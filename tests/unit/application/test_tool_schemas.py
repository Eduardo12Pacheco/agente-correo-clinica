"""Tool argument/result schemas with classification tags (T11, S31, S42)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from clinic_email_agent.application.tools.schemas import (
    TOOL_ARG_MODELS,
    TOOL_RESULT_MODELS,
    TOOL_SPECS,
    BookAppointmentArgs,
    CancelAppointmentArgs,
    GetPriceArgs,
    RegisterPatientArgs,
    SearchKnowledgeArgs,
)
from clinic_email_agent.domain.enums import DataClass
from clinic_email_agent.domain.policy.classification import classification_of

EXPECTED_TOOLS = {
    "search_knowledge",
    "get_clinic_info",
    "list_services",
    "get_price",
    "find_available_slots",
    "verify_identity",
    "register_patient",
    "get_my_appointments",
    "book_appointment",
    "reschedule_appointment",
    "cancel_appointment",
    "request_human",
    "report_emergency",
}


@pytest.mark.unit
def test_all_thirteen_tools_have_arguments_results_and_specs() -> None:
    assert set(TOOL_ARG_MODELS) == EXPECTED_TOOLS
    assert set(TOOL_RESULT_MODELS) == EXPECTED_TOOLS
    assert set(TOOL_SPECS) == EXPECTED_TOOLS


@pytest.mark.unit
def test_every_result_field_has_a_classification_tag() -> None:
    for tool, model in TOOL_RESULT_MODELS.items():
        for field_name in model.model_fields:
            tag = classification_of(model, field_name)
            assert tag is not None, f"{tool}.{field_name} is untagged"


@pytest.mark.unit
def test_no_result_model_exposes_p3_or_p4_data() -> None:
    for tool, model in TOOL_RESULT_MODELS.items():
        for field_name in model.model_fields:
            tag = classification_of(model, field_name)
            assert tag is not None
            assert tag.level <= DataClass.P2, f"{tool}.{field_name} is {tag.level.code}"


@pytest.mark.unit
def test_tool_specs_are_openai_function_schemas() -> None:
    for name, spec in TOOL_SPECS.items():
        assert spec.name == name
        assert spec.description
        assert spec.parameters["type"] == "object"
        assert "properties" in spec.parameters
        assert spec.parameters.get("additionalProperties") is False


@pytest.mark.unit
def test_search_args_validate_bounds() -> None:
    assert SearchKnowledgeArgs(query="precio", k=5).k == 5
    with pytest.raises(ValidationError):
        SearchKnowledgeArgs(query="precio", k=6)
    with pytest.raises(ValidationError):
        SearchKnowledgeArgs(query="")


@pytest.mark.unit
def test_price_and_appointment_args_validate_values() -> None:
    assert GetPriceArgs(service="LIM").service == "LIM"
    with pytest.raises(ValidationError):
        BookAppointmentArgs(service="LIM", branch="XXX", starts_at="2026-12-03T10:00:00-05:00")
    assert CancelAppointmentArgs(appointment_id="APT-1", reason="viaje").reason == "viaje"


@pytest.mark.unit
def test_register_patient_requires_consent_and_a_valid_cedula() -> None:
    with pytest.raises(ValidationError):
        RegisterPatientArgs(
            full_name="Persona Demo",
            cedula="123",
            birth_date="1990-03-15",
            phone="+593 99 000 1000",
            email="persona@paciente.example",
            consent=False,
        )
    with pytest.raises(ValidationError):
        RegisterPatientArgs(
            full_name="Persona Demo",
            cedula="2812345678",
            birth_date="1990-03-15",
            phone="+593 99 000 1000",
            email="no-es-correo",
            consent=True,
        )
