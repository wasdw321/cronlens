# Software Testing LO2

This document describes my CronLens test plan, evaluates it, and explains the instrumentation I used to watch the system. Each plan version matches a git tag. Defect detail is in the LO3 document (`docs/LO3-results.md`).

## 2.1 Construction of the test plan

I wrote plan v1 before any code (tag `v0.1-plan`) and revised it at each iteration. The final version is v6 (`v1.0-submission`).

I used test-driven development. For each requirement I committed the failing test first, then the code that made it pass. So `git log` shows `test:` commits before the matching `feat:` or `fix:` commits.

**Test cases by iteration**
- Iteration 1, parser (FR-P): equivalence partitions and boundary values for each field.
- Iteration 2, matcher and simple search (FR-S): a decision table for the day rule, and worked examples of the next run.
- Iteration 3, time zones (FR-T): tests on real clock-change dates.
- Iteration 4, store and scheduler (FR-J, FR-D): integration tests with a fake clock, a spy runner and a faulty database.
- Iteration 5, command line and API (FR-C, FR-A, SR, RR-2, RR-3): system tests with a separate process and a real socket.
- Iteration 6, added in v2 and extended in v3: oracle, property, fuzz and model-based tests for FR-S3, QR-1, RR-1, RR-2 and FR-D2.
- Iteration 7, added in v2: a faster search for QR-2, with no new tests, because the iteration 6 tests must keep passing.
- Iteration 8, added in v3: a branch-coverage gate (QR-5) and CI on Windows and Linux.

The first search is the simplest correct one, which steps forward one minute at a time. I expected it to miss QR-2, so I planned to measure it first and to optimise only once tests existed to catch a wrong optimisation.

Work starts when every requirement has an ID and a planned test. It finishes when all tests pass, the linter and type checker are clean, and every requirement has a result in LO3.

The tools are pytest, Hypothesis, croniter as a second oracle, ruff, mypy and GitHub Actions.

**Risks**
- Misreading the day rule (high): decision-table tests from `man 5 crontab`.
- Off-by-one errors at field edges (high): boundary tests for every field.
- An endless search for impossible dates (medium): the nine-year limit, tested with `0 0 30 2 *`.
- Clock-change handling (medium): tests on real transition dates.

I kept the minute-stepping search as a test oracle and wrote test doubles by hand (see 2.3).

**Change log**

| Version | Tag | What changed | Why |
|---|---|---|---|
| v1 | `v0.1-plan` | Initial plan | Written before any code |
| v2 | `v0.3-search` | Added iterations 6 and 7. The slow search was kept as an oracle. | The slow search missed QR-2 (median 11.08 ms against 0.5 ms; worst case 1,189 ms against 50 ms). I needed a safety net before optimising. |
| v3 | `v0.4-system` | UTC-only comparisons, API fuzzing, Windows CI planned, flaky tests investigated | BUG-1, BUG-2 and BUG-3 (two only on Windows) |
| v4 | `v0.5-oracles` | Iteration 6 done, Hypothesis profiles, code review, a "same cause elsewhere?" step | Review found BUG-5 to BUG-9. BUG-4 repeated the cause of BUG-3. |
| v5 | `v0.6-fast` | Faster search that skips whole fields (median 0.011 ms, QR-2 met). Instrumentation section added. | QR-3 was missed (p95 696 ms). QR-4 was met (20 clients x 50 requests, 0 errors, p95 83.5 ms in an earlier run, `evidence/loadtest.json` in 83064e7). |
| v6 | `v0.7-qr3`, `v1.0-submission` | Scope cut: mutation tool, nightly job and extra profiles removed, reliability run cut to 10,000 + 2,000 cases, QR-3 fixed | The plan did not fit about 40 hours. A single database query, cached parsing and SQLite WAL mode brought QR-3 p95 to 33.3 ms. I lowered the QR-1 and QR-5 targets before the final measurements, not after. 0 disagreements still gives a failure rate below 3x10^-4 at 95% confidence. |

## 2.2 Evaluation of the quality of the test plan

**Strengths**
- **Oracle before optimisation.** Because I kept the slow search as an oracle (v2), I could accept the fast search at v5 once the unchanged property and comparison tests passed. The median dropped from 11.08 ms to 0.011 ms, about 1,000 times faster, with no new tests.
- **Windows in the CI workflow.** I planned it in v3 and added a Windows leg to the workflow in commit `cd01873` (v0.5). BUG-2 and BUG-3 only appeared on Windows, so a Linux-only pipeline would have missed them.
- **Flaky tests are investigated, not re-run until green** (rule v3(d)). This found BUG-3 and, at the very end, BUG-10, where the QR-4 test sometimes failed on a busy machine.

**Weaknesses**
- I set the QR-3 target (250 ms per tick over 1,000 jobs) without measuring a prototype. It was missed at v0.6 and fixed in `v0.7-qr3`. Measuring in iteration 4 would have shown it much earlier.
- v1 had no code-review step. Review found BUG-5 to BUG-9 only at v0.5, and static analysis found none of them.
- I did not plan the fuzzing budget. At 400 examples the fuzzer found BUG-6 in only one local pipeline run (LO3 3.4).
- The v4 to v5 plan was too big for about 40 hours, so v6 had to cut it back.
- There was no root-cause step until v4. My BUG-3 fix treated a symptom, and BUG-4 followed.

**Improvements**
- Measure a throwaway prototype before fixing any performance target.
- Plan a risk-based review in every iteration from v1.
- Size the fuzzing budget from a pilot run.
- Give each iteration an hour budget, so scope cuts are planned.

## 2.3 Instrumentation of the code

None of these tools changes behaviour when it is off.

**In the product code**
- **API log** (`src/cronlens/api.py`): one line per request with method, path, status and time. It is written even when the request fails, and unexpected errors add a stack trace. It supports RR-2 and QR-4.
- **Scheduler log** (`src/cronlens/scheduler.py`): one line per tick with counts of jobs fired and failed, and one per job with its status and how many runs were skipped. It shows what fired or was skipped (FR-D1 to D5).

**In the tests**
- **FakeClock** (`tests/doubles.py`): lets a test set and move the time. It makes catch-up and clock-change tests repeatable (FR-D, FR-T).
- **SpyRunner**: records every job run and can make chosen jobs fail. It checks exactly-once (FR-D1) and failure isolation (FR-D4), and it feeds the model-based test.
- **FaultSwitch and FaultyConnection**: a switch that makes the database fail for chosen statements, once or several times, and counts the failures. It checks RR-3 (a 503, then recovery) and FR-D5 (no run if recording fails). The `api` fixture in `tests/conftest.py` always uses it.
- **Oracle** (`tests/oracle.py`): the minute-stepping search frozen at `v0.3-search`, plus the BUG-1 fix. It shares the parser, matching and zone code with the product (LO4 G6). It supports FR-S3 and QR-1.
- **Hypothesis profiles** (`tests/conftest.py`): 100 cases per test locally and 400 in CI.
- **Coverage** (pytest-cov): statement and branch coverage, with a QR-5 gate at 95%.

**In the tools**
- **Benchmarks** (`tools/bench.py`, `tools/bench_scheduler.py`, `tools/loadtest.py`): median, p95, p99 and worst case, plus errors and lost writes under load. They measure QR-2 to QR-4.
- **CI runner log** (`ci/run_pipeline.py`): for each stage the command, time, exit code and end of the output, plus the commit. It ties every number in `evidence/` to a local run.
- **Reliability run** (`tools/reliability.py`): 10,000 cases against `croniter`, 2,000 against the oracle.

## 2.4 Evaluation of the instrumentation

**Strengths**
- The oracle was the most useful instrument: it turned the QR-2 optimisation from a guess into a test result.
- The doubles let me test failure paths (RR-3, FR-D5) without breaking a real disk.
- The API log line survives a crash, so the record RR-2 needs is still there.

**Weaknesses**
- No test checks the log output, so a changed format or missing line would go unnoticed.
- The tick log has counts but no duration, so QR-3 is only measured by the benchmark.
- There are no counters inside the search or tick, so I explained the QR-3 miss at v0.6 only by profiling.
- The coverage gate checks the combined statement and branch total, not branch alone (LO4 G3).

**Improvements**
- Add log-capture checks on the main API and scheduler lines (action A7 in LO4).
- Add the duration and a query count to the tick line, so a QR-3 regression shows in normal logs.
- Gate on branch coverage separately.

## Conclusion

The plan was revised five times (v1 to v6), and every change has a tag and a reason. Its best decision was to keep the slow search as an oracle, which made the big speed-up safe. Its worst was setting QR-3 without measuring a prototype. The instrumentation found and explained most problems. It needs log checks and tick timing to catch regressions on its own.
