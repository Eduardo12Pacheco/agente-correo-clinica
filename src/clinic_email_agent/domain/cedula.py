"""Ecuadorian cédula helpers: validation, generation and masking (CLINIC.md §3)."""

from __future__ import annotations

import re

_ALLOWED_PROVINCES = frozenset({*range(1, 25), 28, 30})
_CHECK_COEFFICIENTS = (2, 1, 2, 1, 2, 1, 2, 1, 2)
_NORMALISE_RE = re.compile(r"[\s-]")
_SERIAL_RE = re.compile(r"\d{6}")
_NINE_DIGITS_RE = re.compile(r"\d{9}")
_CHECK_SUBTRACT_THRESHOLD = 10
_SYNTHETIC_PROVINCE = 28
_MAX_SERIAL = 999_999
_MASK_KEEP = 3


def normalise_cedula(value: str) -> str:
    """Remove spaces and dashes from a cédula representation."""
    return _NORMALISE_RE.sub("", value.strip())


def compute_check_digit(first9: str) -> int:
    """Compute the modulo-10 check digit for the first nine digits."""
    if not _NINE_DIGITS_RE.fullmatch(first9):
        raise ValueError("cédula prefix must contain exactly 9 digits")
    total = 0
    for digit, coefficient in zip(first9, _CHECK_COEFFICIENTS, strict=True):
        product = int(digit) * coefficient
        if product >= _CHECK_SUBTRACT_THRESHOLD:
            product -= 9
        total += product
    return (10 - total % 10) % 10


def validate_cedula(value: str, *, synthetic_allowed: bool) -> bool:
    """Validate an Ecuadorian cédula, optionally accepting province 28."""
    if not isinstance(value, str):
        return False
    digits = normalise_cedula(value)
    if not re.fullmatch(r"\d{10}", digits):
        return False
    province = int(digits[:2])
    if province not in _ALLOWED_PROVINCES:
        return False
    if province == _SYNTHETIC_PROVINCE and not synthetic_allowed:
        return False
    if int(digits[2]) not in range(6):
        return False
    return compute_check_digit(digits[:9]) == int(digits[9])


def build_cedula(province: int, third: int, serial6: str | int) -> str:
    """Build a valid cédula; used by the deterministic synthetic seed."""
    if province not in _ALLOWED_PROVINCES:
        raise ValueError(f"invalid province code: {province}")
    if third not in range(6):
        raise ValueError(f"invalid third digit: {third}")
    if isinstance(serial6, int):
        if not 0 <= serial6 <= _MAX_SERIAL:
            raise ValueError(f"invalid serial: {serial6}")
        serial = f"{serial6:06d}"
    elif isinstance(serial6, str) and _SERIAL_RE.fullmatch(serial6):
        serial = serial6
    else:
        raise ValueError(f"invalid serial: {serial6!r}")
    first9 = f"{province:02d}{third}{serial}"
    return f"{first9}{compute_check_digit(first9)}"


def mask_cedula(value: str) -> str:
    """Mask all but the last three digits (``*******678``)."""
    digits = normalise_cedula(value)
    if len(digits) <= _MASK_KEEP:
        return "*" * len(digits)
    return "*" * (len(digits) - _MASK_KEEP) + digits[-_MASK_KEEP:]
