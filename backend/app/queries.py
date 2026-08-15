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

from datetime import date

from sqlalchemy import Subquery, func, select
from sqlalchemy.orm import Session

from app.models import Salary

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
