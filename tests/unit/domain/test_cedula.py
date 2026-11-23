"""Ecuadorian cédula validation and generation (CLINIC.md section 3)."""

import random

import pytest

from clinic_email_agent.domain.cedula import (
    build_cedula,
    compute_check_digit,
    mask_cedula,
    normalise_cedula,
    validate_cedula,
)


def test_published_algorithm_example_is_valid() -> None:
    assert compute_check_digit("171003406") == 5
    assert validate_cedula("1710034065", synthetic_allowed=False) is True


def test_synthetic_cedula_is_only_valid_when_synthetic_data_is_allowed() -> None:
    synthetic = build_cedula(28, 1, 123456)

    assert len(synthetic) == 10
    assert validate_cedula(synthetic, synthetic_allowed=False) is False
    assert validate_cedula(synthetic, synthetic_allowed=True) is True


def test_build_cedula_reconstructs_the_published_example() -> None:
    assert build_cedula(17, 1, "003406") == "1710034065"


@pytest.mark.parametrize("province", [0, 25, 27, 29, 31, 99])
def test_build_cedula_rejects_unknown_provinces(province: int) -> None:
    with pytest.raises(ValueError, match="province"):
        build_cedula(province, 1, "123456")


@pytest.mark.parametrize("province", [28, 1, 17, 24, 30])
def test_build_cedula_accepts_each_allowed_province(province: int) -> None:
    value = build_cedula(province, 2, "654321")

    assert validate_cedula(value, synthetic_allowed=province == 28) is True


@pytest.mark.parametrize("third", [-1, 6, 9])
def test_build_cedula_rejects_invalid_third_digit(third: int) -> None:
    with pytest.raises(ValueError, match="third"):
        build_cedula(17, third, "123456")


@pytest.mark.parametrize("serial", ["12345", "1234567", "ABCDEF", "-12345"])
def test_build_cedula_rejects_invalid_serial(serial: str) -> None:
    with pytest.raises(ValueError, match="serial"):
        build_cedula(17, 1, serial)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "171003406",
        "17100340655",
        "171003406X",
        "1710034064",
        "2510034065",
    ],
)
def test_invalid_cedulas_are_rejected(value: str) -> None:
    assert validate_cedula(value, synthetic_allowed=True) is False


def test_spaces_and_dashes_are_tolerated() -> None:
    assert normalise_cedula("171 003-406 5") == "1710034065"
    assert validate_cedula("171 003-406 5", synthetic_allowed=False) is True


def test_third_digit_six_is_invalid() -> None:
    assert validate_cedula("1760034065", synthetic_allowed=False) is False


def test_compute_check_digit_rejects_wrong_length() -> None:
    with pytest.raises(ValueError, match="9 digits"):
        compute_check_digit("17100340")
    with pytest.raises(ValueError, match="9 digits"):
        compute_check_digit("1710034065")


def test_mask_cedula_keeps_only_the_last_three_digits() -> None:
    assert mask_cedula("2812345678") == "*******678"
    assert mask_cedula("281 234 5678") == "*******678"
    assert mask_cedula("12") == "**"
    assert mask_cedula("") == ""


def test_flipping_any_digit_mostly_invalidates_the_cedula() -> None:
    rng = random.Random(20261122)  # noqa: S311 - deterministic non-crypto test sampling
    valid = 0
    for _ in range(1000):
        value = build_cedula(28, rng.randrange(0, 6), f"{rng.randrange(0, 1_000_000):06d}")
        position = rng.randrange(0, 10)
        original = value[position]
        replacement = str(rng.choice([digit for digit in range(10) if str(digit) != original]))
        flipped = f"{value[:position]}{replacement}{value[position + 1 :]}"
        if not validate_cedula(flipped, synthetic_allowed=True):
            valid += 1

    assert valid >= 900


def test_non_string_and_out_of_range_serial_are_rejected() -> None:
    assert validate_cedula(1710034065, synthetic_allowed=True) is False  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="serial"):
        build_cedula(28, 1, 1_000_000)
