# AI usage

How AI tooling was used on this exercise, what it was good at, and where it was overruled.

**Tool:** Claude Code (Anthropic), used interactively in the terminal with access to the
repository, the test runner and the database.

## Working method

The order of work was fixed before any code existed, and AI was not allowed to change it:

1. Write the requirements document. Decide scope and exclusions first.
2. Write the design notes. Decide the data model, the money representation and the layering.
3. Only then write code, test first, in red–green–refactor cycles.

That order is visible in the commit history: `docs:` commits precede the first `chore:` setup
commit, which precedes the first `test:` commit, which precedes the first `feat:`.

For each unit of work the loop was:

- **Decide** the behaviour and the edge cases, and state them as test names
- **Write the failing test** and run it, confirming the failure is the expected one
- **Implement** until green
- **Review** the implementation line by line, and refactor if the shape is wrong
- **Commit** with a message describing the change, not the tool

The first two red commits were committed *as failing tests* on purpose, so the history shows
red then green rather than a finished feature arriving whole.

## Where AI was genuinely useful

- **Mechanical breadth.** Generating the table of currencies with correct minor-unit exponents,
  the country cost factors and the name lists for the seed script. Tedious, low-risk, easy to
  verify.
- **SQLAlchemy Core expressions.** The window-function and percentile queries are fiddly to
  express in the ORM's expression language. Describing the SQL and having the expression written
  was faster than looking up the API surface.
- **Test enumeration.** Asking "what edge cases does this money conversion have" surfaced the
  zero-exponent currency case (JPY) and the three-decimal case (KWD) before either was
  implemented, which changed the schema — the exponent became a per-currency column rather than
  a constant.
- **Restating a decision as a measurement.** Turning "this feels slow" into a benchmark plus
  `EXPLAIN QUERY PLAN` output, which then justified two rewrites with numbers instead of
  intuition.

## Where judgment overrode the tool

**Bugs the tests missed, found by reading the data.** The seed script initially assigned salary
change reasons off by one, so every employee's *current* salary read as `initial`. Nine seed
tests passed — they asserted counts, uniqueness, determinism and date ordering, all structural
properties. Nothing asserted meaning. The bug was caught by printing twelve rows and looking at
them. The fix went in behind a regression test
(`test_seed_marks_only_the_earliest_record_as_initial`) rather than as a silent correction.

Lesson kept: a passing suite is evidence about the properties you thought to assert, and
nothing more. Look at the output.

**Wrong test expectations, not wrong code.** Two frontend tests failed because the asserted
values were wrong, not the implementation — `usdCompact` renders one decimal place by design.
The temptation is to change the code until the test passes. The correct move was to fix the
test.

**Scope pressure resisted.** Several plausible features were declined and written into the
exclusions list with reasoning: bulk Excel import, RBAC, total compensation modelling,
point-in-time FX rates. The brief rewards a defensible line around the problem more than volume.

**A design decision revised under a new requirement.** FX rates were first stored as text and
parsed to `Decimal` in Python, since SQLite has no exact decimal type. That held until sorting
and aggregating across currencies had to happen in SQL, where text cannot participate in
arithmetic without a float cast. The column became an integer scaled by 10⁶. Recorded as a
revision in the design notes rather than quietly rewritten, because the reasoning matters more
than the final state.

## Verification, not trust

Nothing generated was accepted on the basis that it looked right:

- **Every behaviour has a test that was watched failing first.** A test that never failed is not
  evidence.
- **Percentiles are asserted against hand-computed values.** The fixture organisation is small
  enough to calculate by hand — Engineering's median is the third of six sorted salaries. This
  caught a real bug: SQLAlchemy renders `/` as true division, so the percentile index came back
  as `3.99` and matched no integer rank, and every percentile silently returned zero. A test
  asserting `median > 0` would have passed.
- **Money conversion is verified end to end.** One API test posts ¥5,000,000 and asserts
  `5000000` stored and `"5,000,000 JPY"` formatted. Any hardcoded division by 100 anywhere in
  the stack fails it.
- **Performance claims were measured**, not asserted, and the query plans checked to confirm the
  indexes are used.
- **Seeded output was inspected by eye**, against expected values computed independently — a KWD
  salary at exponent 3 cross-checked against the level base and country factor.

## Honest limitations

- AI accelerated writing code substantially. It did not decide the data model, the scope, or
  what to leave out, and those are the decisions this exercise is actually about.
- It is fluent enough that a wrong answer reads exactly like a right one. The percentile bug and
  the seed reason bug both arrived as confident, well-commented code. Tests asserting concrete
  values, and looking at real output, are what caught them.
- The environment contributed its own failures worth noting: PowerShell 5.1 writes UTF-8 with a
  BOM via `Set-Content -Encoding utf8` and UTF-16 via `>`, which corrupted `pyproject.toml` and
  `requirements.txt` on creation. Neither was an AI mistake, and both were only found by running
  the thing.
