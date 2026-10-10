# LO2 — Test plan

> This plan is a living document. It was written before any code (v1) and revised at every
> iteration. The change log at the bottom records what changed and **why**; each version matches a
> git tag, so the plan can be read alongside the code it described.

## Current version: v1 (tag `v0.1-plan`)

### Approach

Test-driven development: for each requirement, the failing test is committed first, then the code
that makes it pass (visible in `git log` as `test:` commits followed by `feat:`/`fix:` commits).

Planned iterations:

| Iteration | Scope | Tests written first |
|---|---|---|
| 1 | Parser (FR-P1–P5) | Equivalence-partition and boundary tests per field |
| 2 | Matcher + simple search (FR-S1–S5) | Decision table for the day rule; worked examples for `next_run` |
| 3 | Time zones (FR-T) | DST scenario tests on real transition dates |
| 4 | Job store + scheduler (FR-J, FR-D) | Integration tests with a fake clock, a spy runner and an injected faulty database |
| 5 | CLI + HTTP API (FR-C, FR-A, SR, RR-2/3) | Subprocess and real-socket system tests |

The first search implementation will deliberately be the simplest correct one (step forward one
minute at a time). It is obviously correct but probably too slow for QR-2; it will be measured, and
only optimised once tests exist that would catch a mistake in the optimisation.

### Entry and exit criteria

- **Entry** (per iteration): the requirements in scope have IDs and at least one planned test.
- **Exit** (per iteration): all tests pass; ruff and mypy clean; no requirement in scope without a
  test (checked in `docs/traceability.md`).

### Tools

pytest (runner), pytest-cov (coverage), ruff + mypy (static checks), GitHub Actions (CI).
Test doubles are hand-written (`FakeClock`, spy runner, faulty connection) rather than generic mocks, so
they can be reused across unit, integration and system tests.

### Out of scope for v1

Performance (QR-2/QR-3), statistical reliability (QR-1), mutation testing (QR-4): planned for later
iterations once there is working code to measure.

### Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| Misreading the day-of-month/day-of-week rule | High (well-known trap) | Decision-table tests copied from `man 5 crontab` |
| Off-by-one at field boundaries | High | Boundary value tests for every field |
| Infinite search for impossible dates | Medium | FR-S5 search horizon, explicit test for `0 0 30 2 *` |
| DST handling | Medium | Integration tests on real transition dates |

## Change log

| Version | Tag | Change | Reason |
|---|---|---|---|
| v1 | `v0.1-plan` | Initial plan | Written before any code |
