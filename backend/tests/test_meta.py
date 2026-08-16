"""Tests for the metadata endpoint.

The UI populates its filter controls from here rather than hardcoding lists,
so the taxonomies cannot drift between backend and frontend.
"""

from datetime import date

from sqlalchemy.orm import Session

from app.models import Employee


def _add(session: Session, code: str, country_code: str, currency_code: str) -> None:
    session.add(
        Employee(
            employee_code=code,
            first_name="Test",
            last_name=code,
            email=f"{code.lower()}@acme.example",
            department="Engineering",
            level="L3",
            country_code=country_code,
            currency_code=currency_code,
            hire_date=date(2021, 1, 1),
            is_active=True,
        )
    )
    session.commit()


def test_meta_lists_departments_and_levels(client, currencies):
    body = client.get("/api/meta").json()

    assert "Engineering" in body["departments"]
    assert "Legal" in body["departments"]
    assert body["levels"] == ["L1", "L2", "L3", "L4", "L5", "L6"]


def test_meta_lists_salary_change_reasons(client, currencies):
    body = client.get("/api/meta").json()

    assert "promotion" in body["reasons"]
    assert "annual_review" in body["reasons"]


def test_meta_lists_configured_currencies_with_exponents(client, currencies):
    body = client.get("/api/meta").json()

    jpy = next(c for c in body["currencies"] if c["code"] == "JPY")
    assert jpy["minor_unit_exponent"] == 0
    assert jpy["name"] == "Japanese Yen"


def test_meta_lists_only_countries_that_have_employees(client, session, currencies):
    """Derived from data, not from a hardcoded list of every country."""
    _add(session, "ACME-00001", "IN", "INR")
    _add(session, "ACME-00002", "JP", "JPY")

    body = client.get("/api/meta").json()

    assert body["countries"] == ["IN", "JP"]
