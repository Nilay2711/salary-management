"""Tests for resolving current salary from effective-dated history.

`as_of` is always explicit, never date.today(), so future-dated raises are
testable and results do not change with the calendar.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Employee, Salary
from app.queries import current_salary, latest_salary_subquery


def _employee(session: Session, code: str, salaries: list[Salary]) -> Employee:
    employee = Employee(
        employee_code=code,
        first_name="Test",
        last_name=code,
        email=f"{code.lower()}@acme.example",
        department="Engineering",
        level="L4",
        country_code="IN",
        currency_code="INR",
        hire_date=date(2020, 1, 1),
        is_active=True,
    )
    employee.salaries = salaries
    session.add(employee)
    session.commit()
    return employee


def _salary(amount_minor: int, effective_from: date, reason: str = "annual_review") -> Salary:
    return Salary(
        amount_minor=amount_minor,
        currency_code="INR",
        effective_from=effective_from,
        reason=reason,
    )


def test_current_salary_returns_latest_effective_row(session: Session, currencies):
    employee = _employee(
        session,
        "ACME-00001",
        [
            _salary(120000000, date(2021, 4, 1), "initial"),
            _salary(138000000, date(2022, 4, 1)),
            _salary(165000000, date(2023, 7, 1), "promotion"),
        ],
    )

    result = current_salary(session, employee.id, as_of=date(2024, 1, 1))

    assert result.amount_minor == 165000000
    assert result.effective_from == date(2023, 7, 1)


def test_current_salary_ignores_future_dated_rows(session: Session, currencies):
    """A raise dated in the future is stored but is not yet current."""
    employee = _employee(
        session,
        "ACME-00002",
        [
            _salary(120000000, date(2021, 4, 1), "initial"),
            _salary(138000000, date(2022, 4, 1)),
            _salary(165000000, date(2023, 7, 1), "promotion"),
        ],
    )

    result = current_salary(session, employee.id, as_of=date(2022, 6, 1))

    assert result.amount_minor == 138000000


def test_current_salary_returns_none_before_first_effective_date(
    session: Session, currencies
):
    employee = _employee(
        session,
        "ACME-00003",
        [_salary(120000000, date(2021, 4, 1), "initial")],
    )

    assert current_salary(session, employee.id, as_of=date(2020, 12, 31)) is None


def test_current_salary_breaks_ties_by_most_recent_row(session: Session, currencies):
    """Same effective date twice: the later-inserted row wins, deterministically.

    Models a same-day correction. Ordering by effective_from alone would leave
    the winner undefined.
    """
    employee = _employee(
        session,
        "ACME-00004",
        [
            _salary(120000000, date(2022, 4, 1), "initial"),
            _salary(125000000, date(2022, 4, 1), "market_adjustment"),
        ],
    )

    result = current_salary(session, employee.id, as_of=date(2022, 12, 1))

    assert result.amount_minor == 125000000


def test_latest_salary_subquery_resolves_each_employee_independently(
    session: Session, currencies
):
    """One query, one latest row per employee.

    A window function missing PARTITION BY would return a single global latest
    row and pass every single-employee test above.
    """
    _employee(
        session,
        "ACME-00010",
        [
            _salary(100000000, date(2021, 1, 1), "initial"),
            _salary(110000000, date(2022, 1, 1)),
        ],
    )
    _employee(
        session,
        "ACME-00011",
        [
            _salary(200000000, date(2021, 1, 1), "initial"),
            _salary(260000000, date(2023, 1, 1), "promotion"),
        ],
    )
    _employee(
        session,
        "ACME-00012",
        [_salary(300000000, date(2021, 1, 1), "initial")],
    )

    latest = latest_salary_subquery(as_of=date(2024, 1, 1))
    rows = session.execute(
        select(Employee.employee_code, latest.c.amount_minor)
        .join(latest, latest.c.employee_id == Employee.id)
        .order_by(Employee.employee_code)
    ).all()

    assert rows == [
        ("ACME-00010", 110000000),
        ("ACME-00011", 260000000),
        ("ACME-00012", 300000000),
    ]


def test_latest_salary_subquery_excludes_future_rows(session: Session, currencies):
    _employee(
        session,
        "ACME-00020",
        [
            _salary(100000000, date(2021, 1, 1), "initial"),
            _salary(150000000, date(2025, 1, 1), "promotion"),
        ],
    )

    latest = latest_salary_subquery(as_of=date(2024, 1, 1))
    rows = session.execute(select(latest.c.amount_minor)).all()

    assert rows == [(100000000,)]
