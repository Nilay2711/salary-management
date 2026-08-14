"""Tests for exact money handling.

Money is stored as integer minor units. These tests pin down three things:
the minor-unit exponent varies by currency, rounding is half-up and happens
once, and conversion must account for differing exponents.
"""

from decimal import Decimal

import pytest

from app.money import Currency, format_amount, from_minor, to_minor, to_usd_minor

USD = Currency(code="USD", minor_unit_exponent=2, usd_per_unit=Decimal("1"))
INR = Currency(code="INR", minor_unit_exponent=2, usd_per_unit=Decimal("0.012"))
JPY = Currency(code="JPY", minor_unit_exponent=0, usd_per_unit=Decimal("0.0067"))
KWD = Currency(code="KWD", minor_unit_exponent=3, usd_per_unit=Decimal("3.26"))


def test_to_minor_uses_two_decimals_for_usd():
    assert to_minor(Decimal("85000.11"), USD) == 8500011


def test_to_minor_uses_zero_decimals_for_jpy():
    # JPY has no minor unit: 5,000,000 yen is 5000000, not 500000000
    assert to_minor(Decimal("5000000"), JPY) == 5000000


def test_to_minor_uses_three_decimals_for_kwd():
    # KWD has three: 1,234.567 dinar is 1234567
    assert to_minor(Decimal("1234.567"), KWD) == 1234567


def test_to_minor_rounds_half_up():
    # 0.115 USD -> 12 minor units. Banker's rounding would give 11.
    assert to_minor(Decimal("0.115"), USD) == 12


def test_from_minor_round_trips():
    # 8500011 USD minor units -> Decimal("85000.11")
    assert from_minor(8500011, USD) == Decimal("85000.11")
    assert from_minor(to_minor(Decimal("85000.11"), USD), USD) == Decimal("85000.11")


def test_format_amount_respects_exponent():
    # USD: "85,000.11 USD"   JPY: "5,000,000 JPY"
    assert format_amount(8500011, USD) == "85,000.11 USD"
    assert format_amount(5000000, JPY) == "5,000,000 JPY"


def test_to_usd_minor_converts_same_exponent():
    # 1,200,000.00 INR (120000000 minor) at 0.012 -> 14,400.00 USD (1440000 minor)
    assert to_usd_minor(120000000, INR, USD) == 1440000


def test_to_usd_minor_converts_across_exponents():
    # 5,000,000 JPY (5000000 minor, exponent 0) at 0.0067
    #   -> 33,500.00 USD (3350000 minor, exponent 2)
    # Formula: minor * 10^(usd_exponent - source_exponent) * usd_per_unit
    assert to_usd_minor(5000000, JPY, USD) == 3350000


def test_to_usd_minor_is_identity_for_usd():
    assert to_usd_minor(8500011, USD, USD) == 8500011


def test_to_minor_rejects_negative_amount():
    with pytest.raises(ValueError):
        to_minor(Decimal("-1"), USD)
