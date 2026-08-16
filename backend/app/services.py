"""Business rules for salary management.

Deliberately free of any HTTP or framework import. These functions raise
domain errors; mapping them to status codes is the router's job. That keeps
the rules testable as plain calls and reusable from a script, a CLI or an
importer without dragging FastAPI along.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import Level, SalaryChangeReason
from app.models import Currency, Employee, Salary
from app.money import to_minor


class DomainError(Exception):
    """A request that is well-formed but violates a business rule."""


class NotFoundError(Exception):
    """A referenced entity does not exist."""


def get_employee_by_code(session: Session, employee_code: str) -> Employee:
    employee = session.scalars(
        select(Employee).where(Employee.employee_code == employee_code)
    ).first()
    if employee is None:
        raise NotFoundError(f"No employee with code {employee_code}")
    return employee


def get_currency(session: Session, currency_code: str) -> Currency:
    currency = session.get(Currency, currency_code)
    if currency is None:
        raise DomainError(f"Currency {currency_code} is not configured")
    return currency


def record_salary_change(
    session: Session,
    employee: Employee,
    amount: Decimal,
    currency_code: str,
    effective_from: date,
    reason: SalaryChangeReason,
    new_level: Level | None = None,
) -> Salary:
    """Append a salary record, optionally moving the employee to a new level.

    Backdated records are accepted on purpose: HR issues corrections dated in
    the past, and the table is an append-only ledger rather than a mutable
    current-state row. A backdated entry that predates the latest record simply
    does not become the current salary.

    The level lives on the employee rather than on the salary row because it is
    current state, not a compensation event. Changing it alongside the salary
    keeps a promotion coherent: the reason and the level agree.

    Raises:
        DomainError: unknown currency, or an effective date before the hire date.
    """
    currency = get_currency(session, currency_code)

    if effective_from < employee.hire_date:
        raise DomainError(
            f"Effective date {effective_from} is before the hire date "
            f"{employee.hire_date}"
        )

    salary = Salary(
        employee_id=employee.id,
        amount_minor=to_minor(amount, currency.as_money()),
        currency_code=currency.code,
        effective_from=effective_from,
        reason=reason,
    )
    if new_level is not None:
        employee.level = new_level.value

    session.add(salary)
    session.commit()
    session.refresh(salary)
    return salary
