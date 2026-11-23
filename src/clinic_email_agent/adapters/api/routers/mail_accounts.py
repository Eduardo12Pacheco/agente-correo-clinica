"""Mail account configuration endpoints (S4, S5, D40)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import Response

from clinic_email_agent.adapters.api.deps import (
    csrf_guard,
    get_container,
    problem,
    require_roles,
)
from clinic_email_agent.adapters.api.schemas import (
    AccountList,
    AccountOut,
    AccountTestOut,
    AccountUpdate,
    SecretRequest,
)
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.adapters.mail.factory import create_mailbox, create_sender
from clinic_email_agent.adapters.observability.redact import redact_text
from clinic_email_agent.adapters.secrets.env_keyring import CredentialProvider
from clinic_email_agent.application.ports.mail import MailboxPort
from clinic_email_agent.application.ports.repositories import AccountRecord
from clinic_email_agent.domain.enums import Role
from clinic_email_agent.domain.errors import CredentialError

router = APIRouter(tags=["mail-accounts"], dependencies=[Depends(csrf_guard)])


def _out(account: AccountRecord) -> AccountOut:
    return AccountOut(
        id=account.id,
        name=account.name,
        kind=account.kind,
        imap_host=account.imap_host,
        imap_port=account.imap_port,
        imap_security=account.imap_security,
        smtp_host=account.smtp_host,
        smtp_port=account.smtp_port,
        smtp_security=account.smtp_security,
        username=account.username,
        auth_mode=account.auth_mode,
        verify_certs=account.verify_certs,
        folders=account.folders,
        enabled=account.enabled,
        auto_send_enabled=account.auto_send_enabled,
    )


def _require(container: Container, account_id: str) -> AccountRecord:
    account = container.accounts.get(account_id)
    if account is None:
        raise problem(
            status.HTTP_404_NOT_FOUND,
            title="Account not found",
            code="account_not_found",
            detail=account_id,
        )
    return account


@router.get("/mail/accounts", response_model=AccountList)
def list_accounts(
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(Role.ADMIN)),
) -> AccountList:
    """Configured mail accounts; secrets are never part of this model."""
    return AccountList(items=[_out(account) for account in container.accounts.list()])


@router.put("/mail/accounts/{account_id}", response_model=AccountOut)
def update_account(
    account_id: str,
    payload: AccountUpdate,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(Role.ADMIN)),
) -> AccountOut:
    """Update non-secret account settings."""
    account = _require(container, account_id)
    changes = payload.model_dump(exclude_none=True)
    updated = account.model_copy(update=changes)
    container.accounts.upsert(updated)
    return _out(updated)


@router.post("/mail/accounts/{account_id}/test", response_model=AccountTestOut)
def test_account(
    account_id: str,
    request: Request,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(Role.ADMIN)),
) -> AccountTestOut:
    """Connect, print capabilities and never echo a credential."""
    account = _require(container, account_id)
    del request
    try:
        mailbox: MailboxPort
        if account.kind == "simulator":
            mailbox = container.mailbox
            mailbox.connect()
            capabilities = mailbox.capabilities()
            mailbox_status = mailbox.status()
            return AccountTestOut(
                ok=True,
                mode=mailbox_status.mode,
                detail="built-in simulator",
                capabilities={
                    "idle": capabilities.idle,
                    "move": capabilities.move,
                    "uidplus": capabilities.uidplus,
                },
                sender=container.sender.health().ok,
            )
        mailbox = create_mailbox(
            account,
            container.settings,
            clock=container.clock,
            messages=container.messages,
            accounts=container.accounts,
            raw_store=container.raw,
        )
        mailbox.connect()
        capabilities = mailbox.capabilities()
        mailbox_status = mailbox.status()
        sender = create_sender(
            account,
            container.settings,
            clock=container.clock,
            messages=container.messages,
            accounts=container.accounts,
            raw_store=container.raw,
        )
        return AccountTestOut(
            ok=True,
            mode=mailbox_status.mode,
            detail=mailbox_status.last_error or "connection ok",
            capabilities={
                "idle": capabilities.idle,
                "move": capabilities.move,
                "uidplus": capabilities.uidplus,
            },
            sender=sender.health().ok,
        )
    except Exception as exc:
        return AccountTestOut(
            ok=False,
            mode="imap" if account.kind != "simulator" else "simulator",
            detail=redact_text(str(exc)) or type(exc).__name__,
        )


@router.put(
    "/mail/accounts/{account_id}/secret",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def set_account_secret(
    account_id: str,
    payload: SecretRequest,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(Role.ADMIN)),
) -> Response:
    """Store a write-only password in the OS keyring; never echo it back."""
    _require(container, account_id)
    kind: Literal["imap", "smtp"] = "imap"
    try:
        CredentialProvider().set(account_id, kind, payload.secret)
    except CredentialError as exc:
        raise problem(
            status.HTTP_409_CONFLICT,
            title="Keyring unavailable",
            code="keyring_unavailable",
            detail=str(exc),
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


__all__ = ["router"]
