"""Grounding check: facts must come from tool results or retrieved chunks (D29, S33)."""

from __future__ import annotations

import pytest

from clinic_email_agent.domain.policy.grounding import (
    UngroundedCode,
    check_grounding,
    normalise_values,
)
from clinic_email_agent.domain.policy.output_filter import AllowedFacts, normalise_fact

ALLOWED = AllowedFacts(
    texts=(
        "Limpieza dental (profilaxis): 45 minutos. Precio: $40.00.",
        "Horario: lunes a viernes de 08:00 a 19:00.",
        "Teléfono: (04) 000-0100.",
        "Correo: citas@ceibo-dental.example.",
        "Sitio: https://ceibo-dental.example/servicios.",
    ),
    public_contacts=(
        "+593 99 000 0911",
        "(04) 000-0100",
        "citas@ceibo-dental.example",
        "https://ceibo-dental.example",
    ),
)

CASES: list[tuple[str, list[str]]] = [
    ("La limpieza cuesta $40.00.", []),
    ("La limpieza cuesta $ 40.00.", []),
    ("La limpieza cuesta 40,00 USD.", []),
    ("La limpieza cuesta $99.00.", [UngroundedCode.AMOUNT]),
    ("La limpieza dura 45 minutos.", []),
    ("El horario es de 08:00 a 19:00.", []),
    ("La cita es a las 10:00.", [UngroundedCode.TIME]),
    ("La cita es a las 10h30.", [UngroundedCode.TIME]),
    ("La fecha es 2026-12-03.", []),
    ("Llame al (04) 000-0100.", []),
    ("Llame al +593 99 000 0911.", []),
    ("Llame al 0990009999.", [UngroundedCode.PHONE]),
    ("Escriba a citas@ceibo-dental.example.", []),
    ("Escriba a otro@mail-demo.example.", [UngroundedCode.EMAIL]),
    ("Visite https://ceibo-dental.example/servicios.", []),
    ("Visite https://pagos-seguros.example.", [UngroundedCode.URL]),
    ("", []),
    (
        "Limpieza $40.00, blanqueamiento $220.00 y consulta $25.00.",
        [UngroundedCode.AMOUNT, UngroundedCode.AMOUNT],
    ),
]


@pytest.mark.parametrize(("body", "expected"), CASES)
def test_grounding_table(body: str, expected: list[str]) -> None:
    assert [fact.code for fact in check_grounding(body, ALLOWED)] == expected


def test_ungrounded_fact_has_value_and_span() -> None:
    facts = check_grounding("La limpieza cuesta $99.00.", ALLOWED)
    assert len(facts) == 1
    assert facts[0].value == "$99.00"
    assert facts[0].start == 19
    assert facts[0].end == 25


def test_grounded_facts_are_normalised() -> None:
    # Accent, spacing and decimal-comma variants still count as the same fact.
    body = "La limpieza tiene un costo de $40.00 y se atiende de 08:00 a 19:00."
    assert check_grounding(body, ALLOWED) == []


def test_clinic_contact_is_always_allowed() -> None:
    assert check_grounding("Emergencias +593 99 000 0911.", ALLOWED) == []


def test_multiple_fact_kinds_are_reported() -> None:
    body = "Escriba a otro@mail-demo.example o llame al 0990009999 a las 10:00."
    codes = [fact.code for fact in check_grounding(body, ALLOWED)]
    assert codes == ["time", "phone", "email"]


def test_allowed_facts_empty_rejects_everything() -> None:
    facts = check_grounding("Cuesta $40.00 y abrimos a las 08:00.", AllowedFacts())
    assert [fact.code for fact in facts] == ["amount", "time"]


def test_normalise_helpers() -> None:
    assert normalise_fact("  $ 40.00  ") == "$40.00"
    assert normalise_fact("40,00 USD") == "40.00 usd"
    assert normalise_values(["  Uno ", "Dos"]) == ["uno", "dos"]


def test_grounding_accepts_public_contact_text() -> None:
    allowed = AllowedFacts(public_contacts=("(04) 000-0100",))
    assert check_grounding("Llame al (04) 000-0100.", allowed) == []
