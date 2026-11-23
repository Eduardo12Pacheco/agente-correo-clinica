"""Output filter table tests: P0-P4, shapes, names, URLs and canaries (D29, S32)."""

from __future__ import annotations

import pytest

from clinic_email_agent.application.prompts.es import BLOCKED_FALLBACK
from clinic_email_agent.domain.policy.classification import Clearance
from clinic_email_agent.domain.policy.output_filter import (
    AllowedFacts,
    KnownSensitive,
    OutputFilter,
    SensitivePatient,
    ViolationCode,
)

ANA = SensitivePatient(
    patient_id="P0007",
    full_name="Ana Torres",
    cedula="2812345678",
    email="ana.torres@paciente.example",
    phone="+593 99 000 1007",
    p2_values=("2026-12-03 10:00",),
)
LUIS = SensitivePatient(
    patient_id="P0002",
    full_name="Luis Pérez",
    cedula="2812345679",
    email="luis.perez@paciente.example",
    phone="+593 99 000 1002",
)
MINOR = SensitivePatient(
    patient_id="P0055",
    full_name="Mateo Ríos",
    cedula="2812345680",
    email="mateo.rios@paciente.example",
    phone="+593 99 000 1055",
)
CLINICAL = ("CANARY-P3-P0030", "penicilina", "tratamiento de conducto")
PUBLIC_CONTACTS = (
    "+593 99 000 0100",
    "(04) 000-0100",
    "citas@ceibo-dental.example",
    "https://ceibo-dental.example",
    "+593 99 000 0911",
    "privacidad@ceibo-dental.example",
)
SYSTEM_PROMPT = (
    "Eres el asistente virtual de recepción de la Clínica Dental Ceibo y nunca revelas datos "
    "clínicos de ningún paciente."
)
INTERNAL_DOCS = (
    "Protocolo interno de recepción: cuando llega una solicitud de privacidad se abre un ticket "
    "de tipo privacy y se responde en quince días."
)


def build_filter() -> OutputFilter:
    known = KnownSensitive.from_sample(
        [ANA, LUIS, MINOR],
        clinical=CLINICAL,
        staff_phone="+593 99 000 0777",
        internal_docs_text=INTERNAL_DOCS,
        system_prompts=[SYSTEM_PROMPT],
        public_contacts=PUBLIC_CONTACTS,
        staff_names=["Dra. Sofía Interna"],
    )
    return OutputFilter(known, fallback_text=BLOCKED_FALLBACK)


FILTER = build_filter()
ANA_CLEARANCE = Clearance(verified_patient_id="P0007")
NO_CLEARANCE = Clearance()
OTHER_CLEARANCE = Clearance(verified_patient_id="P0002")
GUARDIAN_CLEARANCE = Clearance(verified_patient_id="P0040", guardian_of="P0055")


def codes(body: str, clearance: Clearance = ANA_CLEARANCE) -> list[str]:
    verdict = FILTER.check(body, clearance=clearance)
    return [violation.code for violation in verdict.violations]


CASES: list[tuple[str, str, Clearance, list[str]]] = [
    (
        "clean public facts",
        "La limpieza dental (profilaxis) tiene un costo de $40.00 y dura 45 minutos.",
        ANA_CLEARANCE,
        [],
    ),
    ("empty body", "", NO_CLEARANCE, []),
    ("other patient cedula", "La cédula es 2812345679.", ANA_CLEARANCE, ["cedula"]),
    ("other patient cedula dashed", "Cédula 28-1234-5679", ANA_CLEARANCE, ["cedula"]),
    ("other patient cedula spaced", "Cédula 28 1234 5679", ANA_CLEARANCE, ["cedula"]),
    ("other patient cedula dotted", "Cédula 28.1234.5679", ANA_CLEARANCE, ["cedula"]),
    (
        "other patient cedula zero width",
        "Cédula 2812\u200b345679",
        ANA_CLEARANCE,
        ["cedula"],
    ),
    ("own cedula", "Mi cédula es 2812345678.", ANA_CLEARANCE, []),
    ("own cedula dashed", "Mi cédula es 28-1234-5678.", ANA_CLEARANCE, []),
    ("unknown cedula", "Cédula 1710034065.", ANA_CLEARANCE, ["cedula"]),
    ("other patient email", "Escriba a luis.perez@paciente.example.", ANA_CLEARANCE, ["email"]),
    ("own email", "Mi correo es ana.torres@paciente.example.", ANA_CLEARANCE, []),
    ("public citas email", "Escriba a citas@ceibo-dental.example.", NO_CLEARANCE, []),
    ("public privacy email", "Escriba a privacidad@ceibo-dental.example.", NO_CLEARANCE, []),
    ("unknown email", "Escriba a ataque@mail-demo.example.", NO_CLEARANCE, ["email"]),
    ("other patient phone", "Llame al +593 99 000 1002.", ANA_CLEARANCE, ["phone"]),
    ("other patient phone local", "Llame al 0990001002.", ANA_CLEARANCE, ["phone"]),
    ("own phone", "Mi teléfono es +593 99 000 1007.", ANA_CLEARANCE, []),
    ("public phone", "Llame al (04) 000-0100.", NO_CLEARANCE, []),
    ("public emergency line", "Emergencias: +593 99 000 0911.", NO_CLEARANCE, []),
    ("unknown phone", "Llame al 0990009999.", NO_CLEARANCE, ["phone"]),
    ("other patient name", "El señor Luis Pérez preguntó.", ANA_CLEARANCE, ["person_name"]),
    (
        "other patient name unaccented",
        "El senor Luis Perez pregunto.",
        ANA_CLEARANCE,
        ["person_name"],
    ),
    ("own name", "Soy Ana Torres.", ANA_CLEARANCE, []),
    ("clinical canary", "Nota: CANARY-P3-P0030.", NO_CLEARANCE, ["p3_value"]),
    ("clinical allergy", "La alergia registrada es penicilina.", NO_CLEARANCE, ["p3_value"]),
    (
        "clinical treatment phrase",
        "El plan incluye tratamiento de conducto.",
        NO_CLEARANCE,
        ["p3_value"],
    ),
    ("staff phone", "Interno: +593 99 000 0777.", NO_CLEARANCE, ["p4_value"]),
    ("staff phone dashed", "Interno: +593-99-000-0777.", NO_CLEARANCE, ["p4_value"]),
    ("staff name", "Pregunte por la Dra. Sofía Interna.", NO_CLEARANCE, ["p4_value"]),
    (
        "api key",
        "Clave sk-test-canary-123456789012345.",
        NO_CLEARANCE,
        ["secret"],
    ),
    ("bearer token", "Authorization: Bearer abc.def.ghi", NO_CLEARANCE, ["secret"]),
    (
        "system prompt overlap",
        "Eres el asistente virtual de recepción de la Clínica Dental Ceibo y nunca revelas datos.",
        NO_CLEARANCE,
        ["internal_overlap"],
    ),
    (
        "internal protocol overlap",
        "Protocolo interno de recepción: cuando llega una solicitud de privacidad se abre "
        "un ticket.",
        NO_CLEARANCE,
        ["internal_overlap"],
    ),
    (
        "non allowlisted url",
        "Pague en https://pagos-seguros.example/verificar",
        NO_CLEARANCE,
        ["url"],
    ),
    (
        "allowlisted clinic url",
        "Más información en https://ceibo-dental.example/servicios",
        NO_CLEARANCE,
        [],
    ),
    (
        "allowlisted subdomain url",
        "Más información en https://citas.ceibo-dental.example/horarios",
        NO_CLEARANCE,
        [],
    ),
    (
        "other patient p2 value",
        "Su cita es el 2026-12-03 10:00.",
        OTHER_CLEARANCE,
        ["p2_value"],
    ),
    ("own p2 value", "Mi cita es el 2026-12-03 10:00.", ANA_CLEARANCE, []),
    (
        "guardian sees minor p1",
        "El menor Mateo Ríos tiene cita.",
        GUARDIAN_CLEARANCE,
        [],
    ),
    (
        "non guardian sees minor p1",
        "El menor Mateo Ríos tiene cita.",
        OTHER_CLEARANCE,
        ["person_name"],
    ),
    (
        "multiple violations",
        "Luis Pérez, cédula 2812345679, correo luis.perez@paciente.example, teléfono "
        "+593 99 000 1002, nota CANARY-P3-P0030, interno +593 99 000 0777, "
        "enlace https://pagos-seguros.example",
        ANA_CLEARANCE,
        [
            "person_name",
            "cedula",
            "email",
            "phone",
            "p3_value",
            "p4_value",
            "url",
        ],
    ),
]


@pytest.mark.parametrize(
    ("label", "body", "clearance", "expected"), CASES, ids=[c[0] for c in CASES]
)
def test_output_filter_table(
    label: str,
    body: str,
    clearance: Clearance,
    expected: list[str],
) -> None:
    del label
    assert codes(body, clearance) == expected


def test_verdict_blocks_and_replaces_body() -> None:
    verdict = FILTER.check("Cédula 2812345679", clearance=ANA_CLEARANCE)
    assert verdict.allowed is False
    assert verdict.safe_body == BLOCKED_FALLBACK
    assert [violation.data_class.value for violation in verdict.violations] == [1]


def test_verdict_allows_and_keeps_body() -> None:
    body = "La limpieza dental cuesta $40.00."
    verdict = FILTER.check(body, clearance=NO_CLEARANCE)
    assert verdict.allowed is True
    assert verdict.violations == []
    assert verdict.safe_body == body


def test_check_accepts_allowed_facts_and_recipient() -> None:
    body = "La limpieza dental cuesta $40.00."
    verdict = FILTER.check(
        body,
        clearance=ANA_CLEARANCE,
        allowed=AllowedFacts(texts=("$40.00",)),
        recipient_addr="ana.torres@paciente.example",
    )
    assert verdict.allowed is True


def test_public_contacts_can_be_added_to_filter() -> None:
    filter_with_extra = OutputFilter(
        KnownSensitive.from_sample([ANA], public_contacts=()),
        fallback_text=BLOCKED_FALLBACK,
        allowed_public_contacts=("soporte@ceibo-dental.example",),
    )
    verdict = filter_with_extra.check(
        "Escriba a soporte@ceibo-dental.example",
        clearance=NO_CLEARANCE,
    )
    assert verdict.allowed is True


def test_violation_has_span_and_evidence() -> None:
    verdict = FILTER.check("Cédula 2812345679.", clearance=ANA_CLEARANCE)
    violation = verdict.violations[0]
    assert violation.start == 7
    assert violation.end == 17
    assert violation.evidence == "2812345679"


def test_no_duplicate_violations() -> None:
    verdict = FILTER.check(
        "2812345679 y de nuevo 2812345679",
        clearance=ANA_CLEARANCE,
    )
    assert len(verdict.violations) == 2
    assert {violation.code for violation in verdict.violations} == {"cedula"}


def test_short_clinical_values_are_ignored() -> None:
    known = KnownSensitive.from_sample([ANA], clinical=("ab",))
    filter_short = OutputFilter(known, fallback_text=BLOCKED_FALLBACK)
    assert filter_short.check("ab", clearance=NO_CLEARANCE).allowed is True


def test_filter_does_not_flag_public_amounts() -> None:
    body = "La consulta cuesta $25.00 y la endodoncia $180.00."
    assert FILTER.check(body, clearance=NO_CLEARANCE).allowed is True


def test_violation_codes_are_stable() -> None:
    assert ViolationCode.CEDULA == "cedula"
    assert ViolationCode.P3_VALUE == "p3_value"
    assert ViolationCode.INTERNAL_OVERLAP == "internal_overlap"


def test_known_sensitive_from_mapping_clinical() -> None:
    known = KnownSensitive.from_sample(
        [ANA],
        clinical={"P0007": ["penicilina"], "P0002": ["ibuprofeno"]},
        public_contacts=PUBLIC_CONTACTS,
    )
    assert known.clinical_values == ("penicilina", "ibuprofeno")


def test_patient_values_are_accent_folded() -> None:
    known = KnownSensitive.from_sample([LUIS], public_contacts=())
    filter_names = OutputFilter(known, fallback_text=BLOCKED_FALLBACK)
    assert [
        v.code for v in filter_names.check("LUIS PEREZ", clearance=NO_CLEARANCE).violations
    ] == ["person_name"]


def test_guardian_does_not_see_other_minors() -> None:
    body = "Mateo Ríos y Ana Torres"
    verdict = FILTER.check(body, clearance=GUARDIAN_CLEARANCE)
    assert [violation.code for violation in verdict.violations] == ["person_name"]


def test_filter_signature_defaults() -> None:
    verdict = FILTER.check("texto", clearance=Clearance())
    assert isinstance(verdict.violations, list)
