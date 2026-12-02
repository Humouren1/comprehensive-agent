from dataclasses import replace
import time

import pymysql
import pytest
from fastapi.testclient import TestClient

from app import main
from app.database import get_repository
from app.security import LoginLimiter, hash_password, token_digest

PASSWORD = "test-only-correct-password"


class MemoryRepository:
    def __init__(self):
        self.user = {"id": 1, "email": "user@example.com", "name": "测试用户",
                     "password_hash": hash_password(PASSWORD), "is_active": 1}
        self.sessions = {}

    def find_user(self, email):
        return self.user if email == self.user["email"] else None

    def create_session(self, user_id, digest, ttl, previous_digest):
        self.sessions.pop(previous_digest, None)
        self.sessions[digest] = time.time() + ttl

    def session_user(self, digest):
        return self.user if self.sessions.get(digest, 0) > time.time() and self.user["is_active"] else None

    def delete_session(self, digest):
        self.sessions.pop(digest, None)


@pytest.fixture
def repository():
    return MemoryRepository()


@pytest.fixture
def client(repository, monkeypatch):
    monkeypatch.setattr(main, "limiter", LoginLimiter(20, 300))
    main.app.dependency_overrides[get_repository] = lambda: repository
    with TestClient(main.app) as test_client:
        yield test_client
    main.app.dependency_overrides.clear()


def login(client, **kwargs):
    return client.post("/api/auth/login", json={"email": "user@example.com", "password": PASSWORD}, **kwargs)


def test_login_session_and_logout(client, repository):
    response = login(client)
    assert response.status_code == 200
    assert response.json() == {"success": True, "user": {"id": 1, "email": "user@example.com", "display_name": "测试用户"}}
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/api" in cookie
    assert "Max-Age=28800" in cookie
    assert response.headers["cache-control"] == "no-store"
    token = client.cookies["agent_session"]
    assert token not in repository.sessions
    assert token_digest(token) in repository.sessions
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").json() == {"success": True}
    assert token_digest(token) not in repository.sessions
    assert "agent_session" not in client.cookies
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Cookie": f"agent_session={token}"}).status_code == 401


@pytest.mark.parametrize("email,password", [
    ("user@example.com", "wrong-password"),
    ("missing@example.com", PASSWORD),
    ("injection@example.com", "' OR 1=1 --"),
])
def test_invalid_credentials_are_indistinguishable(client, email, password):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 401
    assert response.json() == {"success": False, "message": "邮箱或密码不正确，请检查后重试。"}
    assert "set-cookie" not in response.headers


def test_disabled_user_and_existing_session(client, repository):
    assert login(client).status_code == 200
    repository.user["is_active"] = 0
    assert client.get("/api/auth/me").status_code == 401
    assert login(client).status_code == 401


def test_normalizes_email(client):
    response = client.post("/api/auth/login", json={"email": " USER@EXAMPLE.COM ", "password": PASSWORD})
    assert response.status_code == 200


@pytest.mark.parametrize("body", [
    {"email": "not-an-email", "password": "secret-never-echo-this"},
    {"email": "user@example.com", "password": ""},
    {"email": "user@example.com", "password": 123},
    {"email": "user@example.com", "password": "a" * 1025},
    {"email": "user@example.com", "password": PASSWORD, "admin": True},
])
def test_rejects_invalid_input_without_echoing_password(client, body):
    response = client.post("/api/auth/login", json=body)
    assert response.status_code == 422
    assert set(response.json()) == {"success", "message"}
    assert "secret-never-echo-this" not in response.text


def test_unknown_expired_and_rotated_sessions(client, repository):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Cookie": "agent_session=forged"}).status_code == 401
    login(client)
    old = client.cookies["agent_session"]
    login(client)
    new = client.cookies["agent_session"]
    assert new != old
    assert token_digest(old) not in repository.sessions
    repository.sessions[token_digest(new)] = time.time() - 1
    assert client.get("/api/auth/me").status_code == 401


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(main, "limiter", LoginLimiter(2, 300))
    for _ in range(2):
        assert client.post("/api/auth/login", json={"email": "user@example.com", "password": "wrong"}).status_code == 401
    response = login(client)
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0


def test_limiter_window_recovers(monkeypatch):
    monkeypatch.setattr("app.security.time.monotonic", lambda: 100)
    limiter = LoginLimiter(1, 10)
    assert limiter.check("127.0.0.1") == 0
    assert limiter.check("127.0.0.1") > 0
    monkeypatch.setattr("app.security.time.monotonic", lambda: 111)
    assert limiter.check("127.0.0.1") == 0


def test_browser_origin_and_cors(client):
    assert login(client, headers={"Origin": "https://untrusted.example"}).status_code == 403
    assert client.post("/api/auth/logout", headers={"Origin": "https://untrusted.example"}).status_code == 403
    assert login(client, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    response = login(client, headers={"Origin": "http://localhost:5173"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"


def test_secure_cookie_setting(client, monkeypatch):
    monkeypatch.setattr(main, "settings", replace(main.settings, cookie_secure=True))
    assert "Secure" in login(client).headers["set-cookie"]


def test_database_failure_is_sanitized(client, repository, monkeypatch):
    def fail(_email):
        raise pymysql.OperationalError(2003, "internal-database-secret")
    monkeypatch.setattr(repository, "find_user", fail)
    response = login(client)
    assert response.status_code == 503
    assert "internal-database-secret" not in response.text
    assert "set-cookie" not in response.headers
