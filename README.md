# Salary Management

Web-based salary management for an HR manager running compensation for 10,000 employees
across 10 countries, replacing a spreadsheet workflow.

**Live:** https://salary-management-3mvr.onrender.com
**Demo video:** https://docs.google.com/videos/d/1sA7VtRTiBGoSi6klQKjrli08wH-H6xjTnKQ_6L3ZO2M/play?usp=sharing

> The deployment runs on Render's free tier and sleeps after 15 minutes of inactivity. The
> first request after that takes around 50 seconds while the container starts. The filesystem
> is ephemeral, so the database is recreated from the seed script on each cold start — every
> visitor sees the same 10,000-employee dataset, and salary changes recorded through the UI do
> not survive a restart.

## What it does

- **Employee directory** — 10,000 employees, with search, filtering by department, level,
  country and status, and sorting including by salary normalised to a base currency. All
  filtering, sorting and pagination happens in SQL.
- **Employee detail** — current compensation and the full effective-dated salary history, with
  each record's reason and date.
- **Record a salary change** — amount, effective date, reason, and an optional level change so a
  promotion stays coherent. Backdated corrections are accepted.
- **Compensation analytics** — headcount and annual payroll, median and quartiles by department,
  level or country, all compared in USD.
- **Pay band outliers** — employees paid outside the P10–P90 band for their department and level,
  ordered by how far outside they sit.

## Stack

| Layer | Choice | Why |
|---|---|---|
| Backend | Python, FastAPI, SQLAlchemy 2.0 | Least code for a typed API; OpenAPI docs come free |
| Database | SQLite | No server to install; a reviewer can clone and run |
| Frontend | React 19, TypeScript, Vite, Mantine | One component library covering tables, forms and charts |
| Tests | pytest, Vitest | 105 tests, full suite under 10 seconds |
| Deployment | Docker, Render | One image serving API and UI from a single origin |

## Running it

Requires Python 3.11+ and Node 18+.

```bash
# backend
python -m venv .venv
source .venv/bin/activate           # Windows: .\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt

cd backend
python seed.py                      # 10,000 employees, ~0.6s
python -m uvicorn app.main:app --reload
```

```bash
# frontend, in a second terminal
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Interactive API docs are at `http://127.0.0.1:8000/docs`.

Reset the data at any time by rerunning `python seed.py`; it drops and recreates every table.
`python seed.py --employees 500 --seed 7` gives a smaller, different, still reproducible
organisation.

### Tests

```bash
cd backend && python -m pytest      # 82 tests
cd frontend && npm test             # 23 tests
```

### Docker

```bash
docker build -t salary-management .
docker run -p 8000:8000 salary-management
```

Serves the API and the built UI on `http://localhost:8000`.

## Architecture

```
backend/
├─ app/
│  ├─ main.py       FastAPI app, router wiring, static assets
│  ├─ db.py         engine, session factory, declarative base
│  ├─ models.py     ORM: currencies, employees, salaries
│  ├─ money.py      exact money handling — no framework, no database
│  ├─ enums.py      fixed taxonomies
│  ├─ schemas.py    request and response contracts
│  ├─ queries.py    read queries: current salary, list, analytics
│  ├─ services.py   business rules — no HTTP
│  └─ routers/      employees, analytics, meta
├─ tests/
└─ seed.py          deterministic 10,000-employee generator

frontend/src/
├─ api.ts           typed client mirroring the Pydantic schemas
├─ format.ts        base-currency display formatting
└─ components/      directory, drawer, salary form, analytics, outliers
```

`money.py` and `services.py` contain no framework or database code, so they are tested as plain
function calls with no fixtures. Routers parse, delegate and serialise. SQL lives in `queries.py`.

## Design decisions

Full reasoning, alternatives rejected and trade-offs accepted are in
[docs/design-notes.md](docs/design-notes.md). The four that shape everything else:

**Money is stored as integer minor units.** Floating point cannot represent decimal fractions
exactly and the error compounds across aggregation, so rounding at the end does not save you.
The minor-unit exponent is held per currency rather than assumed to be 2 — JPY has no minor
unit, KWD has three — and both are present in the seeded data so the behaviour is exercised by
the running system.

**Salary history is effective-dated and append-only.** `employees` has no salary column. A raise
inserts a row; nothing is updated. That is what makes "when was their last raise" and "what did
we pay last year" answerable, and it produces an audit trail for free. The cost is resolving
latest-per-employee in queries, which a window function and one index handle.

**Currency is normalised at read time.** Salaries are stored in the currency the employee is
actually paid in, because that is the fact; the base-currency figure is a derived view. FX rates
are integers scaled by 10⁶ so conversion is exact in SQL as well as in Python.

**`as_of` is always an explicit parameter.** `date.today()` appears once, at the API boundary.
Nothing deeper reads the clock, which keeps tests deterministic and makes future-dated raises
work for free.

## Performance

10,000 employees, 26,466 salary records, measured locally:

| Operation | Time |
|---|---|
| Employee list, first page | 73 ms |
| List sorted by salary in USD | 81 ms |
| List filtered by department | 94 ms |
| Organisation overview | 56 ms |
| Distribution by department | 60 ms |
| Pay band outliers | 98 ms |
| Seed 10,000 employees | 0.6 s |

Nothing loads the full employee set into memory. Query plans, the two queries that needed
restructuring to get here, and the known ceilings are in the design notes.

The deployed instance responds in roughly 0.7–1.8s per request. That is network round-trip plus a
shared-CPU free tier, not query time — the same queries against the same dataset take under
100ms on a local machine.

## Documentation

- [Requirements](docs/requirements.md) — goal, scope, and what is deliberately excluded
- [Design notes](docs/design-notes.md) — decisions, trade-offs, schema, performance
- [Clarifications](docs/clarifications.md) — questions asked before building, and the answers
- [AI usage](docs/ai-usage.md) — how AI tools were used, and where judgment overrode them

## Deliberately not built

Reasoning for each is in the requirements document.

- Authentication and role-based access — a single HR-manager persona, assumed authenticated
- Payroll processing, payslips, tax and deductions — a separate domain
- Bonus, equity and allowances — base salary only, so comparison stays consistent
- Historical FX rates — a current-rate table; point-in-time conversion triples the model
- Excel or CSV import — the seed script covers the data volume
- Creating, editing or deleting employees — onboarding is an HRIS concern, not salary management
- Database migrations — the seed script owns the schema; the database is generated, never
  hand-edited
