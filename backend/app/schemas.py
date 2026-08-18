"""Request and response contracts.

Monetary values leave the API as integer minor units plus a preformatted
display string. No decimal or floating-point amount is exposed: a float in
JSON would undo the exactness the storage model exists to guarantee.
"""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.enums import Department, GroupDimension, Level, SalaryChangeReason


class SalaryOut(BaseModel):
    """One salary record as returned by the API.

    Both the local amount and its base-currency equivalent are exposed, as
    integer minor units. Local is the fact; USD is the derived view used for
    comparison across countries.
    """

    model_config = ConfigDict(from_attributes=True)

    amount_minor: int
    currency_code: str
    formatted: str
    usd_amount_minor: int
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


class EmployeeListItem(EmployeeSummary):
    """An employee as shown in the directory, with the salary in force."""

    current_salary: SalaryOut | None


class EmployeePage(BaseModel):
    """One page of the employee directory.

    `total` is the count of matching employees, not of the page, so the UI can
    render "1,247 employees match" and offer page numbers.
    """

    items: list[EmployeeListItem]
    total: int
    page: int
    page_size: int


class OrganisationOverview(BaseModel):
    """Headline compensation figures for the whole organisation.

    All monetary values are USD minor units. Covers active employees who have
    a salary record in force on the requested date.
    """

    as_of: date
    employee_count: int
    total_payroll_usd_minor: int
    median_salary_usd_minor: int
    average_salary_usd_minor: int
    country_count: int
    currency_count: int


class DistributionGroup(BaseModel):
    """Pay statistics for one group of a dimension."""

    key: str
    headcount: int
    total_usd_minor: int
    p25_usd_minor: int
    median_usd_minor: int
    p75_usd_minor: int


class Distribution(BaseModel):
    """Pay statistics grouped by department, level or country."""

    as_of: date
    dimension: GroupDimension
    groups: list[DistributionGroup]


class BandOutlier(BaseModel):
    """An employee paid outside the P10-P90 band for their department and level."""

    employee_code: str
    full_name: str
    department: Department
    level: Level
    amount_minor: int
    currency_code: str
    usd_amount_minor: int
    band_low_usd_minor: int
    band_high_usd_minor: int
    position: Literal["below", "above"]
    deviation_usd_minor: int


class BandOutliers(BaseModel):
    as_of: date
    items: list[BandOutlier]


class CurrencyOut(BaseModel):
    """A configured currency. The exponent lets the UI format amounts itself."""

    code: str
    name: str
    minor_unit_exponent: int


class Meta(BaseModel):
    """Taxonomies and currencies the UI needs to build its controls."""

    departments: list[str]
    levels: list[str]
    reasons: list[str]
    countries: list[str]
    currencies: list[CurrencyOut]


class SalaryChangeIn(BaseModel):
    """A request to record a new salary.

    `amount` is a decimal in major units, e.g. "165000.00". It is converted to
    minor units server-side using the currency's own exponent, so callers never
    need to know how many decimal places a currency has. Send it as a JSON
    string to avoid any float representation in transit.

    `new_level` is optional and moves the employee to a new level in the same
    operation. A promotion that leaves the level unchanged would put the salary
    record and the employee record into disagreement.
    """

    amount: Decimal = Field(gt=0, description="Amount in major units, e.g. '165000.00'")
    currency_code: str = Field(min_length=3, max_length=3)
    effective_from: date
    reason: SalaryChangeReason
    new_level: Level | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def strip_grouping_separators(cls, value: object) -> object:
        """Accept "1,380,000.00" as well as "1380000.00".

        HR types what they see on a payslip or copies it off a screen, and
        thousands separators come with it. Rejecting a comma with a
        "decimal_parsing" error is technically correct and useless to the
        person typing.

        Only commas and whitespace are removed, and the full stop is always
        the decimal point. Locales that use a comma as the decimal separator
        are deliberately not guessed at: "1,5" is genuinely ambiguous, and
        silently picking an interpretation would be worse than rejecting it.
        """
        if isinstance(value, str):
            return value.replace(",", "").strip()
        return value
