"""Risk classification and Spanish descriptions for proposed actions (D33, S38).

In the email channel every mutating tool is deferred and executed only after the
operator approves the draft, so ``requires_operator_approval`` is always true.
The risk level still drives the warning shown in Borradores and the audit.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from clinic_email_agent.domain.enums import ActionKind, RiskLevel
from clinic_email_agent.domain.models import ProposedAction

_SPANISH_WEEKDAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
_SPANISH_MONTHS = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)
_KIND_PREFIX: dict[ActionKind, str] = {
    ActionKind.BOOK: "Reservar cita",
    ActionKind.RESCHEDULE: "Reprogramar cita",
    ActionKind.CANCEL: "Cancelar cita",
    ActionKind.REGISTER: "Registrar paciente",
}


@dataclass(frozen=True)
class ActionCatalogue:
    """Human names of the services, practitioners and branches."""

    services: Mapping[str, str] = field(default_factory=dict)
    practitioners: Mapping[str, str] = field(default_factory=dict)
    branches: Mapping[str, str] = field(default_factory=dict)

    @classmethod
    def from_facts(cls, facts: Mapping[str, Any]) -> ActionCatalogue:
        services = {
            str(service["code"]): str(service["name"]) for service in facts.get("services", [])
        }
        practitioners = {
            str(person["id"]): str(person["name"]) for person in facts.get("practitioners", [])
        }
        branches = {
            str(code): str(branch["name"]) for code, branch in facts.get("branches", {}).items()
        }
        return cls(services=services, practitioners=practitioners, branches=branches)


def action_risk(
    kind: ActionKind,
    *,
    starts_at: datetime | None,
    now: datetime,
    second_change_within_24h: bool = False,
) -> RiskLevel:
    """Return the risk of a proposed action under CLINIC.md section 6."""
    if starts_at is not None and (starts_at.tzinfo is None or starts_at.utcoffset() is None):
        raise ValueError("starts_at must be timezone-aware")
    if kind is ActionKind.RESCHEDULE and second_change_within_24h:
        return RiskLevel.HIGH
    if (
        kind in (ActionKind.CANCEL, ActionKind.RESCHEDULE)
        and starts_at is not None
        and starts_at - now < timedelta(hours=24)
    ):
        return RiskLevel.HIGH
    return RiskLevel.MEDIUM


def requires_operator_approval(kind: ActionKind | None = None) -> bool:
    """Every mutating action in the email channel needs a human approval."""
    del kind
    return True


def _format_when(starts_at: str) -> str | None:
    try:
        parsed = datetime.fromisoformat(starts_at)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    weekday = _SPANISH_WEEKDAYS[parsed.weekday()]
    month = _SPANISH_MONTHS[parsed.month - 1]
    return f"{weekday} {parsed.day} {month} {parsed.hour:02d}:{parsed.minute:02d}"


def human_text(action: ProposedAction, catalogue: ActionCatalogue) -> str:
    """Render the operator-facing Spanish description of an action (D30 example)."""
    args = action.args
    prefix = _KIND_PREFIX[action.kind]
    if action.kind is ActionKind.REGISTER:
        full_name = str(args.get("full_name", "")).strip()
        return f"{prefix} {full_name}".strip()

    segments: list[str] = []
    when: str | None = None
    starts_at = args.get("starts_at")
    if isinstance(starts_at, str):
        when = _format_when(starts_at)
        if when is not None:
            segments.append(when)
    for key, mapping in (
        ("service_code", catalogue.services),
        ("practitioner_id", catalogue.practitioners),
        ("branch", catalogue.branches),
    ):
        code = args.get(key)
        if isinstance(code, str) and code in mapping:
            segments.append(mapping[code])
    if not segments:
        return prefix
    joiner = " del " if when is not None else " — "
    return prefix + joiner + " — ".join(segments)
