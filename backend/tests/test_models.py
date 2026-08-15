"""Tests for the persistence layer.

These cover the two things the schema promises that are easy to break later:
salary history is append-only and ordered, and FX rates survive a database
round trip as exact Decimals rather than floats.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import Currency, Employee, Salary
from app.money import to_minor


def _employee(**overrides) -> Employee:
    defaults = dict(
        employee_code="ACME-00001",
        first_name="Asha",
        last_name="Menon",
        email="asha.menon@acme.example",
        department="Engineering",
        level="L4",
        country_code="IN",
        currency_code="INR",
        hire_date=date(2021, 4, 1),
        is_active=True,
    )
    return Employee(**{**defaults, **overrides})


def test_persists_employee_with_salary_history(session: Session, currencies):
    employee = _employee()
    employee.salaries = [
        Salary(
            amount_minor=120000000,
            currency_code="INR",
            effective_from=date(2021, 4, 1),
            reason="initial",
        ),
        Salary(
            amount_minor=138000000,
            currency_code="INR",
            effective_from=date(2022, 4, 1),
            reason="annual_review",
        ),
        Salary(
            amount_minor=165000000,
            currency_code="INR",
            effective_from=date(2023, 7, 1),
            reason="promotion",
        ),
    ]
    session.add(employee)
    session.commit()

    stored = session.get(Employee, employee.id)
    assert [s.effective_from for s in stored.salaries] == [
        date(2021, 4, 1),
        date(2022, 4, 1),
        date(2023, 7, 1),
    ]
    assert [s.reason for s in stored.salaries] == [
        "initial",
        "annual_review",
        "promotion",
    ]


def test_fx_rate_round_trips_as_exact_decimal(session: Session, currencies):
    """Guards the decision to store rates as scaled integers, not Numeric.

    SQLite backs Numeric with REAL, so a rate stored that way passes through
    binary floating point. Scaled integers stay exact both in SQL arithmetic
    and on the way back into Python. If someone later 'simplifies' the column
    to Numeric, this test fails.
    """
    inr = session.get(Currency, "INR")
    rate = inr.as_money().usd_per_unit

    assert isinstance(rate, Decimal)
    assert rate == Decimal("0.012")


def test_fx_rate_is_stored_as_an_integer(session: Session, currencies):
    jpy = session.get(Currency, "JPY")

    assert isinstance(jpy.usd_rate_micros, int)
    assert jpy.usd_rate_micros == 6_700
    assert jpy.as_money().usd_per_unit == Decimal("0.0067")


def test_currency_exposes_money_currency(session: Session, currencies):
    """The ORM converts to the framework-free money.Currency, not vice versa."""
    jpy = session.get(Currency, "JPY").as_money()

    assert jpy.code == "JPY"
    assert jpy.minor_unit_exponent == 0
    assert to_minor(Decimal("5000000"), jpy) == 5000000


def test_salary_amounts_are_stored_as_integers(session: Session, currencies):
    employee = _employee(employee_code="ACME-00002", email="b@acme.example")
    employee.salaries = [
        Salary(
            amount_minor=8500011,
            currency_code="USD",
            effective_from=date(2024, 1, 1),
            reason="initial",
        )
    ]
    session.add(employee)
    session.commit()

    stored = session.get(Employee, employee.id).salaries[0]
    assert isinstance(stored.amount_minor, int)
    assert stored.amount_minor == 8500011
