"""Ticket numbers, parsing and subject tags (D21, S16)."""

import pytest

from clinic_email_agent.domain.tickets import (
    TICKET_RE,
    add_ticket_tag,
    format_ticket,
    parse_ticket,
    strip_ticket_tags,
)


def test_ticket_regex_exposes_year_and_sequence() -> None:
    match = TICKET_RE.search("Solicitud CEI-2026-000123")

    assert match is not None
    assert match.group(1) == "2026"
    assert match.group(2) == "000123"


def test_format_ticket_zero_pads_year_and_sequence() -> None:
    assert format_ticket(2026, 1) == "CEI-2026-000001"
    assert format_ticket(2027, 999999) == "CEI-2027-999999"


@pytest.mark.parametrize(("year", "number"), [(0, 1), (10000, 1), (2026, 0), (2026, 1_000_000)])
def test_format_ticket_rejects_out_of_range_values(year: int, number: int) -> None:
    with pytest.raises(ValueError, match="invalid ticket"):
        format_ticket(year, number)


def test_parse_ticket_finds_the_first_number() -> None:
    assert parse_ticket("Re: Precio [CEI-2026-000123]") == "CEI-2026-000123"
    assert parse_ticket("CEI-2026-000001 y CEI-2026-000002") == "CEI-2026-000001"
    assert parse_ticket("Sin etiqueta") is None
    assert parse_ticket("CEI-26-1") is None


def test_strip_ticket_tags_removes_tags_and_normalises_spaces() -> None:
    assert strip_ticket_tags("Re: Precio [CEI-2026-000001]") == "Re: Precio"
    assert strip_ticket_tags("Re: Precio [CEI-2026-000001] y más") == "Re: Precio y más"
    assert strip_ticket_tags("[CEI-2026-000001]") == ""
    assert strip_ticket_tags("Sin etiqueta") == "Sin etiqueta"
    assert strip_ticket_tags("Dos [CEI-2026-000001][CEI-2026-000002]") == "Dos"


def test_add_ticket_tag_appends_once_and_replaces_other_tags() -> None:
    first = add_ticket_tag("Re: Precio", "CEI-2026-000001")
    assert first == "Re: Precio [CEI-2026-000001]"
    assert add_ticket_tag(first, "CEI-2026-000001") == first
    assert add_ticket_tag(first, "CEI-2026-000002") == "Re: Precio [CEI-2026-000002]"


def test_add_ticket_tag_on_empty_subject() -> None:
    assert add_ticket_tag("", "CEI-2026-000001") == "[CEI-2026-000001]"
    assert add_ticket_tag("[CEI-2026-000002]", "CEI-2026-000001") == "[CEI-2026-000001]"


def test_add_ticket_tag_validates_the_incoming_number() -> None:
    with pytest.raises(ValueError, match="invalid ticket"):
        add_ticket_tag("Hola", "CEI-2026-1")
