from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response

from app.chat_models import MAX_ID, SendMessageRequest, decode_cursor
from app.chat_repository import ChatRepository, get_chat_repository
from app.config import settings
from app.schemas import UserResponse
from app.security import LoginLimiter

chat_limiter = LoginLimiter(settings.chat_max_attempts, settings.chat_window)


def create_chat_router(authenticate, verify_origin):
    router = APIRouter(prefix="/api/ai/conversations", tags=["AI 助手"])

    def check_send_limit(user_id):
        wait = chat_limiter.check(str(user_id))
        if wait:
            raise HTTPException(429, "发送过于频繁，请稍后重试。", headers={"Retry-After": str(wait)})

    @router.get("")
    def history(user: UserResponse = Depends(authenticate), repo: ChatRepository = Depends(get_chat_repository),
                limit: int = Query(20, ge=1, le=100), cursor: str | None = Query(None, max_length=512)):
        return {"success": True, "data": repo.list_conversations(user.id, limit, decode_cursor(cursor, "history", user.id))}

    @router.post("", status_code=201, dependencies=[Depends(verify_origin)])
    def create(body: SendMessageRequest, response: Response, user: UserResponse = Depends(authenticate),
               repo: ChatRepository = Depends(get_chat_repository)):
        check_send_limit(user.id)
        data, created = repo.send(user.id, None, str(body.request_id), body.content)
        response.status_code = 201 if created else 200
        return {"success": True, "data": data}

    @router.get("/{conversation_id}/messages")
    def messages(user: UserResponse = Depends(authenticate), repo: ChatRepository = Depends(get_chat_repository),
                 conversation_id: int = Path(gt=0, le=MAX_ID), limit: int = Query(50, ge=1, le=100),
                 before: str | None = Query(None, max_length=512)):
        return {"success": True, "data": repo.get_messages(user.id, conversation_id, limit,
                decode_cursor(before, "messages", user.id, conversation_id))}

    @router.post("/{conversation_id}/messages", status_code=201, dependencies=[Depends(verify_origin)])
    def append(body: SendMessageRequest, response: Response, user: UserResponse = Depends(authenticate),
               repo: ChatRepository = Depends(get_chat_repository), conversation_id: int = Path(gt=0, le=MAX_ID)):
        check_send_limit(user.id)
        data, created = repo.send(user.id, conversation_id, str(body.request_id), body.content)
        response.status_code = 201 if created else 200
        return {"success": True, "data": data}

    return router
