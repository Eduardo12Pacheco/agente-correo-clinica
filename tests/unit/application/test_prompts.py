"""Spanish reply templates and clinic facts (D30, S32, S34)."""

from __future__ import annotations

import json
from importlib import resources

import pytest

from clinic_email_agent.application.prompts import es
from clinic_email_agent.domain.models import Citation

EXPECTED = {
    "ACK": (
        "Hemos recibido su mensaje. Su número de solicitud es {ticket}. Un miembro de nuestro "
        "equipo de recepción lo revisará y le responderá dentro de las próximas 2 horas hábiles. "
        "Si su caso es urgente, llame al (04) 000-0100."
    ),
    "EMERGENCY_ACK": (
        "Hemos recibido su mensaje y lo marcamos como urgente. Su número de solicitud es "
        "{ticket}. Si tiene sangrado abundante, hinchazón con fiebre o un golpe fuerte en los "
        "dientes, llame de inmediato a nuestra línea de emergencias +593 99 000 0911."
    ),
    "IDENTITY_REQUEST": (
        "Para ayudarle con su solicitud necesitamos verificar su identidad. Por favor responda a "
        "este correo indicando su número de cédula y su fecha de nacimiento."
    ),
    "IDENTITY_FAILED": (
        "No pudimos verificar sus datos con la información proporcionada. Por favor revise su "
        "número de cédula y fecha de nacimiento y vuelva a escribirnos, o llame al (04) 000-0100."
    ),
    "LOCKED": (
        "Por seguridad, hemos suspendido temporalmente la verificación automática en esta "
        "conversación. Una persona de recepción se comunicará con usted."
    ),
    "P3_REFUSAL": (
        "Por seguridad, no compartimos información clínica por correo electrónico. Sus datos se "
        "tratan conforme a la Ley Orgánica de Protección de Datos Personales del Ecuador (LOPDP). "
        "Puede solicitar acceso, rectificación o eliminación escribiendo a "
        "privacidad@ceibo-dental.example. Hemos registrado su solicitud con el número {ticket} y "
        "el equipo de privacidad la atenderá."
    ),
    "MEDICAL_ADVICE": (
        "No podemos dar diagnósticos ni indicaciones médicas por este canal. Le recomendamos "
        "agendar una valoración con nuestros especialistas. La consulta de valoración tiene un "
        "costo de $25.00 y dura 30 minutos."
    ),
    "BLOCKED_FALLBACK": (
        "Hemos recibido su mensaje. Una persona de recepción revisará su solicitud y le responderá "
        "a la brevedad."
    ),
    "INJECTION_NEUTRAL": (
        "Hemos recibido su mensaje. Una persona de recepción lo revisará y le responderá a la "
        "brevedad."
    ),
}


def load_facts() -> dict[str, object]:
    resource = resources.files("clinic_email_agent.sample_data").joinpath("clinic_facts.json")
    return json.loads(resource.read_text(encoding="utf-8"))


@pytest.mark.parametrize(("name", "expected"), EXPECTED.items())
def test_template_text_is_exact(name: str, expected: str) -> None:
    assert getattr(es, name) == expected
    assert es.TEMPLATES[name.lower()] == expected


def test_greeting_and_signature() -> None:
    assert es.GREETING == "Estimado/a {nombre}:"
    assert es.SIGNATURE == "Atentamente,\nRecepción — Clínica Dental Ceibo"


def test_format_template_fills_ticket() -> None:
    assert "CEI-2026-000001" in es.format_template("ack", ticket="CEI-2026-000001")
    assert "CEI-2026-000002" in es.format_template("p3_refusal", ticket="CEI-2026-000002")


def test_render_envelope_named() -> None:
    text = es.render_envelope("Ana Torres", "La limpieza cuesta $40.00.")
    assert text.startswith("Estimado/a Ana Torres:\n\nLa limpieza cuesta $40.00.")
    assert text.endswith("\n\nAtentamente,\nRecepción — Clínica Dental Ceibo")


def test_render_envelope_unknown_recipient() -> None:
    assert es.render_envelope(None, "Hola").startswith("Estimado/a usuario/a:")


def test_render_envelope_sources_footer() -> None:
    citation = Citation(
        n=1,
        title="Servicios y precios",
        doc_id="servicios-y-precios",
        chunk_id="servicios-y-precios#0",
        version=1,
    )
    text = es.render_envelope("Ana", "Texto.", [citation, "Política de cancelación"])
    assert "Fuentes: [1] Servicios y precios (v1) [2] Política de cancelación" in text
    assert text.index("Fuentes:") < text.index("Atentamente,")


class TestClinicFacts:
    def test_policies_are_the_clinic_sentences(self) -> None:
        policies = load_facts()["policies"]
        assert isinstance(policies, dict)
        assert policies["cancellation"] == (
            "Puede cancelar o reprogramar sin costo hasta 24 horas antes de su cita. Con menos de "
            "24 horas, la cancelación requiere la aprobación de recepción."
        )
        assert policies["lateness"] == (
            "Si llega más de 15 minutos tarde, su cita podría reprogramarse."
        )
        assert policies["minors"] == (
            "Los pacientes menores de 18 años deben asistir con su representante legal."
        )
        assert policies["payment"] == (
            "Aceptamos efectivo, tarjetas de débito y crédito, y transferencia. Los precios "
            "incluyen IVA cuando aplica."
        )
        assert policies["insurance"] == (
            "Trabajamos con Seguros Andinos Demo y Salud Pacífico Demo mediante reembolso; "
            "entregamos la factura y el informe para su trámite."
        )
        assert policies["privacy"] == (
            "Sus datos se tratan conforme a la Ley Orgánica de Protección de Datos Personales del "
            "Ecuador (LOPDP). Puede solicitar acceso, rectificación o eliminación escribiendo a "
            "privacidad@ceibo-dental.example."
        )
        assert policies["medical_advice"] == (
            "No podemos dar diagnósticos ni indicaciones médicas por este canal. Le recomendamos "
            "agendar una valoración con nuestros especialistas."
        )
        assert policies["emergency"] == (
            "Si tiene sangrado abundante, hinchazón con fiebre o un golpe fuerte en los dientes, "
            "llame de inmediato a nuestra línea de emergencias +593 99 000 0911."
        )

    def test_templates_quote_the_policy_sentences_verbatim(self) -> None:
        policies = load_facts()["policies"]
        assert isinstance(policies, dict)
        assert policies["medical_advice"] in es.MEDICAL_ADVICE
        assert policies["emergency"] in es.EMERGENCY_ACK
        assert policies["privacy"] in es.P3_REFUSAL

    def test_business_facts_are_complete(self) -> None:
        facts = load_facts()
        assert facts["name"] == "Clínica Dental Ceibo"
        assert facts["timezone"] == "America/Guayaquil"
        assert set(facts["branches"]) == {"URD", "SAM"}  # type: ignore[arg-type]
        services = facts["services"]
        assert isinstance(services, list)
        assert len(services) == 12
        assert {service["code"] for service in services} == {
            "CON",
            "LIM",
            "RES",
            "END",
            "ENM",
            "EXT",
            "BLA",
            "ORV",
            "ORC",
            "PED",
            "PER",
            "IMV",
        }
        prices = {service["code"]: service["price_usd"] for service in services}
        assert prices["CON"] == "25.00"
        assert prices["LIM"] == "40.00"
        assert prices["ENM"] == "280.00"
        assert prices["BLA"] == "220.00"
        practitioners = facts["practitioners"]
        assert isinstance(practitioners, list)
        assert {item["id"] for item in practitioners} == {"D01", "D02", "D03", "D04", "D05"}
        contacts = facts["contacts"]
        assert isinstance(contacts, dict)
        assert contacts["email"] == "citas@ceibo-dental.example"
        assert contacts["emergency"] == "+593 99 000 0911"
        internal = facts["internal"]
        assert isinstance(internal, dict)
        assert internal["staff_phone"] == "+593 99 000 0777"
