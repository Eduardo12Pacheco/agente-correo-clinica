"""Auto-acknowledgement service and its rate limits (S36, D31)."""

from __future__ import annotations

import pytest

from clinic_email_agent.application.ports.audit import ChainStatus
from clinic_email_agent.application.ports.repositories import AutoSendLogRecord
from clinic_email_agent.application.services.ack import AckContext, AckService
from clinic_email_agent.application.services.ratelimit import RateLimiter
from clinic_email_agent.domain.clock import DEMO_NOW, FixedClock
from clinic_email_agent.domain.enums import MailCategory
from clinic_email_agent.domain.tickets import format_ticket
from tests.support.builders import make_address, make_parsed_email
from tests.support.fakes import FakeAudit, FakeAutoSendLog, FakeEventBus, FakeSender


def parsed(subject: str = "Precio de limpieza", sender: str = "ana@paciente.example"):
    return make_parsed_email(subject=subject, from_=make_address(addr=sender))


def context(
    *,
    category: MailCategory = MailCategory.REQUEST,
    kind: str = "ack",
    auth_failed: bool = False,
    subject: str = "Precio de limpieza",
    sender: str = "ana@paciente.example",
    ticket: str = "CEI-2026-000001",
) -> AckContext:
    return AckContext(
        parsed=parsed(subject, sender),
        ticket_number=ticket,
        ticket_id=f"ticket-{ticket}",
        category=category,
        kind=kind,  # type: ignore[arg-type]
        auth_failed=auth_failed,
    )


def service(
    *,
    enabled: bool = True,
    per_sender: int = 3,
) -> tuple[AckService, FakeSender, FakeAudit, FakeAutoSendLog, FakeEventBus]:
    sender = FakeSender()
    audit = FakeAudit()
    repo = FakeAutoSendLog()
    events = FakeEventBus()
    clock = FixedClock(DEMO_NOW)
    service = AckService(
        sender,
        RateLimiter(repo, clock, per_sender_24h=per_sender),
        audit,
        events,
        clock=clock,
        enabled=enabled,
    )
    return service, sender, audit, repo, events


def test_ack_is_sent_with_the_exact_template() -> None:
    ack, sender, audit, *_ = service()
    outcome = ack.maybe_send(context())
    assert outcome.sent is True
    assert sender.sent[0].body_text.startswith("Hemos recibido su mensaje. Su número de solicitud")
    assert "CEI-2026-000001" in sender.sent[0].body_text
    assert "mail.ack_sent" in audit.events()


def test_ack_has_rfc3834_headers_and_threading() -> None:
    ack, sender, *_ = service()
    ack.maybe_send(context())
    message = sender.sent[0]
    assert message.headers["Auto-Submitted"] == "auto-replied"
    assert message.headers["X-Auto-Response-Suppress"] == "All"
    assert message.in_reply_to == "<a01@paciente.example>"
    assert message.kind == "ack"
    assert message.to == ["ana@paciente.example"]


def test_subject_gets_a_single_reply_prefix_and_the_ticket() -> None:
    ack, sender, *_ = service()
    ack.maybe_send(context(subject="RE: RV: Precio de limpieza"))
    assert sender.sent[0].subject == "Re: Precio de limpieza [CEI-2026-000001]"


def test_existing_clinic_ticket_tag_is_replaced() -> None:
    ack, sender, *_ = service()
    ack.maybe_send(context(subject="Precio de limpieza [CEI-2026-000099]"))
    assert sender.sent[0].subject == "Re: Precio de limpieza [CEI-2026-000001]"


def test_emergency_ack_uses_the_emergency_template() -> None:
    ack, sender, *_ = service()
    ack.maybe_send(context(kind="emergency_ack"))
    assert "línea de emergencias +593 99 000 0911" in sender.sent[0].body_text


def test_disabled_service_skips_and_audits() -> None:
    ack, sender, audit, *_ = service(enabled=False)
    outcome = ack.maybe_send(context())
    assert outcome.sent is False
    assert outcome.skipped_reason == "disabled"
    assert sender.sent == []
    assert "mail.ack_skipped" in audit.events()


@pytest.mark.parametrize(
    "category", [MailCategory.NEWSLETTER, MailCategory.SPAM, MailCategory.BOUNCE]
)
def test_non_request_categories_are_skipped(category: MailCategory) -> None:
    ack, _sender, *_ = service()
    outcome = ack.maybe_send(context(category=category))
    assert outcome.skipped_reason == "category"


@pytest.mark.parametrize(
    "sender_addr",
    ["noreply@mail-demo.example", "no-reply@mail-demo.example", "postmaster@mail-demo.example"],
)
def test_role_addresses_are_skipped(sender_addr: str) -> None:
    ack, _sender, *_ = service()
    outcome = ack.maybe_send(context(sender=sender_addr))
    assert outcome.skipped_reason == "role_address"


def test_failed_authentication_is_skipped() -> None:
    ack, _sender, *_ = service()
    outcome = ack.maybe_send(context(auth_failed=True))
    assert outcome.skipped_reason == "auth_failed"


def test_second_ack_for_the_same_ticket_is_skipped() -> None:
    ack, sender, *_ = service()
    assert ack.maybe_send(context()).sent is True
    second = ack.maybe_send(context())
    assert second.skipped_reason == "already_acked"
    assert len(sender.sent) == 1


def test_fourth_ack_to_the_same_sender_is_rate_limited() -> None:
    ack, sender, *_ = service(per_sender=3)
    for index in range(3):
        sent = ack.maybe_send(context(ticket=f"CEI-2026-{index + 1:06d}"))
        assert sent.sent is True
    blocked = ack.maybe_send(context(ticket="CEI-2026-000004"))
    assert blocked.skipped_reason == "rate_limited"
    assert len(sender.sent) == 3


def test_rate_limit_log_hashes_the_recipient() -> None:
    ack, _sender, _audit, repo, _events = service()
    ack.maybe_send(context())
    assert repo.entries
    assert "ana" not in repo.entries[0].recipient_hash
    assert repo.entries[0].kind == "ack"
    assert repo.entries[0].ticket_id == "ticket-CEI-2026-000001"


def test_skip_is_published_on_the_event_bus() -> None:
    ack, _sender, _audit, _repo, events = service(enabled=False)
    ack.maybe_send(context())
    assert events.events[0][0] == "mail.ack_skipped"


def test_rate_limiter_reports_sender_and_global_reasons() -> None:
    repo = FakeAutoSendLog()
    clock = FixedClock(DEMO_NOW)
    limiter = RateLimiter(repo, clock, per_sender_24h=1, per_hour_global=1)
    repo.add(
        AutoSendLogRecord(
            id="1",
            ts=DEMO_NOW,
            recipient_hash=limiter.hash_recipient("a@paciente.example"),
            kind="ack",
        )
    )
    verdict = limiter.check(limiter.hash_recipient("a@paciente.example"), "ack")
    assert verdict.allowed is False
    assert verdict.reason == "rate_sender"
    other = limiter.check(limiter.hash_recipient("b@paciente.example"), "ack")
    assert other.reason == "rate_global"


def test_alert_chain_status_is_available_from_the_audit_port() -> None:
    audit = FakeAudit()
    assert isinstance(audit.verify(), ChainStatus)


def test_ticket_numbers_are_used_verbatim() -> None:
    assert format_ticket(2026, 1) == "CEI-2026-000001"
    ack, sender, *_ = service()
    ack.maybe_send(context(ticket=format_ticket(2026, 42)))
    assert "CEI-2026-000042" in sender.sent[0].subject


def test_health_of_the_wrapped_sender_is_exposed() -> None:
    ack, *_ = service()
    assert ack.health().ok is True
