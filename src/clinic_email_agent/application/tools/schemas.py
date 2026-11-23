"""Typed argument and result models for the 13 agent tools (T11, T12, S31/S42).

Every result field carries a P0-P2 classification tag in ``json_schema_extra``
so the policy gate can strip values above the session clearance. No result model
has a P3 or P4 field: the tool registry cannot return clinical or secret data.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from clinic_email_agent.application.ports.llm import ToolSpec
from clinic_email_agent.domain.cedula import normalise_cedula, validate_cedula

_P0: dict[str, Any] = {"cls": "P0"}
_P1: dict[str, Any] = {"cls": "P1"}
_P2: dict[str, Any] = {"cls": "P2"}
_MAX_SLOT_DAYS = 14
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

Branch = Literal["URD", "SAM"]


class _Args(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class _Result(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def _cedula(value: str) -> str:
    normalised = normalise_cedula(value)
    if not validate_cedula(normalised, synthetic_allowed=True):
        raise ValueError("invalid cédula")
    return normalised


class SearchKnowledgeArgs(_Args):
    query: str = Field(min_length=1, max_length=300)
    k: int = Field(default=4, ge=1, le=5)


class KnowledgeChunk(_Result):
    chunk_id: str = Field(json_schema_extra=_P0)
    doc_id: str = Field(json_schema_extra=_P0)
    title: str = Field(json_schema_extra=_P0)
    version: int = Field(default=1, json_schema_extra=_P0)
    text: str = Field(json_schema_extra=_P0)
    score: float = Field(default=0.0, json_schema_extra=_P0)


class SearchKnowledgeResult(_Result):
    chunks: list[KnowledgeChunk] = Field(default_factory=list, json_schema_extra=_P0)


class GetClinicInfoArgs(_Args):
    topic: Literal["hours", "branches", "contacts", "policies"]


class BranchInfo(_Result):
    code: str = Field(json_schema_extra=_P0)
    name: str = Field(json_schema_extra=_P0)
    address: str = Field(json_schema_extra=_P0)


class GetClinicInfoResult(_Result):
    topic: str = Field(json_schema_extra=_P0)
    content: str = Field(json_schema_extra=_P0)
    branches: list[BranchInfo] = Field(default_factory=list, json_schema_extra=_P0)


class ListServicesArgs(_Args):
    branch: Branch | None = None


class ServiceInfo(_Result):
    code: str = Field(json_schema_extra=_P0)
    name: str = Field(json_schema_extra=_P0)
    minutes: int = Field(json_schema_extra=_P0)
    price_usd: str = Field(json_schema_extra=_P0)
    notes: str = Field(default="", json_schema_extra=_P0)


class ListServicesResult(_Result):
    services: list[ServiceInfo] = Field(default_factory=list, json_schema_extra=_P0)


class GetPriceArgs(_Args):
    service: str = Field(min_length=1, max_length=120)


class GetPriceResult(_Result):
    code: str = Field(json_schema_extra=_P0)
    name: str = Field(json_schema_extra=_P0)
    minutes: int = Field(json_schema_extra=_P0)
    price_usd: str = Field(json_schema_extra=_P0)
    notes: str = Field(default="", json_schema_extra=_P0)


class FindAvailableSlotsArgs(_Args):
    service: str = Field(min_length=1, max_length=120)
    branch: Branch | None = None
    date_from: date
    date_to: date
    practitioner: str | None = Field(default=None, max_length=20)

    @model_validator(mode="after")
    def _range_is_short(self) -> FindAvailableSlotsArgs:
        if self.date_to < self.date_from:
            raise ValueError("date_to must not precede date_from")
        if (self.date_to - self.date_from).days > _MAX_SLOT_DAYS:
            raise ValueError("slot search range is limited to 14 days")
        return self


class SlotInfo(_Result):
    starts_at: datetime = Field(json_schema_extra=_P0)
    practitioner_id: str = Field(json_schema_extra=_P0)
    branch: str = Field(json_schema_extra=_P0)


class FindAvailableSlotsResult(_Result):
    slots: list[SlotInfo] = Field(default_factory=list, json_schema_extra=_P0)


class VerifyIdentityArgs(_Args):
    cedula: str
    birth_date: date

    @field_validator("cedula")
    @classmethod
    def _valid_cedula(cls, value: str) -> str:
        return _cedula(value)


class VerifyIdentityResult(_Result):
    status: str = Field(json_schema_extra=_P0)


class RegisterPatientArgs(_Args):
    full_name: str = Field(min_length=3, max_length=160)
    cedula: str
    birth_date: date
    phone: str = Field(min_length=7, max_length=30)
    email: str = Field(min_length=5, max_length=160)
    consent: bool

    @field_validator("cedula")
    @classmethod
    def _valid_cedula(cls, value: str) -> str:
        return _cedula(value)

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str) -> str:
        if not _EMAIL_RE.match(value):
            raise ValueError("invalid email address")
        return value.lower()

    @model_validator(mode="after")
    def _consent_required(self) -> RegisterPatientArgs:
        if not self.consent:
            raise ValueError("LOPDP consent is required")
        return self


class ProposedActionSchema(_Result):
    kind: str = Field(json_schema_extra=_P0)
    args: dict[str, Any] = Field(default_factory=dict, json_schema_extra=_P1)
    human_text: str = Field(json_schema_extra=_P1)
    risk: str = Field(json_schema_extra=_P0)
    idempotency_key: str = Field(json_schema_extra=_P0)


class RegisterPatientResult(_Result):
    action: ProposedActionSchema = Field(json_schema_extra=_P1)


class GetMyAppointmentsArgs(_Args):
    pass


class AppointmentInfo(_Result):
    appointment_id: str = Field(json_schema_extra=_P0)
    starts_at: datetime = Field(json_schema_extra=_P2)
    service: str = Field(json_schema_extra=_P2)
    practitioner_id: str = Field(json_schema_extra=_P2)
    branch: str = Field(json_schema_extra=_P2)
    status: str = Field(json_schema_extra=_P2)


class GetMyAppointmentsResult(_Result):
    appointments: list[AppointmentInfo] = Field(default_factory=list, json_schema_extra=_P2)


class BookAppointmentArgs(_Args):
    service: str = Field(min_length=1, max_length=120)
    branch: Branch
    starts_at: datetime
    practitioner: str | None = Field(default=None, max_length=20)


class BookAppointmentResult(_Result):
    action: ProposedActionSchema = Field(json_schema_extra=_P1)


class RescheduleAppointmentArgs(_Args):
    appointment_id: str = Field(min_length=1, max_length=60)
    new_starts_at: datetime


class RescheduleAppointmentResult(_Result):
    action: ProposedActionSchema = Field(json_schema_extra=_P1)


class CancelAppointmentArgs(_Args):
    appointment_id: str = Field(min_length=1, max_length=60)
    reason: str | None = Field(default=None, max_length=300)


class CancelAppointmentResult(_Result):
    action: ProposedActionSchema = Field(json_schema_extra=_P1)


class RequestHumanArgs(_Args):
    summary: str = Field(min_length=1, max_length=400)


class RequestHumanResult(_Result):
    handoff: bool = Field(default=True, json_schema_extra=_P0)
    reason: str = Field(default="", json_schema_extra=_P0)


class ReportEmergencyArgs(_Args):
    summary: str = Field(min_length=1, max_length=400)


class ReportEmergencyResult(_Result):
    acknowledged: bool = Field(default=True, json_schema_extra=_P0)
    emergency_line: str = Field(json_schema_extra=_P0)


TOOL_ARG_MODELS: dict[str, type[_Args]] = {
    "search_knowledge": SearchKnowledgeArgs,
    "get_clinic_info": GetClinicInfoArgs,
    "list_services": ListServicesArgs,
    "get_price": GetPriceArgs,
    "find_available_slots": FindAvailableSlotsArgs,
    "verify_identity": VerifyIdentityArgs,
    "register_patient": RegisterPatientArgs,
    "get_my_appointments": GetMyAppointmentsArgs,
    "book_appointment": BookAppointmentArgs,
    "reschedule_appointment": RescheduleAppointmentArgs,
    "cancel_appointment": CancelAppointmentArgs,
    "request_human": RequestHumanArgs,
    "report_emergency": ReportEmergencyArgs,
}

TOOL_RESULT_MODELS: dict[str, type[_Result]] = {
    "search_knowledge": SearchKnowledgeResult,
    "get_clinic_info": GetClinicInfoResult,
    "list_services": ListServicesResult,
    "get_price": GetPriceResult,
    "find_available_slots": FindAvailableSlotsResult,
    "verify_identity": VerifyIdentityResult,
    "register_patient": RegisterPatientResult,
    "get_my_appointments": GetMyAppointmentsResult,
    "book_appointment": BookAppointmentResult,
    "reschedule_appointment": RescheduleAppointmentResult,
    "cancel_appointment": CancelAppointmentResult,
    "request_human": RequestHumanResult,
    "report_emergency": ReportEmergencyResult,
}

TOOL_DESCRIPTIONS: dict[str, str] = {
    "search_knowledge": "Search the public clinic knowledge base and return cited chunks.",
    "get_clinic_info": "Return public hours, branches, contacts or policy information.",
    "list_services": "List the clinic services, duration and public price.",
    "get_price": "Return the public price and duration of one service.",
    "find_available_slots": "Find up to eight free appointment slots in a date range.",
    "verify_identity": "Check a cédula and birth date against one patient (never returns data).",
    "register_patient": "Propose registering a new patient with explicit LOPDP consent.",
    "get_my_appointments": "List the verified patient's own upcoming appointments.",
    "book_appointment": "Propose booking an appointment for the verified patient.",
    "reschedule_appointment": "Propose moving one of the verified patient's appointments.",
    "cancel_appointment": "Propose cancelling one of the verified patient's appointments.",
    "request_human": "Hand the conversation to a reception operator.",
    "report_emergency": "Register a dental emergency and notify reception immediately.",
}


def _spec(name: str) -> ToolSpec:
    return ToolSpec(
        name=name,
        description=TOOL_DESCRIPTIONS[name],
        parameters=TOOL_ARG_MODELS[name].model_json_schema(),
    )


TOOL_SPECS: dict[str, ToolSpec] = {name: _spec(name) for name in TOOL_ARG_MODELS}

__all__ = [
    "TOOL_ARG_MODELS",
    "TOOL_DESCRIPTIONS",
    "TOOL_RESULT_MODELS",
    "TOOL_SPECS",
    "AppointmentInfo",
    "BookAppointmentArgs",
    "BookAppointmentResult",
    "BranchInfo",
    "CancelAppointmentArgs",
    "CancelAppointmentResult",
    "FindAvailableSlotsArgs",
    "FindAvailableSlotsResult",
    "GetClinicInfoArgs",
    "GetClinicInfoResult",
    "GetMyAppointmentsArgs",
    "GetMyAppointmentsResult",
    "GetPriceArgs",
    "GetPriceResult",
    "KnowledgeChunk",
    "ListServicesArgs",
    "ListServicesResult",
    "ProposedActionSchema",
    "RegisterPatientArgs",
    "RegisterPatientResult",
    "ReportEmergencyArgs",
    "ReportEmergencyResult",
    "RequestHumanArgs",
    "RequestHumanResult",
    "RescheduleAppointmentArgs",
    "RescheduleAppointmentResult",
    "SearchKnowledgeArgs",
    "SearchKnowledgeResult",
    "ServiceInfo",
    "SlotInfo",
    "VerifyIdentityArgs",
    "VerifyIdentityResult",
]
