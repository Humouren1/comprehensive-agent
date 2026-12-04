"""Read local configuration without embedding credentials in application code."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


@dataclass(frozen=True)
class Settings:
    db_host: str = field(default_factory=lambda: os.getenv("DB_HOST", "127.0.0.1"))
    db_port: int = field(default_factory=lambda: int(os.getenv("DB_PORT", "3306")))
    db_user: str = field(default_factory=lambda: os.getenv("DB_USER", "root"))
    db_password: str = field(default_factory=lambda: os.getenv("DB_PASSWORD", ""), repr=False)
    db_name: str = field(default_factory=lambda: os.getenv("DB_NAME", "comprehensive_agent"))
    db_charset: str = field(default_factory=lambda: os.getenv("DB_CHARSET", "utf8mb4"))
    session_ttl: int = field(default_factory=lambda: int(os.getenv("SESSION_TTL_SECONDS", "28800")))
    cookie_secure: bool = field(default_factory=lambda: os.getenv("COOKIE_SECURE", "false").lower() == "true")
    allowed_origins: tuple[str, ...] = field(default_factory=lambda: tuple(
        value.strip().rstrip("/") for value in os.getenv(
            "ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",") if value.strip()
    ))
    login_max_attempts: int = field(default_factory=lambda: int(os.getenv("LOGIN_MAX_ATTEMPTS", "10")))
    login_window: int = field(default_factory=lambda: int(os.getenv("LOGIN_WINDOW_SECONDS", "300")))
    register_max_attempts: int = field(default_factory=lambda: int(os.getenv("REGISTER_MAX_ATTEMPTS", "5")))
    register_window: int = field(default_factory=lambda: int(os.getenv("REGISTER_WINDOW_SECONDS", "300")))
    cookie_name: str = "agent_session"
    chat_max_attempts: int = field(default_factory=lambda: int(os.getenv("CHAT_MAX_ATTEMPTS", "60")))
    chat_window: int = field(default_factory=lambda: int(os.getenv("CHAT_WINDOW_SECONDS", "60")))

    def __post_init__(self):
        if min(self.session_ttl, self.login_max_attempts, self.login_window,
               self.register_max_attempts, self.register_window, self.chat_max_attempts, self.chat_window) <= 0:
            raise ValueError("Session and rate-limit settings must be positive")
        if "*" in self.allowed_origins:
            raise ValueError("ALLOWED_ORIGINS must contain explicit origins")


settings = Settings()
