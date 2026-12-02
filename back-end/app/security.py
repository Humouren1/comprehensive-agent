import hashlib
import secrets
import time
from collections import deque
from threading import Lock

from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

password_hasher = PasswordHash.recommended()
# Keep unknown users on the password-verification path as well.
dummy_hash = password_hasher.hash(secrets.token_urlsafe(32))


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        return password_hasher.verify(password, stored_hash)
    except (UnknownHashError, ValueError):
        return False


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class LoginLimiter:
    """A bounded, thread-safe per-IP limiter for a single development worker."""

    def __init__(self, limit: int, window: int):
        self.limit = limit
        self.window = window
        self.attempts: dict[str, deque[float]] = {}
        self.lock = Lock()

    def check(self, client_ip: str) -> int:
        """Return retry-after seconds, or zero when the request may proceed."""
        now = time.monotonic()
        with self.lock:
            for ip, entries in list(self.attempts.items()):
                while entries and entries[0] <= now - self.window:
                    entries.popleft()
                if not entries:
                    del self.attempts[ip]
            if client_ip not in self.attempts and len(self.attempts) >= 10_000:
                return self.window
            entries = self.attempts.setdefault(client_ip, deque())
            if len(entries) >= self.limit:
                return max(1, int(self.window - (now - entries[0])) + 1)
            entries.append(now)
            return 0
