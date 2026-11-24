# LO1: Requirements and test strategy

**System under test:** `cronlens`, a cron-expression engine and persistent job scheduler that I wrote
for this coursework in Python 3.12 (standard library only at run time).

It has four parts:

1. **Engine** (`parser.py`, `schedule.py`): parses standard 5-field cron expressions and computes
   when a job next runs, in any IANA time zone.
2. **Job store** (`store.py`): named jobs kept in SQLite, with a record of every run.
3. **Scheduler** (`scheduler.py`): on each "tick" it fires the jobs that are due, exactly once each,
   surviving restarts, clock jumps, failing jobs and database errors. Time comes from an injectable
   `Clock`, so tests can control it.
4. **Interfaces** (`cli.py`, `api.py`): a command-line tool and a JSON HTTP API.

**Why I chose it.** It is small enough to build in a few days, but its behaviour is precisely
specified (the Vixie-cron dialect in `man 5 crontab`) and has well-known traps: the
day-of-month/day-of-week "OR" rule, Sunday as `0` or `7`, 29 February, dates that never exist
(`30 2`), daylight-saving gaps and overlaps, search speed, and exactly-once execution across
restarts. There are two test oracles I can compare against (a brute-force "check every minute"
search and the third-party library `croniter`), a real database to inject faults into, and a
concurrent HTTP interface, so I could test it at unit, integration and system level.

## 1.1 Range of requirements

Each requirement has an ID used in the test plan, test names and results (`docs/traceability.md`).

### Functional: parsing (FR-P)

| ID | Requirement |
|---|---|
| FR-P1 | An expression has exactly 5 whitespace-separated fields: minute (0–59), hour (0–23), day-of-month (1–31), month (1–12), day-of-week (0–7; 0 and 7 both mean Sunday). Leading/trailing whitespace and runs of spaces/tabs are allowed. |
| FR-P2 | Each field accepts `*`, a value `a`, a range `a-b`, a step `*/n`, `a-b/n` or `a/n` (from `a` to the field maximum), and comma-separated lists of these. *Clarified in v0.5 (SPEC-1):* the day-of-week maximum is 7, so `1/2` is {1,3,5,7} and includes Sunday. |
| FR-P3 | Month names `JAN`–`DEC` and day names `SUN`–`SAT` are accepted, case-insensitively, wherever a number is allowed in that field. |
| FR-P4 | Macros are accepted: `@yearly`/`@annually`, `@monthly`, `@weekly`, `@daily`/`@midnight`, `@hourly`. |
| FR-P5 | Invalid input raises `CronSyntaxError` (a `ValueError`) whose message names the offending field and token. Invalid: wrong field count, out-of-range value, reversed range (`5-1`), step 0, empty list item, unknown name or macro, any other character. |

### Functional: scheduling engine (FR-S)

| ID | Requirement |
|---|---|
| FR-S1 | `matches(expr, t)` is true exactly when minute, hour and month match **and** the day rule (FR-S2) holds. Seconds are ignored. |
| FR-S2 | Day rule (Vixie cron): if **both** day-of-month and day-of-week are restricted (the field does not start with `*`), a day matches if **either** matches. Otherwise both must match. |
| FR-S3 | `next_run(expr, after)` returns the earliest matching minute **strictly after** `after`. |
| FR-S4 | `next_runs(expr, after, n)` returns the first `n` runs in strictly increasing order (1 ≤ n ≤ 1000). |
| FR-S5 | If no run exists within 9 years of `after` (e.g. `0 0 30 2 *`), `NoRunError` is raised instead of searching forever. (9 years covers the longest gap between real 29 Februaries: 2096 → 2104.) |

### Functional: time zones (FR-T)

| ID | Requirement |
|---|---|
| FR-T1 | Expressions are evaluated in the wall-clock time of a given IANA zone (default `UTC`); results are time-zone-aware. |
| FR-T2 | Spring-forward gap: a local time that does not exist (e.g. 01:30 on the day UK clocks go forward) is **skipped**. |
| FR-T3 | Fall-back overlap: a local time that occurs twice runs **once**, at its first occurrence. |
| FR-T4 | An unknown zone name is rejected with a clear error. |

### Functional: job store and scheduler (FR-J, FR-D)

| ID | Requirement |
|---|---|
| FR-J1 | A job has a unique name, a valid expression and a valid zone; invalid or duplicate jobs are rejected with a clear error and nothing is stored. |
| FR-J2 | Job names match `^[A-Za-z0-9_.-]{1,64}$`. |
| FR-J3 | Jobs and their run history persist across process restarts. |
| FR-D1 | `tick()` fires every job whose next scheduled time (after its last scheduled run, or after its creation) is ≤ the current time. |
| FR-D2 | **Exactly-once:** a given (job, scheduled time) fires at most once (across repeated ticks, scheduler restarts and the clock moving backwards) and is never silently missed. |
| FR-D3 | **Misfire coalescing:** if a job missed several runs (e.g. the scheduler was down), it fires **once**, for the most recent missed time, and the number of skipped runs is recorded. |
| FR-D4 | A job that raises an exception is recorded as `failed`; other due jobs in the same tick still run. |
| FR-D5 | Runs are recorded **before** the job executes. If that write fails, the job is not executed in that tick and the scheduler keeps running (it retries on the next tick). |

### Functional: interfaces (FR-C, FR-A)

| ID | Requirement |
|---|---|
| FR-C1 | `cronlens next EXPR [--after ISO] [--tz ZONE] [-n N]` prints one ISO-8601 time per line and exits 0. |
| FR-C2 | `cronlens validate EXPR` exits 0 for a valid expression; invalid input exits 2 with the error on stderr and nothing on stdout. |
| FR-A1 | `GET /next?expr=&after=&tz=&n=` returns `200` and JSON `{"expr", "tz", "runs": [...]}`. |
| FR-A2 | `POST /jobs` (JSON `{name, expr, tz}`) → `201`; `GET /jobs` → list; `DELETE /jobs/{name}` → `204`/`404`; `GET /jobs/upcoming?hours=H` → the next runs of all jobs within H hours, merged in time order (max 100). |
| FR-A3 | Errors are JSON `{"error": message}`: `400` invalid input, `404` unknown path or job, `409` duplicate job, `413` body too large, `503` database unavailable. `GET /health` → `200 {"status": "ok"}`. |

### Measurable quality attributes (QR)

| ID | Attribute | Target |
|---|---|---|
| QR-1 | Correctness of `next_run` against an independent oracle | 0 disagreements in ≥ 10,000 random cases ⇒ failure rate < 3×10⁻⁴ per call at 95% confidence (rule of three) |
| QR-2 | Latency of one `next_run` call | median ≤ 0.5 ms; 99th percentile ≤ 5 ms; worst case ≤ 50 ms |
| QR-3 | Scheduler throughput | one `tick()` over 1,000 jobs ≤ 250 ms |
| QR-4 | API under concurrent load (20 parallel clients, mixed reads/writes, local) | 0 errors, 0 lost writes, 95th percentile ≤ 100 ms |
| QR-5 | Test adequacy | branch coverage ≥ 95% |

*Note on QR-5:* I planned mutation testing as a second adequacy measure but dropped it in plan v6 to
keep the project within the time available (LO2 change log; LO4 G1).

### Robustness and security (RR, SR)

| ID | Requirement |
|---|---|
| RR-1 | No input string of any content or length makes the parser raise anything other than `CronSyntaxError`. |
| RR-2 | No request makes the API return `500` or drop the connection. |
| RR-3 | A database failure during a request returns `503`, and the server keeps serving afterwards. |
| SR-1 | The API rejects expressions over 256 characters, `n > 100`, `hours > 744` and bodies over 4 KiB (bounds the work one request can cause). |
| SR-2 | All SQL is parameterised: SQL-injection payloads in any field are either rejected by validation or stored as plain text, and never change other data. |

### Qualitative / maintainability (MR)

| ID | Requirement |
|---|---|
| MR-1 | `ruff` lint clean, `mypy --strict` clean, cyclomatic complexity ≤ 10 per function. |
| MR-2 | Error messages are actionable: they say which field/parameter is wrong and why. |
| MR-3 | Parsing, searching, storage, scheduling and interfaces live in separate modules; time and storage are injected so they can be replaced in tests. |

## 1.2 Level of requirements

| Level | Requirements | What is exercised |
|---|---|---|
| **Unit** | FR-P1–P5, FR-S1–S2, FR-J2 | `parser.py`, `matches()`, name validation: pure functions, no clock, zone or database |
| **Unit → integration** | FR-S3–S5, QR-2 | the search in `schedule.py` built on the parser and matcher |
| **Integration** | FR-T1–T4 | `schedule.py` with the real IANA zone database (`zoneinfo`) |
| **Integration** | FR-J1, FR-J3, FR-D1–D5, SR-2, QR-3 | `store.py` on a real SQLite file; `scheduler.py` + store + engine + a fake clock; faults injected into the database connection |
| **System** | FR-C1–C2, FR-A1–A3, QR-4, RR-2–3, SR-1 | the CLI run as a real subprocess; the HTTP server on a real socket, called over HTTP, including concurrently |
| **Cross-cutting** | QR-1, QR-5, RR-1, MR-1–3 | the whole code base (oracles, coverage, fuzzing, static analysis, review) |

## 1.3 Test approach for each kind of requirement

| Requirements | Technique(s) | Why it fits |
|---|---|---|
| FR-P1–P5 | **Equivalence partitioning + boundary value analysis** (unit, test-first) | Each field has numeric bounds (0/59, 1/31, 0/7…) and syntactic classes (value, range, step, list, name); boundaries are where off-by-one bugs live. |
| FR-S1–S2 | **Decision table** for the day rule | 4 combinations of {DOM restricted?} × {DOW restricted?} × match outcomes, taken from `man 5 crontab`. |
| FR-S3–S5 | Worked examples + **property-based testing** (Hypothesis) + **differential testing** against the brute-force oracle | The search is easy to get wrong at month roll-over and in leap years. Properties such as "result matches" and "no matching minute is skipped" must hold for every input. |
| QR-1 | **Statistical random testing**: 10,000 cases against `croniter`, plus 2,000 against the brute-force oracle as a cross-check | Gives a number for reliability instead of "the tests pass". |
| FR-T1–T4 | **Scenario tests** on real DST transitions (Europe/London, America/New_York, Australia/Lord_Howe's 30-minute shift) | DST depends on real zone data, so it is tested in integration with `zoneinfo`, not mocked. |
| FR-J, FR-D | **Integration tests with test doubles**: a `FakeClock` (stub) controls time; a recording runner (spy) observes fires; a faulty connection (**fault injection**) fails writes on demand; "restart" means a new `Scheduler` on the same database file | Time and failure are the hard parts of a scheduler, and I cannot control them with the real clock or a healthy database. |
| FR-D2 | **Model-based (stateful) property testing**: Hypothesis generates random sequences of clock moves, ticks and restarts and checks them against a simple model | Exactly-once is a property of *sequences*, which hand-written examples cover poorly. |
| FR-C, FR-A, RR-2–3, SR-1 | **Black-box system tests** over a real subprocess and real socket | Checks exit codes, output and HTTP status codes as a user sees them. |
| SR-2 | **Security tests**: a list of SQL-injection payloads in every field | Shows parameterisation works end to end. |
| RR-1 | **Fuzzing** (Hypothesis-generated text and grammar-aware near-misses) | Robustness is about inputs nobody writes by hand. |
| QR-2–QR-4 | **Benchmarking** with repeated measurement and percentiles; **load test** with concurrent clients | Latency is a distribution, so one timing is not enough. |
| QR-5 | **Coverage** (statement + branch) | Shows which code and branches the tests run, but not whether the tests would notice a fault (see the note under QR-5). |
| MR-1–3 | **Static analysis** (ruff, mypy) and **code review** against a checklist | Qualitative attributes are reviewed, not unit-tested. |

## 1.4 Appropriateness of the chosen approach

**Strengths.** Every requirement maps to at least one technique (`docs/traceability.md`), and the
riskiest ones (FR-S3 search, FR-D2 exactly-once) get three techniques each. The oracles check
results without me working out expected answers by hand, which is the main limit of example tests.
I fixed the measurable targets before testing, so LO4 can compare results against them.

**Weaknesses I accepted.**
- *The oracles are not fully independent.* The brute-force oracle is my own code and could share a
  misreading of the specification (for example, of the day rule). `croniter` is independent but has
  documented differences from Vixie cron, so disagreements need manual triage. Mitigation:
  decision-table tests taken directly from `man 5 crontab`.
- *Fault injection is simulated.* Database failures are injected at the Python connection layer, not
  by a real full disk or crash mid-write; SQLite's own atomicity is trusted, not tested.
- *DST results depend on the installed zone database*; I test a fixed set of real transitions, not
  every zone.
- *Performance is measured on one laptop*; the CI gate allows 2× the target to avoid flaky failures.
- *Security scope is narrow:* there is no authentication, so access control is out of scope. SR-1 and
  SR-2 cover the risks that do apply (resource exhaustion, injection).
- *No usability testing* of the CLI beyond its output format.
