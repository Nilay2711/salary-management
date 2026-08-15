# Clarifications

Questions raised before development began, and the guidance received. Recorded here because
the scoping decisions below shaped the requirements document and the data model.

## Questions asked

1. **Salary history** — Should the system maintain effective-dated salary records including
   previous raises and an audit trail, or is the current salary sufficient?
2. **Salary components** — Base salary only, or also bonuses, equity and allowances?
3. **Bulk import** — Since the current process is Excel-based, should HR be able to import
   employee salary data from existing spreadsheets?
4. **Roles** — Is a single HR Manager role sufficient, or is role-based access needed for HR,
   line managers and employees?

Development proceeded on documented assumptions rather than waiting, so the questions were
non-blocking.

## Guidance received

1. **Salary history** — Left to judgment: decide whether historical revisions with effective
   dates are essential, or whether current salary is sufficient for the MVP.
2. **Salary components** — A single base salary figure is fine for the MVP; extending the schema
   is optional.
3. **Bulk import** — No spreadsheet import tool needed. Populating 10,000 employees via a clean
   seed script is acceptable.
4. **Roles** — A single HR Manager persona is sufficient. No RBAC or multi-user workflows; the
   user can be assumed internal and already authenticated.

## Decisions taken

| Question | Decision | Rationale |
|---|---|---|
| Salary history | **In scope** — effective-dated, append-only | The product exists to answer questions about how the organisation pays people. "When was their last raise" and "what did we pay last year" cannot be answered from a mutable column. Also yields an audit trail. Cost is resolving latest-per-employee in queries, handled with a window function and a supporting index. |
| Salary components | **Base salary only** | Keeps cross-country comparison consistent. Total compensation needs vesting schedules and grant maths, which is a separate model with no bearing on the core architecture. |
| Bulk import | **Out of scope** — seed script instead | Import is I/O plumbing rather than a design decision, and can be added without changing the core model. |
| Roles | **Out of scope** — single persona, assumed authenticated | One persona means RBAC would add auth plumbing without exercising any interesting design decision. The API assumes an authenticated HR Manager context. |

Currency handling was not raised as a question. It was treated as a design decision and is
covered in the [design notes](design-notes.md): salaries are stored in local currency and
normalised to a base currency at read time.
