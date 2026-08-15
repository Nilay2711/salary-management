# Salary Management System — Requirements

## 1. Goal

Build a web-based salary management system for ACME's HR Manager, replacing the current Excel-based workflow used to manage salary data for 10,000 employees across multiple countries. The system should make it easy to manage employee compensation data and answer common questions about how the organization pays its people.

## 2. Persona & Jobs-to-be-Done

**Primary persona:** HR Manager

The HR Manager should be able to:

- Find a specific employee's compensation quickly.
- Identify employees whose compensation falls outside expected ranges.
- Answer questions about payroll and compensation across departments, countries, and levels.
- Record salary changes with an effective date and reason, and view the history later.
- Compare compensation across countries using a common base currency.

## 3. In Scope

1. **Employee directory** — Server-side pagination, search, filtering by department, country, and level, and sorting.
2. **Employee details** — View current compensation and complete salary history.
3. **Salary changes** — Record a new salary, effective date, and reason for the change.
4. **Compensation analytics** — Headcount and total payroll by department and country, along with median, P25, and P75 salary by department and level.
5. **Band outlier detection** — Flag employees whose salary falls outside the P10–P90 band for their department and level, computed in base currency.
6. **Multi-currency support** — Store each salary in the employee's local currency, with base-currency normalization for all comparisons and roll-ups.

## 4. Out of Scope

- **Authentication / RBAC** — There is a single HR Manager persona. Multi-role access is a natural production extension, but adds auth plumbing without exercising any interesting design decision here.
- **Payroll processing, payslips, tax, and statutory deductions** — Separate payroll-domain concerns. This system manages salary data and answers questions about it; it does not disburse pay.
- **Bonus, equity, and allowances** — Base salary only, which keeps cross-country comparison consistent. Total compensation needs vesting schedules and grant maths, which is its own model.
- **Historical FX rates** — A fixed current-rate table is used. Point-in-time conversion is correct for auditing past payroll, but it triples the complexity of the compensation model, and the questions being asked are about how the organization pays people today.
- **Excel/CSV bulk import** — The current workflow is Excel-based, so import is an honest next step. It is I/O plumbing rather than a design decision, and can be added without changing the core model.
- **Free-form natural-language querying** — Analytics are exposed as deterministic, predefined metrics so results are predictable and testable.
- **Approval workflows, notifications, and employee self-service** — These introduce additional personas beyond the primary HR Manager use case.

## 5. Assumptions

Clarifying questions were raised before development began and answered — see
[clarifications](clarifications.md). Salary history, total-compensation scope, bulk import, and
user roles were all confirmed as decisions to own rather than constraints to satisfy. The
following assumptions are therefore in force:

- **Salary history is maintained**, rather than a single current-salary field. This was left to
  judgment, and history was judged essential: the system exists to answer questions about how
  the organisation pays people, and questions such as "when was their last raise" or "what did
  we pay last year" are unanswerable against a mutable column. Append-only rows also produce an
  audit trail, which compensation data requires. The cost is resolving latest-per-employee in
  queries, which is addressed in the design notes.

- Salary means **annual gross base salary**, stored in the employee's local currency.
- The base currency for all comparison and roll-up is **USD**.
- FX rates are static, defined in configuration, and applied at read time.
- Department, level, and country are fixed taxonomies, not user-managed.
- A salary change takes effect on its effective date; no mid-period proration is computed.
- The 10,000 seeded employees are synthetic data, safe to expose publicly.

## 6. Non-Functional Requirements

- Store monetary values as integer minor units rather than floating-point values, to avoid rounding errors.
- Perform filtering, sorting, pagination, and aggregation at the database level rather than loading all 10,000 employees into application memory.
- List and analytics operations should target approximately **200ms or less** on the seeded dataset under normal local conditions.
- Tests should be fast and deterministic, using a fixed seed and avoiding network or wall-clock dependencies.
- Keep clear separation between business logic, data access, and UI concerns.

## 7. Success Criteria

- The system can be seeded with 10,000 employees and used without relying on Excel for day-to-day salary management.
- An HR Manager can find employees, view salary history, and record salary changes.
- The HR Manager can answer the core compensation questions through the available analytics and comparisons.
- Core salary-management and analytics logic is covered by meaningful, deterministic tests.
- The application is fully functional and deployable, with artifacts explaining the reasoning behind the design decisions.
