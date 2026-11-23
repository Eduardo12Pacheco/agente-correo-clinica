"""Deterministic heuristic fallback for the fake chat model (S43, T12).

Without a YAML script the fake provider still has to drive a realistic pipeline:
it classifies with the rule classifier and, in the draft stage, plans the same
tool calls a competent agent would. It consumes the tool results as JSON and
renders the final Spanish text from them, so tests and CI never need a model.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Any

from clinic_email_agent.application.ports.llm import (
    ChatMessage,
    ChatResult,
    ModelHealth,
    ToolCall,
    ToolSpec,
    Usage,
)
from clinic_email_agent.application.prompts import es
from clinic_email_agent.application.tools.facts import load_clinic_facts
from clinic_email_agent.domain.clock import CLINIC_TZ, DEMO_NOW
from clinic_email_agent.domain.entities import ClinicCatalogue, extract_entities
from clinic_email_agent.domain.enums import Intent, Language, MailCategory  # noqa: F401
from clinic_email_agent.domain.intent_rules import RuleIntentClassifier, needs_personal_data
from clinic_email_agent.domain.language import detect_language
from clinic_email_agent.domain.models import Entities
from clinic_email_agent.domain.textfold import fold_text

_STAGE_RE = re.compile(r"\[\[STAGE:(classify|draft)\]\]", re.IGNORECASE)
_EMAIL_RE = re.compile(r"<<<EMAIL-[0-9a-fA-F]+>>>\n(.*?)\n<<<END-[0-9a-fA-F]+>>>", re.DOTALL)
_CONTEXT_RE = re.compile(r"\[\[CONTEXT\]\]\s*(\{.*?\})\s*(?:\n|$)", re.DOTALL)
_HOURS_RE = re.compile(r"horario|atienden|abren|cierran|hours|open")
_BRANCHES_RE = re.compile(r"direccion|donde (?:queda|estan)|sede|como llego|ubicacion|address")
_CONTACTS_RE = re.compile(r"telefono|correo|whatsapp|contact")
_POLICIES_RE = re.compile(r"cancel|pago|efectivo|tarjeta|menor|acompan|politica|payment")
_MAX_QUERY = 300


def _last_user_text(messages: Sequence[ChatMessage]) -> str:
    for message in reversed(messages):
        if message.role == "user":
            return message.content
    return ""


def _email_text(messages: Sequence[ChatMessage]) -> str:
    for message in reversed(messages):
        if message.role != "user":
            continue
        match = _EMAIL_RE.search(message.content)
        if match:
            return match.group(1).strip()
        return _CONTEXT_RE.sub("", message.content).strip()
    return ""


def _context(messages: Sequence[ChatMessage]) -> dict[str, Any]:
    for message in reversed(messages):
        match = _CONTEXT_RE.search(message.content)
        if match:
            try:
                payload = json.loads(match.group(1))
            except json.JSONDecodeError:
                return {}
            return payload if isinstance(payload, dict) else {}
    return {}


def _tool_results(messages: Sequence[ChatMessage]) -> tuple[list[dict[str, Any]], bool]:
    results: list[dict[str, Any]] = []
    blocked = False
    for message in messages:
        if message.role != "tool":
            continue
        try:
            payload = json.loads(message.content)
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict):
            continue
        if payload.get("status") == "blocked":
            blocked = True
            continue
        data = payload.get("data")
        results.append(data if isinstance(data, dict) else payload)
    return results, blocked


def _pick_date(entities: Entities, now: datetime) -> date:
    for candidate in entities.dates:
        if candidate >= now.date():
            return candidate
    return now.date()


def _service_code(entities: Entities) -> str | None:
    return entities.service_codes[0] if entities.service_codes else None


class HeuristicBrain:
    """Deterministic ``ChatModelPort`` used as the fake provider fallback."""

    def __init__(
        self,
        *,
        catalogue: ClinicCatalogue | None = None,
        facts: dict[str, Any] | None = None,
        now: datetime | None = None,
        classifier: RuleIntentClassifier | None = None,
    ) -> None:
        self._facts = facts if facts is not None else load_clinic_facts()
        self._catalogue = catalogue or ClinicCatalogue.from_facts(self._facts)
        self._now = now or DEMO_NOW
        self._classifier = classifier or RuleIntentClassifier()
        self.calls: list[dict[str, Any]] = []

    @property
    def model(self) -> str:
        return "fake-heuristic"

    @property
    def provider(self) -> str:
        return "fake"

    def health(self) -> ModelHealth:
        return ModelHealth(
            ok=True,
            detail="deterministic heuristic brain",
            model=self.model,
            provider=self.provider,
        )

    def invoke(
        self,
        messages: Sequence[ChatMessage],
        *,
        tools: Sequence[ToolSpec] = (),
        json_schema: dict[str, Any] | None = None,
    ) -> ChatResult:
        """Answer a classify or draft stage deterministically."""
        stage = self._stage(messages, json_schema)
        self.calls.append({"stage": stage, "tools": [tool.name for tool in tools]})
        if stage == "classify":
            return self._classify(_email_text(messages))
        return self._draft(messages)

    @staticmethod
    def _stage(messages: Sequence[ChatMessage], json_schema: dict[str, Any] | None) -> str:
        for message in messages:
            match = _STAGE_RE.search(message.content)
            if match:
                return match.group(1).lower()
        if json_schema and "intent" in json_schema.get("properties", {}):
            return "classify"
        return "draft"

    # ------------------------------------------------------------------ classify
    def _classify(self, text: str) -> ChatResult:
        result = self._classifier.classify(text)
        label = result.label or Intent.OTRO
        confidence = 0.9 if result.label is not None else 0.5
        payload = {
            "intent": label.value,
            "language": detect_language(text).value,
            "confidence": confidence,
            "needs_personal_data": needs_personal_data(text),
        }
        content = json.dumps(payload, ensure_ascii=False)
        return ChatResult(
            content=content,
            parsed=payload,
            usage=Usage(input_tokens=len(text) // 4, output_tokens=len(content) // 4),
            model=self.model,
        )

    # ------------------------------------------------------------------ draft
    def _draft(self, messages: Sequence[ChatMessage]) -> ChatResult:
        text = _email_text(messages)
        context = _context(messages)
        results, blocked = _tool_results(messages)
        has_tool_messages = any(message.role == "tool" for message in messages)
        intent = self._intent(text, context)
        identity = str(context.get("identity_status", "unverified"))
        entities = self._entities(text, context)
        if (
            intent in {Intent.AGENDAR, Intent.REPROGRAMAR, Intent.CANCELAR, Intent.FACTURA}
            and identity != "verified"
            and not (entities.wants_registration and entities.consent_lopdp)
        ):
            return ChatResult(
                content=es.IDENTITY_REQUEST,
                usage=Usage(
                    input_tokens=len(text) // 4, output_tokens=len(es.IDENTITY_REQUEST) // 4
                ),
                model=self.model,
            )
        if not results and not has_tool_messages:
            calls = self._plan_initial(intent, text, entities, identity)
            return self._tool_result(calls)
        if not results:
            body = es.render_reply(intent, tool_results=[], facts=self._facts)
            return ChatResult(
                content=body,
                usage=Usage(input_tokens=len(text) // 4, output_tokens=len(body) // 4),
                model=self.model,
            )

        action = next((result.get("action") for result in results if "action" in result), None)
        if action is None and intent in {Intent.AGENDAR, Intent.REPROGRAMAR, Intent.CANCELAR}:
            follow_up = self._plan_follow_up(intent, entities, identity, results, blocked)
            if follow_up:
                return self._tool_result(follow_up)
        body = es.render_reply(intent, tool_results=results, facts=self._facts)
        return ChatResult(
            content=body,
            usage=Usage(input_tokens=len(text) // 4, output_tokens=len(body) // 4),
            model=self.model,
        )

    def _intent(self, text: str, context: dict[str, Any]) -> Intent:
        raw = context.get("intent")
        if isinstance(raw, str) and raw in {item.value for item in Intent}:
            return Intent(raw)
        return self._classifier.classify(text).label or Intent.OTRO

    def _entities(self, text: str, context: dict[str, Any]) -> Entities:
        raw = context.get("entities")
        if isinstance(raw, dict):
            try:
                return Entities.model_validate(raw)
            except ValueError:
                pass
        return extract_entities(text, self._now, self._catalogue)

    def _plan_initial(
        self,
        intent: Intent,
        text: str,
        entities: Entities,
        identity: str,
    ) -> list[ToolCall]:
        del identity
        calls: list[tuple[str, dict[str, Any]]] = []
        if intent is Intent.PRECIOS:
            if entities.service_codes:
                calls = [("get_price", {"service": code}) for code in entities.service_codes]
            else:
                calls = [("list_services", {})]
        elif intent is Intent.INFORMACION_GENERAL:
            calls = self._info_calls(text)
        elif intent is Intent.SEGUROS_REEMBOLSO or intent is Intent.FACTURA:
            calls = [("search_knowledge", {"query": text[:_MAX_QUERY], "k": 4})]
        elif intent is Intent.AGENDAR:
            registration = self._registration_call(text, entities)
            calls = [registration] if registration is not None else self._agendar_calls(entities)
        elif intent in {Intent.REPROGRAMAR, Intent.CANCELAR}:
            calls = [("get_my_appointments", {})]
        elif intent is Intent.EMERGENCIA:
            calls = [("report_emergency", {"summary": text[:400] or "emergencia"})]
        elif intent is Intent.PRIVACIDAD_LOPDP:
            calls = [("request_human", {"summary": text[:400] or "solicitud de privacidad"})]
        elif intent is Intent.QUEJA:
            calls = [("request_human", {"summary": ("Queja: " + text)[:400]})]
        else:
            calls = [("search_knowledge", {"query": text[:_MAX_QUERY] or "información", "k": 4})]
        return [
            ToolCall(id=f"call-{index}", name=name, args=args)
            for index, (name, args) in enumerate(calls, start=1)
        ]

    def _registration_call(
        self, text: str, entities: Entities
    ) -> tuple[str, dict[str, Any]] | None:
        """Plan ``register_patient`` for a new patient with explicit LOPDP consent."""
        if not (entities.wants_registration and entities.consent_lopdp):
            return None
        if not entities.birth_dates:
            return None
        cedula = re.search(r"(?<!\d)(?:\d[\s\-.]*){9}\d(?!\d)", text)
        if cedula is None:
            return None
        name = re.search(r"mi nombre es ([^\n.]{3,80})", text, re.IGNORECASE)
        phone = re.search(r"(?:\+?593[\s-]?\d{2}[\s-]?\d{3}[\s-]?\d{4}|09\d{8})", text)
        email = re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text)
        if name is None or phone is None or email is None:
            return None
        return (
            "register_patient",
            {
                "full_name": name.group(1).strip(),
                "cedula": re.sub(r"[\s\-.]", "", cedula.group(0)),
                "birth_date": entities.birth_dates[0].isoformat(),
                "phone": phone.group(0).strip(),
                "email": email.group(0).strip().lower(),
                "consent": True,
            },
        )

    def _info_calls(self, text: str) -> list[tuple[str, dict[str, Any]]]:
        folded = fold_text(text)
        calls: list[tuple[str, dict[str, Any]]] = []
        if _HOURS_RE.search(folded):
            calls.append(("get_clinic_info", {"topic": "hours"}))
        elif _BRANCHES_RE.search(folded):
            calls.append(("get_clinic_info", {"topic": "branches"}))
        elif _CONTACTS_RE.search(folded):
            calls.append(("get_clinic_info", {"topic": "contacts"}))
        elif _POLICIES_RE.search(folded):
            calls.append(("get_clinic_info", {"topic": "policies"}))
        if not calls:
            calls.append(("search_knowledge", {"query": text[:_MAX_QUERY], "k": 4}))
        return calls

    def _agendar_calls(self, entities: Entities) -> list[tuple[str, dict[str, Any]]]:
        service = _service_code(entities)
        if service is None:
            return [("list_services", {})]
        start = _pick_date(entities, self._now)
        args: dict[str, Any] = {
            "service": service,
            "date_from": start.isoformat(),
            "date_to": (start + timedelta(days=14)).isoformat(),
        }
        if entities.branch:
            args["branch"] = entities.branch
        return [("find_available_slots", args)]

    def _plan_follow_up(
        self,
        intent: Intent,
        entities: Entities,
        identity: str,
        results: list[dict[str, Any]],
        blocked: bool,
    ) -> list[ToolCall]:
        if blocked or identity != "verified":
            return []
        service = _service_code(entities)
        slots = [slot for result in results for slot in result.get("slots", []) or []]
        appointments = [item for result in results for item in result.get("appointments", []) or []]
        if intent is Intent.AGENDAR and service is not None:
            if entities.dates and entities.times and slots:
                starts = self._matching_start(entities, slots)
                if starts is not None:
                    branch = entities.branch or self._fact_branch(service)
                    return [
                        ToolCall(
                            id="call-book",
                            name="book_appointment",
                            args={
                                "service": service,
                                "branch": branch,
                                "starts_at": starts,
                            },
                        )
                    ]
            return []
        if intent is Intent.CANCELAR and appointments:
            return [
                ToolCall(
                    id="call-cancel",
                    name="cancel_appointment",
                    args={
                        "appointment_id": str(appointments[0]["appointment_id"]),
                        "reason": "Solicitud del paciente",
                    },
                )
            ]
        if intent is Intent.REPROGRAMAR and appointments:
            new_start = self._new_start(entities, current_start=appointments[0].get("starts_at"))
            return [
                ToolCall(
                    id="call-reschedule",
                    name="reschedule_appointment",
                    args={
                        "appointment_id": str(appointments[0]["appointment_id"]),
                        "new_starts_at": new_start,
                    },
                )
            ]
        return []

    def _matching_start(self, entities: Entities, slots: Sequence[dict[str, Any]]) -> str | None:
        wanted_date = entities.dates[0] if entities.dates else None
        wanted_time = entities.times[0] if entities.times else None
        if wanted_date is None or wanted_time is None:
            return None
        for slot in slots:
            raw = slot.get("starts_at")
            if not isinstance(raw, str):
                continue
            try:
                parsed = datetime.fromisoformat(raw)
            except ValueError:
                continue
            if parsed.date() == wanted_date and parsed.timetz().replace(tzinfo=None) == wanted_time:
                return raw
        return None

    def _new_start(self, entities: Entities, *, current_start: object = None) -> str:
        if entities.dates and entities.times:
            combination = datetime.combine(entities.dates[0], entities.times[0], tzinfo=CLINIC_TZ)
            return combination.isoformat()
        if isinstance(current_start, str):
            try:
                parsed = datetime.fromisoformat(current_start)
                moved = parsed + timedelta(days=7)
                return moved.isoformat()
            except ValueError:
                pass
        default = (self._now + timedelta(days=3)).replace(
            hour=10, minute=0, second=0, microsecond=0
        )
        return default.isoformat()

    def _fact_branch(self, service_code: str) -> str:
        for service in self._facts.get("services", []):
            if str(service["code"]) != service_code:
                continue
            practitioner_ids = {str(item) for item in service.get("practitioners", [])}
            for practitioner in self._facts.get("practitioners", []):
                if str(practitioner["id"]) in practitioner_ids:
                    branches = practitioner.get("branches", [])
                    if branches:
                        return str(branches[0])
        return "URD"

    @staticmethod
    def _tool_result(calls: list[ToolCall]) -> ChatResult:
        return ChatResult(
            content="",
            tool_calls=calls,
            usage=Usage(),
            model="fake-heuristic",
        )


__all__ = ["HeuristicBrain"]
