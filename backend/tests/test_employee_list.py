"""Tests for the employee list: filtering, sorting, pagination.

The list is the screen an HR manager lives in, and it is the one that has to
work against 10,000 rows without loading them.
"""

from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.models import Employee, Salary


def _add(
    session: Session,
    code: str,
    *,
    first_name: str = "Test",
    last_name: str = "Person",
    department: str = "Engineering",
    level: str = "L4",
    country_code: str = "IN",
    currency_code: str = "INR",
    hire_date: date = date(2021, 1, 1),
    is_active: bool = True,
    salaries: list[Salary] | None = None,
) -> Employee:
    employee = Employee(
        employee_code=code,
        first_name=first_name,
        last_name=last_name,
        email=f"{code.lower()}@acme.example",
        department=department,
        level=level,
        country_code=country_code,
        currency_code=currency_code,
        hire_date=hire_date,
        is_active=is_active,
    )
    employee.salaries = salaries or []
    session.add(employee)
    session.commit()
    return employee


def _salary(amount_minor: int, currency_code: str = "INR") -> Salary:
    return Salary(
        amount_minor=amount_minor,
        currency_code=currency_code,
        effective_from=date(2022, 1, 1),
        reason="initial",
    )


@pytest.fixture
def org(session: Session, currencies):
    """A small organisation spanning departments, levels and currencies."""
    _add(
        session,
        "ACME-00001",
        first_name="Asha",
        last_name="Menon",
        department="Engineering",
        level="L5",
        country_code="IN",
        currency_code="INR",
        salaries=[_salary(600000000)],  # 6,000,000 INR = 72,000 USD
    )
    _add(
        session,
        "ACME-00002",
        first_name="Kenji",
        last_name="Tanaka",
        department="Engineering",
        level="L3",
        country_code="JP",
        currency_code="JPY",
        salaries=[_salary(9000000, "JPY")],  # 9,000,000 JPY = 60,300 USD
    )
    _add(
        session,
        "ACME-00003",
        first_name="Grace",
        last_name="Osei",
        department="Sales",
        level="L2",
        country_code="US",
        currency_code="USD",
        salaries=[_salary(9500000, "USD")],  # 95,000 USD
    )
    _add(
        session,
        "ACME-00004",
        first_name="Liam",
        last_name="Novak",
        department="Sales",
        level="L4",
        country_code="US",
        currency_code="USD",
        is_active=False,
        salaries=[_salary(11000000, "USD")],  # 110,000 USD
    )
    # No salary record at all: a future hire must still be listed.
    _add(
        session,
        "ACME-00005",
        first_name="Mei",
        last_name="Chen",
        department="Design",
        level="L1",
        country_code="US",
        currency_code="USD",
        hire_date=date(2026, 6, 1),
    )
    return session


def _codes(body) -> list[str]:
    return [item["employee_code"] for item in body["items"]]


def test_list_returns_every_employee_with_a_total(client, org):
    body = client.get("/api/employees").json()

    assert body["total"] == 5
    assert len(body["items"]) == 5


def test_list_includes_employees_without_salary_history(client, org):
    body = client.get("/api/employees").json()

    entry = next(i for i in body["items"] if i["employee_code"] == "ACME-00005")
    assert entry["current_salary"] is None


def test_list_reports_salary_in_local_currency_and_usd(client, org):
    body = client.get("/api/employees?search=Tanaka").json()

    salary = body["items"][0]["current_salary"]
    assert salary["amount_minor"] == 9000000
    assert salary["currency_code"] == "JPY"
    assert salary["formatted"] == "9,000,000 JPY"
    # 9,000,000 JPY at 0.0067 = 60,300.00 USD
    assert salary["usd_amount_minor"] == 6030000


def test_filter_by_department(client, org):
    body = client.get("/api/employees?department=Sales").json()

    assert body["total"] == 2
    assert set(_codes(body)) == {"ACME-00003", "ACME-00004"}


def test_filter_by_level(client, org):
    body = client.get("/api/employees?level=L5").json()

    assert _codes(body) == ["ACME-00001"]


def test_filter_by_country(client, org):
    body = client.get("/api/employees?country_code=US").json()

    assert body["total"] == 3


def test_filter_by_active_status(client, org):
    body = client.get("/api/employees?is_active=false").json()

    assert _codes(body) == ["ACME-00004"]


def test_filters_combine(client, org):
    body = client.get("/api/employees?department=Sales&is_active=true").json()

    assert _codes(body) == ["ACME-00003"]


def test_search_matches_name_case_insensitively(client, org):
    body = client.get("/api/employees?search=menon").json()

    assert _codes(body) == ["ACME-00001"]


def test_search_matches_employee_code(client, org):
    body = client.get("/api/employees?search=ACME-00003").json()

    assert _codes(body) == ["ACME-00003"]


def test_sort_by_salary_compares_in_usd_not_local_amounts(client, org):
    """The point of normalising: 9,000,000 JPY must not outrank 110,000 USD."""
    body = client.get("/api/employees?sort=salary_desc").json()

    # 110,000 > 95,000 > 72,000 > 60,300 USD, then the employee with no salary.
    assert _codes(body) == [
        "ACME-00004",
        "ACME-00003",
        "ACME-00001",
        "ACME-00002",
        "ACME-00005",
    ]


def test_sort_by_name(client, org):
    body = client.get("/api/employees?sort=name_asc").json()

    assert _codes(body)[0] == "ACME-00005"  # Chen


def test_sort_by_hire_date(client, org):
    body = client.get("/api/employees?sort=hire_date_desc").json()

    assert _codes(body)[0] == "ACME-00005"  # hired 2026-06-01


def test_unknown_sort_key_is_rejected(client, org):
    response = client.get("/api/employees?sort=salary; DROP TABLE employees")

    assert response.status_code == 422


def test_pagination_returns_the_requested_page(client, org):
    first = client.get("/api/employees?sort=code_asc&page=1&page_size=2").json()
    second = client.get("/api/employees?sort=code_asc&page=2&page_size=2").json()

    assert _codes(first) == ["ACME-00001", "ACME-00002"]
    assert _codes(second) == ["ACME-00003", "ACME-00004"]
    assert first["total"] == 5
    assert first["page"] == 1
    assert first["page_size"] == 2


def test_page_beyond_the_end_is_empty_but_valid(client, org):
    body = client.get("/api/employees?page=99&page_size=25").json()

    assert body["items"] == []
    assert body["total"] == 5


def test_page_size_is_capped(client, org):
    response = client.get("/api/employees?page_size=5000")

    assert response.status_code == 422


def test_as_of_excludes_future_dated_salaries(client, session: Session, currencies):
    _add(
        session,
        "ACME-00100",
        salaries=[
            Salary(
                amount_minor=100000000,
                currency_code="INR",
                effective_from=date(2021, 1, 1),
                reason="initial",
            ),
            Salary(
                amount_minor=200000000,
                currency_code="INR",
                effective_from=date(2025, 1, 1),
                reason="promotion",
            ),
        ],
    )

    body = client.get("/api/employees?as_of=2024-01-01").json()

    assert body["items"][0]["current_salary"]["amount_minor"] == 100000000
