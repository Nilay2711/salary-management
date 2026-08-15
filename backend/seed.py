"""Seed the database with a realistic organisation.

Usage:
    python seed.py                      # 10,000 employees into ./salary.db
    python seed.py --employees 500      # smaller dataset
    python seed.py --seed 7             # a different but still reproducible org

Three properties matter here:

* **Deterministic.** A `Random` instance seeded explicitly, never the global
  `random` module, so the same seed always produces the same organisation and a
  reviewer sees exactly the numbers that were demonstrated.
* **Fast.** Rows are inserted with executemany rather than one ORM object at a
  time. At 10,000 employees and roughly 30,000 salary rows that is the
  difference between a couple of seconds and most of a minute.
* **Realistic.** Salaries derive from level, country cost and department, with
  variance, plus a small share of deliberate outliers. Uniform random data would
  make every median identical and leave the analytics with nothing to show.
"""

from __future__ import annotations

import argparse
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from random import Random

from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from app.db import Base, SessionFactory, engine
from app.enums import Department, Level, SalaryChangeReason
from app.models import USD_RATE_SCALE, Currency, Employee, Salary
from app.money import to_minor

# code, name, minor unit exponent, USD per unit as an exact decimal string.
# JPY (exponent 0) and KWD (exponent 3) are included deliberately: they make the
# per-currency exponent visible in real data rather than only in unit tests.
CURRENCIES = [
    ("USD", "US Dollar", 2, "1"),
    ("EUR", "Euro", 2, "1.08"),
    ("GBP", "Pound Sterling", 2, "1.27"),
    ("INR", "Indian Rupee", 2, "0.012"),
    ("JPY", "Japanese Yen", 0, "0.0067"),
    ("SGD", "Singapore Dollar", 2, "0.74"),
    ("AUD", "Australian Dollar", 2, "0.66"),
    ("CAD", "Canadian Dollar", 2, "0.73"),
    ("BRL", "Brazilian Real", 2, "0.19"),
    ("KWD", "Kuwaiti Dinar", 3, "3.26"),
]

# country, currency, cost-of-labour factor relative to the US, hiring weight.
COUNTRIES = [
    ("US", "USD", 1.00, 24),
    ("IN", "INR", 0.28, 30),
    ("GB", "GBP", 0.86, 10),
    ("DE", "EUR", 0.82, 9),
    ("JP", "JPY", 0.74, 7),
    ("SG", "SGD", 0.78, 5),
    ("AU", "AUD", 0.84, 5),
    ("CA", "CAD", 0.80, 5),
    ("BR", "BRL", 0.38, 4),
    ("KW", "KWD", 0.62, 1),
]

# Annual gross base in USD at the midpoint of each level, before country,
# department and individual variance.
LEVEL_BASE_USD = {
    Level.L1: 48_000,
    Level.L2: 68_000,
    Level.L3: 95_000,
    Level.L4: 128_000,
    Level.L5: 172_000,
    Level.L6: 235_000,
}

# Seniority pyramid: most of the organisation sits in the middle.
LEVEL_WEIGHTS = {
    Level.L1: 18,
    Level.L2: 26,
    Level.L3: 24,
    Level.L4: 18,
    Level.L5: 10,
    Level.L6: 4,
}

DEPARTMENT_FACTOR = {
    Department.ENGINEERING: 1.12,
    Department.PRODUCT: 1.08,
    Department.DESIGN: 1.00,
    Department.SALES: 1.02,
    Department.MARKETING: 0.94,
    Department.FINANCE: 0.98,
    Department.PEOPLE: 0.90,
    Department.SUPPORT: 0.78,
    Department.OPERATIONS: 0.86,
    Department.LEGAL: 1.06,
}

DEPARTMENT_WEIGHTS = {
    Department.ENGINEERING: 34,
    Department.PRODUCT: 8,
    Department.DESIGN: 6,
    Department.SALES: 14,
    Department.MARKETING: 7,
    Department.FINANCE: 6,
    Department.PEOPLE: 5,
    Department.SUPPORT: 12,
    Department.OPERATIONS: 5,
    Department.LEGAL: 3,
}

FIRST_NAMES = [
    "Asha", "Rohan", "Mei", "Liam", "Sofia", "Kenji", "Amara", "Noah", "Priya",
    "Lucas", "Yuki", "Elena", "Omar", "Hana", "Diego", "Ingrid", "Arjun", "Chloe",
    "Tomas", "Fatima", "Ravi", "Nadia", "Sean", "Anika", "Marco", "Leila",
    "Ethan", "Sana", "Pablo", "Grace",
]

SURNAMES = [
    "Menon", "Silva", "Tanaka", "Okafor", "Novak", "Fernandes", "Kaur", "Muller",
    "Rossi", "Haddad", "Nakamura", "Dube", "Larsen", "Costa", "Iyer", "Schmidt",
    "Ali", "Petrov", "Nguyen", "Brennan", "Sharma", "Kim", "Dias", "Weber",
    "Osei", "Lopez", "Chen", "Moreau", "Reddy", "Bianchi",
]

# The organisation's history: nobody was hired before this.
FOUNDED = date(2015, 1, 1)
# Fixed reference date so a seeded dataset does not drift with the calendar.
TODAY = date(2026, 1, 1)


def _weighted(rng: Random, weights: dict):
    """Pick one key, weighted. Kept explicit so the RNG draw order is stable."""
    keys = list(weights)
    return rng.choices(keys, weights=[weights[key] for key in keys], k=1)[0]


def _target_usd(rng: Random, level: Level, department: Department, cost_factor: float) -> float:
    """A plausible annual salary in USD for this profile.

    Floats are fine here: this is synthetic data generation, not money
    arithmetic. The value is converted to exact minor units exactly once,
    below, and every calculation after that is integer.
    """
    spread = rng.gauss(1.0, 0.11)
    spread = min(max(spread, 0.74), 1.32)
    amount = LEVEL_BASE_USD[level] * cost_factor * DEPARTMENT_FACTOR[department] * spread

    # 2% of the organisation sits outside the normal band, so outlier
    # detection has something real to find in the demo data.
    roll = rng.random()
    if roll < 0.01:
        amount *= rng.uniform(1.38, 1.55)
    elif roll < 0.02:
        amount *= rng.uniform(0.58, 0.68)

    return amount


def _salary_history(
    rng: Random,
    employee_id: int,
    hire_date: date,
    currency_code: str,
    exponent: int,
    usd_per_unit: Decimal,
    target_usd: float,
    created_at: datetime,
) -> list[dict]:
    """Build one employee's compensation events, oldest first.

    The current salary is `target_usd`; earlier records are back-computed by
    removing each raise, so the history ends where the employee is now.
    """
    money_currency = _money_currency(currency_code, exponent, usd_per_unit)

    years = max((TODAY - hire_date).days // 365, 0)
    raise_count = min(years, rng.randint(0, 4))

    # Built newest-first: start from where the employee is now and walk each
    # raise backwards. A reason describes the record it produced, so the reason
    # drawn with a raise belongs to the newer of the two amounts.
    amounts_usd = [target_usd]
    reasons = []
    for _ in range(raise_count):
        if rng.random() < 0.25:
            step, reason = rng.uniform(1.15, 1.26), SalaryChangeReason.PROMOTION
        else:
            step, reason = rng.uniform(1.04, 1.11), SalaryChangeReason.ANNUAL_REVIEW
        amounts_usd.append(amounts_usd[-1] / step)
        reasons.append(reason)

    # The oldest record is the starting salary, never a raise.
    reasons.append(SalaryChangeReason.INITIAL)

    # Flip both so index 0 is the earliest record.
    amounts_usd.reverse()
    reasons.reverse()

    span = max((TODAY - hire_date).days, 1)
    offsets = sorted(rng.randint(0, span) for _ in range(raise_count))

    rows = []
    for index, (amount_usd, reason) in enumerate(zip(amounts_usd, reasons)):
        effective_from = hire_date if index == 0 else hire_date + timedelta(days=offsets[index - 1])
        local_amount = Decimal(str(round(amount_usd, 2))) / usd_per_unit
        rows.append(
            {
                "employee_id": employee_id,
                "amount_minor": to_minor(local_amount, money_currency),
                "currency_code": currency_code,
                "effective_from": effective_from,
                "reason": reason.value,
                "created_at": created_at,
            }
        )
    return rows


def _money_currency(code: str, exponent: int, usd_per_unit: Decimal):
    from app.money import Currency as MoneyCurrency

    return MoneyCurrency(code=code, minor_unit_exponent=exponent, usd_per_unit=usd_per_unit)


def seed(session: Session, employee_count: int, rng: Random) -> None:
    """Populate currencies, employees and salary history.

    Re-runnable: existing rows are cleared first, so seeding twice leaves one
    dataset rather than two.
    """
    session.execute(delete(Salary))
    session.execute(delete(Employee))
    session.execute(delete(Currency))
    session.commit()

    session.execute(
        insert(Currency),
        [
            {
                "code": code,
                "name": name,
                "minor_unit_exponent": exponent,
                "usd_rate_micros": int(Decimal(rate) * USD_RATE_SCALE),
            }
            for code, name, exponent, rate in CURRENCIES
        ],
    )

    country_weights = {country: weight for country, _, _, weight in COUNTRIES}
    country_meta = {country: (currency, factor) for country, currency, factor, _ in COUNTRIES}
    currency_meta = {code: (exponent, Decimal(rate)) for code, _, exponent, rate in CURRENCIES}

    created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    employee_rows: list[dict] = []
    salary_rows: list[dict] = []

    for index in range(1, employee_count + 1):
        country = _weighted(rng, country_weights)
        currency_code, cost_factor = country_meta[country]
        exponent, usd_per_unit = currency_meta[currency_code]
        department = _weighted(rng, DEPARTMENT_WEIGHTS)
        level = _weighted(rng, LEVEL_WEIGHTS)

        hire_date = FOUNDED + timedelta(days=rng.randint(0, (TODAY - FOUNDED).days - 1))
        first_name = rng.choice(FIRST_NAMES)
        last_name = rng.choice(SURNAMES)

        employee_rows.append(
            {
                "id": index,
                "employee_code": f"ACME-{index:05d}",
                "first_name": first_name,
                "last_name": last_name,
                "email": f"{first_name.lower()}.{last_name.lower()}.{index}@acme.example",
                "department": department.value,
                "level": level.value,
                "country_code": country,
                "currency_code": currency_code,
                "hire_date": hire_date,
                "is_active": rng.random() > 0.04,
            }
        )

        salary_rows.extend(
            _salary_history(
                rng,
                employee_id=index,
                hire_date=hire_date,
                currency_code=currency_code,
                exponent=exponent,
                usd_per_unit=usd_per_unit,
                target_usd=_target_usd(rng, level, department, cost_factor),
                created_at=created_at,
            )
        )

    # executemany: one compiled statement, not one round trip per row.
    session.execute(insert(Employee), employee_rows)
    session.execute(insert(Salary), salary_rows)
    session.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the salary database.")
    parser.add_argument("--employees", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=42, help="RNG seed, for reproducibility")
    args = parser.parse_args()

    # The seed script owns the schema. There is no migration tool by design:
    # the database is generated, never hand-edited, so recreating it is both
    # simpler and safer than evolving it. Anything a reviewer needs is one
    # command away.
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    started = time.perf_counter()
    with SessionFactory() as session:
        seed(session, employee_count=args.employees, rng=Random(args.seed))
        salary_count = session.query(Salary).count()
    elapsed = time.perf_counter() - started

    print(
        f"Seeded {args.employees:,} employees and {salary_count:,} salary records "
        f"in {elapsed:.2f}s (rng seed {args.seed})."
    )


if __name__ == "__main__":
    main()
