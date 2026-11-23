"""Entity extraction over the clinic catalogue (S25, T5)."""

from __future__ import annotations

import json
from datetime import date, time
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.domain.cedula import build_cedula, mask_cedula
from clinic_email_agent.domain.clock import DEMO_NOW
from clinic_email_agent.domain.entities import ClinicCatalogue, extract_entities

_FACTS = json.loads(
    (
        Path(__file__).parents[3]
        / "src"
        / "clinic_email_agent"
        / "sample_data"
        / "clinic_facts.json"
    ).read_text(encoding="utf-8")
)


def _catalogue(facts: dict[str, Any] | None = None) -> ClinicCatalogue:
    return ClinicCatalogue.from_facts(facts or _FACTS)


def _entities(text: str, catalogue: ClinicCatalogue | None = None):
    return extract_entities(text, DEMO_NOW, catalogue or _catalogue())


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Quiero una limpieza dental", ["LIM"]),
        ("Necesito una profilaxis", ["LIM"]),
        ("Me duele, necesito endodoncia", ["END"]),
        ("Endodoncia molar por favor", ["ENM"]),
        ("Me recomendaron un tratamiento de conducto", ["END"]),
        ("Quiero blanqueamiento", ["BLA"]),
        ("Quiero blanquear mis dientes", ["BLA"]),
        ("Necesito una extracción", ["EXT"]),
        ("Quiero sacar la muela", ["EXT"]),
        ("Quisiera una consulta", ["CON"]),
        ("Necesito una valoración", ["CON"]),
        ("Quiero una revisión", ["CON"]),
        ("Me interesa la ortodoncia", ["ORV"]),
        ("Quiero control de ortodoncia", ["ORC"]),
        ("Precio de brackets", ["ORV"]),
        ("Turno de odontopediatría para mi niño", ["PED"]),
        ("Odontopediatría para mi hija", ["PED"]),
        ("Necesito periodoncia", ["PER"]),
        ("Me duelen las encías", ["PER"]),
        ("Quiero un implante", ["IMV"]),
        ("Necesito una resina", ["RES"]),
        ("Quiero un empaste", ["RES"]),
        ("Se me cayó una calza", ["RES"]),
    ],
)
def test_service_synonyms(text: str, expected: list[str]) -> None:
    assert _entities(text).service_codes == expected


def test_multiple_services_keep_catalogue_order() -> None:
    entities = _entities("Quiero limpieza y blanqueamiento")
    assert entities.service_codes == ["LIM", "BLA"]


def test_catalogue_filter_drops_unknown_services() -> None:
    facts = json.loads(json.dumps(_FACTS))
    facts["services"] = [item for item in facts["services"] if item["code"] != "BLA"]
    assert _entities("Quiero blanqueamiento y limpieza", _catalogue(facts)).service_codes == ["LIM"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Prefiero la sede Urdesa", "URD"),
        ("¿Queda en Samborondón?", "SAM"),
        ("En urdesa por favor", "URD"),
        ("La sede de samborondon", "SAM"),
    ],
)
def test_branch_detection(text: str, expected: str) -> None:
    assert _entities(text).branch == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Con la Dra. Mendoza", "D01"),
        ("Prefiero al Dr. Salazar", "D02"),
        ("La Dra. Rivas me atendió", "D03"),
        ("Dr. Cevallos por favor", "D04"),
        ("Dra. Paredes", "D05"),
    ],
)
def test_practitioner_by_surname(text: str, expected: str) -> None:
    assert _entities(text).practitioner == expected


def test_cedulas_are_validated_and_masked() -> None:
    cedula = build_cedula(28, 1, 123456)
    spaced = f"{cedula[:2]} {cedula[2:5]} {cedula[5:]}"
    entities = _entities(f"Mi cédula es {spaced}")
    assert entities.cedulas == [mask_cedula(cedula)]


def test_invalid_cedulas_are_ignored() -> None:
    assert _entities("Mi cédula es 1234567890").cedulas == []
    assert _entities("Mi cédula es 28123456789").cedulas == []


def test_dates_times_and_birth_dates_are_separated() -> None:
    entities = _entities("Nací el 15/03/1990 y quiero una cita el 5 de diciembre a las 10:30")
    assert entities.birth_dates == [date(1990, 3, 15)]
    assert entities.dates == [date(2026, 12, 5)]
    assert entities.times == [time(10, 30)]


def test_consent_and_registration_flags() -> None:
    entities = _entities(
        "Acepto el tratamiento de mis datos personales. Soy paciente nueva, quiero registrarme."
    )
    assert entities.consent_lopdp is True
    assert entities.wants_registration is True


def test_no_consent_by_default() -> None:
    entities = _entities("Quiero una cita para limpieza")
    assert entities.consent_lopdp is False
    assert entities.wants_registration is False


def test_accent_folding_for_consent() -> None:
    assert _entities("Autorizo el uso de mis datos personales").consent_lopdp is True


@given(st.text(max_size=300))
def test_extract_entities_never_raises(text: str) -> None:
    extract_entities(text, DEMO_NOW, _catalogue())
