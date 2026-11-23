"""Local accounts, argon2id passwords, sessions and CSRF tokens (D36, S51)."""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from clinic_email_agent.adapters.persistence.models import SessionRow, UserRow
from clinic_email_agent.application.ports.repositories import UserRecord, UserRepo
from clinic_email_agent.domain.clock import Clock
from clinic_email_agent.domain.enums import Role

SESSION_COOKIE = "clinic_session"
CSRF_HEADER = "X-CSRF-Token"
SESSION_TTL = timedelta(hours=8)
LOGIN_WINDOW_S = 60.0
LOGIN_ATTEMPTS = 5

_HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)


def hash_password(password: str) -> str:
    """Hash a password with argon2id (D36 parameters)."""
    return _HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Constant-time-ish argon2 verification that never raises for bad input."""
    try:
        return _HASHER.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def hash_token(token: str) -> str:
    """Store only the SHA-256 of a session token (D36)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class InvalidCredentials(Exception):
    """Wrong username/password or a disabled account (indistinguishable)."""


class LoginRateLimited(Exception):
    """Too many attempts for an (IP, username) pair in the last minute."""

    def __init__(self, retry_after: int) -> None:
        super().__init__(f"retry after {retry_after}s")
        self.retry_after = retry_after


class LoginRateLimiter:
    """In-memory 5-attempts/minute limiter keyed by ``(ip, username)``."""

    def __init__(self, *, limit: int = LOGIN_ATTEMPTS, window_s: float = LOGIN_WINDOW_S) -> None:
        self._limit = limit
        self._window_s = window_s
        self._lock = threading.Lock()
        self._attempts: dict[tuple[str, str], deque[float]] = {}

    def _trim(self, key: tuple[str, str], now: float) -> deque[float]:
        attempts = self._attempts.setdefault(key, deque())
        cutoff = now - self._window_s
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()
        return attempts

    def retry_after(self, key: tuple[str, str], *, now: float | None = None) -> int:
        """Return seconds to wait, or 0 when a new attempt is allowed."""
        moment = time.monotonic() if now is None else now
        with self._lock:
            attempts = self._trim(key, moment)
            if len(attempts) >= self._limit:
                return max(1, int(self._window_s - (moment - attempts[0])) + 1)
            return 0

    def record(self, key: tuple[str, str], *, now: float | None = None) -> None:
        """Record one failed attempt."""
        moment = time.monotonic() if now is None else now
        with self._lock:
            self._trim(key, moment).append(moment)

    def clear(self, key: tuple[str, str]) -> None:
        """Forget the attempts of a successful login."""
        with self._lock:
            self._attempts.pop(key, None)


@dataclass(frozen=True)
class AuthSession:
    """The authenticated user behind one request."""

    user: UserRecord
    csrf_token: str
    token: str
    expires_at: datetime

    @property
    def username(self) -> str:
        return self.user.username

    @property
    def role(self) -> Role:
        return self.user.role


class AuthManager:
    """User lookup, session lifecycle and CSRF token issuance."""

    def __init__(
        self,
        *,
        users: UserRepo,
        sessions: sessionmaker[Session],
        clock: Clock,
        now_provider: Callable[[], datetime] | None = None,
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._clock = clock
        self._now = now_provider
        self._limiter = LoginRateLimiter()

    # --------------------------------------------------------------- helpers
    def _moment(self) -> datetime:
        return self._now() if self._now is not None else self._clock.now()

    def ensure_admin(self, password: str) -> bool:
        """Create the ``admin`` user on the first run; return whether it did."""
        if self._users.count() > 0:
            return False
        now = self._moment()
        self._users.create(
            UserRecord(
                id=str(uuid.uuid4()),
                username="admin",
                password_hash=hash_password(password),
                role=Role.ADMIN,
                created_at=now,
            )
        )
        return True

    def has_users(self) -> bool:
        """Whether any local account exists yet."""
        return self._users.count() > 0

    # ---------------------------------------------------------------- login
    def login(self, *, username: str, password: str, client_ip: str) -> tuple[str, str, UserRecord]:
        """Validate credentials, open a session and return ``(token, csrf, user)``."""
        key = (client_ip, username.lower())
        retry_after = self._limiter.retry_after(key)
        if retry_after:
            raise LoginRateLimited(retry_after)
        self._limiter.record(key)
        user = self._users.by_username(username)
        if user is None or user.disabled or not verify_password(user.password_hash, password):
            raise InvalidCredentials
        self._limiter.clear(key)
        now = self._moment()
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        with self._sessions() as session:
            session.add(
                SessionRow(
                    id=str(uuid.uuid4()),
                    token_hash=hash_token(token),
                    user_id=user.id,
                    csrf_token=csrf,
                    created_at=now,
                    expires_at=now + SESSION_TTL,
                    last_seen_at=now,
                )
            )
            session.commit()
        return token, csrf, user

    def resolve(self, token: str | None) -> AuthSession | None:
        """Return the live session for ``token``, sliding its expiry."""
        if not token:
            return None
        digest = hash_token(token)
        now = self._moment()
        with self._sessions() as session:
            row = session.scalar(select(SessionRow).where(SessionRow.token_hash == digest))
            if row is None:
                return None
            if row.expires_at <= now:
                session.delete(row)
                session.commit()
                return None
            user = session.get(UserRow, row.user_id)
            if user is None or user.disabled:
                session.delete(row)
                session.commit()
                return None
            row.last_seen_at = now
            row.expires_at = now + SESSION_TTL
            session.commit()
            return AuthSession(
                user=UserRecord(
                    id=user.id,
                    username=user.username,
                    password_hash=user.password_hash,
                    role=Role(user.role),
                    disabled=user.disabled,
                    created_at=user.created_at,
                ),
                csrf_token=row.csrf_token,
                token=token,
                expires_at=row.expires_at,
            )

    def logout(self, token: str | None) -> None:
        """Delete the session of ``token`` (no-op when already gone)."""
        if not token:
            return
        with self._sessions() as session:
            session.execute(delete(SessionRow).where(SessionRow.token_hash == hash_token(token)))
            session.commit()


__all__ = [
    "CSRF_HEADER",
    "SESSION_COOKIE",
    "SESSION_TTL",
    "AuthManager",
    "AuthSession",
    "InvalidCredentials",
    "LoginRateLimited",
    "LoginRateLimiter",
    "hash_password",
    "hash_token",
    "verify_password",
]
