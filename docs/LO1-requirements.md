# Software Testing LO1

This document lists the requirements for `cronlens` and explains how I chose to test them. `cronlens` is a Python cron engine. It works out when schedules next run and stores and runs jobs. It also has a command line tool and a web API. I chose it because `man 5 crontab` describes it precisely and it has known traps, such as the day rule, 29 February and daylight saving time. It can be tested at unit, integration and system level.

## 1.1 Range of requirements

Each ID below is used in the test names and in the LO3 results (`docs/LO3-test-results.md`). FR means functional, RR robustness, SR security, MR maintainability and QR a measurable quality target.

| ID | Requirement |
|---|---|
| **Parsing** | |
| FR-P1 | An expression has exactly five fields, each with its own valid range. |
| FR-P2 | Fields accept stars, single values, ranges, steps and lists. Decision SPEC-1: in the weekday field a step from 1 includes Sunday. |
| FR-P3 | Month and weekday names work in any letter case. |
| FR-P4 | Shortcut words such as `@daily` and `@hourly` are accepted. |
| FR-P5 | Bad input gives a syntax error that names the field and the bad token. |
| **Engine** | |
| FR-S1 | An expression matches a time when minute, hour, month and day all fit. |
| FR-S2 | If both day fields are restricted, either one may match. Otherwise both must. |
| FR-S3 | The next run is the earliest matching minute after a given time. |
| FR-S4 | I can ask for the next several runs, in increasing order. |
| FR-S5 | If there is no run within nine years, the search stops with a clear error. |
| **Time zones** | |
| FR-T1 | Expressions use local clock time in a chosen zone, and UTC by default. |
| FR-T2 | A local time that does not exist in a spring clock change is skipped. |
| FR-T3 | A local time that happens twice in an autumn clock change runs once. |
| FR-T4 | An unknown zone name is rejected with a clear error. |
| **Store and scheduler** | |
| FR-J1 | A job needs a unique name, a valid expression and a valid zone. |
| FR-J2 | Job names use only letters, digits, dot, dash and underscore, up to 64 long. |
| FR-J3 | Jobs and run history survive a restart. |
| FR-D1 | Each tick runs every job that is due. |
| FR-D2 | A scheduled run happens exactly once, even across restarts and backward clock moves. |
| FR-D3 | A job that missed several runs fires once, and the number skipped is recorded. |
| FR-D4 | A failing job is recorded as failed, and other due jobs still run. |
| FR-D5 | A run is recorded before the job runs. If that fails, the job is not run. |
| **Interfaces** | |
| FR-C1 | The `next` command prints upcoming run times, one per line. |
| FR-C2 | The `validate` command exits with code 2 and an error message for bad input. |
| FR-A1 | The next-runs request returns the expression, zone and run times as JSON. |
| FR-A2 | The API can create, list and delete jobs, and list upcoming runs of all jobs. |
| FR-A3 | Errors come back as JSON with the right status code, and a health check reports the server is up. |
| **Robustness, security, maintainability** | |
| RR-1 | No input string makes the parser fail in any way except its own syntax error. |
| RR-2 | No request makes the API return a 500 or drop the connection. |
| RR-3 | A database failure returns a 503, and the server keeps serving. |
| SR-1 | The API limits the size of expressions, counts, hours and bodies. |
| SR-2 | All SQL is parameterised, so injection text never changes other data. |
| MR-1 | The code passes the linter and type checker, and no function is too complex. |
| MR-2 | Error messages say which field is wrong and why. |
| MR-3 | The code is split into separate modules, and time and storage are injected. |

That is 35 requirements. With the five measurable quality targets below, which I set before testing and revised once in plan v6 before the final measurements, there are 40 in total.

- **QR-1 Correctness of `next_run`:** 0 disagreements with an independent oracle in at least 10,000 random cases. With no failures, the rule of three gives a failure rate below 3x10^-4 per call at 95% confidence. The first plan asked for 100,000 cases; I cut this in plan v6 for time.
- **QR-2 Latency of one `next_run`:** median 0.5 ms or less, p99 5 ms or less, worst case 50 ms or less. `GET /jobs/upcoming` can call it up to 100 times, so a 0.5 ms median keeps that request near 50 ms, inside QR-4.
- **QR-3 Throughput:** one `tick()` over 1,000 jobs takes 250 ms or less. The default tick is every 15 s, so 250 ms leaves the scheduler idle most of the time.
- **QR-4 API load:** with 20 parallel local clients doing mixed reads and writes, 0 errors, 0 lost writes and p95 of 100 ms or less. 100 ms feels instant to a user, and a lost write would break FR-A2.
- **QR-5 Test adequacy:** branch coverage of 95% or more. Branch coverage shows untested error paths that statement coverage hides, and 95% leaves room for defensive code that is hard to reach. I planned a 90% mutation score too, but cut it in plan v6 for time (see LO2 and LO4 G1).

## 1.2 Level of requirements

- **Unit:** FR-P1 to P5, FR-S1 to S2 and FR-J2.
- **Unit to integration:** FR-S3 to S5 and QR-2.
- **Integration:** FR-T1 to T4. FR-J1, FR-J3, FR-D1 to D5, SR-2 and QR-3, with a real SQLite file, a fake clock and injected faults.
- **System:** FR-C1 to C2, FR-A1 to A3, QR-4, RR-2 to RR-3 and SR-1.
- **All levels:** QR-1, QR-5, RR-1 and MR-1 to MR-3.

## 1.3 Identifying test approach for chosen attributes

I picked each technique for the risk it covers.

- **Parsing (FR-P1 to P5):** equivalence partitions and boundary values. Off-by-one bugs sit at the edges of each field.
- **Day rule (FR-S1 to S2):** a decision table from `man 5 crontab`, because the rule combines several conditions.
- **Search (FR-S3 to S5):** worked examples, property-based tests with Hypothesis, and a comparison against a slow brute-force oracle.
- **Correctness (QR-1):** 10,000 random cases against the `croniter` library and 2,000 against my oracle. This gives a number for reliability.
- **Time zones (FR-T1 to T4):** scenarios on real clock changes in London, New York and Lord Howe.
- **Jobs and scheduler (FR-J, FR-D):** a fake clock, a spy that records runs, a database connection that can be made to fail, and a restart simulated by building a new scheduler on the same file. I cannot control time and failure any other way.
- **Exactly once (FR-D2):** model-based testing of random sequences of ticks, clock moves and restarts, because exactly-once is about whole sequences.
- **Interfaces and robustness (FR-C, FR-A, RR-2 to RR-3, SR-1):** black-box system tests, which check what a user sees.
- **SR-2 and RR-1:** SQL-injection payloads and fuzzing.
- **QR-2 to QR-4:** benchmarks with percentiles and a parallel load test.
- **QR-5 and MR-1 to MR-3:** branch coverage, a linter, a type checker and a checklist review.

## 1.4 Assessment of the appropriateness of the testing approach

**Strengths**
- Every requirement has a technique (see the LO3 results). The riskiest, FR-S3 and FR-D2, get three each.
- I fixed the QR targets before the final measurements, so the comparison in LO4 is fair.

**Weaknesses and improvements**
- Oracle independence: my brute-force oracle could share my misreading of the spec, and `croniter` differs from the real cron in places. I would add decision-table tests taken from the manual.
- Simulated faults: I fake failures in the code, not with a full disk or a crash. I would use a size-limited filesystem.
- Time zones: I test a fixed set of clock changes, not every zone. I would sweep all of them against the oracle.
- Performance: I measured on one laptop.
- Scope: there is no authentication or command line usability testing.

## Summary

There are 40 requirements, five of them quality targets with reasons behind their numbers. Each has a test level and a technique chosen for its risk. I wrote down the oracle weakness before testing, and it was later confirmed by ORC-1 and SPEC-1 (see `docs/LO3-results.md`).
