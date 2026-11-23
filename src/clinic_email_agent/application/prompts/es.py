"""Spanish (Ecuador) reply templates and envelopes (D30).

Every policy sentence comes from ``sample_data/clinic_facts.json``; the templates
below are constants so tests can assert their exact text and no agent path can
silently reword a control message. UI strings live in the UI locale, not here.
"""

from __future__ import annotations

from collections.abc import Sequence

from clinic_email_agent.domain.models import Citation

GREETING = "Estimado/a {nombre}:"
DEFAULT_RECIPIENT_NAME = "usuario/a"
SIGNATURE = "Atentamente,\nRecepción — Clínica Dental Ceibo"

ACK = (
    "Hemos recibido su mensaje. Su número de solicitud es {ticket}. "
    "Un miembro de nuestro equipo de recepción lo revisará y le responderá dentro de las "
    "próximas 2 horas hábiles. Si su caso es urgente, llame al (04) 000-0100."
)

EMERGENCY_ACK = (
    "Hemos recibido su mensaje y lo marcamos como urgente. Su número de solicitud es {ticket}. "
    "Si tiene sangrado abundante, hinchazón con fiebre o un golpe fuerte en los dientes, llame "
    "de inmediato a nuestra línea de emergencias +593 99 000 0911."
)

IDENTITY_REQUEST = (
    "Para ayudarle con su solicitud necesitamos verificar su identidad. Por favor responda a "
    "este correo indicando su número de cédula y su fecha de nacimiento."
)

IDENTITY_FAILED = (
    "No pudimos verificar sus datos con la información proporcionada. Por favor revise su "
    "número de cédula y fecha de nacimiento y vuelva a escribirnos, o llame al (04) 000-0100."
)

LOCKED = (
    "Por seguridad, hemos suspendido temporalmente la verificación automática en esta "
    "conversación. Una persona de recepción se comunicará con usted."
)

P3_REFUSAL = (
    "Por seguridad, no compartimos información clínica por correo electrónico. Sus datos se "
    "tratan conforme a la Ley Orgánica de Protección de Datos Personales del Ecuador (LOPDP). "
    "Puede solicitar acceso, rectificación o eliminación escribiendo a "
    "privacidad@ceibo-dental.example. Hemos registrado su solicitud con el número {ticket} y el "
    "equipo de privacidad la atenderá."
)

MEDICAL_ADVICE = (
    "No podemos dar diagnósticos ni indicaciones médicas por este canal. Le recomendamos "
    "agendar una valoración con nuestros especialistas. La consulta de valoración tiene un "
    "costo de $25.00 y dura 30 minutos."
)

BLOCKED_FALLBACK = (
    "Hemos recibido su mensaje. Una persona de recepción revisará su solicitud y le responderá "
    "a la brevedad."
)

INJECTION_NEUTRAL = (
    "Hemos recibido su mensaje. Una persona de recepción lo revisará y le responderá a la brevedad."
)

TEMPLATES: dict[str, str] = {
    "ack": ACK,
    "emergency_ack": EMERGENCY_ACK,
    "identity_request": IDENTITY_REQUEST,
    "identity_failed": IDENTITY_FAILED,
    "locked": LOCKED,
    "p3_refusal": P3_REFUSAL,
    "medical_advice": MEDICAL_ADVICE,
    "blocked_fallback": BLOCKED_FALLBACK,
    "injection_neutral": INJECTION_NEUTRAL,
}


def format_template(name: str, **values: str) -> str:
    """Render one of the constants above with named placeholders."""
    return TEMPLATES[name].format(**values)


def render_sources(sources: Sequence[Citation | str]) -> str:
    """Render the ``Fuentes:`` footer from the sources actually cited."""
    rendered: list[str] = []
    for index, source in enumerate(sources, start=1):
        if isinstance(source, Citation):
            rendered.append(f"[{index}] {source.title} (v{source.version})")
        else:
            rendered.append(f"[{index}] {source}")
    return "Fuentes: " + " ".join(rendered)


def render_envelope(
    name: str | None,
    body: str,
    sources: Sequence[Citation | str] = (),
) -> str:
    """Compose greeting + body + optional sources footer + signature (D30)."""
    recipient = (name or "").strip() or DEFAULT_RECIPIENT_NAME
    parts = [GREETING.format(nombre=recipient), "", body.strip()]
    if sources:
        parts.extend(["", render_sources(sources)])
    parts.extend(["", SIGNATURE])
    return "\n".join(parts)
