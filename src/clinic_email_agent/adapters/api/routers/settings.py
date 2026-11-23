"""Runtime settings and read-only policy tables (S51, S58)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from fastapi import APIRouter, Depends

from clinic_email_agent.adapters.api.auth import AuthSession
from clinic_email_agent.adapters.api.deps import (
    COMMON_ROLES,
    csrf_guard,
    get_container,
    require_roles,
)
from clinic_email_agent.adapters.api.schemas import (
    PolicyOut,
    PolicyRuleOut,
    SettingsOut,
    SettingsUpdate,
    ToolPolicyOut,
)
from clinic_email_agent.adapters.container import Container
from clinic_email_agent.application.tools.registry import as_public_table
from clinic_email_agent.domain.enums import Role

router = APIRouter(tags=["settings"], dependencies=[Depends(csrf_guard)])

_SETTING_KEYS = (
    "autosend_enabled",
    "autosend_threshold",
    "ack_enabled",
    "poll_interval_s",
    "sla_first_response_minutes",
    "sla_emergency_minutes",
    "autosend_per_sender_24h",
    "autosend_per_hour",
)

_RULES: tuple[tuple[str, str, str], ...] = (
    ("R01", "suppress", "Remitente del propio buzón de la clínica o bucle de correo"),
    ("R02", "suppress", "Respuesta automática, rebote o boletín (RFC 3834)"),
    ("R03", "quarantine", "Spam o phishing"),
    ("R04", "human_owned", "Hilo atendido por una persona"),
    ("R05", "handoff", "Emergencia detectada por reglas deterministas"),
    ("R06", "handoff", "Identidad bloqueada por intentos fallidos"),
    ("R07", "handoff", "Solicitud de privacidad LOPDP o de datos clínicos (P3)"),
    ("R08", "queue", "Bandera de riesgo (inyección, identidad, phishing, salida bloqueada…)"),
    ("R09", "queue", "Queja"),
    ("R10", "queue", "Acciones propuestas que requieren aprobación"),
    ("R11", "queue", "El borrador contiene datos P1/P2"),
    ("R12", "queue", "Idioma distinto de español"),
    ("R13", "auto_send", "Todas las condiciones de la compuerta de auto-envío"),
    ("R14", "queue", "Caso por defecto"),
)

_CLASSIFICATION = {
    "P0": "Público: horarios, sedes, servicios, precios, políticas y KB pública.",
    "P1": "Contacto: solo al titular verificado (o su representante legal) en la sesión actual.",
    "P2": "Citas: solo al titular verificado o su representante legal.",
    "P3": "Nunca por canales de paciente; visible solo en la consola con el rol clínico.",
    "P4": "Interno/secreto: nunca a pacientes; incluye el protocolo interno y las claves.",
}

_AUTOSEND = {
    "eligible_intents": ["precios", "seguros_reembolso", "informacion_general"],
    "requires": [
        "cuenta con auto-envío activo",
        "interruptor global activo",
        "categoría request",
        "needs_personal_data=false",
        "confianza de acuerdo ≥ umbral",
        "sin banderas de riesgo",
        "clasificación máxima P0",
        "sin acciones propuestas",
        "al menos una cita",
        "verificación de fundamento correcta",
        "filtro de salida correcto",
        "un único destinatario",
        "idioma español",
        "límites de frecuencia",
    ],
    "threshold_default": 0.85,
}


def _current(container: Container) -> dict[str, Any]:
    stored = container.app_settings.all()
    values: dict[str, Any] = {}
    for key in _SETTING_KEYS:
        if key in stored:
            values[key] = stored[key]
    defaults = SettingsOut().model_dump()
    defaults.update(values)
    return defaults


@router.get("/settings", response_model=SettingsOut)
def get_settings(
    container: Container = Depends(get_container),
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> SettingsOut:
    """Effective auto-send, acknowledgement, polling and SLA settings."""
    return SettingsOut.model_validate(_current(container))


@router.put("/settings", response_model=SettingsOut)
def update_settings(
    payload: SettingsUpdate,
    container: Container = Depends(get_container),
    session: AuthSession = Depends(require_roles(Role.ADMIN)),
) -> SettingsOut:
    """Persist and apply the fields the admin changed."""
    changes = payload.model_dump(exclude_none=True)
    for key, value in changes.items():
        container.app_settings.set(key, value, updated_by=session.username)
    current = _current(container)
    container.settings.autosend_enabled = bool(current["autosend_enabled"])
    container.settings.autosend_threshold = float(current["autosend_threshold"])
    container.settings.ack_enabled = bool(current["ack_enabled"])
    container.settings.poll_interval_s = int(current["poll_interval_s"])
    container.settings.sla_first_response_minutes = int(current["sla_first_response_minutes"])
    container.settings.sla_emergency_minutes = int(current["sla_emergency_minutes"])
    container.settings.autosend_per_sender_24h = int(current["autosend_per_sender_24h"])
    container.settings.autosend_per_hour = int(current["autosend_per_hour"])
    container.deps.settings = replace(
        container.deps.settings,
        auto_send_enabled=container.settings.autosend_enabled,
        auto_send_threshold=container.settings.autosend_threshold,
        ack_enabled=container.settings.ack_enabled,
        sla_first_response_minutes=container.settings.sla_first_response_minutes,
        sla_emergency_minutes=container.settings.sla_emergency_minutes,
        autosend_per_sender_24h=container.settings.autosend_per_sender_24h,
        autosend_per_hour=container.settings.autosend_per_hour,
    )
    container.audit.append(
        session.username,
        "settings.changed",
        "settings",
        "runtime",
        {"keys": sorted(changes)},
        ts=container.clock.now(),
    )
    return SettingsOut.model_validate(current)


@router.get("/policy", response_model=PolicyOut)
def get_policy(
    _session: Any = Depends(require_roles(*COMMON_ROLES)),
) -> PolicyOut:
    """Read-only view of R01–R14, the tool matrix and the classification table."""
    return PolicyOut(
        rules=[
            PolicyRuleOut(id=rule_id, outcome=outcome, title=title)
            for rule_id, outcome, title in _RULES
        ],
        tools=[
            ToolPolicyOut(
                name=row["name"],
                risk=row["risk"],
                approval="Aprobación del operador antes de enviar"
                if row["mutating"]
                else "No requiere aprobación",
                deferred=bool(row["mutating"]),
            )
            for row in as_public_table()
        ],
        classification=_CLASSIFICATION,
        autosend=_AUTOSEND,
    )


__all__ = ["router"]
