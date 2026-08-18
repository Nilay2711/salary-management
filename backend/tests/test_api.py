"""API contract tests.

Exercised through the real FastAPI app against an in-memory database, so
routing, validation, serialisation and the money conversion are all covered
end to end.
"""

from datetime import date

from sqlalchemy.orm import Session

from app.models import Employee, Salary


def _employee(
    session: Session,
    code: str = "ACME-00001",
    currency_code: str = "INR",
    hire_date: date = date(2021, 4, 1),
    salaries: list[Salary] | None = None,
) -> Employee:
    employee = Employee(
        employee_code=code,
        first_name="Asha",
        last_name="Menon",
        email=f"{code.lower()}@acme.example",
        department="Engineering",
        level="L4",
        country_code="IN",
        currency_code=currency_code,
        hire_date=hire_date,
        is_active=True,
    )
    employee.salaries = salaries if salaries is not None else []
    session.add(employee)
    session.commit()
    return employee


def _salary(
    amount_minor: int,
    effective_from: date,
    currency_code: str = "INR",
    reason: str = "annual_review",
) -> Salary:
    return Salary(
        amount_minor=amount_minor,
        currency_code=currency_code,
        effective_from=effective_from,
        reason=reason,
    )


def test_health_reports_ok(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_get_employee_returns_current_salary_and_history(
    client, session: Session, currencies
):
    _employee(
        session,
        salaries=[
            _salary(120000000, date(2021, 4, 1), reason="initial"),
            _salary(138000000, date(2022, 4, 1)),
            _salary(165000000, date(2023, 7, 1), reason="promotion"),
        ],
    )

    response = client.get("/api/employees/ACME-00001?as_of=2024-01-01")

    assert response.status_code == 200
    body = response.json()
    assert body["employee_code"] == "ACME-00001"
    assert body["full_name"] == "Asha Menon"
    assert body["department"] == "Engineering"
    assert body["current_salary"]["amount_minor"] == 165000000
    assert body["current_salary"]["formatted"] == "1,650,000.00 INR"
    # Newest first: history is read top-down by a human.
    assert [item["amount_minor"] for item in body["salary_history"]] == [
        165000000,
        138000000,
        120000000,
    ]


def test_get_employee_excludes_future_dated_salary_from_current(
    client, session: Session, currencies
):
    _employee(
        session,
        salaries=[
            _salary(120000000, date(2021, 4, 1), reason="initial"),
            _salary(165000000, date(2025, 1, 1), reason="promotion"),
        ],
    )

    response = client.get("/api/employees/ACME-00001?as_of=2024-01-01")

    assert response.json()["current_salary"]["amount_minor"] == 120000000


def test_get_employee_without_salary_history_returns_null_current(
    client, session: Session, currencies
):
    _employee(session)

    response = client.get("/api/employees/ACME-00001?as_of=2024-01-01")

    assert response.status_code == 200
    assert response.json()["current_salary"] is None


def test_get_unknown_employee_returns_404(client, session: Session, currencies):
    response = client.get("/api/employees/ACME-99999")

    assert response.status_code == 404


def test_record_salary_change_appends_row_and_moves_current(
    client, session: Session, currencies
):
    _employee(
        session,
        salaries=[_salary(120000000, date(2021, 4, 1), reason="initial")],
    )

    response = client.post(
        "/api/employees/ACME-00001/salaries",
        json={
            "amount": "1380000.00",
            "currency_code": "INR",
            "effective_from": "2022-04-01",
            "reason": "annual_review",
        },
    )

    assert response.status_code == 201
    assert response.json()["amount_minor"] == 138000000

    detail = client.get("/api/employees/ACME-00001?as_of=2022-12-01").json()
    assert detail["current_salary"]["amount_minor"] == 138000000
    # Append-only: the original row is still there.
    assert len(detail["salary_history"]) == 2


def test_record_salary_change_converts_using_currency_exponent(
    client, session: Session, currencies
):
    """End-to-end proof that the minor-unit exponent is honoured.

    JPY has no minor unit, so 5,000,000 yen must store as 5000000, not
    500000000. A hardcoded /100 anywhere in the stack fails here.
    """
    _employee(session, code="ACME-00002", currency_code="JPY")

    response = client.post(
        "/api/employees/ACME-00002/salaries",
        json={
            "amount": "5000000",
            "currency_code": "JPY",
            "effective_from": "2023-01-01",
            "reason": "initial",
        },
    )

    assert response.status_code == 201
    assert response.json()["amount_minor"] == 5000000
    assert response.json()["formatted"] == "5,000,000 JPY"


def test_record_salary_change_rejects_non_positive_amount(
    client, session: Session, currencies
):
    _employee(session)

    response = client.post(
        "/api/employees/ACME-00001/salaries",
        json={
            "amount": "0",
            "currency_code": "INR",
            "effective_from": "2022-04-01",
            "reason": "annual_review",
        },
    )

    assert response.status_code == 422


def test_record_salary_change_rejects_date_before_hire_date(
    client, session: Session, currencies
):
    _employee(session, hire_date=date(2021, 4, 1))

    response = client.post(
        "/api/employees/ACME-00001/salaries",
        json={
            "amount": "1200000.00",
            "currency_code": "INR",
            "effective_from": "2020-01-01",
            "reason": "initial",
        },
    )

    assert response.status_code == 400
    assert "hire date" in response.json()["detail"].lower()


def test_record_salary_change_rejects_unknown_currency(
    client, session: Session, currencies
):
    _employee(session)

    response = client.post(
        "/api/employees/ACME-00001/salaries",
        json={
            "amount": "1200000.00",
            "currency_code": "XYZ",
            "effective_from": "2022-04-01",
            "reason": "annual_review",
        },
    )

    assert response.status_code == 400
    assert "currency" in response.json()["detail"].lower()


def test_record_salary_change_rejects_unknown_reason(
    client, session: Session, currencies
):
    _employee(session)

    response = client.post(
        "/api/employees/ACME-00001/salaries",
        json={
            "amount": "1200000.00",
            "currency_code": "INR",
            "effective_from": "2022-04-01",
            "reason": "because_i_said_so",
        },
    )

    assert response.status_code == 422


def test_record_salary_change_for_unknown_employee_returns_404(
    client, session: Session, currencies
):
    response = client.post(
        "/api/employees/ACME-99999/salaries",
        json={
            "amount": "1200000.00",
            "currency_code": "INR",
            "effective_from": "2022-04-01",
            "reason": "annual_review",
        },
    )

    assert response.status_code == 404


def test_promotion_can_move_the_employee_to_a_new_level(
    client, session: Session, currencies
):
    """A promotion that leaves the level untouched is incoherent data.

    The salary record would say 'promotion' while the employee record still
    reads L4, and every level-based analytic would be wrong.
    """
    _employee(session)

    response = client.post(
        "/api/employees/ACME-00001/salaries",
        json={
            "amount": "1650000.00",
            "currency_code": "INR",
            "effective_from": "2023-07-01",
            "reason": "promotion",
            "new_level": "L5",
        },
    )

    assert response.status_code == 201
    assert client.get("/api/employees/ACME-00001").json()["level"] == "L5"


def test_salary_change_without_a_new_level_leaves_the_level_alone(
    client, session: Session, currencies
):
    _employee(session)

    client.post(
        "/api/employees/ACME-00001/salaries",
        json={
            "amount": "1380000.00",
            "currency_code": "INR",
            "effective_from": "2022-04-01",
            "reason": "annual_review",
        },
    )

    assert client.get("/api/employees/ACME-00001").json()["level"] == "L4"


def test_salary_change_rejects_an_unknown_level(client, session: Session, currencies):
    _employee(session)

    response = client.post(
        "/api/employees/ACME-00001/salaries",
        json={
            "amount": "1380000.00",
            "currency_code": "INR",
            "effective_from": "2022-04-01",
            "reason": "promotion",
            "new_level": "L99",
        },
    )

    assert response.status_code == 422


def test_amount_accepts_thousands_separators(client, session: Session, currencies):
    """HR types what they see: "1,380,000.00", copied from a payslip or a screen.

    Rejecting a comma with a decimal_parsing error is technically correct and
    useless to the person typing it.
    """
    _employee(session)

    response = client.post(
        "/api/employees/ACME-00001/salaries",
        json={
            "amount": "1,380,000.00",
            "currency_code": "INR",
            "effective_from": "2022-04-01",
            "reason": "annual_review",
        },
    )

    assert response.status_code == 201
    assert response.json()["amount_minor"] == 138000000


def test_amount_accepts_surrounding_whitespace(client, session: Session, currencies):
    _employee(session)

    response = client.post(
        "/api/employees/ACME-00001/salaries",
        json={
            "amount": "  1380000.00 ",
            "currency_code": "INR",
            "effective_from": "2022-04-01",
            "reason": "annual_review",
        },
    )

    assert response.status_code == 201


def test_amount_still_rejects_nonsense(client, session: Session, currencies):
    _employee(session)

    response = client.post(
        "/api/employees/ACME-00001/salaries",
        json={
            "amount": "not a number",
            "currency_code": "INR",
            "effective_from": "2022-04-01",
            "reason": "annual_review",
        },
    )

    assert response.status_code == 422


def test_backdated_correction_is_allowed(client, session: Session, currencies):
    """HR issues corrections dated in the past; the ledger accepts them."""
    _employee(
        session,
        salaries=[_salary(120000000, date(2022, 4, 1), reason="initial")],
    )

    response = client.post(
        "/api/employees/ACME-00001/salaries",
        json={
            "amount": "1250000.00",
            "currency_code": "INR",
            "effective_from": "2021-06-01",
            "reason": "market_adjustment",
        },
    )

    assert response.status_code == 201
    detail = client.get("/api/employees/ACME-00001?as_of=2023-01-01").json()
    # The correction predates the initial row, so current salary is unchanged.
    assert detail["current_salary"]["amount_minor"] == 120000000
    assert len(detail["salary_history"]) == 2
