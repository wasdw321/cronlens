# LO2 — Test plan

> This plan is a living document. It was written before any code (v1) and revised at every
> iteration. The change log at the bottom records what changed and **why**; each version matches a
> git tag, so the plan can be read alongside the code it described.

## Current version: v3 (tag `v0.4-system`)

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
| 6 *(added v2)* | Oracle-based testing of the search (FR-S3, QR-1) | Property-based tests and differential tests against the minute-stepping search, kept as a reference oracle |
| 7 *(added v2)* | Fast search (QR-2) | No new behaviour: the tests from iteration 6 must keep passing |
| 6 *(extended v3)* | Robustness (RR-1, RR-2) and scheduler sequences (FR-D2) | Fuzzing of parser and API; model-based stateful test of the scheduler |
| 8 *(added v3)* | Adequacy (QR-5), CI | Mutation testing; CI on **Windows and Linux** |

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

Statistical reliability (QR-1), load testing (QR-4) and mutation testing (QR-5): planned for later
iterations once there is working code to measure. *(v2: QR-2 was brought forward, see change log.)*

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
| v2 | `v0.3-search` | Added iterations 6 and 7. The minute-stepping search is kept permanently as a **test oracle**, not thrown away. | `tools/bench.py` showed the simple search misses QR-2 by a wide margin (median 11 ms vs 0.5 ms; worst case 1.19 s vs 50 ms; `evidence/bench/v0.3-naive.json`). Optimising is risky (month/leap-year roll-over), so it is postponed until property-based and differential tests exist that would catch a wrong optimisation. |
| v3 | `v0.4-system` | (a) Every time comparison in tests and code must be done in UTC; added as a review rule. (b) Fuzzing of the API added to iteration 6. (c) CI must run on Windows as well as Linux. (d) Flaky tests are investigated, never re-run until green. | (a) BUG-1, TD-1 and TD-2 all came from Python comparing same-zone datetimes by wall time. (b) BUG-2 showed that hand-picked inputs miss crash paths; only a payload with a `"` found it. (c) BUG-2 and BUG-3 only appear on Windows (file-path zone lookup; TCP reset on close), so a Linux-only pipeline would never have seen them. (d) BUG-3 first appeared as a one-off failure; reproducing it with larger bodies showed a real defect. |
