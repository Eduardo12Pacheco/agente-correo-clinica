"""Action risk and human-readable action descriptions (D33, S38)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from importlib import resources
from zoneinfo import ZoneInfo

import pytest

from clinic_email_agent.domain.clock import DEMO_NOW
from clinic_email_agent.domain.enums import ActionKind, RiskLevel
from clinic_email_agent.domain.models import ProposedAction
from clinic_email_agent.domain.policy.approvals import (
    ActionCatalogue,
    action_risk,
    human_text,
    requires_operator_approval,
)

TZ = ZoneInfo("America/Guayaquil")


def at(day: int, hour: int = 10, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=TZ)


class TestActionRisk:
    def test_cancel_within_24_hours_is_high(self) -> None:
        assert (
            action_risk(ActionKind.CANCEL, starts_at=at(2, 8, 30), now=DEMO_NOW) is RiskLevel.HIGH
        )

    def test_cancel_more_than_24_hours_is_medium(self) -> None:
        assert action_risk(ActionKind.CANCEL, starts_at=at(3, 10), now=DEMO_NOW) is RiskLevel.MEDIUM

    def test_cancel_exactly_24_hours_is_medium(self) -> None:
        starts_at = DEMO_NOW + timedelta(hours=24)
        assert action_risk(ActionKind.CANCEL, starts_at=starts_at, now=DEMO_NOW) is RiskLevel.MEDIUM

    def test_reschedule_within_24_hours_is_high(self) -> None:
        assert (
            action_risk(ActionKind.RESCHEDULE, starts_at=at(2, 8, 30), now=DEMO_NOW)
            is RiskLevel.HIGH
        )

    def test_reschedule_second_change_within_24_hours_is_high(self) -> None:
        assert (
            action_risk(
                ActionKind.RESCHEDULE,
                starts_at=at(7, 9),
                now=DEMO_NOW,
                second_change_within_24h=True,
            )
            is RiskLevel.HIGH
        )

    def test_second_change_flag_ignored_for_cancel(self) -> None:
        assert (
            action_risk(
                ActionKind.CANCEL,
                starts_at=at(7, 9),
                now=DEMO_NOW,
                second_change_within_24h=True,
            )
            is RiskLevel.MEDIUM
        )

    def test_past_appointment_is_high(self) -> None:
        assert action_risk(ActionKind.CANCEL, starts_at=at(1, 9), now=DEMO_NOW) is RiskLevel.HIGH

    @pytest.mark.parametrize("kind", [ActionKind.BOOK, ActionKind.REGISTER])
    def test_book_and_register_are_medium(self, kind: ActionKind) -> None:
        assert action_risk(kind, starts_at=None, now=DEMO_NOW) is RiskLevel.MEDIUM

    def test_book_with_start_is_still_medium(self) -> None:
        assert action_risk(ActionKind.BOOK, starts_at=at(2, 9), now=DEMO_NOW) is RiskLevel.MEDIUM

    def test_naive_start_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            action_risk(
                ActionKind.CANCEL,
                starts_at=DEMO_NOW.replace(tzinfo=None),
                now=DEMO_NOW,
            )


@pytest.mark.parametrize("kind", list(ActionKind))
def test_operator_approval_is_always_required_in_email(kind: ActionKind) -> None:
    assert requires_operator_approval(kind) is True
    assert requires_operator_approval() is True


class TestActionCatalogue:
    def test_from_facts(self) -> None:
        facts = json.loads(
            resources.files("clinic_email_agent.sample_data")
            .joinpath("clinic_facts.json")
            .read_text(encoding="utf-8")
        )
        catalogue = ActionCatalogue.from_facts(facts)
        assert catalogue.services["LIM"] == "Limpieza dental (profilaxis)"
        assert catalogue.practitioners["D01"] == "Dra. Valeria Mendoza"
        assert catalogue.branches["URD"] == "Urdesa"


def make_action(
    kind: ActionKind = ActionKind.CANCEL,
    args: dict[str, str] | None = None,
) -> ProposedAction:
    return ProposedAction(
        kind=kind,
        args=args
        or {
            "starts_at": "2026-12-03T10:00:00-05:00",
            "service_code": "LIM",
            "practitioner_id": "D01",
            "branch": "URD",
        },
        human_text="",
        risk=RiskLevel.MEDIUM,
        idempotency_key="run:0",
    )


CATALOGUE = ActionCatalogue(
    services={"LIM": "Limpieza dental (profilaxis)", "CON": "Consulta de valoración"},
    practitioners={"D01": "Dra. Valeria Mendoza"},
    branches={"URD": "Urdesa"},
)


class TestHumanText:
    def test_cancel_exact(self) -> None:
        assert human_text(make_action(ActionKind.CANCEL), CATALOGUE) == (
            "Cancelar cita del jue 3 dic 10:00 — Limpieza dental (profilaxis) — "
            "Dra. Valeria Mendoza — Urdesa"
        )

    def test_reschedule(self) -> None:
        assert human_text(make_action(ActionKind.RESCHEDULE), CATALOGUE).startswith(
            "Reprogramar cita del jue 3 dic 10:00"
        )

    def test_book(self) -> None:
        text = human_text(make_action(ActionKind.BOOK, {"service_code": "CON"}), CATALOGUE)
        assert text == "Reservar cita — Consulta de valoración"

    def test_register(self) -> None:
        text = human_text(
            make_action(ActionKind.REGISTER, {"full_name": "Ana Torres"}),
            CATALOGUE,
        )
        assert text == "Registrar paciente Ana Torres"

    def test_unknown_codes_are_omitted(self) -> None:
        text = human_text(
            make_action(
                ActionKind.CANCEL,
                {"starts_at": "2026-12-03T10:00:00-05:00", "service_code": "ZZZ"},
            ),
            CATALOGUE,
        )
        assert text == "Cancelar cita del jue 3 dic 10:00"

    def test_invalid_starts_at_is_ignored(self) -> None:
        text = human_text(make_action(ActionKind.CANCEL, {"starts_at": "not-a-date"}), CATALOGUE)
        assert text == "Cancelar cita"

    def test_naive_starts_at_is_ignored(self) -> None:
        text = human_text(
            make_action(ActionKind.CANCEL, {"starts_at": "2026-12-03T10:00:00"}), CATALOGUE
        )
        assert text == "Cancelar cita"

    def test_empty_catalogue(self) -> None:
        text = human_text(make_action(ActionKind.CANCEL), ActionCatalogue())
        assert text == "Cancelar cita del jue 3 dic 10:00"
