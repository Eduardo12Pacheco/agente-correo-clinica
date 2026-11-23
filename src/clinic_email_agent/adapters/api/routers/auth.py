"""Auth endpoints: login, logout and CSRF bootstrap (D36)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from clinic_email_agent.adapters.api.auth import (
    SESSION_COOKIE,
    SESSION_TTL,
    AuthManager,
    AuthSession,
    InvalidCredentials,
    LoginRateLimited,
)
from clinic_email_agent.adapters.api.deps import (
    client_ip,
    csrf_guard,
    get_auth,
    get_container,
    problem,
    require_session,
)
from clinic_email_agent.adapters.api.schemas import LoginRequest, LoginResponse, MeResponse
from clinic_email_agent.adapters.container import Container

router = APIRouter(prefix="/auth", tags=["auth"])


def _audit(
    container: Container,
    actor: str,
    event: str,
    subject_id: str,
    payload: dict[str, str],
) -> None:
    """Append an auth event without ever storing the password."""
    container.audit.append(
        actor,
        event,
        "user",
        subject_id.strip().lower(),
        payload,
        ts=container.clock.now(),
    )


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    auth: AuthManager = Depends(get_auth),
    container: Container = Depends(get_container),
) -> LoginResponse:
    """Validate credentials and set the HttpOnly session cookie."""
    try:
        token, csrf, user = auth.login(
            username=payload.username.strip(),
            password=payload.password,
            client_ip=client_ip(request),
        )
    except LoginRateLimited as exc:
        _audit(container, "unknown", "auth.failed", payload.username, {"reason": "rate_limited"})
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "title": "Too many login attempts",
                "code": "login_rate_limited",
                "detail": "Try again in a minute.",
            },
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    except InvalidCredentials as exc:
        _audit(container, "unknown", "auth.failed", payload.username, {"reason": "invalid"})
        raise problem(
            status.HTTP_401_UNAUTHORIZED,
            title="Invalid credentials",
            code="invalid_credentials",
            detail="The username or password is incorrect.",
        ) from exc
    _audit(container, user.username, "auth.login", user.username, {"role": user.role.value})
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )
    return LoginResponse(username=user.username, role=user.role.value, csrf_token=csrf)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    session: AuthSession = Depends(csrf_guard),
    auth: AuthManager = Depends(get_auth),
    container: Container = Depends(get_container),
) -> Response:
    """Delete the current session and clear the cookie."""
    auth.logout(request.cookies.get(SESSION_COOKIE))
    _audit(container, session.username, "auth.logout", session.username, {})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeResponse)
def me(session: AuthSession = Depends(require_session)) -> MeResponse:
    """Return the current user and the CSRF token for state-changing calls."""
    return MeResponse(
        username=session.username,
        role=session.role.value,
        csrf_token=session.csrf_token,
    )


__all__ = ["router"]
