"""FastAPI dependencies: container access, sessions, CSRF and roles (D36)."""

from __future__ import annotations

import secrets
from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status

from clinic_email_agent.adapters.api.auth import (
    CSRF_HEADER,
    SESSION_COOKIE,
    AuthManager,
    AuthSession,
)
from clinic_email_agent.adapters.api.sse import EventBus
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.domain.enums import Role

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})
COMMON_ROLES = (Role.RECEPCION, Role.CLINICIAN, Role.ADMIN)


def problem(
    status_code: int,
    *,
    title: str,
    code: str,
    detail: str = "",
) -> HTTPException:
    """Build an RFC 9457 problem raised through FastAPI."""
    return HTTPException(
        status_code=status_code,
        detail={"title": title, "code": code, "detail": detail},
    )


def get_container(request: Request) -> Container:
    """Return the process-wide composition root."""
    return request.app.state.container  # type: ignore[no-any-return]


def get_auth(request: Request) -> AuthManager:
    """Return the account/session manager."""
    return request.app.state.auth  # type: ignore[no-any-return]


def get_bus(request: Request) -> EventBus:
    """Return the SSE event bus."""
    return request.app.state.event_bus  # type: ignore[no-any-return]


def client_ip(request: Request) -> str:
    """Best-effort peer address for the login rate limiter (no proxy trust)."""
    return request.client.host if request.client is not None else "unknown"


def require_session(request: Request, auth: AuthManager = Depends(get_auth)) -> AuthSession:
    """401 unless the request carries a live session cookie."""
    session = auth.resolve(request.cookies.get(SESSION_COOKIE))
    if session is None:
        raise problem(
            status.HTTP_401_UNAUTHORIZED,
            title="Authentication required",
            code="unauthorized",
            detail="Log in to access this resource.",
        )
    request.state.session = session
    return session


def require_roles(*roles: Role) -> Callable[..., AuthSession]:
    """Dependency factory enforcing an exact role allow-list."""
    allowed = frozenset(roles)

    def dependency(session: AuthSession = Depends(require_session)) -> AuthSession:
        if session.role not in allowed:
            raise problem(
                status.HTTP_403_FORBIDDEN,
                title="Insufficient role",
                code="forbidden",
                detail=(
                    "This resource requires one of: "
                    f"{', '.join(sorted(role.value for role in allowed))}."
                ),
            )
        return session

    return dependency


def csrf_guard(
    request: Request,
    session: AuthSession = Depends(require_session),
) -> AuthSession:
    """Require a matching ``X-CSRF-Token`` on every non-safe method."""
    if request.method.upper() in SAFE_METHODS:
        return session
    header = request.headers.get(CSRF_HEADER, "")
    if not header or not secrets.compare_digest(header, session.csrf_token):
        raise problem(
            status.HTTP_403_FORBIDDEN,
            title="CSRF validation failed",
            code="csrf_failed",
            detail="Send the token returned by GET /api/v1/auth/me in X-CSRF-Token.",
        )
    return session


__all__ = [
    "COMMON_ROLES",
    "client_ip",
    "csrf_guard",
    "get_auth",
    "get_bus",
    "get_container",
    "problem",
    "require_roles",
    "require_session",
]
