import pymysql
import pytest
from fastapi.testclient import TestClient

from app import main
from app.database import get_repository
from app.security import LoginLimiter, verify_password

PASSWORD = "  register-test-password  "
VALID = {"name": "  测试用户  ", "email": " NEW@EXAMPLE.COM ", "password": PASSWORD}


class RegistrationRepository:
    def __init__(self):
        self.users = {}

    def create_user(self, email, password_hash, name):
        if email in self.users:
            raise pymysql.IntegrityError(1062, "duplicate entry")
        user_id = len(self.users) + 1
        self.users[email] = {"id": user_id, "email": email, "password_hash": password_hash, "name": name}
        return user_id

    def find_user(self, email):
        return self.users.get(email)


@pytest.fixture
def repository():
    return RegistrationRepository()


@pytest.fixture
def client(repository, monkeypatch):
    monkeypatch.setattr(main, "register_limiter", LoginLimiter(20, 300))
    monkeypatch.setattr(main, "limiter", LoginLimiter(20, 300))
    main.app.dependency_overrides[get_repository] = lambda: repository
    try:
        with TestClient(main.app) as test_client:
            yield test_client
    finally:
        main.app.dependency_overrides.clear()


def test_register_normalizes_identity_and_hashes_exact_password(client, repository):
    response = client.post("/api/auth/register", json=VALID)
    assert response.status_code == 201
    assert response.json() == {"success": True, "user": {
        "id": 1, "email": "new@example.com", "display_name": "测试用户",
    }}
    stored_hash = repository.users["new@example.com"]["password_hash"]
    assert stored_hash.startswith("$argon2id$")
    assert verify_password(PASSWORD, stored_hash)
    assert not verify_password(PASSWORD.strip(), stored_hash)
    assert PASSWORD not in response.text and stored_hash not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert "set-cookie" not in response.headers
    assert not client.cookies
    assert client.get("/api/auth/me").status_code == 401


def test_duplicate_email_preserves_existing_account(client, repository):
    assert client.post("/api/auth/register", json=VALID).status_code == 201
    original = repository.users["new@example.com"].copy()
    response = client.post("/api/auth/register", json={
        "name": "another-name", "email": "new@example.com", "password": "a-different-password",
    })
    assert response.status_code == 409
    assert response.json()["success"] is False
    assert "已注册" in response.json()["message"]
    assert repository.users == {"new@example.com": original}
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("patch", [
    {"name": " \n\t "}, {"name": "a" * 256}, {"name": None}, {"name": 123},
    {"email": "not-an-email"}, {"email": "a" * 245 + "@example.com"},
    {"password": "a" * 11}, {"password": "a" * 1025}, {"password": None}, {"password": 123},
    {"id": 1}, {"is_active": 1}, {"password_hash": "injected"}, {"confirmPassword": PASSWORD},
])
def test_invalid_registration_never_creates_account(client, repository, patch):
    response = client.post("/api/auth/register", json={**VALID, **patch})
    assert response.status_code == 422
    assert response.json()["success"] is False
    assert set(response.json()) == {"success", "message"}
    assert PASSWORD not in response.text
    assert not repository.users
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("body", [{}, {"email": "new@example.com", "password": PASSWORD}, []])
def test_missing_fields_and_invalid_body(client, repository, body):
    assert client.post("/api/auth/register", json=body).status_code == 422
    assert not repository.users


@pytest.mark.parametrize("name,password", [("用", "a" * 12), ("名" * 255, "a" * 1024), ("😀", "🔒" * 12)])
def test_valid_boundaries_and_unicode(client, repository, name, password):
    response = client.post("/api/auth/register", json={**VALID, "name": name, "password": password})
    assert response.status_code == 201
    assert response.json()["user"]["display_name"] == name
    assert verify_password(password, repository.users["new@example.com"]["password_hash"])


def test_register_limiter_does_not_block_login(client, repository, monkeypatch):
    monkeypatch.setattr(main, "register_limiter", LoginLimiter(1, 300))
    assert client.post("/api/auth/register", json=VALID).status_code == 201
    response = client.post("/api/auth/register", json={**VALID, "email": "second@example.com"})
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0
    assert len(repository.users) == 1
    assert client.post("/api/auth/login", json={"email": "missing@example.com", "password": PASSWORD}).status_code == 401


def test_register_checks_origin_and_supports_frontend_cors(client, repository):
    for headers in ({"Origin": "https://untrusted.example"}, {"Sec-Fetch-Site": "cross-site"}):
        assert client.post("/api/auth/register", json=VALID, headers=headers).status_code == 403
    assert not repository.users
    response = client.post("/api/auth/register", json=VALID, headers={"Origin": "http://localhost:5173"})
    assert response.status_code == 201
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"


@pytest.mark.parametrize("error", [
    pymysql.OperationalError(2003, "private-db-details"),
    pymysql.IntegrityError(1452, "private-constraint-details"),
])
def test_database_errors_do_not_report_success_or_leak_details(client, repository, monkeypatch, error):
    def fail(*_args):
        raise error
    monkeypatch.setattr(repository, "create_user", fail)
    response = client.post("/api/auth/register", json=VALID)
    assert response.status_code == 503
    assert response.json()["success"] is False
    assert "private-" not in response.text
    assert "set-cookie" not in response.headers
