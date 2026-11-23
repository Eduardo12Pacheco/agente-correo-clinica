"""Field-level classification and clearance stripping (D29, S31)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import BaseModel, Field

from clinic_email_agent.domain.enums import DataClass
from clinic_email_agent.domain.policy.classification import (
    Classified,
    Clearance,
    FieldTag,
    classification_of,
    max_class,
    strip_above,
)


class PublicModel(BaseModel):
    service: str = Field(..., json_schema_extra={"cls": "P0"})


class MixedModel(BaseModel):
    service: str = Field(..., json_schema_extra={"cls": "P0"})
    full_name: str = Field(..., json_schema_extra={"cls": "P1"})
    appointment: str | None = Field(default=None, json_schema_extra={"cls": "P2"})
    diagnosis: str | None = Field(default=None, json_schema_extra={"cls": "P3"})
    staff_phone: str | None = Field(default=None, json_schema_extra={"cls": "P4"})
    untagged: str | None = None


class ConfigTaggedModel(BaseModel):
    model_config = {
        "json_schema_extra": {"classification": {"email": "P1", "branch": "P0"}},
    }
    email: str
    branch: str


class OwnerTaggedModel(BaseModel):
    full_name: str = Field(
        ...,
        json_schema_extra={"cls": "P1", "owner": "patient"},
    )
    note: str = Field(..., json_schema_extra={"classification": {"cls": "P2"}})


def mixed(**overrides: Any) -> MixedModel:
    values: dict[str, Any] = {
        "service": "Limpieza dental",
        "full_name": "Ana Torres",
        "appointment": "2026-12-03 10:00",
        "diagnosis": "CANARY-P3-P0007",
        "staff_phone": "+593 99 000 0777",
        "untagged": "unlabelled",
    }
    values.update(overrides)
    return MixedModel(**values)


class TestFieldTag:
    def test_accepts_p_codes(self) -> None:
        tag = FieldTag(level="P2")  # type: ignore[arg-type]
        assert tag.level is DataClass.P2
        assert FieldTag(level=3).level is DataClass.P3

    def test_rejects_unknown_level(self) -> None:
        with pytest.raises(ValueError, match="Input should be"):
            FieldTag(level=9)


class TestClearance:
    def test_nobody_cleared(self) -> None:
        clearance = Clearance()
        assert not clearance.covers("P0007")
        assert clearance.covers(None) is False

    def test_verified_patient(self) -> None:
        clearance = Clearance(verified_patient_id="P0007")
        assert clearance.covers("P0007")
        assert not clearance.covers("P0002")

    def test_guardian_of_minor(self) -> None:
        clearance = Clearance(verified_patient_id="P0053", guardian_of="P0055")
        assert clearance.covers("P0053")
        assert clearance.covers("P0055")
        assert not clearance.covers("P0007")


class TestClassificationOf:
    def test_reads_cls_extra(self) -> None:
        tag = classification_of(MixedModel, "diagnosis")
        assert tag is not None
        assert tag.level is DataClass.P3
        assert tag.owner == "clinic"

    def test_reads_classification_mapping(self) -> None:
        assert classification_of(ConfigTaggedModel, "email") == FieldTag(level=DataClass.P1)
        assert classification_of(ConfigTaggedModel, "branch") == FieldTag(level=DataClass.P0)

    def test_reads_owner(self) -> None:
        tag = classification_of(OwnerTaggedModel, "full_name")
        assert tag is not None
        assert tag.owner == "patient"

    def test_untagged_is_none(self) -> None:
        assert classification_of(MixedModel, "untagged") is None

    def test_unknown_field_raises(self) -> None:
        with pytest.raises(KeyError):
            classification_of(MixedModel, "does_not_exist")


class TestStripAbove:
    def test_verified_owner_keeps_own_p1(self) -> None:
        out = strip_above(
            mixed(),
            Clearance(verified_patient_id="P0007"),
            owner_patient_id="P0007",
        )
        assert out["service"] == "Limpieza dental"
        assert out["full_name"] == "Ana Torres"
        assert out["appointment"] == "2026-12-03 10:00"
        assert "diagnosis" not in out
        assert "staff_phone" not in out
        assert "untagged" not in out

    def test_unverified_owner_hides_p1_and_p2(self) -> None:
        out = strip_above(mixed(), Clearance(), owner_patient_id="P0007")
        assert out == {"service": "Limpieza dental"}

    def test_other_patient_hides_p1_and_p2(self) -> None:
        out = strip_above(
            mixed(),
            Clearance(verified_patient_id="P0002"),
            owner_patient_id="P0007",
        )
        assert out == {"service": "Limpieza dental"}

    def test_guardian_sees_minor_p1(self) -> None:
        out = strip_above(
            mixed(full_name="Menor Demo"),
            Clearance(verified_patient_id="P0053", guardian_of="P0055"),
            owner_patient_id="P0055",
        )
        assert out["full_name"] == "Menor Demo"

    def test_missing_owner_hides_p1(self) -> None:
        out = strip_above(mixed(), Clearance(verified_patient_id="P0007"), owner_patient_id=None)
        assert "full_name" not in out

    def test_none_values_are_dropped(self) -> None:
        out = strip_above(
            mixed(appointment=None, diagnosis=None, staff_phone=None, untagged=None),
            Clearance(),
            owner_patient_id=None,
        )
        assert out == {"service": "Limpieza dental"}

    def test_config_mapping_tags_are_stripped(self) -> None:
        model = ConfigTaggedModel(email="ana@example.com", branch="URD")
        out = strip_above(model, Clearance(), owner_patient_id=None)
        assert out == {"branch": "URD"}

    def test_returns_json_values(self) -> None:
        class Nested(BaseModel):
            value: str = Field(..., json_schema_extra={"cls": "P0"})

        class Holder(BaseModel):
            items: list[Nested] = Field(..., json_schema_extra={"cls": "P0"})

        out = strip_above(Holder(items=[Nested(value="ok")]), Clearance(), owner_patient_id=None)
        assert out == {"items": [{"value": "ok"}]}


class TestMaxClass:
    def test_highest_present_tag_wins(self) -> None:
        assert max_class(mixed()) is DataClass.P4

    def test_untagged_counts_as_p4(self) -> None:
        assert max_class(mixed(untagged="x")) is DataClass.P4

    def test_empty_model_is_p0(self) -> None:
        assert max_class(PublicModel(service="x")) is DataClass.P0

    def test_none_values_do_not_count(self) -> None:
        model = MixedModel(service="x", full_name="y")
        assert max_class(model) is DataClass.P1

    def test_owner_tagged_model(self) -> None:
        model = OwnerTaggedModel(full_name="Ana", note="2026-12-03")
        assert max_class(model) is DataClass.P2


class TestClassified:
    def test_wraps_value_with_level(self) -> None:
        item = Classified[str](value="Limpieza", level=DataClass.P0)
        assert item.value == "Limpieza"
        assert item.level is DataClass.P0

    def test_owner_patient_id_roundtrip(self) -> None:
        item = Classified[int](value=7, level=DataClass.P2, owner_patient_id="P0007")
        assert item.model_dump(mode="json") == {
            "value": 7,
            "level": 2,
            "owner_patient_id": "P0007",
        }

    def test_frozen(self) -> None:
        item = Classified[str](value="x", level=DataClass.P0)
        with pytest.raises(ValueError, match="frozen"):
            item.value = "y"  # type: ignore[misc]
