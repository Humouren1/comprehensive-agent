"""All writes for a turn commit together; IDs and unique keys arbitrate retries."""

from fastapi import HTTPException

from app.database import Database
from app.chat_models import conversation_json, message_json, encode_cursor, utc_string

ASSISTANT_REPLY = "模型暂未接入"
SUMMARY = "id, title, preview, message_count, created_at, updated_at"


class ChatRepository:
    def __init__(self, database):
        self.database = database

    def list_conversations(self, user_id, limit, cursor=None):
        with self.database.connection() as connection, connection.cursor() as query:
            sql = f"SELECT {SUMMARY} FROM ai_conversations WHERE user_id = %s"
            args = [user_id]
            if cursor:
                stamp, last_id = cursor
                sql += " AND (updated_at < %s OR (updated_at = %s AND id < %s))"
                args.extend([stamp, stamp, last_id])
            query.execute(sql + " ORDER BY updated_at DESC, id DESC LIMIT %s", (*args, limit + 1))
            rows = query.fetchall()
            page = rows[:limit]
            token = encode_cursor("history", user_id, utc_string(page[-1]["updated_at"]), str(page[-1]["id"])) if len(rows) > limit else None
            return {"items": [conversation_json(row) for row in page], "next_cursor": token}

    def get_messages(self, user_id, conversation_id, limit, before=None):
        with self.database.connection() as connection, connection.cursor() as query:
            # Hold a shared row lock so the count and fetched page describe the same state.
            query.execute(f"SELECT {SUMMARY} FROM ai_conversations WHERE id = %s AND user_id = %s LOCK IN SHARE MODE",
                          (conversation_id, user_id))
            conversation = query.fetchone()
            if not conversation:
                raise HTTPException(404, "对话不存在。")
            sql = "SELECT id, role, content, created_at FROM ai_messages WHERE conversation_id = %s"
            args = [conversation_id]
            if before:
                sql += " AND id < %s"
                args.append(before)
            query.execute(sql + " ORDER BY id DESC LIMIT %s", (*args, limit + 1))
            rows = query.fetchall()
            page = list(reversed(rows[:limit]))
            token = encode_cursor("messages", user_id, str(conversation_id), str(page[0]["id"])) if len(rows) > limit else None
            return {"conversation": conversation_json(conversation), "messages": [message_json(row) for row in page], "previous_cursor": token}

    def send(self, user_id, conversation_id, request_id, content):
        with self.database.connection() as connection, connection.cursor() as query:
            if conversation_id is None:
                # The unique (user_id, creation_request_id) key serializes concurrent creates.
                # A no-op duplicate update takes an exclusive lock without changing history.
                query.execute(
                    "INSERT INTO ai_conversations (user_id, creation_request_id, title, preview, message_count, created_at, updated_at) "
                    "VALUES (%s, %s, %s, %s, 0, UTC_TIMESTAMP(6), UTC_TIMESTAMP(6)) "
                    "ON DUPLICATE KEY UPDATE id = LAST_INSERT_ID(id)",
                    (user_id, request_id, content[:24], content[:80]),
                )
                conversation_id = query.lastrowid
            query.execute(f"SELECT {SUMMARY} FROM ai_conversations WHERE id = %s AND user_id = %s FOR UPDATE",
                          (conversation_id, user_id))
            conversation = query.fetchone()
            if not conversation:
                raise HTTPException(404, "对话不存在。")
            query.execute("SELECT id, role, content, created_at FROM ai_messages WHERE conversation_id = %s AND request_id = %s ORDER BY id FOR UPDATE",
                          (conversation_id, request_id))
            previous = query.fetchall()
            if previous:
                if len(previous) != 2 or previous[0]["role"] != "user" or previous[1]["role"] != "assistant":
                    raise RuntimeError("Incomplete stored chat turn")
                if previous[0]["content"] != content:
                    raise HTTPException(409, "同一个请求 ID 不能用于不同的消息内容。")
                return {"conversation": conversation_json(conversation), "messages": [message_json(row) for row in previous]}, False

            self._insert_turn(query, conversation_id, request_id, content)
            query.execute("UPDATE ai_conversations SET preview = %s, message_count = message_count + 2, "
                          "updated_at = GREATEST(updated_at, UTC_TIMESTAMP(6)) WHERE id = %s", (content[:80], conversation_id))
            query.execute(f"SELECT {SUMMARY} FROM ai_conversations WHERE id = %s", (conversation_id,))
            conversation = query.fetchone()
            query.execute("SELECT id, role, content, created_at FROM ai_messages WHERE conversation_id = %s AND request_id = %s ORDER BY id",
                          (conversation_id, request_id))
            messages = query.fetchall()
            return {"conversation": conversation_json(conversation), "messages": [message_json(row) for row in messages]}, True

    def _insert_turn(self, query, conversation_id, request_id, content):
        query.execute("INSERT INTO ai_messages (conversation_id, request_id, role, content, created_at) "
                      "VALUES (%s, %s, 'user', %s, UTC_TIMESTAMP(6)), (%s, %s, 'assistant', %s, UTC_TIMESTAMP(6))",
                      (conversation_id, request_id, content, conversation_id, request_id, ASSISTANT_REPLY))


repository = ChatRepository(Database())


def get_chat_repository():
    return repository
