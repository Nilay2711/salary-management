"""Tests for compensation analytics.

The fixture organisation is deliberately tiny so every percentile can be
checked by hand. Percentiles use the nearest-rank definition, 1-based on
ascending values: index = ceil(p * n).

Engineering, sorted USD: 50k, 60k, 70k, 80k, 90k, 100.5k  (n = 6)
    p25 -> ceil(1.5) = 2nd ->  60k
    p50 -> ceil(3.0) = 3rd ->  70k
    p75 -> ceil(4.5) = 5th ->  90k
Sales, sorted USD: 40k, 60k  (n = 2)
    p25 -> ceil(0.5) = 1st -> 40k
    p50 -> ceil(1.0) = 1st -> 40k
    p75 -> ceil(1.5) = 2nd -> 60k
"""

from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.models import Employee, Salary


def _add(
    session: Session,
    code: str,
    *,
    department: str,
    level: str,
    amount_minor: int | None,
    currency_code: str = "USD",
    country_code: str = "US",
    is_active: bool = True,
) -> Employee:
    employee = Employee(
        employee_code=code,
        first_name="Test",
        last_name=code,
        email=f"{code.lower()}@acme.example",
        department=department,
        level=level,
        country_code=country_code,
        currency_code=currency_code,
        hire_date=date(2020, 1, 1),
        is_active=is_active,
    )
    if amount_minor is not None:
        employee.salaries = [
            Salary(
                amount_minor=amount_minor,
                currency_code=currency_code,
                effective_from=date(2021, 1, 1),
                reason="initial",
            )
        ]
    session.add(employee)
    session.commit()
    return employee


@pytest.fixture
def org(session: Session, currencies):
    for index, thousands in enumerate([50, 60, 70, 80, 90], start=1):
        _add(
            session,
            f"ACME-0000{index}",
            department="Engineering",
            level="L3",
            amount_minor=thousands * 1000 * 100,
        )
    # 15,000,000 JPY at 0.0067 = 100,500 USD. Exercises a zero-exponent
    # currency inside an aggregate.
    _add(
        session,
        "ACME-00006",
        department="Engineering",
        level="L3",
        amount_minor=15_000_000,
        currency_code="JPY",
        country_code="JP",
    )
    _add(session, "ACME-00007", department="Sales", level="L2", amount_minor=4_000_000)
    _add(session, "ACME-00008", department="Sales", level="L2", amount_minor=6_000_000)
    # Excluded: no longer employed.
    _add(
        session,
        "ACME-00009",
        department="Sales",
        level="L2",
        amount_minor=99_900_000,
        is_active=False,
    )
    # Excluded: no salary record yet.
    _add(session, "ACME-00010", department="Design", level="L1", amount_minor=None)
    return session


def _group(body, key):
    return next(g for g in body["groups"] if g["key"] == key)


def test_overview_reports_headcount_and_payroll(client, org):
    body = client.get("/api/analytics/overview?as_of=2024-01-01").json()

    # 8 active employees with a salary; the leaver and the unpaid hire are out.
    assert body["employee_count"] == 8
    # 50 + 60 + 70 + 80 + 90 + 100.5 + 40 + 60 = 550.5k USD
    assert body["total_payroll_usd_minor"] == 55_050_000


def test_overview_median_and_average(client, org):
    body = client.get("/api/analytics/overview?as_of=2024-01-01").json()

    # sorted: 40, 50, 60, 60, 70, 80, 90, 100.5 -> ceil(0.5*8) = 4th = 60k
    assert body["median_salary_usd_minor"] == 6_000_000
    # 550,500 / 8 = 68,812.50
    assert body["average_salary_usd_minor"] == 6_881_250


def test_overview_excludes_inactive_employees(client, org):
    body = client.get("/api/analytics/overview?as_of=2024-01-01").json()

    # The leaver earns 999k; including them would more than double payroll.
    assert body["total_payroll_usd_minor"] == 55_050_000


def test_distribution_by_department(client, org):
    body = client.get(
        "/api/analytics/distribution?dimension=department&as_of=2024-01-01"
    ).json()

    engineering = _group(body, "Engineering")
    assert engineering["headcount"] == 6
    assert engineering["total_usd_minor"] == 45_050_000
    assert engineering["p25_usd_minor"] == 6_000_000
    assert engineering["median_usd_minor"] == 7_000_000
    assert engineering["p75_usd_minor"] == 9_000_000


def test_distribution_handles_small_groups(client, org):
    body = client.get(
        "/api/analytics/distribution?dimension=department&as_of=2024-01-01"
    ).json()

    sales = _group(body, "Sales")
    assert sales["headcount"] == 2
    assert sales["p25_usd_minor"] == 4_000_000
    assert sales["median_usd_minor"] == 4_000_000
    assert sales["p75_usd_minor"] == 6_000_000


def test_distribution_omits_groups_with_no_paid_employees(client, org):
    body = client.get(
        "/api/analytics/distribution?dimension=department&as_of=2024-01-01"
    ).json()

    assert "Design" not in [group["key"] for group in body["groups"]]


def test_distribution_by_country_normalises_currencies(client, org):
    body = client.get(
        "/api/analytics/distribution?dimension=country&as_of=2024-01-01"
    ).json()

    japan = _group(body, "JP")
    assert japan["headcount"] == 1
    # 15,000,000 JPY reported as 100,500.00 USD, not 150,000.00
    assert japan["total_usd_minor"] == 10_050_000


def test_distribution_by_level(client, org):
    body = client.get(
        "/api/analytics/distribution?dimension=level&as_of=2024-01-01"
    ).json()

    assert _group(body, "L3")["headcount"] == 6
    assert _group(body, "L2")["headcount"] == 2


def test_distribution_rejects_unknown_dimension(client, org):
    response = client.get("/api/analytics/distribution?dimension=salary")

    assert response.status_code == 422


def test_outliers_flag_employees_outside_the_band(client, session: Session, currencies):
    """A group of 22: one far below, one far above.

    sorted: 50k, then 100k..119k, then 200k
    p10 -> ceil(2.2) = 3rd  -> 101k
    p90 -> ceil(19.8) = 20th -> 118k
    """
    _add(session, "ACME-00500", department="Finance", level="L4", amount_minor=5_000_000)
    for index, thousands in enumerate(range(100, 120), start=1):
        _add(
            session,
            f"ACME-006{index:02d}",
            department="Finance",
            level="L4",
            amount_minor=thousands * 1000 * 100,
        )
    _add(session, "ACME-00700", department="Finance", level="L4", amount_minor=20_000_000)

    body = client.get("/api/analytics/outliers?as_of=2024-01-01").json()
    flagged = {item["employee_code"]: item for item in body["items"]}

    assert "ACME-00500" in flagged
    assert "ACME-00700" in flagged
    assert flagged["ACME-00500"]["position"] == "below"
    assert flagged["ACME-00700"]["position"] == "above"
    assert flagged["ACME-00500"]["band_low_usd_minor"] == 10_100_000
    assert flagged["ACME-00500"]["band_high_usd_minor"] == 11_800_000


def test_outliers_ignore_groups_too_small_to_have_a_band(
    client, session: Session, currencies
):
    """Two people in a band cannot meaningfully be outliers of each other."""
    _add(session, "ACME-00800", department="Legal", level="L6", amount_minor=1_000_000)
    _add(session, "ACME-00801", department="Legal", level="L6", amount_minor=90_000_000)

    body = client.get("/api/analytics/outliers?as_of=2024-01-01").json()

    assert body["items"] == []


def test_outliers_are_ordered_by_deviation(client, session: Session, currencies):
    _add(session, "ACME-00900", department="People", level="L2", amount_minor=1_000_000)
    for index, thousands in enumerate(range(100, 120), start=1):
        _add(
            session,
            f"ACME-01{index:03d}",
            department="People",
            level="L2",
            amount_minor=thousands * 1000 * 100,
        )
    _add(session, "ACME-00901", department="People", level="L2", amount_minor=15_000_000)

    body = client.get("/api/analytics/outliers?as_of=2024-01-01").json()

    # The 10k-below-band employee deviates further than the 32k-above one.
    assert body["items"][0]["employee_code"] == "ACME-00900"
