"""Read queries over effective-dated salary history.

"Current salary" is defined once, here, and reused by the detail view, the
employee list and the analytics endpoints, so the definition cannot drift
between them.

Two shapes are provided because the two situations differ:

* :func:`current_salary` for one employee - an indexed ORDER BY ... LIMIT 1.
* :func:`latest_salary_subquery` for every employee at once - a single
  window-function pass, joined into list and aggregate queries.

Using the window function for a single employee would be wasteful; using the
single-employee query in a loop over 10,000 employees would be 10,000 queries.

`as_of` is always an explicit argument. Nothing here calls date.today(), which
keeps results deterministic and makes future-dated raises testable.
"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import ColumnElement, Subquery, case, func, or_, select
from sqlalchemy.orm import Session

from app.enums import SortKey
from app.models import Currency, Employee, Salary

# Highest minor-unit exponent any real currency uses (KWD, BHD, TND use 3).
MAX_MINOR_UNIT_EXPONENT = 3

# Tie-break on id so that two rows sharing an effective date - a same-day
# correction, for instance - resolve to the most recently inserted row rather
# than to whichever the database happens to return first.
_LATEST_FIRST = (Salary.effective_from.desc(), Salary.id.desc())


def current_salary(session: Session, employee_id: int, as_of: date) -> Salary | None:
    """The salary in force for one employee on `as_of`.

    Returns None if the employee had no salary record by that date.
    Walks ix_salaries_employee_effective and stops at the first row.
    """
    statement = (
        select(Salary)
        .where(Salary.employee_id == employee_id, Salary.effective_from <= as_of)
        .order_by(*_LATEST_FIRST)
        .limit(1)
    )
    return session.scalars(statement).first()


def latest_salary_subquery(as_of: date) -> Subquery:
    """One row per employee: the salary in force on `as_of`.

    Intended to be joined into list and analytics queries so that resolving
    current salary for the whole organisation costs a single pass rather than
    one query per employee.

    Employees with no salary record on or before `as_of` are absent, so callers
    joining this in should use an outer join if such employees must still appear.
    """
    ranked = (
        select(
            Salary.employee_id,
            Salary.amount_minor,
            Salary.currency_code,
            Salary.effective_from,
            Salary.reason,
            func.row_number()
            .over(partition_by=Salary.employee_id, order_by=_LATEST_FIRST)
            .label("row_number"),
        )
        .where(Salary.effective_from <= as_of)
        .subquery()
    )

    return select(
        ranked.c.employee_id,
        ranked.c.amount_minor,
        ranked.c.currency_code,
        ranked.c.effective_from,
        ranked.c.reason,
    ).where(ranked.c.row_number == 1).subquery()


def usd_comparison_value(amount_minor: ColumnElement, currency: type[Currency]) -> ColumnElement:
    """An exact integer expression for comparing amounts across currencies.

    Amounts cannot be compared as stored: 9,000,000 JPY would outrank
    200,000 USD. Converting needs both the FX rate and the difference in
    minor-unit exponents, and doing it in SQL is what allows sorting and
    aggregation without loading rows into Python.

    The expression is integer throughout - no CAST to REAL anywhere - by
    scaling every currency up to the same exponent instead of dividing:

        value = amount_minor * usd_rate_micros * 10^(MAX_EXPONENT - exponent)

    The result is USD scaled by 10^(6 + MAX_MINOR_UNIT_EXPONENT - 2), a
    constant factor, so it orders and sums correctly. Divide by
    USD_COMPARISON_SCALE once, at the point a figure is displayed.
    """
    exponent_scale = case(
        *[
            (currency.minor_unit_exponent == exponent, 10 ** (MAX_MINOR_UNIT_EXPONENT - exponent))
            for exponent in range(MAX_MINOR_UNIT_EXPONENT + 1)
        ],
        else_=1,
    )
    return amount_minor * currency.usd_rate_micros * exponent_scale


# Divisor taking a usd_comparison_value back to USD minor units.
USD_COMPARISON_SCALE = 10 ** (6 + MAX_MINOR_UNIT_EXPONENT - 2)


@dataclass(frozen=True)
class EmployeeFilters:
    """Filters for the employee list. Every field is optional."""

    search: str | None = None
    department: str | None = None
    level: str | None = None
    country_code: str | None = None
    currency_code: str | None = None
    is_active: bool | None = None


@dataclass(frozen=True)
class EmployeePage:
    """One page of employees, each with the salary in force on `as_of`."""

    items: list
    total: int


def list_employees(
    session: Session,
    *,
    as_of: date,
    filters: EmployeeFilters,
    sort: SortKey,
    page: int,
    page_size: int,
) -> EmployeePage:
    """A filtered, sorted, paginated page of employees with current salary.

    All filtering, sorting, counting and pagination happen in SQL. Only the
    requested page is ever materialised, so the cost is independent of how
    many employees the organisation has.

    The join to current salary is an outer join on purpose: an employee with
    no salary record on or before `as_of` - a future hire, for instance - must
    still appear rather than silently vanish from a headcount screen.
    """
    latest = latest_salary_subquery(as_of)

    base = (
        select(
            Employee,
            latest.c.amount_minor,
            latest.c.currency_code.label("salary_currency_code"),
            latest.c.effective_from,
            latest.c.reason,
        )
        .outerjoin(latest, latest.c.employee_id == Employee.id)
        .outerjoin(Currency, Currency.code == latest.c.currency_code)
    )

    conditions = []
    if filters.search:
        pattern = f"%{filters.search}%"
        conditions.append(
            or_(
                Employee.first_name.ilike(pattern),
                Employee.last_name.ilike(pattern),
                Employee.employee_code.ilike(pattern),
                Employee.email.ilike(pattern),
            )
        )
    if filters.department:
        conditions.append(Employee.department == filters.department)
    if filters.level:
        conditions.append(Employee.level == filters.level)
    if filters.country_code:
        conditions.append(Employee.country_code == filters.country_code)
    if filters.currency_code:
        conditions.append(Employee.currency_code == filters.currency_code)
    if filters.is_active is not None:
        conditions.append(Employee.is_active.is_(filters.is_active))

    if conditions:
        base = base.where(*conditions)

    total = session.scalar(
        select(func.count()).select_from(base.subquery())
    )

    rows = session.execute(
        base.order_by(*_order_by(sort, latest))
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()

    return EmployeePage(items=list(rows), total=total or 0)


def _order_by(sort: SortKey, latest: Subquery) -> tuple:
    """Map a sort key to column expressions.

    A lookup rather than string interpolation: the request never contributes
    SQL text, only a choice between expressions defined here. A tie-breaker on
    employee_code is appended so paging is stable when the primary sort ties.
    """
    salary_value = usd_comparison_value(latest.c.amount_minor, Currency)

    orders = {
        SortKey.NAME_ASC: (Employee.last_name.asc(), Employee.first_name.asc()),
        SortKey.NAME_DESC: (Employee.last_name.desc(), Employee.first_name.desc()),
        SortKey.CODE_ASC: (Employee.employee_code.asc(),),
        SortKey.CODE_DESC: (Employee.employee_code.desc(),),
        SortKey.DEPARTMENT_ASC: (Employee.department.asc(),),
        SortKey.DEPARTMENT_DESC: (Employee.department.desc(),),
        SortKey.HIRE_DATE_ASC: (Employee.hire_date.asc(),),
        SortKey.HIRE_DATE_DESC: (Employee.hire_date.desc(),),
        # SQLite sorts NULL below every value, so employees with no salary
        # land last on a descending sort, which is what a reader expects.
        SortKey.SALARY_ASC: (salary_value.asc(),),
        SortKey.SALARY_DESC: (salary_value.desc(),),
    }
    return (*orders[sort], Employee.employee_code.asc())
