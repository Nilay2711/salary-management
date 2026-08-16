"""Employee endpoints.

Routers stay thin: parse input, delegate to services or queries, serialise the
result. Business rules live in services.py; SQL lives in queries.py.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app import queries, services
from app.db import get_session
from app.enums import Department, Level, SortKey
from app.models import Currency, Salary
from app.money import format_amount, to_usd_minor
from app.schemas import (
    EmployeeDetail,
    EmployeeListItem,
    EmployeePage,
    SalaryChangeIn,
    SalaryOut,
)

router = APIRouter(prefix="/api/employees", tags=["employees"])

BASE_CURRENCY_CODE = "USD"

# A page has to fit on a screen; an unbounded page size is a denial-of-service
# waiting to happen on a 10,000-row table.
MAX_PAGE_SIZE = 200


class _CurrencyCache:
    """Currencies for one request, fetched once.

    A page of 25 employees can reference a dozen currencies; without this the
    serialiser would issue a lookup per row.
    """

    def __init__(self, session: Session) -> None:
        self._session = session
        self._cache: dict[str, Currency] = {}

    def get(self, code: str) -> Currency:
        if code not in self._cache:
            self._cache[code] = self._session.get(Currency, code)
        return self._cache[code]


def _salary_out(
    currencies: _CurrencyCache,
    *,
    amount_minor: int,
    currency_code: str,
    effective_from: date,
    reason: str,
) -> SalaryOut:
    """Serialise a salary: local amount, display string and USD equivalent.

    Formatting and conversion are boundary concerns, so they happen here rather
    than in the model or the service.
    """
    currency = currencies.get(currency_code).as_money()
    usd = currencies.get(BASE_CURRENCY_CODE).as_money()
    return SalaryOut(
        amount_minor=amount_minor,
        currency_code=currency_code,
        formatted=format_amount(amount_minor, currency),
        usd_amount_minor=to_usd_minor(amount_minor, currency, usd),
        effective_from=effective_from,
        reason=reason,
    )


def _salary_out_from_model(currencies: _CurrencyCache, salary: Salary) -> SalaryOut:
    return _salary_out(
        currencies,
        amount_minor=salary.amount_minor,
        currency_code=salary.currency_code,
        effective_from=salary.effective_from,
        reason=salary.reason,
    )


@router.get("", response_model=EmployeePage)
def list_employees(
    search: str | None = Query(default=None, description="Name, code or email"),
    department: Department | None = None,
    level: Level | None = None,
    country_code: str | None = Query(default=None, min_length=2, max_length=2),
    currency_code: str | None = Query(default=None, min_length=3, max_length=3),
    is_active: bool | None = None,
    sort: SortKey = SortKey.CODE_ASC,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=MAX_PAGE_SIZE),
    as_of: date | None = None,
    session: Session = Depends(get_session),
) -> EmployeePage:
    """The employee directory.

    Filtering, sorting, counting and pagination all happen in SQL, so the cost
    is set by the page size rather than by the size of the organisation.
    """
    result = queries.list_employees(
        session,
        as_of=as_of or date.today(),
        filters=queries.EmployeeFilters(
            search=search,
            department=department.value if department else None,
            level=level.value if level else None,
            country_code=country_code,
            currency_code=currency_code,
            is_active=is_active,
        ),
        sort=sort,
        page=page,
        page_size=page_size,
    )

    currencies = _CurrencyCache(session)
    items = [
        EmployeeListItem(
            employee_code=employee.employee_code,
            full_name=employee.full_name,
            email=employee.email,
            department=employee.department,
            level=employee.level,
            country_code=employee.country_code,
            currency_code=employee.currency_code,
            hire_date=employee.hire_date,
            is_active=employee.is_active,
            current_salary=(
                _salary_out(
                    currencies,
                    amount_minor=amount_minor,
                    currency_code=salary_currency_code,
                    effective_from=effective_from,
                    reason=reason,
                )
                if amount_minor is not None
                else None
            ),
        )
        for employee, amount_minor, salary_currency_code, effective_from, reason in result.items
    ]

    return EmployeePage(
        items=items, total=result.total, page=page, page_size=page_size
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

    currencies = _CurrencyCache(session)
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
        current_salary=_salary_out_from_model(currencies, current) if current else None,
        salary_history=[_salary_out_from_model(currencies, s) for s in history],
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
            new_level=payload.new_level,
        )
    except services.NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
    except services.DomainError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error

    return _salary_out_from_model(_CurrencyCache(session), salary)
