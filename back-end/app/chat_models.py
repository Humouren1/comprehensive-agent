"""Chat contract, UTC serialization and scoped keyset cursors."""

import base64
import binascii
import json
import re
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_ID = 9223372036854775807


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    content: str = Field(strict=True, min_length=1)

    @field_validator("content")
    @classmethod
    def clean_content(cls, content):
        content = content.strip()
        # Strict encoding also rejects unpaired surrogates before reaching MySQL.
        if not content or len(content.encode("utf-16-le")) // 2 > 4000:
            raise ValueError("消息必须为 1–4000 个 UTF-16 单元")
        return content


def utc_string(value: datetime) -> str:
    return value.replace(tzinfo=timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def conversation_json(row):
    return {"id": str(row["id"]), "title": row["title"], "preview": row["preview"],
            "message_count": row["message_count"], "created_at": utc_string(row["created_at"]),
            "updated_at": utc_string(row["updated_at"])}


def message_json(row):
    return {"id": str(row["id"]), "role": row["role"], "content": row["content"],
            "created_at": utc_string(row["created_at"])}


def encode_cursor(kind, user_id, *values):
    raw = json.dumps([1, kind, str(user_id), *values], separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(token, kind, user_id, conversation_id=None):
    if token is None:
        return None
    try:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", token):
            raise ValueError()
        data = json.loads(base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True))
        if (not isinstance(data, list) or len(data) != 5 or data[:3] != [1, kind, str(user_id)]
                or not isinstance(data[4], str) or not data[4].isascii() or not data[4].isdigit()
                or not 1 <= int(data[4]) <= MAX_ID):
            raise ValueError()
        if kind == "history":
            if not isinstance(data[3], str) or not data[3].endswith("Z"):
                raise ValueError()
            stamp = datetime.fromisoformat(data[3].replace("Z", "+00:00"))
            if stamp.utcoffset().total_seconds() != 0 or stamp.year < 1000:
                raise ValueError()
            return stamp.replace(tzinfo=None), int(data[4])
        if data[3] != str(conversation_id):
            raise ValueError()
        return int(data[4])
    except (ValueError, TypeError, binascii.Error, UnicodeError, OverflowError):
        raise HTTPException(422, "分页游标无效，请刷新对话。") from None
