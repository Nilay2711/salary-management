"""Employee endpoints.

Routers stay thin: parse input, delegate to services or queries, serialise the
result. Business rules live in services.py; SQL lives in queries.py.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app import queries, services
from app.db import get_session
from app.models import Currency, Salary
from app.money import format_amount
from app.schemas import EmployeeDetail, SalaryChangeIn, SalaryOut

router = APIRouter(prefix="/api/employees", tags=["employees"])


def _to_salary_out(session: Session, salary: Salary) -> SalaryOut:
    """Serialise a salary, formatting the amount with its own currency.

    Formatting is a boundary concern, so it happens here rather than in the
    model or the service.
    """
    currency = session.get(Currency, salary.currency_code)
    return SalaryOut(
        amount_minor=salary.amount_minor,
        currency_code=salary.currency_code,
        formatted=format_amount(salary.amount_minor, currency.as_money()),
        effective_from=salary.effective_from,
        reason=salary.reason,
    )


@router.get("/{employee_code}", response_model=EmployeeDetail)
def get_employee(
    employee_code: str,
    as_of: date | None = Query(
        default=None,
        description="Resolve current salary as at this date. Defaults to today.",
    ),
    session: Session = Depends(get_session),
) -> EmployeeDetail:
    """One employee with their current salary and full history.

    `as_of` defaults to today here, at the boundary. Nothing deeper in the
    stack reads the clock.
    """
    try:
        employee = services.get_employee_by_code(session, employee_code)
    except services.NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error

    effective_date = as_of or date.today()
    current = queries.current_salary(session, employee.id, as_of=effective_date)
    # Newest first: salary history is read top-down by a human.
    history = sorted(
        employee.salaries, key=lambda s: (s.effective_from, s.id), reverse=True
    )

    return EmployeeDetail(
        employee_code=employee.employee_code,
        full_name=employee.full_name,
        email=employee.email,
        department=employee.department,
        level=employee.level,
        country_code=employee.country_code,
        currency_code=employee.currency_code,
        hire_date=employee.hire_date,
        is_active=employee.is_active,
        current_salary=_to_salary_out(session, current) if current else None,
        salary_history=[_to_salary_out(session, s) for s in history],
    )


@router.post(
    "/{employee_code}/salaries",
    response_model=SalaryOut,
    status_code=status.HTTP_201_CREATED,
)
def record_salary_change(
    employee_code: str,
    payload: SalaryChangeIn,
    session: Session = Depends(get_session),
) -> SalaryOut:
    """Append a salary record for an employee."""
    try:
        employee = services.get_employee_by_code(session, employee_code)
        salary = services.record_salary_change(
            session,
            employee=employee,
            amount=payload.amount,
            currency_code=payload.currency_code,
            effective_from=payload.effective_from,
            reason=payload.reason,
        )
    except services.NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
    except services.DomainError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error

    return _to_salary_out(session, salary)
