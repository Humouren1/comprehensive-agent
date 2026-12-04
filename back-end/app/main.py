import logging
import secrets
from typing import Annotated

import pymysql
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.chat import create_chat_router
from app.database import AuthRepository, get_repository
from app.schemas import AuthResponse, LoginRequest, RegisterRequest, SuccessResponse, UserResponse
from app.security import LoginLimiter, dummy_hash, hash_password, token_digest, verify_password

logger = logging.getLogger(__name__)
app = FastAPI(title="Agent Workspace API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.allowed_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Accept", "Cache-Control"],
)

limiter = LoginLimiter(settings.login_max_attempts, settings.login_window)
register_limiter = LoginLimiter(settings.register_max_attempts, settings.register_window)
Repository = Annotated[AuthRepository, Depends(get_repository)]


@app.middleware("http")
async def prevent_auth_caching(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/api/auth/", "/api/ai/")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(HTTPException)
async def http_error(_request: Request, error: HTTPException):
    if _request.url.path.startswith("/api/ai/"):
        return JSONResponse(status_code=error.status_code, content={"detail": error.detail},
                            headers={**(error.headers or {}), "Cache-Control": "no-store"})
    return JSONResponse(
        status_code=error.status_code,
        content={"success": False, "message": error.detail},
        headers=error.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, _error: RequestValidationError):
    if request.url.path.startswith("/api/ai/"):
        return JSONResponse(status_code=422, content={"detail": "消息、请求 ID 或分页参数无效。"}, headers={"Cache-Control": "no-store"})
    # Never include Pydantic's raw `input` field: it can contain the password.
    message = "请提供有效的邮箱和密码。"
    if request.url.path == "/api/auth/register":
        message = "请提供 1–255 个字符的昵称、有效邮箱和 12–1024 个字符的密码。"
    return JSONResponse(status_code=422, content={"success": False, "message": message})


@app.exception_handler(pymysql.MySQLError)
async def database_error(_request: Request, error: pymysql.MySQLError):
    logger.error("Database request failed (%s)", type(error).__name__)
    if _request.url.path.startswith("/api/ai/"):
        return JSONResponse(status_code=503, content={"detail": "对话服务暂时不可用，请稍后重试。"}, headers={"Cache-Control": "no-store"})
    return JSONResponse(status_code=503, content={"success": False, "message": "账户服务暂时不可用，请稍后重试。"})


def verify_origin(request: Request):
    origin = request.headers.get("origin")
    if (origin and origin not in settings.allowed_origins) or request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(status_code=403, detail="不允许来自此来源的请求。")


def public_user(user: dict) -> UserResponse:
    return UserResponse(id=user["id"], email=user["email"], display_name=user["name"] or user["email"])


def current_user(request: Request, repo: Repository) -> UserResponse:
    token = request.cookies.get(settings.cookie_name)
    user = repo.session_user(token_digest(token)) if token else None
    if not user:
        raise HTTPException(status_code=401, detail="尚未登录或登录已过期。")
    return public_user(user)


@app.get("/api/health", response_model=SuccessResponse)
def health():
    """Application liveness; this endpoint does not check MySQL readiness."""
    return SuccessResponse()


@app.exception_handler(Exception)
async def unexpected_error(request: Request, error: Exception):
    logger.error("Request failed (%s)", type(error).__name__)
    content = {"detail": "对话保存失败，请稍后重试。"} if request.url.path.startswith("/api/ai/") else {"success": False, "message": "服务暂时不可用。"}
    return JSONResponse(status_code=500, content=content, headers={"Cache-Control": "no-store"})


@app.post("/api/auth/login", response_model=AuthResponse, dependencies=[Depends(verify_origin)])
def login(body: LoginRequest, request: Request, response: Response, repo: Repository):
    retry_after = limiter.check(request.client.host if request.client else "unknown")
    if retry_after:
        raise HTTPException(429, "登录尝试较频繁，请稍后再试。", headers={"Retry-After": str(retry_after)})

    user = repo.find_user(str(body.email))
    password_ok = verify_password(body.password, user["password_hash"] if user else dummy_hash)
    if not user or not password_ok or not user["is_active"]:
        raise HTTPException(401, "邮箱或密码不正确，请检查后重试。")

    token = secrets.token_urlsafe(32)
    previous = request.cookies.get(settings.cookie_name)
    repo.create_session(user["id"], token_digest(token), settings.session_ttl, token_digest(previous) if previous else None)
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=settings.session_ttl,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api",
    )
    return AuthResponse(user=public_user(user))


@app.post("/api/auth/register", status_code=201, response_model=AuthResponse, dependencies=[Depends(verify_origin)])
def register(body: RegisterRequest, request: Request, repo: Repository):
    """Create an account; the user signs in separately through the login page."""
    retry_after = register_limiter.check(request.client.host if request.client else "unknown")
    if retry_after:
        raise HTTPException(429, "操作较频繁，请稍后再试。", headers={"Retry-After": str(retry_after)})

    email = str(body.email)
    try:
        user_id = repo.create_user(email, hash_password(body.password), body.name)
    except pymysql.IntegrityError as error:
        # The database unique index also handles simultaneous registrations.
        if error.args and error.args[0] == 1062:
            raise HTTPException(409, "该邮箱已注册，请使用其他邮箱，或返回登录。") from None
        raise

    return AuthResponse(user=UserResponse(id=user_id, email=email, display_name=body.name))


@app.get("/api/auth/me", response_model=AuthResponse)
def me(user: Annotated[UserResponse, Depends(current_user)]):
    """Reuse current_user as a dependency for future protected endpoints."""
    return AuthResponse(user=user)


@app.post("/api/auth/logout", response_model=SuccessResponse, dependencies=[Depends(verify_origin)])
def logout(request: Request, response: Response, repo: Repository):
    token = request.cookies.get(settings.cookie_name)
    if token:
        repo.delete_session(token_digest(token))
    response.delete_cookie(settings.cookie_name, path="/api", httponly=True, secure=settings.cookie_secure, samesite="lax")
    return SuccessResponse()


app.include_router(create_chat_router(current_user, verify_origin))
