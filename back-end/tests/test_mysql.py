"""Opt-in MySQL integration check: all test rows are rolled back."""

from contextlib import contextmanager
import os
import secrets

import pytest
from fastapi.testclient import TestClient

from app import main
from app.database import AuthRepository, Database, get_repository
from app.security import LoginLimiter, hash_password, token_digest, verify_password

pytestmark = pytest.mark.skipif(os.getenv("RUN_MYSQL_TESTS") != "1", reason="Set RUN_MYSQL_TESTS=1 to check local MySQL")


def test_real_mysql_login_lifecycle(monkeypatch):
    with Database().connection() as connection:
        class TransactionDatabase:
            @contextmanager
            def connection(self):
                yield connection

        repo = AuthRepository(TransactionDatabase())
        email = f"integration-{secrets.token_hex(8)}@example.com"
        password = secrets.token_urlsafe(24)
        try:
            repo.create_user(email, hash_password(password), "集成测试")
            assert repo.find_user(email)["password_hash"] != password
            assert repo.find_user("' OR 1=1 --") is None
            main.app.dependency_overrides[get_repository] = lambda: repo
            monkeypatch.setattr(main, "limiter", LoginLimiter(20, 300))
            with TestClient(main.app) as client:
                assert client.post("/api/auth/login", json={"email": email, "password": "wrong"}).status_code == 401
                response = client.post("/api/auth/login", json={"email": email, "password": password})
                assert response.status_code == 200
                assert response.json()["user"]["email"] == email
                assert client.get("/api/auth/me").status_code == 200
                token = client.cookies["agent_session"]
                assert repo.session_user(token_digest(token)) is not None
                assert client.post("/api/auth/logout").status_code == 200
                assert repo.session_user(token_digest(token)) is None
                assert client.get("/api/auth/me").status_code == 401
                client.post("/api/auth/login", json={"email": email, "password": password})
                with connection.cursor() as cursor:
                    cursor.execute("UPDATE auth_sessions SET expires_at = UTC_TIMESTAMP() - INTERVAL 1 SECOND WHERE user_id = %s", (repo.find_user(email)["id"],))
                assert client.get("/api/auth/me").status_code == 401
        finally:
            main.app.dependency_overrides.clear()
            connection.rollback()


def test_real_mysql_register_duplicate_and_login(monkeypatch):
    with Database().connection() as connection:
        class TransactionDatabase:
            @contextmanager
            def connection(self):
                yield connection

        repo = AuthRepository(TransactionDatabase())
        email = f"registration-{secrets.token_hex(8)}@example.com"
        password = "  " + secrets.token_urlsafe(24) + "  "
        name = "O'Reilly 测试 😀"
        main.app.dependency_overrides[get_repository] = lambda: repo
        monkeypatch.setattr(main, "limiter", LoginLimiter(20, 300))
        monkeypatch.setattr(main, "register_limiter", LoginLimiter(20, 300))
        try:
            with TestClient(main.app) as client:
                response = client.post("/api/auth/register", json={
                    "name": f" {name} ", "email": f" {email.upper()} ", "password": password,
                })
                assert response.status_code == 201
                assert response.json()["user"]["email"] == email
                assert response.json()["user"]["display_name"] == name
                assert "set-cookie" not in response.headers
                assert client.get("/api/auth/me").status_code == 401
                user = repo.find_user(email)
                assert user["is_active"] == 1
                assert verify_password(password, user["password_hash"])
                assert not verify_password(password.strip(), user["password_hash"])
                with connection.cursor() as cursor:
                    cursor.execute("SELECT COUNT(*) AS count FROM auth_sessions WHERE user_id = %s", (user["id"],))
                    assert cursor.fetchone()["count"] == 0
                duplicate = client.post("/api/auth/register", json={
                    "name": "replacement", "email": email, "password": "different-password",
                })
                assert duplicate.status_code == 409
                assert repo.find_user(email) == user
                assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200
                assert client.get("/api/auth/me").json()["user"]["id"] == user["id"]
                assert client.post("/api/auth/logout").status_code == 200
                assert client.get("/api/auth/me").status_code == 401
        finally:
            main.app.dependency_overrides.clear()
            connection.rollback()
        assert repo.find_user(email) is None
