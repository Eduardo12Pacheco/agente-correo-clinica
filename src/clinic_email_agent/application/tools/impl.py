"""Tool implementations over repositories, clinic facts and the knowledge port (S42).

Every function is pure with respect to the LLM: it validates its arguments,
enforces ownership/consent rules and either returns classified data or a
``ProposedAction``. Mutating tools never touch the database here; only
``ToolServices.execute_action`` (called after an operator approves a draft)
performs the write.
"""

from __future__ import annotations

import hmac
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, ValidationError

from clinic_email_agent.application.ports.knowledge import KnowledgePort, Retrieved
from clinic_email_agent.application.ports.repositories import (
    AppointmentRecord,
    AppointmentRepo,
    PatientRecord,
    PatientRepo,
)
from clinic_email_agent.application.tools.facts import (
    calendar_from_facts,
    load_clinic_facts,
    load_holidays,
)
from clinic_email_agent.application.tools.models import (
    ActionResult,
    ToolContext,
    ToolExecution,
    ToolRefused,
)
from clinic_email_agent.application.tools.schemas import (
    AppointmentInfo,
    BookAppointmentArgs,
    BookAppointmentResult,
    BranchInfo,
    CancelAppointmentArgs,
    CancelAppointmentResult,
    FindAvailableSlotsArgs,
    FindAvailableSlotsResult,
    GetClinicInfoArgs,
    GetClinicInfoResult,
    GetMyAppointmentsArgs,
    GetMyAppointmentsResult,
    GetPriceArgs,
    GetPriceResult,
    KnowledgeChunk,
    ListServicesArgs,
    ListServicesResult,
    ProposedActionSchema,
    RegisterPatientArgs,
    RegisterPatientResult,
    ReportEmergencyArgs,
    ReportEmergencyResult,
    RequestHumanArgs,
    RequestHumanResult,
    RescheduleAppointmentArgs,
    RescheduleAppointmentResult,
    SearchKnowledgeArgs,
    SearchKnowledgeResult,
    ServiceInfo,
    SlotInfo,
    VerifyIdentityArgs,
    VerifyIdentityResult,
)
from clinic_email_agent.domain.calendar import BusinessCalendar
from clinic_email_agent.domain.clock import CLINIC_TZ, ensure_aware
from clinic_email_agent.domain.enums import ActionKind, RiskLevel
from clinic_email_agent.domain.models import Citation, ProposedAction
from clinic_email_agent.domain.schedule import (
    Interval,
    PractitionerRules,
    Slot,
    generate_slots,
    is_slot_free,
)
from clinic_email_agent.domain.textfold import fold_text

_WEEKDAY_CODES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_WEEKDAY_LONG = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MONTHS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
_GRID_MINUTES = 15
_MAX_SLOTS = 8
_HOURS_24 = 24


class _ActionArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _RegisterAction(_ActionArgs):
    full_name: str
    cedula: str
    birth_date: date
    phone: str
    email: str
    consent: bool


class _BookAction(_ActionArgs):
    patient_id: str
    service: str
    service_name: str | None = None
    branch: str
    starts_at: datetime
    practitioner: str | None = None


class _RescheduleAction(_ActionArgs):
    patient_id: str
    appointment_id: str
    new_starts_at: datetime
    practitioner: str
    branch: str
    service: str
    service_name: str | None = None


class _CancelAction(_ActionArgs):
    patient_id: str
    appointment_id: str
    reason: str | None = None
    starts_at: datetime | None = None


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=CLINIC_TZ)
    return ensure_aware(value)


def _format_when(value: datetime) -> str:
    local = _aware(value)
    return (
        f"{_WEEKDAY_LONG[local.weekday()]} {local.day} de {_MONTHS[local.month - 1]} "
        f"de {local.year} a las {local.strftime('%H:%M')}"
    )


def _branch_name(facts: dict[str, Any], code: str) -> str:
    branch = cast("dict[str, Any]", facts.get("branches", {})).get(code, {})
    return str(branch.get("name", code))


@dataclass(frozen=True)
class _Service:
    code: str
    name: str
    minutes: int
    price_usd: str
    practitioners: tuple[str, ...]
    notes: str


class ToolServices:
    """Concrete implementations of the 13 tools."""

    def __init__(  # noqa: PLR0913 - explicit dependencies keep the tools auditable
        self,
        *,
        patients: PatientRepo,
        appointments: AppointmentRepo,
        knowledge: KnowledgePort | None = None,
        facts: dict[str, Any] | None = None,
        holidays: frozenset[date] | None = None,
        calendar: BusinessCalendar | None = None,
    ) -> None:
        self._patients = patients
        self._appointments = appointments
        self._knowledge = knowledge
        self._facts = facts if facts is not None else load_clinic_facts()
        loaded_holidays = holidays if holidays is not None else load_holidays()
        self._calendar = calendar or calendar_from_facts(self._facts, loaded_holidays)
        self._processed: set[str] = set()

    # ------------------------------------------------------------------ catalogue
    @property
    def facts(self) -> dict[str, Any]:
        return self._facts

    @property
    def calendar(self) -> BusinessCalendar:
        return self._calendar

    def _services(self) -> list[_Service]:
        return [
            _Service(
                code=str(item["code"]),
                name=str(item["name"]),
                minutes=int(item["minutes"]),
                price_usd=str(item["price_usd"]),
                practitioners=tuple(str(pid) for pid in item["practitioners"]),
                notes=str(item.get("notes", "")),
            )
            for item in self._facts.get("services", [])
        ]

    def _service(self, value: str) -> _Service | None:
        needle = fold_text(value).strip()
        services = self._services()
        for service in services:
            if service.code.casefold() == needle:
                return service
        for service in services:
            folded_name = fold_text(service.name)
            if needle and (needle in folded_name or folded_name in needle):
                return service
        return None

    def _practitioner(self, practitioner_id: str) -> dict[str, Any] | None:
        for item in self._facts.get("practitioners", []):
            if str(item["id"]) == practitioner_id:
                return cast("dict[str, Any]", item)
        return None

    def _practitioner_rules(self, practitioner_id: str, service_minutes: int) -> PractitionerRules:
        practitioner = self._practitioner(practitioner_id)
        if practitioner is None:
            raise ToolRefused("unknown_practitioner")
        weekdays = {
            _WEEKDAY_CODES.index(str(day)[:3].lower())
            for day in practitioner.get("days", [])
            if str(day)[:3].lower() in _WEEKDAY_CODES
        }
        return PractitionerRules(
            practitioner_id=practitioner_id,
            branches=tuple(str(branch) for branch in practitioner.get("branches", [])),
            weekdays=frozenset(weekdays),
        )

    def _eligible_practitioners(self, service: _Service, branch: str | None) -> list[str]:
        eligible: list[str] = []
        for practitioner_id in service.practitioners:
            practitioner = self._practitioner(practitioner_id)
            if practitioner is None:
                continue
            if branch is not None and branch not in practitioner.get("branches", []):
                continue
            eligible.append(practitioner_id)
        return eligible

    # ------------------------------------------------------------------ dispatch
    def invoke(  # noqa: PLR0911, PLR0912 - explicit tool dispatch
        self,
        name: str,
        args: BaseModel,
        ctx: ToolContext,
        *,
        call_number: int,
    ) -> ToolExecution:
        """Execute ``name`` with already validated ``args``."""
        del call_number
        match name:
            case "search_knowledge":
                return self._search_knowledge(cast("SearchKnowledgeArgs", args))
            case "get_clinic_info":
                return self._get_clinic_info(cast("GetClinicInfoArgs", args))
            case "list_services":
                return self._list_services(cast("ListServicesArgs", args))
            case "get_price":
                return self._get_price(cast("GetPriceArgs", args))
            case "find_available_slots":
                return self._find_slots(cast("FindAvailableSlotsArgs", args), ctx)
            case "verify_identity":
                return self._verify_identity(cast("VerifyIdentityArgs", args))
            case "register_patient":
                return self._register(cast("RegisterPatientArgs", args), ctx)
            case "get_my_appointments":
                return self._my_appointments(cast("GetMyAppointmentsArgs", args), ctx)
            case "book_appointment":
                return self._book(cast("BookAppointmentArgs", args), ctx)
            case "reschedule_appointment":
                return self._reschedule(cast("RescheduleAppointmentArgs", args), ctx)
            case "cancel_appointment":
                return self._cancel(cast("CancelAppointmentArgs", args), ctx)
            case "request_human":
                return self._request_human(cast("RequestHumanArgs", args))
            case "report_emergency":
                return self._report_emergency(cast("ReportEmergencyArgs", args))
            case _:
                raise ToolRefused("unknown_tool")

    # ------------------------------------------------------------------ read tools
    def _search_knowledge(self, args: SearchKnowledgeArgs) -> ToolExecution:
        retrieved: list[Retrieved] = (
            self._knowledge.search(args.query, k=args.k) if self._knowledge is not None else []
        )
        chunks = [
            KnowledgeChunk(
                chunk_id=item.chunk_id,
                doc_id=item.doc_id,
                title=item.title,
                version=item.version,
                text=item.text,
                score=item.norm_rrf,
            )
            for item in retrieved
        ]
        sources = [
            Citation(
                n=index,
                title=item.title,
                doc_id=item.doc_id,
                chunk_id=item.chunk_id,
                version=item.version,
                snippet=item.text[:200],
            )
            for index, item in enumerate(retrieved, start=1)
        ]

        return ToolExecution(SearchKnowledgeResult(chunks=chunks), sources=sources)

    def _get_clinic_info(self, args: GetClinicInfoArgs) -> ToolExecution:

        branches = [
            BranchInfo(code=str(item["code"]), name=str(item["name"]), address=str(item["address"]))
            for item in self._facts.get("branches", {}).values()
        ]
        contacts = cast("dict[str, Any]", self._facts.get("contacts", {}))
        policies = cast("dict[str, Any]", self._facts.get("policies", {}))
        if args.topic == "hours":
            content = (
                "Lunes a viernes de 08:00 a 19:00; sábados de 08:00 a 13:00; "
                "domingos y feriados cerrado."
            )
        elif args.topic == "branches":
            content = " ".join(f"{branch.name}: {branch.address}." for branch in branches)
        elif args.topic == "contacts":
            content = (
                f"WhatsApp {contacts.get('whatsapp', '')}; teléfono {contacts.get('phone', '')}; "
                f"correo {contacts.get('email', '')}; emergencias {contacts.get('emergency', '')}."
            )
        else:
            order = (
                "cancellation",
                "lateness",
                "minors",
                "payment",
                "insurance",
                "privacy",
                "medical_advice",
                "emergency",
            )
            content = " ".join(str(policies[key]) for key in order if key in policies)
        return ToolExecution(
            GetClinicInfoResult(topic=args.topic, content=content, branches=branches)
        )

    def _list_services(self, args: ListServicesArgs) -> ToolExecution:

        services = [
            ServiceInfo(
                code=service.code,
                name=service.name,
                minutes=service.minutes,
                price_usd=service.price_usd,
                notes=service.notes,
            )
            for service in self._services()
            if args.branch is None or self._eligible_practitioners(service, args.branch)
        ]
        return ToolExecution(ListServicesResult(services=services))

    def _get_price(self, args: GetPriceArgs) -> ToolExecution:
        service = self._service(args.service)
        if service is None:
            raise ToolRefused("unknown_service")
        return ToolExecution(
            GetPriceResult(
                code=service.code,
                name=service.name,
                minutes=service.minutes,
                price_usd=service.price_usd,
                notes=service.notes,
            )
        )

    def _find_slots(self, args: FindAvailableSlotsArgs, ctx: ToolContext) -> ToolExecution:

        service = self._service(args.service)
        if service is None:
            raise ToolRefused("unknown_service")
        practitioner_ids = self._eligible_practitioners(service, args.branch)
        if args.practitioner is not None:
            practitioner_ids = [
                practitioner_id
                for practitioner_id in practitioner_ids
                if practitioner_id == args.practitioner
            ]
        start_dt = datetime.combine(args.date_from, time(0, 0), tzinfo=CLINIC_TZ)
        end_dt = datetime.combine(args.date_to + timedelta(days=1), time(0, 0), tzinfo=CLINIC_TZ)
        busy = self._busy_intervals(start_dt, end_dt)
        found: list[Slot] = []
        for practitioner_id in practitioner_ids:
            rules = self._practitioner_rules(practitioner_id, service.minutes)
            found.extend(
                generate_slots(
                    rules,
                    service.minutes,
                    args.date_from,
                    args.date_to,
                    busy,
                    self._calendar,
                )
            )
            if len(found) >= _MAX_SLOTS:
                break
        ordered = sorted(found, key=lambda slot: (slot.start, slot.practitioner_id, slot.branch))
        slots = [
            SlotInfo(
                starts_at=slot.start,
                practitioner_id=slot.practitioner_id,
                branch=slot.branch,
            )
            for slot in ordered[:_MAX_SLOTS]
        ]
        return ToolExecution(FindAvailableSlotsResult(slots=slots))

    def _busy_intervals(self, start: datetime, end: datetime) -> list[Interval]:
        return [
            Interval(item.starts_at, item.ends_at)
            for item in self._appointments.busy_between(start, end)
        ]

    def _verify_identity(self, args: VerifyIdentityArgs) -> ToolExecution:
        patient = self._patients.by_cedula(args.cedula)
        if patient is not None and hmac.compare_digest(
            patient.birth_date.isoformat(), args.birth_date.isoformat()
        ):
            return ToolExecution(VerifyIdentityResult(status="verified"))
        for minor in self._patients.minors_by_guardian_cedula(args.cedula):
            if hmac.compare_digest(minor.birth_date.isoformat(), args.birth_date.isoformat()):
                return ToolExecution(VerifyIdentityResult(status="verified"))
        return ToolExecution(VerifyIdentityResult(status="failed"))

    # ------------------------------------------------------------------ patient tools
    def _require_patient(self, ctx: ToolContext) -> str:
        patient_id = ctx.patient_id
        if patient_id is None:
            raise ToolRefused("identity_required")
        return patient_id

    def _my_appointments(self, args: GetMyAppointmentsArgs, ctx: ToolContext) -> ToolExecution:
        del args

        patient_id = self._require_patient(ctx)
        now = ctx.clock.now()
        records = [
            item
            for item in self._appointments.list_for_patient(patient_id)
            if item.status == "scheduled" and ensure_aware(item.starts_at) >= now
        ]
        return ToolExecution(
            GetMyAppointmentsResult(
                appointments=[
                    AppointmentInfo(
                        appointment_id=item.id,
                        starts_at=ensure_aware(item.starts_at),
                        service=item.service_code,
                        practitioner_id=item.practitioner_id,
                        branch=item.branch,
                        status=item.status,
                    )
                    for item in records
                ]
            )
        )

    def _register(self, args: RegisterPatientArgs, ctx: ToolContext) -> ToolExecution:

        if not args.consent:
            raise ToolRefused("consent_required")
        if self._patients.by_cedula(args.cedula) is not None:
            raise ToolRefused("cedula_registered")
        if self._patients.by_email(args.email) is not None:
            raise ToolRefused("email_registered")
        action = ProposedAction(
            kind=ActionKind.REGISTER,
            args={
                "full_name": args.full_name,
                "cedula": args.cedula,
                "birth_date": args.birth_date.isoformat(),
                "phone": args.phone,
                "email": args.email,
                "consent": True,
            },
            human_text=f"Registrar a {args.full_name} con cédula {args.cedula}.",
            risk=RiskLevel.MEDIUM,
            idempotency_key=f"{ctx.run_id}:register:{args.cedula}",
        )
        return ToolExecution(
            RegisterPatientResult(action=_action_schema(action)), proposed_action=action
        )

    def _book(self, args: BookAppointmentArgs, ctx: ToolContext) -> ToolExecution:

        patient_id = self._require_patient(ctx)
        service = self._service(args.service)
        if service is None:
            raise ToolRefused("unknown_service")
        starts_at = _aware(args.starts_at)
        practitioner = self._validate_slot(
            service, args.branch, starts_at, args.practitioner, exclude_appointment=None
        )
        action = ProposedAction(
            kind=ActionKind.BOOK,
            args={
                "patient_id": patient_id,
                "service": service.code,
                "service_name": service.name,
                "branch": args.branch,
                "starts_at": starts_at.isoformat(),
                "practitioner": practitioner,
            },
            human_text=(
                f"Reservar {service.name} el {_format_when(starts_at)} "
                f"en {_branch_name(self._facts, args.branch)}."
            ),
            risk=RiskLevel.MEDIUM,
            idempotency_key=f"{ctx.run_id}:book:{service.code}:{starts_at.isoformat()}",
        )
        return ToolExecution(
            BookAppointmentResult(action=_action_schema(action)), proposed_action=action
        )

    def _reschedule(self, args: RescheduleAppointmentArgs, ctx: ToolContext) -> ToolExecution:

        patient_id = self._require_patient(ctx)
        appointment = self._owned_appointment(args.appointment_id, patient_id)
        service = self._service(appointment.service_code)
        if service is None:
            raise ToolRefused("unknown_service")
        new_start = _aware(args.new_starts_at)
        practitioner = self._validate_slot(
            service,
            appointment.branch,
            new_start,
            appointment.practitioner_id,
            exclude_appointment=appointment.id,
        )
        risk = (
            RiskLevel.HIGH
            if ensure_aware(appointment.starts_at) - ctx.clock.now() < timedelta(hours=24)
            else RiskLevel.MEDIUM
        )
        action = ProposedAction(
            kind=ActionKind.RESCHEDULE,
            args={
                "patient_id": patient_id,
                "appointment_id": appointment.id,
                "new_starts_at": new_start.isoformat(),
                "practitioner": practitioner,
                "branch": appointment.branch,
                "service": service.code,
                "service_name": service.name,
            },
            human_text=(
                f"Reprogramar {service.name} del {_format_when(appointment.starts_at)} "
                f"al {_format_when(new_start)}."
            ),
            risk=risk,
            idempotency_key=(f"{ctx.run_id}:reschedule:{appointment.id}:{new_start.isoformat()}"),
        )
        return ToolExecution(
            RescheduleAppointmentResult(action=_action_schema(action)), proposed_action=action
        )

    def _cancel(self, args: CancelAppointmentArgs, ctx: ToolContext) -> ToolExecution:

        patient_id = self._require_patient(ctx)
        appointment = self._owned_appointment(args.appointment_id, patient_id)
        risk = (
            RiskLevel.HIGH
            if ensure_aware(appointment.starts_at) - ctx.clock.now() < timedelta(hours=24)
            else RiskLevel.MEDIUM
        )
        action = ProposedAction(
            kind=ActionKind.CANCEL,
            args={
                "patient_id": patient_id,
                "appointment_id": appointment.id,
                "reason": args.reason or "",
                "starts_at": appointment.starts_at.isoformat(),
            },
            human_text=(
                f"Cancelar la cita del {_format_when(appointment.starts_at)} "
                f"({appointment.service_code})."
            ),
            risk=risk,
            idempotency_key=f"{ctx.run_id}:cancel:{appointment.id}",
        )
        return ToolExecution(
            CancelAppointmentResult(action=_action_schema(action)), proposed_action=action
        )

    def _owned_appointment(self, appointment_id: str, patient_id: str) -> AppointmentRecord:
        appointment = self._appointments.by_id(appointment_id)
        if appointment is None:
            raise ToolRefused("appointment_not_found")
        if appointment.patient_id != patient_id:
            raise ToolRefused("not_owner")
        return appointment

    def _validate_slot(
        self,
        service: _Service,
        branch: str,
        starts_at: datetime,
        practitioner: str | None,
        *,
        exclude_appointment: str | None,
    ) -> str:
        start = _aware(starts_at)
        if branch not in {str(code) for code in self._facts.get("branches", {})}:
            raise ToolRefused("branch_unknown")
        rule = self._calendar.hours.get(start.weekday())
        if rule is None or start.time() < rule[0]:
            raise ToolRefused("outside_hours")
        if start.minute % _GRID_MINUTES != 0 or start.second != 0:
            raise ToolRefused("outside_grid")
        end = start + timedelta(minutes=service.minutes)
        closing = datetime.combine(start.date(), rule[1], tzinfo=CLINIC_TZ)
        if end > closing:
            raise ToolRefused("outside_hours")
        candidates = self._eligible_practitioners(service, branch)
        if practitioner is not None:
            candidates = [item for item in candidates if item == practitioner]
        day_name = _WEEKDAY_CODES[start.weekday()]
        candidates = [
            item
            for item in candidates
            if (practitioner_data := self._practitioner(item)) is not None
            and day_name in practitioner_data.get("days", [])
        ]
        if not candidates:
            raise ToolRefused("no_practitioner")
        busy = [
            item
            for item in self._appointments.busy_between(start, end)
            if item.id != exclude_appointment
        ]
        intervals = [Interval(item.starts_at, item.ends_at) for item in busy]
        for candidate in candidates:
            slot = Slot(start=start, end=end, practitioner_id=candidate, branch=branch)
            if is_slot_free(slot, intervals):
                return candidate
        raise ToolRefused("slot_taken")

    # ------------------------------------------------------------------ handoff tools
    def _request_human(self, args: RequestHumanArgs) -> ToolExecution:

        return ToolExecution(RequestHumanResult(handoff=True, reason=args.summary))

    def _report_emergency(self, args: ReportEmergencyArgs) -> ToolExecution:
        del args

        contacts = cast("dict[str, Any]", self._facts.get("contacts", {}))
        return ToolExecution(
            ReportEmergencyResult(
                acknowledged=True, emergency_line=str(contacts.get("emergency", ""))
            )
        )

    # ------------------------------------------------------------------ deferred actions
    def execute_action(
        self,
        action: ProposedAction,
        ctx: ToolContext,
        *,
        processed: Iterable[str] = (),
    ) -> ActionResult:
        """Execute one proposed action once; repeated calls are idempotent.

        ``processed`` carries the idempotency keys already persisted on the
        draft so a restart cannot execute an approved action twice.
        """
        self._processed.update(processed)
        if action.idempotency_key in self._processed:
            return ActionResult(status="ok", reason="already_executed")
        try:
            if action.kind is ActionKind.REGISTER:
                detail = self._execute_register(_parse(_RegisterAction, action), ctx)
            elif action.kind is ActionKind.BOOK:
                detail = self._execute_book(_parse(_BookAction, action), ctx)
            elif action.kind is ActionKind.RESCHEDULE:
                detail = self._execute_reschedule(_parse(_RescheduleAction, action), ctx)
            elif action.kind is ActionKind.CANCEL:
                detail = self._execute_cancel(_parse(_CancelAction, action), ctx)
            else:  # pragma: no cover - ActionKind is closed
                return ActionResult(status="failed", reason="unknown_action")
        except ToolRefused as error:
            return ActionResult(status="failed", reason=error.reason)
        except ValidationError:
            return ActionResult(status="failed", reason="invalid_args")
        self._processed.add(action.idempotency_key)
        return ActionResult(status="ok", detail=detail)

    def _execute_register(self, args: _RegisterAction, ctx: ToolContext) -> dict[str, Any]:
        if not args.consent:
            raise ToolRefused("consent_required")
        if self._patients.by_cedula(args.cedula) is not None:
            raise ToolRefused("cedula_registered")
        if self._patients.by_email(args.email) is not None:
            raise ToolRefused("email_registered")
        patient_id = self._next_patient_id()
        record = PatientRecord(
            id=patient_id,
            full_name=args.full_name,
            cedula=args.cedula,
            birth_date=args.birth_date,
            sex="no_especificado",
            phone=args.phone,
            email=args.email,
            consent_lopdp_at=ctx.clock.now(),
        )
        self._patients.save(record)
        return {"patient_id": patient_id}

    def _execute_book(self, args: _BookAction, ctx: ToolContext) -> dict[str, Any]:
        patient_id = args.patient_id or self._require_patient(ctx)
        if self._patients.by_id(patient_id) is None:
            raise ToolRefused("patient_not_found")
        service = self._service(args.service)
        if service is None:
            raise ToolRefused("unknown_service")
        start = _aware(args.starts_at)
        practitioner = self._validate_slot(
            service, args.branch, start, args.practitioner, exclude_appointment=None
        )
        appointment = AppointmentRecord(
            id=str(uuid.uuid4()),
            patient_id=patient_id,
            practitioner_id=practitioner,
            service_code=service.code,
            branch=args.branch,
            starts_at=start,
            ends_at=start + timedelta(minutes=service.minutes),
            status="scheduled",
        )
        self._appointments.save(appointment)
        return {"appointment_id": appointment.id}

    def _execute_reschedule(self, args: _RescheduleAction, ctx: ToolContext) -> dict[str, Any]:
        appointment = self._owned_appointment(args.appointment_id, args.patient_id)
        service = self._service(args.service)
        if service is None:
            raise ToolRefused("unknown_service")
        start = _aware(args.new_starts_at)
        practitioner = self._validate_slot(
            service,
            args.branch,
            start,
            args.practitioner,
            exclude_appointment=appointment.id,
        )
        updated = appointment.model_copy(
            update={
                "starts_at": start,
                "ends_at": start + timedelta(minutes=service.minutes),
                "practitioner_id": practitioner,
            }
        )
        self._appointments.save(updated)
        return {"appointment_id": appointment.id, "starts_at": start.isoformat()}

    def _execute_cancel(self, args: _CancelAction, ctx: ToolContext) -> dict[str, Any]:
        appointment = self._owned_appointment(args.appointment_id, args.patient_id)
        self._appointments.set_status(appointment.id, "cancelled")
        return {"appointment_id": appointment.id, "status": "cancelled"}

    def _next_patient_id(self) -> str:
        highest = 0
        for item in self._patients.all():
            if item.id.startswith("P") and item.id[1:].isdigit():
                highest = max(highest, int(item.id[1:]))
        return f"P{highest + 1:04d}"


def _parse(model: type[BaseModel], action: ProposedAction) -> Any:
    return model.model_validate(action.args)


def _action_schema(action: ProposedAction) -> Any:

    return ProposedActionSchema(
        kind=action.kind.value,
        args=dict(action.args),
        human_text=action.human_text,
        risk=action.risk.value,
        idempotency_key=action.idempotency_key,
    )


__all__ = ["ToolServices"]
