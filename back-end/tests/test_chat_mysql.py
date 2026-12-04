"""Opt-in real InnoDB tests. Ordinary tests roll back; concurrency uses owned fixtures."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import os
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main, chat
from app.chat_repository import ChatRepository, get_chat_repository
from app.database import AuthRepository, Database, get_repository
from app.security import LoginLimiter, hash_password

pytestmark = pytest.mark.skipif(os.getenv("RUN_MYSQL_TESTS") != "1", reason="Set RUN_MYSQL_TESTS=1 to check local MySQL")
ROOT = "/api/ai/conversations"


def payload(content="hello", key=None):
    return {"request_id": key or str(uuid4()), "content": content}


@pytest.fixture
def db_client(monkeypatch):
    with Database().connection() as connection:
        class TransactionDatabase:
            @contextmanager
            def connection(self):
                # Savepoints give each API call rollback semantics inside the test transaction.
                with connection.cursor() as cursor:
                    cursor.execute("SAVEPOINT api_request")
                try:
                    yield connection
                except Exception:
                    with connection.cursor() as cursor:
                        cursor.execute("ROLLBACK TO SAVEPOINT api_request")
                    raise

        database = TransactionDatabase()
        auth = AuthRepository(database)
        repo = ChatRepository(database)
        password = "test-only-chat-password"
        emails = [f"chat-{uuid4().hex}@example.com" for _ in range(2)]
        ids = [auth.create_user(email, hash_password(password), "Chat test") for email in emails]
        main.app.dependency_overrides[get_repository] = lambda: auth
        main.app.dependency_overrides[get_chat_repository] = lambda: repo
        monkeypatch.setattr(main, "limiter", LoginLimiter(100, 60))
        monkeypatch.setattr(chat, "chat_limiter", LoginLimiter(1000, 60))
        try:
            with TestClient(main.app, raise_server_exceptions=False) as client:
                assert client.post("/api/auth/login", json={"email": emails[0], "password": password}).status_code == 200
                yield client, repo, connection, emails, password, ids
        finally:
            main.app.dependency_overrides.clear()
            connection.rollback()


def test_rounds_replay_conflict_and_relogin(db_client):
    http, repo, connection, emails, password, ids = db_client
    first = payload("  " + "😀中文" * 30 + "\n第二行  ")
    response = http.post(ROOT, json=first)
    assert response.status_code == 201
    result = response.json()["data"]
    cid = result["conversation"]["id"]
    assert isinstance(cid, str)
    assert result["conversation"]["title"] == first["content"].strip()[:24]
    assert result["conversation"]["preview"] == first["content"].strip()[:80]
    assert result["conversation"]["message_count"] == 2
    assert [x["role"] for x in result["messages"]] == ["user", "assistant"]
    assert result["messages"][1]["content"] == "模型暂未接入"
    assert all(isinstance(m["id"], str) and m["created_at"].endswith("Z") for m in result["messages"])
    replay = http.post(ROOT, json=first)
    assert replay.status_code == 200 and replay.json()["data"] == result
    assert http.post(ROOT, json={**first, "content": "changed"}).status_code == 409
    second = payload("O'Reilly\n继续")
    path = ROOT + f"/{cid}/messages"
    appended = http.post(path, json=second)
    assert appended.status_code == 201
    assert appended.json()["data"]["conversation"]["message_count"] == 4
    assert http.post(path, json=second).json() == appended.json()
    assert http.post(path, json={**second, "content": "changed"}).status_code == 409
    retry_first = http.post(ROOT, json=first).json()["data"]
    assert retry_first["messages"] == result["messages"]
    assert retry_first["conversation"]["message_count"] == 4
    assert len(http.get(path).json()["data"]["messages"]) == 4
    assert http.post("/api/auth/logout").status_code == 200
    assert http.get(ROOT).status_code == 401
    assert http.post("/api/auth/login", json={"email": emails[0], "password": password}).status_code == 200
    assert http.get(ROOT).json()["data"]["items"][0]["id"] == cid


def test_owner_checks_and_creation_key_scope(db_client):
    http, repo, connection, emails, password, ids = db_client
    body = payload()
    first = http.post(ROOT, json=body).json()["data"]["conversation"]["id"]
    assert http.post("/api/auth/login", json={"email": emails[1], "password": password}).status_code == 200
    assert http.get(ROOT).json()["data"]["items"] == []
    assert http.get(ROOT + f"/{first}/messages").status_code == 404
    assert http.post(ROOT + f"/{first}/messages", json=payload()).status_code == 404
    assert http.get(ROOT + "/9223372036854775807/messages").status_code == 404
    second = http.post(ROOT, json=body)
    assert second.status_code == 201 and second.json()["data"]["conversation"]["id"] != first


def test_keyset_pagination_and_same_timestamp_ties(db_client):
    http, repo, connection, emails, password, ids = db_client
    created = [http.post(ROOT, json=payload(f"conversation {i}")).json()["data"]["conversation"]["id"] for i in range(5)]
    with connection.cursor() as query:
        query.execute("UPDATE ai_conversations SET updated_at = '2026-01-01 00:00:00.123456' WHERE user_id = %s", (ids[0],))
    fetched, cursor = [], None
    for _ in range(3):
        page = http.get(ROOT, params={"limit": 2, **({"cursor": cursor} if cursor else {})}).json()["data"]
        fetched.extend(item["id"] for item in page["items"])
        cursor = page["next_cursor"]
    assert fetched == list(reversed(created)) and cursor is None
    path = ROOT + f"/{created[0]}/messages"
    for i in range(3):
        assert http.post(path, json=payload(f"message {i}")).status_code == 201
    all_messages, before = [], None
    for _ in range(3):
        page = http.get(path, params={"limit": 3, **({"before": before} if before else {})}).json()["data"]
        all_messages = page["messages"] + all_messages
        before = page["previous_cursor"]
    msg_ids = [int(m["id"]) for m in all_messages]
    assert len(msg_ids) == len(set(msg_ids)) == 8
    assert msg_ids == sorted(msg_ids) and before is None
    assert http.get(ROOT).json()["data"]["items"][0]["id"] == created[0]


def test_partial_write_rolls_back_creation_and_append(db_client, monkeypatch):
    http, repo, connection, emails, password, ids = db_client
    existing = http.post(ROOT, json=payload()).json()["data"]["conversation"]
    def fail(query, cid, key, content):
        query.execute("INSERT INTO ai_messages (conversation_id, request_id, role, content, created_at) VALUES (%s, %s, 'user', %s, UTC_TIMESTAMP(6))", (cid, key, content))
        raise RuntimeError("injected failure after user message")
    monkeypatch.setattr(repo, "_insert_turn", fail)
    assert http.post(ROOT, json=payload()).status_code == 500
    path = ROOT + f"/{existing['id']}/messages"
    assert http.post(path, json=payload()).status_code == 500
    result = http.get(path).json()["data"]
    assert result["conversation"] == existing and len(result["messages"]) == 2
    assert len(http.get(ROOT).json()["data"]["items"]) == 1


@pytest.fixture
def committed_user():
    """Concurrency needs separate connections to see the same committed account."""
    database = Database()
    user_id = AuthRepository(database).create_user(f"parallel-chat-{uuid4().hex}@example.com", hash_password(uuid4().hex), "Chat concurrency test")
    try:
        yield database, user_id
    finally:
        # Only rows belonging to this freshly created fixture account are removed.
        with database.connection() as connection, connection.cursor() as query:
            query.execute("DELETE m FROM ai_messages m JOIN ai_conversations c ON c.id = m.conversation_id WHERE c.user_id = %s", (user_id,))
            query.execute("DELETE FROM ai_conversations WHERE user_id = %s", (user_id,))
            query.execute("DELETE FROM use_data WHERE id = %s", (user_id,))


def parallel_send(repo, user_id, cid, contents, key=None):
    barrier = Barrier(len(contents))
    def run(content):
        barrier.wait(timeout=10)
        try:
            return repo.send(user_id, cid, key or str(uuid4()), content)
        except HTTPException as error:
            return error.status_code
    with ThreadPoolExecutor(max_workers=len(contents)) as pool:
        return list(pool.map(run, contents))


def test_concurrent_replays_and_serialized_turns(committed_user):
    database, user_id = committed_user
    repo = ChatRepository(database)
    results = parallel_send(repo, user_id, None, ["first"] * 6, str(uuid4()))
    assert sum(created for _, created in results) == 1
    assert len({data["conversation"]["id"] for data, _ in results}) == 1
    assert len({data["messages"][0]["id"] for data, _ in results}) == 1
    cid = int(results[0][0]["conversation"]["id"])
    results = parallel_send(repo, user_id, cid, ["second"] * 6, str(uuid4()))
    assert sum(created for _, created in results) == 1
    assert len({data["messages"][0]["id"] for data, _ in results}) == 1
    results = parallel_send(repo, user_id, cid, [f"unique-{i}" for i in range(6)])
    assert all(created for _, created in results)
    page = repo.get_messages(user_id, cid, 100)
    assert page["conversation"]["message_count"] == len(page["messages"]) == 16
    assert [m["role"] for m in page["messages"]] == ["user", "assistant"] * 8
    for target in [None, cid]:
        conflicts = parallel_send(repo, user_id, target, ["one", "two"], str(uuid4()))
        assert sum(result == 409 for result in conflicts) == 1
        assert sum(isinstance(result, tuple) and result[1] for result in conflicts) == 1


def test_real_transaction_failure_has_no_partial_rows(committed_user, monkeypatch):
    database, user_id = committed_user
    repo = ChatRepository(database)
    saved, _ = repo.send(user_id, None, str(uuid4()), "saved")
    def fail(query, cid, key, content):
        query.execute("INSERT INTO ai_messages (conversation_id, request_id, role, content, created_at) VALUES (%s, %s, 'user', %s, UTC_TIMESTAMP(6))", (cid, key, content))
        raise RuntimeError("injected failure")
    monkeypatch.setattr(repo, "_insert_turn", fail)
    for cid in [None, int(saved["conversation"]["id"])]:
        with pytest.raises(RuntimeError):
            repo.send(user_id, cid, str(uuid4()), "failed turn")
    assert repo.list_conversations(user_id, 100)["items"] == [saved["conversation"]]
    assert len(repo.get_messages(user_id, int(saved["conversation"]["id"]), 100)["messages"]) == 2
