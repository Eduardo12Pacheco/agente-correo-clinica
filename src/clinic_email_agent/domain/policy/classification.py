"""Field-level data classification and clearance stripping (D29, S31).

Every value exchanged with the model carries a ``P0``..``P4`` tag. The tags live
in the pydantic field metadata (``json_schema_extra``) so the same declaration
drives validation, the JSON schema and the policy gate. Untagged fields are
treated as ``P4`` (deny by default): forgetting a tag can hide data from the
model, never leak it.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from clinic_email_agent.domain.enums import DataClass

OwnerKind = Literal["patient", "clinic"]

_LEVEL_KEYS = ("cls", "classification")
_FIELD_TAG_KEY = "cls"


class FieldTag(BaseModel):
    """Classification tag attached to one model field."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    level: DataClass
    owner: OwnerKind = "clinic"

    @field_validator("level", mode="before")
    @classmethod
    def _accept_p_codes(cls, value: object) -> object:
        if isinstance(value, str):
            raw = value.strip().upper()
            if raw.startswith("P") and raw[1:].isdigit():
                return int(raw[1:])
        return value


class Clearance(BaseModel):
    """Who is allowed to see P1/P2 values in the current session."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    verified_patient_id: str | None = None
    guardian_of: str | None = None

    def covers(self, owner_patient_id: str | None) -> bool:
        """Return whether the clearance covers ``owner_patient_id``."""
        if owner_patient_id is None:
            return False
        return owner_patient_id in {self.verified_patient_id, self.guardian_of}


class Classified[T](BaseModel):
    """A value plus the classification level it was produced with."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: T
    level: DataClass
    owner_patient_id: str | None = None


def _field_tag_from_extra(extra: Any) -> FieldTag | None:
    if extra is None:
        return None
    if isinstance(extra, str):
        return FieldTag(level=extra)
    if isinstance(extra, dict):
        raw = extra.get(_FIELD_TAG_KEY, extra.get("classification"))
        if raw is None:
            return None
        if isinstance(raw, dict):
            return FieldTag(
                level=raw.get(_FIELD_TAG_KEY, raw.get("level")),
                owner=raw.get("owner", "clinic"),
            )
        owner = extra.get("owner", "clinic")
        return FieldTag(level=raw, owner=owner)
    raise TypeError(f"unsupported classification metadata: {extra!r}")


def classification_of(model: type[BaseModel], field_name: str) -> FieldTag | None:
    """Return the tag declared on ``model.field_name`` or ``None`` when untagged."""
    field = model.model_fields[field_name]
    tag = _field_tag_from_extra(field.json_schema_extra)
    if tag is not None:
        return tag
    config_extra = model.model_config.get("json_schema_extra")
    if isinstance(config_extra, dict):
        mapping = config_extra.get("classification")
        if isinstance(mapping, dict) and field_name in mapping:
            return _field_tag_from_extra({"classification": mapping[field_name]})
    return None


def _effective_tag(model: type[BaseModel], field_name: str) -> FieldTag:
    return classification_of(model, field_name) or FieldTag(level=DataClass.P4)


def _present(value: Any) -> bool:
    return value is not None and value not in ("", [], {})


def max_class(obj: BaseModel) -> DataClass:
    """Return the highest classification among the present fields of ``obj``."""
    highest = DataClass.P0
    for field_name in type(obj).model_fields:
        if not _present(getattr(obj, field_name)):
            continue
        highest = max(highest, _effective_tag(type(obj), field_name).level)
    return highest


def strip_above(
    obj: BaseModel,
    clearance: Clearance,
    owner_patient_id: str | None,
) -> dict[str, Any]:
    """Return the JSON view of ``obj`` without fields above the clearance.

    ``P0`` is always kept, ``P1``/``P2`` only when ``clearance`` covers
    ``owner_patient_id`` and ``P3``/``P4`` never (there is no email channel
    clearance for them).
    """
    kept: list[str] = []
    for field_name in type(obj).model_fields:
        tag = _effective_tag(type(obj), field_name)
        if tag.level is DataClass.P0 or (
            tag.level in (DataClass.P1, DataClass.P2) and clearance.covers(owner_patient_id)
        ):
            kept.append(field_name)
    if not kept:
        return {}
    dumped = obj.model_dump(mode="json", include=set(kept))
    return {name: value for name, value in dumped.items() if _present(value)}
