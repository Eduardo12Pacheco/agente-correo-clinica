"""Lookalike-domain helpers (D23, S19)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.domain.security.lookalike import (
    LookalikeMatch,
    damerau_levenshtein,
    lookalike_of,
    normalise_homoglyphs,
    registrable_domain,
)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("domain", "expected"),
    [
        ("ceibo-dental.example", "ceibo-dental.example"),
        ("mail.ceibo-dental.example", "ceibo-dental.example"),
        ("MAIL.Ceibo-Dental.Example.", "ceibo-dental.example"),
        ("ceibo-dental.example.verificar-cuenta.example", "verificar-cuenta.example"),
        ("localhost", "localhost"),
        ("", ""),
        ("127.0.0.1", "0.1"),
    ],
)
def test_registrable_domain(domain: str, expected: str) -> None:
    assert registrable_domain(domain) == expected


@pytest.mark.unit
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("ceib0-dental.example", "ceibodentalexample"),
        ("ceibo-dentai.example", "ceibodentaiexample"),
        ("rnundo.example", "mundoexample"),
        ("vvix.example", "wixexample"),
        ("CEIBO-DENTAL.example", "ceibodentalexample"),
        ("cеibo-dental.example", "cеibodentalexample"),  # noqa: RUF001
    ],
)
def test_normalise_homoglyphs(value: str, expected: str) -> None:
    assert normalise_homoglyphs(value) == expected


@pytest.mark.unit
@pytest.mark.parametrize(
    ("a", "b", "distance"),
    [
        ("", "", 0),
        ("", "abc", 3),
        ("abc", "abc", 0),
        ("abc", "abd", 1),
        ("abc", "ab", 1),
        ("ab", "ba", 1),
        ("ceibodentalexample", "ceibodentaiexample", 1),
        ("kitten", "sitting", 3),
    ],
)
def test_damerau_levenshtein(a: str, b: str, distance: int) -> None:
    assert damerau_levenshtein(a, b) == distance


@pytest.mark.unit
@given(st.text(max_size=40), st.text(max_size=40))
def test_damerau_levenshtein_properties(a: str, b: str) -> None:
    assert damerau_levenshtein(a, a) == 0
    assert damerau_levenshtein(a, b) == damerau_levenshtein(b, a)


@pytest.mark.unit
@pytest.mark.parametrize(
    "domain",
    [
        "ceibo-dentai.example",
        "ceib0-dental.example",
        "ceibo-dental.exampl",
        "cеibo-dental.example",  # noqa: RUF001
    ],
)
def test_lookalike_matches(domain: str) -> None:
    match = lookalike_of(domain, "ceibo-dental.example")
    assert isinstance(match, LookalikeMatch)
    assert match.protected == "ceibo-dental.example"
    assert 0 <= match.distance <= 2


@pytest.mark.unit
@pytest.mark.parametrize(
    "domain",
    [
        "ceibo-dental.example",
        "mail.ceibo-dental.example",
        "otro-sitio.example",
        "example",
        "",
    ],
)
def test_lookalike_non_matches(domain: str) -> None:
    assert lookalike_of(domain, "ceibo-dental.example") is None


@pytest.mark.unit
@given(st.text(max_size=60))
def test_lookalike_never_raises(value: str) -> None:
    assert lookalike_of(value, "ceibo-dental.example") is None or isinstance(
        lookalike_of(value, "ceibo-dental.example"), LookalikeMatch
    )
