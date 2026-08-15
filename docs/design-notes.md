# Design Notes

Design decisions behind the salary management system, with the alternatives considered
and the trade-offs accepted. Each decision follows the same shape: what was decided,
why, what was rejected, and what it costs.

---

## 1. Money is stored as integer minor units

**Decision.** Every monetary value is an `INTEGER` count of the currency's smallest unit.
`$85,000.11` is stored as `8500011`. Division happens once, at the display boundary.

**Why.** Floating-point cannot represent most decimal fractions exactly, and the error
compounds across aggregation. Summing 10,000 salaries as floats produces a total that has
drifted, and rounding at the end does not fix it — by then the accumulated error can already
exceed half a minor unit. `SUM()` over `INTEGER` in SQLite is exact; over `REAL` it drifts
inside the database, where it is invisible.

**Rejected.**
- `FLOAT` / `REAL` — inexact, and rounding at the end masks rather than prevents the error.
- `DECIMAL` — correct in MySQL and PostgreSQL, but SQLite has no native decimal type and
  would fall back to text or float storage. Integers are exact in every engine, so this
  choice stays portable.

**Trade-off accepted.** Amounts must be converted at the API and UI boundaries rather than
read directly. That is one helper function in `money.py` and it is the correct place for
presentation logic to live anyway.

---

## 2. The minor-unit exponent belongs to the currency, not to a constant

**Decision.** The `currencies` table stores `minor_unit_exponent` per currency. Parsing and
formatting read it. No `/ 100` appears anywhere in the codebase.

**Why.** Minor units are not universally hundredths. JPY has no minor unit at all — ¥5,000,000
is `5000000`, not `500000000`. KWD, BHD, and TND use three decimals. A hardcoded `100` makes
every yen salary wrong by a factor of 100, and the bug is silent because the number still
looks plausible.

**Rejected.** A module-level `MINOR_UNITS = 100` constant. It works until the first
non-decimal currency, which for a multi-country organisation is immediately.

**Trade-off accepted.** One extra column and one lookup on format. JPY is included in the
seed data deliberately so this behaviour is exercised by the running system and its tests,
not just asserted in a document.

---

## 3. Currency is normalised at read time, not at write time

**Decision.** Each salary is stored in the currency the employee is actually paid in.
Conversion to the base currency (USD) happens when comparing or aggregating.

**Why.** The local amount is the fact — it is what the contract says and what the employee
receives. A base-currency figure is a derived view whose correctness depends on a rate that
changes over time. Store facts, derive views. Converting on write destroys the original, and
every subsequent rate correction silently rewrites historical records.

**Rate direction is named explicitly.** The rate is USD per unit of the currency: how many USD
one unit buys. INR is `0.012`. Names like `rate` or `fx_rate` are ambiguous about direction, and
inverted conversion is the second most common money bug after floats.

**Rate storage was revised during the build.** The rate was first stored as text and parsed to
`Decimal` in Python, since SQLite has no exact decimal type. That held until sorting and
aggregating salaries across currencies had to happen in SQL — text cannot take part in
arithmetic without a `CAST(... AS REAL)`, which is precisely the float the design excludes. The
column is now `usd_rate_micros`, an integer scaled by 10⁶: exact in SQL arithmetic, exact
returning to Python as `Decimal(micros) / 1_000_000`, and finer than any published FX rate.

**Rejected.** Storing a pre-converted `usd_amount_minor` alongside the local amount. It is
faster to query and immediately becomes stale, giving two numbers that disagree and no rule
for which one wins.

**Trade-off accepted.** Analytics queries carry a join and a multiplication. Because rates
are static and the currency table is tiny, the cost is negligible at this scale. A converted
total may differ from the sum of individually converted parts by a few minor units; that is
inherent to currency conversion, and rounding is applied once, at the point the figure is
produced.

---

## 4. Salary history is effective-dated and append-only

**Decision.** `employees` has no salary column. The `salaries` table holds one immutable row
per compensation event — amount, currency, `effective_from`, reason. A raise inserts a row.
Nothing is ever updated.

**Why.** `UPDATE employees SET salary = ...` destroys the past. HR could not then answer
"what were they paid last year", "when was their last raise", or "who has not had a raise in
18 months" — and those are exactly the questions this system exists to answer. Append-only
storage also produces an audit trail for free, which compensation data requires.

Current salary therefore becomes a query: the most recent row per employee with
`effective_from <= as_of`, resolved with a window function
(`ROW_NUMBER() OVER (PARTITION BY employee_id ORDER BY effective_from DESC)`).

**Rejected.** A mutable `current_salary_minor` column on `employees` as the source of truth.
Simpler to read, but it cannot answer any historical question and loses the audit trail.

**Trade-off accepted.** Every list and analytics query must resolve latest-per-employee
instead of reading a column. At roughly 10,000 employees and ~30,000 salary rows, the window
function runs in single-digit milliseconds given the
`(employee_id, effective_from DESC)` index. If that ceases to hold, the upgrade path is to
denormalise `current_salary_minor` onto `employees`, maintained on write, with the
effective-dated table remaining the source of truth. This is deliberately not done now —
the measurement does not justify it.

---

## 5. `as_of` is an explicit parameter, never `date.today()` inside logic

**Decision.** Every function that resolves current salary takes an `as_of: date` argument.
Today's date is supplied only at the API boundary.

**Why.** Tests must be deterministic and free of wall-clock dependencies. A `date.today()`
call buried in a query makes future-dated raises untestable without mocking the clock, and
produces tests that pass today and fail next January. Passing the date in makes time an
input — dependency injection in its cheapest form.

**Bonus.** Future-dated raises, a genuine HR need, come for free: a row with a future
`effective_from` simply is not current yet.

**Trade-off accepted.** One extra parameter threaded through the query layer.

---

## 6. Layering: thin routers, framework-free logic, no speculative abstraction

**Decision.**

```
backend/
├─ app/
│  ├─ main.py         # FastAPI app, wiring
│  ├─ db.py           # engine, session factory
│  ├─ models.py       # SQLAlchemy ORM tables
│  ├─ schemas.py      # Pydantic request/response contracts
│  ├─ money.py        # minor units, conversion, formatting
│  ├─ queries.py      # SQL for listing and analytics
│  ├─ services.py     # salary change rules, outlier detection
│  └─ routers/        # employees.py, analytics.py
├─ tests/
└─ seed.py
```

**Why.** `money.py` and `services.py` contain no framework and no database code, so they are
testable with plain function calls and no fixtures — which is what makes the suite fast.
Routers parse, delegate, and return. This is the separation of business logic, data access,
and presentation that the requirements commit to.

**Rejected.** Repository classes behind interfaces, a service registry, and a
dependency-injection container. There is one implementation of each concern and one database.
An abstraction with a single implementation is cost with no benefit, and it obscures the code
it claims to organise.

**Trade-off accepted.** Swapping the persistence layer would mean editing `queries.py`
directly rather than adding an adapter. Given SQLAlchemy already abstracts the SQL dialect
and `DATABASE_URL` already abstracts the engine, that scenario is well covered without a
hand-rolled port.

---

## Schema

```
currencies
  code                TEXT     PK        -- 'USD', 'INR', 'JPY'
  name                TEXT
  minor_unit_exponent INTEGER            -- 2, 2, 0
  usd_rate_micros     INTEGER            -- 1000000, 12000, 6700 (USD per unit x 10^6)

employees
  id             INTEGER  PK             -- surrogate key, never shown in the UI
  employee_code  TEXT     UNIQUE         -- 'ACME-00001', human-facing
  first_name     TEXT
  last_name      TEXT
  email          TEXT     UNIQUE
  department     TEXT                    -- fixed taxonomy
  level          TEXT                    -- 'L1'..'L6'
  country_code   TEXT                    -- ISO-3166 alpha-2
  currency_code  TEXT     FK -> currencies.code
  hire_date      DATE
  is_active      BOOLEAN

salaries
  id             INTEGER  PK
  employee_id    INTEGER  FK -> employees.id
  amount_minor   INTEGER                 -- annual gross base, minor units
  currency_code  TEXT     FK -> currencies.code
  effective_from DATE
  reason         TEXT                    -- initial | annual_review | promotion | market_adjustment
  created_at     TIMESTAMP
```

Two details worth noting. `employee_code` is separate from `id` because HR needs a stable
human-readable identifier and a database surrogate key should never surface in a UI. And
`currency_code` appears on `salaries` as well as `employees`: an employee who relocates
changes currency, and historical rows must retain the currency they were actually paid in.

`department`, `level`, and `country_code` are stored as `TEXT` and validated against Python
enums at the API boundary rather than through lookup tables. The requirements assume these
taxonomies are fixed, so three join tables would add joins without adding capability.

```mermaid
erDiagram
    CURRENCIES {
        string  code PK
        string  name
        int     minor_unit_exponent
        int     usd_rate_micros
    }
    EMPLOYEES {
        int     id PK
        string  employee_code UK
        string  first_name
        string  last_name
        string  email UK
        string  department
        string  level
        string  country_code
        string  currency_code FK
        date    hire_date
        bool    is_active
    }
    SALARIES {
        int     id PK
        int     employee_id FK
        int     amount_minor
        string  currency_code FK
        date    effective_from
        string  reason
        datetime created_at
    }
    CURRENCIES ||--o{ EMPLOYEES : "paid in"
    CURRENCIES ||--o{ SALARIES  : "denominated in"
    EMPLOYEES  ||--o{ SALARIES  : "has history"
```

---

## Indexes

```sql
CREATE INDEX ix_salaries_employee_effective ON salaries(employee_id, effective_from DESC);
CREATE INDEX ix_employees_department        ON employees(department);
CREATE INDEX ix_employees_country           ON employees(country_code);
CREATE INDEX ix_employees_dept_level        ON employees(department, level);
```

`ix_salaries_employee_effective` is the one that matters. It is what makes
latest-salary-per-employee cheap, and the effective-dated design does become slow without it.
`ix_employees_dept_level` serves band-outlier analytics, which groups by exactly that pair.

**Name search.** `LIKE '%smith%'` cannot use an index — a leading wildcard forces a scan.
On 10,000 rows that scan costs a few milliseconds, so it is accepted as-is. SQLite FTS5 is
the answer at roughly ten times this data volume, and is not built now.

---

## Performance approach

- All filtering, sorting, pagination, and aggregation is expressed in SQL. The application
  never loads the full employee set into memory.
- Percentiles for median, P25, P75, and the P10–P90 outlier band are computed in SQL using
  window functions rather than in Python.
- The target is roughly 200ms or less for list and analytics endpoints on the seeded dataset.
  Query plans are checked with `EXPLAIN QUERY PLAN` where a query is non-trivial.

### Cross-currency comparison in SQL

Sorting or aggregating by salary requires converting to the base currency, which needs both
the FX rate and the difference in minor-unit exponents. Doing that in Python would mean
loading every row. The conversion is therefore an integer SQL expression:

```
value = amount_minor * usd_rate_micros * 10^(MAX_EXPONENT - minor_unit_exponent)
```

Scaling every currency *up* to a common exponent avoids division, so the expression stays
integer with no `CAST(... AS REAL)` anywhere. The result is USD scaled by a constant factor,
which orders and sums correctly; it is divided back down once, at display.

### Measured

10,000 employees, 26,466 salary records, page size 25, median of five runs:

| Query | Time |
|---|---|
| Unfiltered first page | 73 ms |
| Sorted by salary in USD | 81 ms |
| Filtered by department (3,318 matches) | 94 ms |
| Name search (328 matches) | 100 ms |
| Deep page (offset 7,475) | 96 ms |
| Filter and sort combined | 95 ms |

Plans confirm `ix_salaries_employee_effective` serves the window function and
`ix_employees_department` serves the department filter. The single-employee lookup is a direct
index seek.

Analytics over the same dataset:

| Endpoint | Time |
|---|---|
| Organisation overview | 56 ms |
| Distribution by department | 60 ms |
| Distribution by country | 57 ms |
| Band outliers (limit 50) | 98 ms |

Two of these needed restructuring to get there, and both are worth recording:

* **Overview** first issued three queries — the aggregate, then a distinct count of countries,
  then of currencies — each rebuilding the whole valued set. Folding the distinct counts into
  the single aggregate took it from 151 ms to 56 ms.
* **Band outliers** first derived bands with `GROUP BY` and joined them back, which scans the
  valued set twice: 270 ms. Computing the band as a *windowed* aggregate carried alongside each
  row makes it one pass: 98 ms.

### Percentiles

SQLite has no `percentile_cont`. Percentiles use the nearest-rank definition — rank rows within
the group with `ROW_NUMBER()`, count them with `COUNT(*) OVER`, then select the row at
`ceil(p × n)`. The index is computed with integer arithmetic and an explicit `CAST` to integer,
because SQLAlchemy renders `/` as true division and a fractional index matches no rank.

Nearest rank rather than interpolation is a deliberate choice: every percentile reported is a
salary somebody is actually paid, which is easier to defend to an HR manager than an
interpolated figure nobody earns.

**Known ceiling.** Each list request materialises the latest-salary set across all salary rows;
the plan shows SQLite building a transient index over it, which is the bulk of the ~70ms floor.
Well inside target at this size, so it is left alone. If the organisation grew by an order of
magnitude, the fix is to denormalise `current_salary_minor` onto `employees`, maintained on
write, keeping the effective-dated table as the source of truth.

**Pagination.** Offset-based, because HR needs a total count and the ability to jump to a page,
neither of which keyset pagination provides. Offset degrades on very deep pages; measured at
offset 7,475 it does not, so it stays. Keyset would be the answer at a much larger scale, at the
cost of losing page numbers.

## Testing approach

- In-memory SQLite, with a fresh database per test, keeps the suite fast and isolated.
- Seed data uses a fixed random seed, so runs are reproducible.
- No wall-clock or network dependencies; `as_of` dates are passed explicitly.
- `money.py` and `services.py` are tested as plain functions, without a database or HTTP
  client, which is where most of the assertion value sits.
