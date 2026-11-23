"""Deterministic spam scoring (D24, S18)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.domain.security.spam import SPAM_PHRASES, SpamResult, score_spam
from tests.support.builders import make_link, make_parsed_email


def _result(body: str = "Hola, quisiera una cita.", **overrides: object) -> SpamResult:
    email = make_parsed_email(body_text=body, body_new=body, **overrides)
    return score_spam(email)


def _codes(result: SpamResult) -> list[str]:
    return [signal.code for signal in result.signals]


@pytest.mark.unit
@pytest.mark.parametrize("phrase", SPAM_PHRASES)
def test_each_phrase_adds_weight(phrase: str) -> None:
    result = _result(f"Hola: {phrase}.")
    assert "spam_phrase" in _codes(result)
    assert result.score == pytest.approx(0.25)


@pytest.mark.unit
def test_phrase_weights_are_capped() -> None:
    body = " ".join(SPAM_PHRASES)
    result = _result(body)
    assert result.score == pytest.approx(0.75)
    assert "spam_phrase" in _codes(result)


@pytest.mark.unit
def test_uppercase_subject() -> None:
    result = _result(subject="COMPRA AHORA")
    assert "uppercase_subject" in _codes(result)
    assert result.score == pytest.approx(0.15)


@pytest.mark.unit
def test_subject_with_three_exclamations() -> None:
    result = _result(subject="Hola!!!")
    assert "subject_exclamations" in _codes(result)
    assert result.score == pytest.approx(0.10)


@pytest.mark.unit
def test_empty_body_with_links() -> None:
    result = _result(
        body="",
        links=[make_link(text="ver", href="https://ejemplo.example/x", domain="ejemplo.example")],
    )
    assert "empty_body_with_links" in _codes(result)
    assert result.score == pytest.approx(0.20)


@pytest.mark.unit
def test_undisclosed_recipients() -> None:
    result = _result(headers={"to": "undisclosed-recipients:;"})
    assert "undisclosed_recipients" in _codes(result)
    assert result.score == pytest.approx(0.10)


@pytest.mark.unit
def test_signals_combine() -> None:
    result = _result(
        "oferta exclusiva gane dinero",
        subject="OFERTA!!!",
    )
    assert result.score == pytest.approx(0.50 + 0.15 + 0.10)


@pytest.mark.unit
def test_clean_message_scores_zero() -> None:
    result = _result("¿Cuánto cuesta una limpieza dental?")
    assert result.score == 0.0
    assert result.signals == []


@pytest.mark.unit
@given(st.text(max_size=200), st.text(max_size=100))
def test_score_spam_never_raises(subject: str, body: str) -> None:
    email = make_parsed_email(subject=subject, body_text=body, body_new=body)
    result = score_spam(email)
    assert 0.0 <= result.score <= 1.0
