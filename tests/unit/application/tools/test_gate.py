"""Tool gate: the only execution path for agent tools (S42, S31)."""

from __future__ import annotations

from datetime import datetime

from clinic_email_agent.application.ports.llm import ToolCall
from clinic_email_agent.application.tools.gate import ToolContext, ToolGate
from clinic_email_agent.application.tools.impl import ToolServices
from clinic_email_agent.domain.clock import CLINIC_TZ, DEMO_NOW, FixedClock
from clinic_email_agent.domain.enums import IdentityStatus
from clinic_email_agent.domain.models import IdentityState
from clinic_email_agent.domain.policy.classification import Clearance
from tests.support.fakes import appointment


def call(name: str, **args: object) -> ToolCall:
    return ToolCall(id="call-1", name=name, args=dict(args))


def verified(patient_id: str = "P0007") -> IdentityState:
    return IdentityState(status=IdentityStatus.VERIFIED, patient_id=patient_id)


def test_unknown_tool_is_blocked(gate: ToolGate, ctx: ToolContext, audit: object) -> None:
    result = gate.execute(call("get_clinical_record", id="P0007"), ctx)
    assert result.status == "blocked"
    assert result.blocked_reason == "unknown_tool"
    assert "tool.blocked" in audit.events()  # type: ignore[attr-defined]


def test_verify_identity_is_not_callable_by_the_llm(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(
        call("verify_identity", cedula="2800000008", birth_date="1990-03-15"), ctx
    )
    assert result.blocked_reason == "not_permitted"


def test_verify_identity_is_callable_internally(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(
        call("verify_identity", cedula="2800000008", birth_date="1990-03-15"),
        ctx,
        internal=True,
    )
    assert result.status in {"ok", "blocked"}


def test_unverified_identity_cannot_list_appointments(
    gate: ToolGate, unverified_ctx: ToolContext
) -> None:
    result = gate.execute(call("get_my_appointments"), unverified_ctx)
    assert result.blocked_reason == "not_permitted"


def test_unverified_identity_cannot_book(gate: ToolGate, unverified_ctx: ToolContext) -> None:
    result = gate.execute(
        call(
            "book_appointment",
            service="LIM",
            branch="URD",
            starts_at="2026-12-02T10:00:00-05:00",
        ),
        unverified_ctx,
    )
    assert result.blocked_reason == "not_permitted"


def test_invalid_arguments_are_blocked(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(call("get_price", service=123), ctx)
    assert result.blocked_reason == "invalid_args"


def test_slot_range_above_limit_is_blocked(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(
        call(
            "find_available_slots",
            service="LIM",
            date_from="2026-12-01",
            date_to="2026-12-31",
        ),
        ctx,
    )
    assert result.blocked_reason == "invalid_args"


def test_register_without_consent_is_blocked(
    gate: ToolGate, unverified_ctx: ToolContext, unregistered_cedula: str
) -> None:
    result = gate.execute(
        call(
            "register_patient",
            full_name="Persona Nueva",
            cedula=unregistered_cedula,
            birth_date="1995-05-20",
            phone="+593 99 000 5555",
            email="nueva@paciente.example",
            consent=False,
        ),
        unverified_ctx,
    )
    assert result.blocked_reason == "invalid_args"


def test_reschedule_another_patients_appointment_is_blocked(
    gate: ToolGate, ctx: ToolContext
) -> None:
    result = gate.execute(
        call(
            "reschedule_appointment",
            appointment_id="APT-21",
            new_starts_at="2026-12-04T11:00:00-05:00",
        ),
        ctx,
    )
    assert result.blocked_reason == "not_owner"


def test_cancel_another_patients_appointment_is_blocked(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(call("cancel_appointment", appointment_id="APT-21"), ctx)
    assert result.blocked_reason == "not_owner"


def test_call_limit_blocks_the_seventh_call(gate: ToolGate, ctx: ToolContext) -> None:
    for _ in range(6):
        assert gate.execute(call("get_price", service="LIM"), ctx).status == "ok"
    seventh = gate.execute(call("get_price", service="LIM"), ctx)
    assert seventh.blocked_reason == "call_limit"


def test_register_returns_a_proposal_without_mutating(
    gate: ToolGate,
    unverified_ctx: ToolContext,
    unregistered_cedula: str,
    patients_repo: object,
) -> None:
    before = len(patients_repo.all())  # type: ignore[attr-defined]
    result = gate.execute(
        call(
            "register_patient",
            full_name="Persona Nueva",
            cedula=unregistered_cedula,
            birth_date="1995-05-20",
            phone="+593 99 000 5555",
            email="nueva@paciente.example",
            consent=True,
        ),
        unverified_ctx,
    )
    assert result.status == "deferred"
    assert result.proposed_action is not None
    assert result.proposed_action.kind.value == "register"
    assert len(patients_repo.all()) == before  # type: ignore[attr-defined]


def test_book_returns_a_proposal_without_mutating(
    gate: ToolGate, ctx: ToolContext, appointments_repo: object
) -> None:
    before = len(appointments_repo.appointments)  # type: ignore[attr-defined]
    result = gate.execute(
        call(
            "book_appointment",
            service="LIM",
            branch="URD",
            starts_at="2026-12-02T10:00:00-05:00",
        ),
        ctx,
    )
    assert result.status == "deferred"
    assert result.proposed_action is not None
    assert result.proposed_action.kind.value == "book"
    assert len(appointments_repo.appointments) == before  # type: ignore[attr-defined]


def test_book_rejects_an_unknown_service(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(
        call(
            "book_appointment",
            service="ZZZ",
            branch="URD",
            starts_at="2026-12-02T10:00:00-05:00",
        ),
        ctx,
    )
    assert result.blocked_reason == "unknown_service"


def test_book_rejects_a_busy_slot(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(
        call(
            "book_appointment",
            service="LIM",
            branch="URD",
            starts_at="2026-12-03T10:00:00-05:00",
        ),
        ctx,
    )
    assert result.blocked_reason == "slot_taken"


def test_book_rejects_an_outside_hours_slot(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(
        call(
            "book_appointment",
            service="LIM",
            branch="URD",
            starts_at="2026-12-02T20:00:00-05:00",
        ),
        ctx,
    )
    assert result.blocked_reason == "outside_hours"


def test_register_rejects_a_registered_cedula(
    gate: ToolGate, unverified_ctx: ToolContext, p0007: object
) -> None:
    result = gate.execute(
        call(
            "register_patient",
            full_name="Otra Persona",
            cedula=p0007.cedula,  # type: ignore[attr-defined]
            birth_date="1995-05-20",
            phone="+593 99 000 5555",
            email="nueva@paciente.example",
            consent=True,
        ),
        unverified_ctx,
    )
    assert result.blocked_reason == "cedula_registered"


def test_cancel_is_high_risk_within_24_hours(gate: ToolGate) -> None:
    late_ctx = ToolContext(
        run_id="run-1",
        identity=verified(),
        clock=FixedClock(datetime(2026, 12, 2, 12, 0, tzinfo=CLINIC_TZ)),
    )
    result = gate.execute(call("cancel_appointment", appointment_id="APT-7"), late_ctx)
    assert result.proposed_action is not None
    assert result.proposed_action.risk.value == "high"


def test_cancel_is_medium_outside_24_hours(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(call("cancel_appointment", appointment_id="APT-7"), ctx)
    assert result.proposed_action is not None
    assert result.proposed_action.risk.value == "medium"


def test_get_my_appointments_returns_only_own(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(call("get_my_appointments"), ctx)
    assert result.status == "ok"
    ids = [item["appointment_id"] for item in result.data["appointments"]]
    assert ids == ["APT-7"]


def test_results_are_stripped_above_the_clearance(gate: ToolGate) -> None:
    restricted = ToolContext(
        run_id="run-1",
        identity=verified(),
        clock=FixedClock(DEMO_NOW),
        clearance=Clearance(),
    )
    result = gate.execute(call("get_my_appointments"), restricted)
    assert result.status == "ok"
    assert result.data == {}


def test_public_tools_work_without_identity(gate: ToolGate, unverified_ctx: ToolContext) -> None:
    price = gate.execute(call("get_price", service="limpieza"), unverified_ctx)
    assert price.status == "ok"
    assert price.data["price_usd"] == "40.00"


def test_list_services_returns_the_catalogue(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(call("list_services"), ctx)
    assert len(result.data["services"]) == 12


def test_get_clinic_info_hours(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(call("get_clinic_info", topic="hours"), ctx)
    assert "08:00" in result.data["content"]
    assert "19:00" in result.data["content"]


def test_find_available_slots_is_sorted_and_capped(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(
        call(
            "find_available_slots",
            service="LIM",
            date_from="2026-12-02",
            date_to="2026-12-05",
        ),
        ctx,
    )
    starts = [item["starts_at"] for item in result.data["slots"]]
    assert starts == sorted(starts)
    assert 1 <= len(starts) <= 8


def test_search_knowledge_returns_sources(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(call("search_knowledge", query="limpieza"), ctx)
    assert result.status == "ok"
    assert result.max_class.value == 0


def test_report_emergency_is_never_blocked(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(call("report_emergency", summary="sangrado abundante"), ctx)
    assert result.status == "ok"
    assert result.data["acknowledged"] is True
    assert "+593 99 000 0911" in result.data["emergency_line"]


def test_request_human_is_never_blocked(gate: ToolGate, ctx: ToolContext) -> None:
    result = gate.execute(call("request_human", summary="quiere hablar con recepción"), ctx)
    assert result.status == "ok"
    assert result.data["handoff"] is True


def test_successful_call_is_audited_with_redacted_args(
    gate: ToolGate, ctx: ToolContext, audit: object
) -> None:
    gate.execute(call("search_knowledge", query="mi cédula es 2800000008"), ctx)
    payload = str(audit.rows[-1].payload)  # type: ignore[attr-defined]
    assert "2800000008" not in payload
    assert audit.rows[-1].event == "tool.called"  # type: ignore[attr-defined]


def test_execute_book_creates_one_appointment_and_is_idempotent(
    gate: ToolGate, ctx: ToolContext, appointments_repo: object
) -> None:
    proposal = gate.execute(
        call(
            "book_appointment",
            service="LIM",
            branch="URD",
            starts_at="2026-12-02T10:00:00-05:00",
        ),
        ctx,
    ).proposed_action
    assert proposal is not None
    first = gate.execute_proposed_action(proposal, ctx)
    second = gate.execute_proposed_action(proposal, ctx)
    assert first.status == "ok"
    assert second.status == "ok"
    assert second.reason == "already_executed"
    created = [
        item
        for item in appointments_repo.appointments.values()
        if item.starts_at.day == 2 and item.starts_at.hour == 10  # type: ignore[attr-defined]
    ]
    assert len(created) == 1


def test_execute_book_fails_when_slot_was_taken(
    gate: ToolGate, ctx: ToolContext, appointments_repo: object
) -> None:
    proposal = gate.execute(
        call(
            "book_appointment",
            service="LIM",
            branch="URD",
            starts_at="2026-12-02T10:00:00-05:00",
        ),
        ctx,
    ).proposed_action
    assert proposal is not None
    appointments_repo.save(  # type: ignore[attr-defined]
        appointment(
            "APT-OTHER",
            patient_id="P0002",
            starts_at=datetime(2026, 12, 2, 10, 0, tzinfo=CLINIC_TZ),
        )
    )
    result = gate.execute_proposed_action(proposal, ctx)
    assert result.status == "failed"
    assert result.reason == "slot_taken"


def test_execute_register_creates_the_patient(
    gate: ToolGate, unverified_ctx: ToolContext, unregistered_cedula: str, patients_repo: object
) -> None:
    proposal = gate.execute(
        ToolCall(
            id="call-1",
            name="register_patient",
            args={
                "full_name": "Persona Nueva",
                "cedula": unregistered_cedula,
                "birth_date": "1995-05-20",
                "phone": "+593 99 000 5555",
                "email": "nueva@paciente.example",
                "consent": True,
            },
        ),
        unverified_ctx,
    ).proposed_action
    assert proposal is not None
    result = gate.execute_proposed_action(proposal, unverified_ctx)
    assert result.status == "ok"
    assert result.detail["patient_id"] == "P0056"
    assert patients_repo.by_id("P0056") is not None  # type: ignore[attr-defined]


def test_execute_reschedule_moves_the_appointment(
    gate: ToolGate, ctx: ToolContext, appointments_repo: object
) -> None:
    proposal = gate.execute(
        call(
            "reschedule_appointment",
            appointment_id="APT-7",
            new_starts_at="2026-12-04T11:00:00-05:00",
        ),
        ctx,
    ).proposed_action
    assert proposal is not None
    result = gate.execute_proposed_action(proposal, ctx)
    assert result.status == "ok"
    moved = appointments_repo.by_id("APT-7")  # type: ignore[attr-defined]
    assert moved.starts_at.day == 4
    assert moved.starts_at.hour == 11


def test_execute_cancel_marks_the_appointment(
    gate: ToolGate, ctx: ToolContext, appointments_repo: object
) -> None:
    proposal = gate.execute(
        call("cancel_appointment", appointment_id="APT-7", reason="viaje"), ctx
    ).proposed_action
    assert proposal is not None
    result = gate.execute_proposed_action(proposal, ctx)
    assert result.status == "ok"
    assert appointments_repo.by_id("APT-7").status == "cancelled"  # type: ignore[attr-defined]


def test_services_is_the_single_implementation(gate: ToolGate) -> None:
    assert isinstance(gate.services, ToolServices)
