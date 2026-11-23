"""Architecture guard: no tool result may expose clinical or secret data (S31)."""

from __future__ import annotations

from clinic_email_agent.application.tools.registry import TOOL_DEFINITIONS
from clinic_email_agent.application.tools.schemas import TOOL_RESULT_MODELS
from clinic_email_agent.domain.enums import DataClass
from clinic_email_agent.domain.policy.classification import classification_of


def test_every_tool_result_field_has_a_classification_tag() -> None:
    untagged: list[str] = []
    for tool, model in TOOL_RESULT_MODELS.items():
        for field_name in model.model_fields:
            if classification_of(model, field_name) is None:
                untagged.append(f"{tool}.{field_name}")
    assert untagged == []


def test_no_tool_result_contains_a_p3_or_p4_field() -> None:
    leaking: list[str] = []
    for tool, model in TOOL_RESULT_MODELS.items():
        for field_name in model.model_fields:
            tag = classification_of(model, field_name)
            assert tag is not None
            if tag.level >= DataClass.P3:
                leaking.append(f"{tool}.{field_name}:{tag.level.code}")
    assert leaking == []


def test_registry_has_no_clinical_record_tool() -> None:
    assert "get_clinical_record" not in TOOL_DEFINITIONS
    assert "get_clinical_record" not in TOOL_RESULT_MODELS


def test_all_thirteen_tools_have_result_models() -> None:
    assert set(TOOL_DEFINITIONS) == set(TOOL_RESULT_MODELS)
    assert len(TOOL_RESULT_MODELS) == 13
