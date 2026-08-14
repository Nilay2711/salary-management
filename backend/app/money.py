"""Exact money handling.

Monetary values are integer counts of a currency's smallest unit, because
binary floating point cannot represent decimal fractions exactly and the
error compounds across aggregation. All arithmetic here uses Decimal, and
rounding is half-up and applied exactly once, at the point a value is
produced.

Deliberately free of any framework or database import, so money rules can be
tested as plain functions.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

TEN = Decimal(10)
WHOLE = Decimal(1)


@dataclass(frozen=True)
class Currency:
    """A currency and the metadata needed to store and convert amounts.

    `minor_unit_exponent` is the number of decimal places the currency uses:
    2 for USD, 0 for JPY, 3 for KWD. It is held per currency rather than as a
    constant because assuming hundredths is wrong for both extremes.

    `usd_per_unit` is how many USD one unit of this currency buys. The name
    states the direction, because inverted conversion is the most common
    currency bug after floating point.
    """

    code: str
    minor_unit_exponent: int
    usd_per_unit: Decimal


def _scale(exponent: int) -> Decimal:
    """Power of ten for a minor-unit exponent, as an exact Decimal.

    `TEN ** exponent` rather than `10 ** exponent` so negative exponents stay
    exact instead of becoming floats.
    """
    return TEN**exponent


def to_minor(amount: Decimal, currency: Currency) -> int:
    """Convert a decimal amount to whole minor units, rounding half up.

    Raises:
        ValueError: if the amount is negative.
    """
    if amount < 0:
        raise ValueError(f"amount must not be negative, got {amount}")
    scaled = amount * _scale(currency.minor_unit_exponent)
    return int(scaled.quantize(WHOLE, rounding=ROUND_HALF_UP))


def from_minor(minor: int, currency: Currency) -> Decimal:
    """Convert whole minor units back to a decimal amount."""
    return Decimal(minor) / _scale(currency.minor_unit_exponent)


def format_amount(minor: int, currency: Currency) -> str:
    """Render minor units for display, e.g. '85,000.11 USD', '5,000,000 JPY'.

    The decimal places come from the currency, so no branching per currency
    is needed.
    """
    amount = from_minor(minor, currency)
    return f"{amount:,.{currency.minor_unit_exponent}f} {currency.code}"


def to_usd_minor(minor: int, currency: Currency, usd: Currency) -> int:
    """Convert minor units in `currency` to USD minor units.

    Shifts by the difference in minor-unit exponents before applying the rate,
    so currencies with a different number of decimal places convert correctly:
    5,000,000 JPY (exponent 0) becomes 3350000 USD minor units (exponent 2),
    not 33500.

    Rounds half up exactly once, at the return.
    """
    shift = _scale(usd.minor_unit_exponent - currency.minor_unit_exponent)
    converted = Decimal(minor) * shift * currency.usd_per_unit
    return int(converted.quantize(WHOLE, rounding=ROUND_HALF_UP))
