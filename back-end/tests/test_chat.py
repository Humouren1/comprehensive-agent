from datetime import datetime
import json
from unittest.mock import Mock
from uuid import uuid4

import pymysql
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main, chat
from app.chat_models import SendMessageRequest, decode_cursor, encode_cursor, utc_string
from app.chat_repository import get_chat_repository
from app.schemas import UserResponse
from app.security import LoginLimiter

ROOT = "/api/ai/conversations"


@pytest.fixture
def client(monkeypatch):
    main.app.dependency_overrides[main.current_user] = lambda: UserResponse(id=42, email="chat@example.com", display_name="Chat")
    repo = Mock()
    repo.list_conversations.return_value = {"items": [], "next_cursor": None}
    repo.get_messages.return_value = {"conversation": {}, "messages": [], "previous_cursor": None}
    repo.send.return_value = ({"conversation": {}, "messages": []}, True)
    main.app.dependency_overrides[get_chat_repository] = lambda: repo
    monkeypatch.setattr(chat, "chat_limiter", LoginLimiter(100, 60))
    try:
        with TestClient(main.app, raise_server_exceptions=False) as value:
            yield value, repo
    finally:
        main.app.dependency_overrides.clear()


@pytest.mark.parametrize("method,path", [("GET", ROOT), ("POST", ROOT), ("GET", ROOT + "/1/messages"), ("POST", ROOT + "/1/messages")])
def test_requires_session(method, path):
    with TestClient(main.app) as client:
        response = client.request(method, path, json={"request_id": str(uuid4()), "content": "hello"} if method == "POST" else None)
    assert response.status_code == 401
    assert set(response.json()) == {"detail"}
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("content", ["", " \n\t", "a" * 4001, "😀" * 2001, "\ud800", 123, None])
def test_invalid_content(client, content):
    http, repo = client
    response = http.post(ROOT, content=json.dumps({"request_id": str(uuid4()), "content": content}), headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert set(response.json()) == {"detail"}
    repo.send.assert_not_called()


@pytest.mark.parametrize("extra", [{"request_id": "not-uuid"}, {"user_id": 7}, {"role": "assistant"}, {"messages": []}])
def test_rejects_forged_request_fields(client, extra):
    http, repo = client
    response = http.post(ROOT, json={"request_id": str(uuid4()), "content": "text", **extra})
    assert response.status_code == 422
    repo.send.assert_not_called()


def test_content_uuid_status_and_defaults(client):
    http, repo = client
    key = str(uuid4()).upper()
    response = http.post(ROOT, json={"request_id": key, "content": "  first\nsecond 😀  "})
    assert response.status_code == 201
    repo.send.assert_called_with(42, None, key.lower(), "first\nsecond 😀")
    repo.send.return_value = ({"conversation": {}, "messages": []}, False)
    assert http.post(ROOT + "/12/messages", json={"request_id": key, "content": "again"}).status_code == 200
    repo.send.assert_called_with(42, 12, key.lower(), "again")
    assert http.get(ROOT).json() == {"success": True, "data": {"items": [], "next_cursor": None}}
    repo.list_conversations.assert_called_with(42, 20, None)
    assert http.get(ROOT + "/12/messages").status_code == 200
    repo.get_messages.assert_called_with(42, 12, 50, None)
    assert len(SendMessageRequest(request_id=key, content="  " + "😀" * 2000 + "  ").content) == 2000


@pytest.mark.parametrize("path", ["?limit=0", "?limit=101", "?limit=abc", "?cursor=bad", "?cursor=", "/0/messages", "/-1/messages", "/9223372036854775808/messages", "/1/messages?before=bad", "/1/messages?limit=101"])
def test_invalid_pagination(client, path):
    http, repo = client
    assert http.get(ROOT + path).status_code == 422
    repo.list_conversations.assert_not_called()
    repo.get_messages.assert_not_called()


def test_scoped_cursor_validation():
    stamp = datetime(2026, 12, 3, 12, 34, 56, 123456)
    token = encode_cursor("history", 42, utc_string(stamp), "19")
    assert decode_cursor(token, "history", 42) == (stamp, 19)
    with pytest.raises(HTTPException):
        decode_cursor(token, "history", 43)
    token = encode_cursor("messages", 42, "12", "19")
    assert decode_cursor(token, "messages", 42, 12) == 19
    with pytest.raises(HTTPException):
        decode_cursor(token, "messages", 42, 13)


@pytest.mark.parametrize("exception,status", [(HTTPException(404, "对话不存在。"), 404), (HTTPException(409, "请求冲突。"), 409), (pymysql.OperationalError(2003, "private-db-details"), 503), (RuntimeError("private-internal-error"), 500)])
def test_chat_errors_are_safe_and_not_cached(client, exception, status):
    http, repo = client
    repo.send.side_effect = exception
    result = http.post(ROOT, json={"request_id": str(uuid4()), "content": "sensitive-message"})
    assert result.status_code == status
    assert set(result.json()) == {"detail"}
    assert "private-" not in result.text and "sensitive-message" not in result.text
    assert result.headers["cache-control"] == "no-store"


def test_origin_cors_and_account_rate_limit(client, monkeypatch):
    http, repo = client
    body = {"request_id": str(uuid4()), "content": "hello"}
    assert http.post(ROOT, json=body, headers={"Origin": "https://invalid.example"}).status_code == 403
    repo.send.assert_not_called()
    preflight = http.options(ROOT, headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "cache-control"})
    assert preflight.status_code == 200
    monkeypatch.setattr(chat, "chat_limiter", LoginLimiter(1, 60))
    assert http.post(ROOT, json=body).status_code == 201
    blocked = http.post(ROOT, json=body)
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0
    main.app.dependency_overrides[main.current_user] = lambda: UserResponse(id=43, email="other@example.com", display_name="Other")
    assert http.post(ROOT, json=body).status_code == 201
