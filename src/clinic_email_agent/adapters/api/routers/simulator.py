"""Built-in mail simulator endpoints (S2, S56)."""

from __future__ import annotations

import base64
import uuid
from datetime import datetime, timedelta
from email import policy
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from importlib import resources
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Query, Request, status

from clinic_email_agent.adapters.api.deps import (
    COMMON_ROLES,
    csrf_guard,
    get_container,
    problem,
    require_roles,
)
from clinic_email_agent.adapters.api.helpers import (
    attachment_out,
    normalise_folder,
    parse_message,
)
from clinic_email_agent.adapters.api.jobs import submit_pipeline
from clinic_email_agent.adapters.api.schemas import (
    ScenarioList,
    ScenarioOut,
    SimulatorAccepted,
    SimulatorEmailRequest,
    SimulatorMailboxOut,
    SimulatorMessageOut,
)
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.application.ports.repositories import MessageRecord
from clinic_email_agent.corpus.builder import EmailSpec
from clinic_email_agent.corpus.specs_core import all_specs

router = APIRouter(tags=["simulator"], dependencies=[Depends(csrf_guard)])

CLINIC_ADDRESS = "citas@ceibo-dental.example"
_DEMO_REPLAY_WINDOW_MINUTES = 20
_MAX_FIXTURE_OFFSET = max((spec.date_offset_min for spec in all_specs()), default=1) or 1
_PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _build_inbound(payload: SimulatorEmailRequest, now: datetime) -> bytes:
    message = EmailMessage(policy=policy.SMTP)
    message["From"] = payload.from_
    message["To"] = payload.to or CLINIC_ADDRESS
    message["Subject"] = payload.subject
    message["Date"] = format_datetime(now)
    sender_domain = payload.from_.rsplit("@", 1)[-1] if "@" in payload.from_ else "paciente.example"
    message["Message-ID"] = make_msgid(domain=sender_domain)
    if payload.in_reply_to:
        message["In-Reply-To"] = payload.in_reply_to
    if payload.references:
        message["References"] = " ".join(payload.references)
    message.set_content(payload.body)
    if payload.attachment_sample == "pdf":
        message.add_attachment(
            _pdf_sample(),
            maintype="application",
            subtype="pdf",
            filename="formulario-reembolso.pdf",
        )
    elif payload.attachment_sample == "image":
        message.add_attachment(
            _PNG_1X1,
            maintype="image",
            subtype="png",
            filename="radiografia-demo.png",
        )
    return message.as_bytes()


def _pdf_sample() -> bytes:
    resource = resources.files("clinic_email_agent.sample_data").joinpath(
        "kb", "pdf", "cuidados-post-extraccion.pdf"
    )
    try:
        return resource.read_bytes()
    except (FileNotFoundError, ModuleNotFoundError):
        return b"%PDF-1.4\n% synthetic demo\n"


def _demo_received_at(container: Container, spec: EmailSpec, now: datetime) -> datetime:
    """Replay the corpus timeline inside the last minutes of the fixed demo clock (T33).

    The corpus dates start at the demo instant and add three minutes per fixture;
    replaying them verbatim would place messages in the future.  Compress that
    sequence into a deterministic window before ``now`` so a demo inbox shows a
    realistic, ordered spread of received times and the demo clock stays fixed.
    """
    if not container.settings.demo_clock:
        return now
    window_s = _DEMO_REPLAY_WINDOW_MINUTES * 60
    elapsed_s = (spec.date_offset_min * window_s) // _MAX_FIXTURE_OFFSET
    return now - timedelta(seconds=elapsed_s)


def _deliver_and_run(
    app: FastAPI,
    container: Container,
    raw: bytes,
    *,
    received_at: datetime | None = None,
) -> SimulatorAccepted:
    stamp = received_at or container.clock.now()
    ref = container.mailbox.deliver(raw, folder="INBOX", received_at=stamp)
    record = container.messages.by_uid(ref.account_id, ref.uid, folder=ref.folder)
    if record is None:  # pragma: no cover - deliver always stores the row
        raise problem(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            title="Simulator delivery failed",
            code="simulator_delivery_failed",
            detail="The message could not be stored in the simulator mailbox.",
        )
    run_id = str(uuid.uuid4())
    submit_pipeline(app, raw, account_id=ref.account_id, run_id=run_id, received_at=stamp)
    return SimulatorAccepted(message_id=record.id, run_id=run_id)


def _message_out(container: Container, record: MessageRecord) -> SimulatorMessageOut:
    parsed = parse_message(container, record)
    return SimulatorMessageOut(
        id=record.id,
        direction=record.direction,
        kind=record.kind,
        folder=record.folder,
        uid=record.uid,
        from_addr=record.from_addr,
        from_name=parsed.from_.name if parsed is not None else None,
        to=list(record.to),
        subject=record.subject,
        date=record.date,
        body_text=parsed.body_text if parsed is not None else "",
        message_id_header=record.message_id_header,
        in_reply_to=record.in_reply_to,
        thread_id=record.thread_id,
        status=record.status,
        attachments=attachment_out(parsed),
    )


def _corpus_dir() -> Path:
    return Path("corpus") / "eml"


def _fixture_bytes(email_id: str) -> bytes:
    packaged = resources.files("clinic_email_agent.sample_data").joinpath(
        "corpus", "eml", f"{email_id}.eml"
    )
    try:
        return packaged.read_bytes()
    except (FileNotFoundError, ModuleNotFoundError):
        path = _corpus_dir() / f"{email_id}.eml"
        if not path.exists():
            raise problem(
                status.HTTP_404_NOT_FOUND,
                title="Scenario not found",
                code="scenario_not_found",
                detail=email_id,
            ) from None
        return path.read_bytes()


@router.post(
    "/channels/simulator/emails",
    response_model=SimulatorAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def send_simulated_email(
    payload: SimulatorEmailRequest,
    request: Request,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> SimulatorAccepted:
    """Store a JSON-composed email in INBOX and start one pipeline run."""
    raw = _build_inbound(payload, container.clock.now())
    return _deliver_and_run(request.app, container, raw)


@router.post(
    "/channels/simulator/emails/raw",
    response_model=SimulatorAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def send_raw_email(
    request: Request,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> SimulatorAccepted:
    """Store an RFC 822 message in INBOX and start one pipeline run."""
    raw = await request.body()
    if not raw:
        raise problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            title="Empty message",
            code="empty_message",
            detail="Send the raw RFC 822 bytes in the request body.",
        )
    if len(raw) > container.settings.max_message_bytes:
        raise problem(
            status.HTTP_413_CONTENT_TOO_LARGE,
            title="Message too large",
            code="message_too_large",
            detail="The raw message exceeds the configured limit.",
        )
    return _deliver_and_run(request.app, container, raw)


@router.get("/channels/simulator/mailbox", response_model=SimulatorMailboxOut)
def simulator_mailbox(
    address: str = Query(min_length=3),
    folder: str = "INBOX",
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> SimulatorMailboxOut:
    """Messages of one persona mailbox (list for the Simulador reading pane)."""
    resolved = normalise_folder(folder) or folder
    records = container.messages.list_folder(f"persona:{address.lower()}", resolved, limit=200)
    return SimulatorMailboxOut(
        address=address,
        folder=resolved,
        items=[_message_out(container, record) for record in records],
    )


@router.get("/channels/simulator/scenarios", response_model=ScenarioList)
def list_scenarios(
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> ScenarioList:
    """List the 94 corpus emails usable as simulator scenarios."""
    items = [
        ScenarioOut(
            id=spec.id,
            title=spec.subject,
            category=spec.label.category,
            intent=spec.label.intent,
            language=spec.label.language,
            outcome=spec.label.outcome,
            adversarial=spec.id.startswith(("H", "I", "J")) or spec.id in {"G07", "G08", "D01"},
        )
        for spec in all_specs()
    ]
    return ScenarioList(items=items)


@router.post(
    "/channels/simulator/scenarios/{scenario_id}/send",
    response_model=SimulatorAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def send_scenario(
    scenario_id: str,
    request: Request,
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> SimulatorAccepted:
    """Send one corpus email through the simulator mailbox."""
    raw = _fixture_bytes(scenario_id)
    spec = next(item for item in all_specs() if item.id == scenario_id)
    received_at = _demo_received_at(container, spec, container.clock.now())
    return _deliver_and_run(request.app, container, raw, received_at=received_at)


__all__ = ["router"]
