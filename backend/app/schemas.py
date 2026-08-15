"""Request and response contracts.

Monetary values leave the API as integer minor units plus a preformatted
display string. No decimal or floating-point amount is exposed: a float in
JSON would undo the exactness the storage model exists to guarantee.
"""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.enums import Department, Level, SalaryChangeReason


class SalaryOut(BaseModel):
    """One salary record as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    amount_minor: int
    currency_code: str
    formatted: str
    effective_from: date
    reason: SalaryChangeReason


class EmployeeSummary(BaseModel):
    """Employee fields shared by the detail view and the list view."""

    model_config = ConfigDict(from_attributes=True)

    employee_code: str
    full_name: str
    email: str
    department: Department
    level: Level
    country_code: str
    currency_code: str
    hire_date: date
    is_active: bool


class EmployeeDetail(EmployeeSummary):
    """An employee with their current salary and full history.

    `current_salary` is null for an employee with no salary record on or
    before the requested date, which is a real state for a future hire.
    """

    current_salary: SalaryOut | None
    salary_history: list[SalaryOut]


class SalaryChangeIn(BaseModel):
    """A request to record a new salary.

    `amount` is a decimal in major units, e.g. "165000.00". It is converted to
    minor units server-side using the currency's own exponent, so callers never
    need to know how many decimal places a currency has. Send it as a JSON
    string to avoid any float representation in transit.
    """

    amount: Decimal = Field(gt=0, description="Amount in major units, e.g. '165000.00'")
    currency_code: str = Field(min_length=3, max_length=3)
    effective_from: date
    reason: SalaryChangeReason
