"""ORM models.

Two decisions are load-bearing here and both are covered by tests:

* Salary is an append-only, effective-dated table rather than a column on
  employees, so history and audit come for free.
* ``usd_per_unit`` is stored as text, not Numeric. SQLite backs Numeric with
  REAL, which would route the rate through binary floating point; text keeps
  it exact and portable.
"""

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app import money


class Currency(Base):
    """A currency, its minor-unit exponent and its rate to the base currency."""

    __tablename__ = "currencies"

    code: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    minor_unit_exponent: Mapped[int] = mapped_column(Integer)
    # Text, not Numeric: see module docstring.
    usd_per_unit: Mapped[str] = mapped_column(String(32))

    def as_money(self) -> money.Currency:
        """Convert to the framework-free money.Currency.

        The dependency points this way on purpose: money.py knows nothing
        about the ORM, which is what lets its tests run without a database.
        """
        return money.Currency(
            code=self.code,
            minor_unit_exponent=self.minor_unit_exponent,
            usd_per_unit=Decimal(self.usd_per_unit),
        )


class Employee(Base):
    """An employee. Deliberately has no salary column."""

    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Human-facing identifier. The surrogate key never surfaces in the UI.
    employee_code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    first_name: Mapped[str] = mapped_column(String(64))
    last_name: Mapped[str] = mapped_column(String(64))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    department: Mapped[str] = mapped_column(String(64), index=True)
    level: Mapped[str] = mapped_column(String(8))
    country_code: Mapped[str] = mapped_column(String(2), index=True)
    currency_code: Mapped[str] = mapped_column(ForeignKey("currencies.code"))
    hire_date: Mapped[date] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(default=True)

    salaries: Mapped[list["Salary"]] = relationship(
        back_populates="employee",
        cascade="all, delete-orphan",
        order_by="Salary.effective_from",
    )

    __table_args__ = (
        # Serves band-outlier analytics, which groups by exactly this pair.
        Index("ix_employees_dept_level", "department", "level"),
    )

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class Salary(Base):
    """One compensation event. Rows are inserted, never updated."""

    __tablename__ = "salaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    amount_minor: Mapped[int] = mapped_column(Integer)
    # Present on the salary as well as the employee: relocation changes
    # currency, and historical rows must keep what the person was actually paid in.
    currency_code: Mapped[str] = mapped_column(ForeignKey("currencies.code"))
    effective_from: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    employee: Mapped["Employee"] = relationship(back_populates="salaries")

    __table_args__ = (
        # The index that makes latest-salary-per-employee cheap. Without it,
        # the effective-dated design does get slow.
        Index("ix_salaries_employee_effective", "employee_id", "effective_from"),
    )
