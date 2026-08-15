"""Tests for the seed script.

Run at small N so they stay fast. The generation logic is identical at 50 and
at 10,000, so the invariants below hold for the real dataset too.
"""

from random import Random

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Currency, Employee, Salary
from seed import seed


def test_seed_creates_the_requested_number_of_employees(session: Session):
    seed(session, employee_count=50, rng=Random(42))

    assert session.scalar(select(func.count()).select_from(Employee)) == 50


def test_seed_gives_every_employee_at_least_one_salary(session: Session):
    seed(session, employee_count=50, rng=Random(42))

    employees_with_salary = session.scalar(
        select(func.count(func.distinct(Salary.employee_id)))
    )
    assert employees_with_salary == 50


def test_seed_salaries_never_predate_the_hire_date(session: Session):
    seed(session, employee_count=50, rng=Random(42))

    rows = session.execute(
        select(Salary.effective_from, Employee.hire_date).join(
            Employee, Employee.id == Salary.employee_id
        )
    ).all()
    assert rows
    assert all(effective >= hired for effective, hired in rows)


def test_seed_is_deterministic_for_a_fixed_seed(new_session):
    first, second = new_session(), new_session()

    seed(first, employee_count=30, rng=Random(7))
    seed(second, employee_count=30, rng=Random(7))

    def fingerprint(db: Session):
        return db.execute(
            select(Employee.employee_code, Salary.amount_minor, Salary.effective_from)
            .join(Salary, Salary.employee_id == Employee.id)
            .order_by(Employee.employee_code, Salary.effective_from)
        ).all()

    assert fingerprint(first) == fingerprint(second)


def test_seed_produces_different_data_for_a_different_seed(new_session):
    first, second = new_session(), new_session()

    seed(first, employee_count=30, rng=Random(7))
    seed(second, employee_count=30, rng=Random(8))

    def amounts(db: Session):
        return db.scalars(select(Salary.amount_minor).order_by(Salary.id)).all()

    assert amounts(first) != amounts(second)


def test_seed_marks_only_the_earliest_record_as_initial(session: Session):
    """Exactly one 'initial' per employee, and it is their oldest record.

    Later records are raises. Getting this backwards produces data where every
    current salary reads as 'initial', which is nonsense to an HR manager.
    """
    seed(session, employee_count=100, rng=Random(42))

    rows = session.execute(
        select(Salary.employee_id, Salary.effective_from, Salary.reason).order_by(
            Salary.employee_id, Salary.effective_from, Salary.id
        )
    ).all()

    by_employee: dict[int, list[str]] = {}
    for employee_id, _, reason in rows:
        by_employee.setdefault(employee_id, []).append(reason)

    for reasons in by_employee.values():
        assert reasons[0] == "initial"
        assert "initial" not in reasons[1:]


def test_seed_produces_raises_not_only_initial_records(session: Session):
    seed(session, employee_count=100, rng=Random(42))

    reasons = set(session.scalars(select(Salary.reason)).all())

    assert "annual_review" in reasons
    assert "promotion" in reasons


def test_seed_includes_a_zero_exponent_currency(session: Session):
    """JPY is seeded on purpose so the exponent design is exercised by real data."""
    seed(session, employee_count=50, rng=Random(42))

    jpy = session.get(Currency, "JPY")
    assert jpy is not None
    assert jpy.minor_unit_exponent == 0


def test_seed_spans_multiple_countries_and_currencies(session: Session):
    seed(session, employee_count=200, rng=Random(42))

    countries = session.scalars(select(func.distinct(Employee.country_code))).all()
    currencies = session.scalars(select(func.distinct(Employee.currency_code))).all()

    assert len(countries) > 1
    assert len(currencies) > 1


def test_seed_is_rerunnable_without_duplicating_data(session: Session):
    seed(session, employee_count=20, rng=Random(1))
    seed(session, employee_count=20, rng=Random(1))

    assert session.scalar(select(func.count()).select_from(Employee)) == 20


def test_seeded_employee_codes_are_unique_and_padded(session: Session):
    seed(session, employee_count=20, rng=Random(1))

    codes = session.scalars(select(Employee.employee_code).order_by(Employee.id)).all()
    assert len(set(codes)) == 20
    assert codes[0] == "ACME-00001"
