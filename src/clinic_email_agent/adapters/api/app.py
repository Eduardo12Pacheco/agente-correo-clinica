"""FastAPI application factory: routers, errors, headers and lifespan (T16)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import threading
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from clinic_email_agent import __version__
from clinic_email_agent.adapters.api.auth import AuthManager
from clinic_email_agent.adapters.api.routers import (
    audit,
    auth,
    drafts,
    eval,
    events,
    kb,
    mail_accounts,
    patients,
    privacy,
    settings,
    simulator,
    status,
    threads,
    traces,
)
from clinic_email_agent.adapters.api.security import SecurityHeadersMiddleware
from clinic_email_agent.adapters.api.spa import mount_spa
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.adapters.mail.factory import create_mailbox
from clinic_email_agent.adapters.mail.polling import Watcher
from clinic_email_agent.application.services.ingestion import IngestionService
from clinic_email_agent.domain.errors import DomainError

logger = logging.getLogger(__name__)


def _problem_response(
    status_code: int,
    *,
    title: str,
    code: str,
    detail: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "type": "about:blank",
            "title": title,
            "status": status_code,
            "detail": detail,
            "code": code,
        },
        media_type="application/problem+json",
        headers=headers,
    )


def _install_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        del request
        detail = exc.detail
        headers = dict(exc.headers or {})
        if isinstance(detail, dict):
            return _problem_response(
                exc.status_code,
                title=str(detail.get("title", "Request failed")),
                code=str(detail.get("code", "request_failed")),
                detail=str(detail.get("detail", "")),
                headers=headers,
            )
        return _problem_response(
            exc.status_code,
            title="Request failed",
            code="request_failed",
            detail=str(detail),
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        del request
        errors = "; ".join(
            f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
            for error in exc.errors()
        )
        return _problem_response(
            422,
            title="Validation error",
            code="validation_error",
            detail=errors,
        )

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError) -> JSONResponse:
        del request
        return _problem_response(
            422,
            title="Domain rule rejected the request",
            code=type(exc).__name__,
            detail=str(exc),
        )

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "")
        logger.exception("unhandled API error", extra={"request_id": request_id})
        return _problem_response(
            500,
            title="Internal server error",
            code="internal_error",
            detail=f"Request id: {request_id}",
        )


def _start_watchers(app: FastAPI, container: Container) -> None:
    """Start one watcher thread per enabled real account (D39)."""
    if not container.settings.mail_real_enabled:
        return
    ingestion = IngestionService(
        messages=container.messages,
        accounts=container.accounts,
        raw_store=container.raw,
        clock=container.clock,
    )
    for account in container.accounts.list():
        if account.kind == "simulator" or not account.enabled:
            continue
        try:
            mailbox = create_mailbox(
                account,
                container.settings,
                clock=container.clock,
                messages=container.messages,
                accounts=container.accounts,
                raw_store=container.raw,
            )
        except Exception:
            logger.exception("cannot start mailbox watcher", extra={"account": account.id})
            continue
        stop = threading.Event()
        watcher = Watcher(
            mailbox=mailbox,
            ingestion=ingestion,
            account_id=account.id,
            runner=container.runner,
            poll_interval_s=container.settings.poll_interval_s,
            idle_reissue_s=container.settings.idle_reissue_s,
            backoff_max_s=container.settings.poll_backoff_max_s,
        )
        thread = threading.Thread(
            target=watcher.run,
            args=(stop,),
            name=f"mail-watch-{account.id}",
            daemon=True,
        )
        thread.start()
        app.state.watcher_stops.append(stop)


async def _sla_loop(app: FastAPI, interval_s: float) -> None:
    while True:
        await asyncio.sleep(interval_s)
        container: Container = app.state.container
        try:
            await asyncio.to_thread(container.sla.refresh, container.clock.now())
        except Exception:
            logger.exception("SLA refresh failed")


def create_app(
    container: Container,
    *,
    sse_heartbeat_s: float = 15.0,
    sla_interval_s: float = 30.0,
    mount_ui: bool = True,
) -> FastAPI:
    """Build the ASGI app around an already-composed container."""
    bus = container.events
    auth_manager = AuthManager(
        users=container.users,
        sessions=container.sessions,
        clock=container.clock,
    )
    if not auth_manager.has_users() and container.settings.admin_password is not None:
        auth_manager.ensure_admin(container.settings.admin_password.get_secret_value())

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.container = container
        application.state.auth = auth_manager
        application.state.event_bus = bus
        application.state.sse_heartbeat_s = sse_heartbeat_s
        application.state.executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="clinic-pipeline"
        )
        application.state.watcher_stops = []
        _start_watchers(application, container)
        task: asyncio.Task[None] | None = None
        if sla_interval_s > 0:
            task = asyncio.create_task(_sla_loop(application, sla_interval_s))
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            for stop in application.state.watcher_stops:
                stop.set()
            application.state.executor.shutdown(wait=True)

    app = FastAPI(
        title="clinic-mail API",
        version=__version__,
        description="REST + SSE API of the Clinica Dental Ceibo email agent.",
        lifespan=lifespan,
    )
    app.add_middleware(SecurityHeadersMiddleware)
    _install_handlers(app)

    prefix = "/api/v1"
    app.include_router(status.health_router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(status.router, prefix=prefix)
    app.include_router(patients.router, prefix=prefix)
    app.include_router(threads.router, prefix=prefix)
    app.include_router(drafts.router, prefix=prefix)
    app.include_router(simulator.router, prefix=prefix)
    app.include_router(mail_accounts.router, prefix=prefix)
    app.include_router(settings.router, prefix=prefix)
    app.include_router(audit.router, prefix=prefix)
    app.include_router(traces.router, prefix=prefix)
    app.include_router(eval.router, prefix=prefix)
    app.include_router(kb.router, prefix=prefix)
    app.include_router(events.router, prefix=prefix)
    app.include_router(privacy.router, prefix=prefix)

    if mount_ui:
        mount_spa(app)
    return app


__all__ = ["create_app"]
