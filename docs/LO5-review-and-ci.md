# LO5: Reviews, inspections and automated testing

## 5.1 Code review

### (a) Checklist

Each item comes from a requirement in `docs/LO1-requirements.md` or a lesson in `docs/bug-log.md`.

| # | Check | Source |
|---|---|---|
| C1 | Aware datetimes are compared or subtracted only after converting to UTC (same-zone comparison uses wall time and ignores `fold`) | BUG-1, TD-2 |
| C2 | Every exception reachable from user input maps to a documented error: `CronSyntaxError` in the parser, a 4xx/503 JSON reply in the API, a non-zero exit in the CLI | RR-1, RR-2, BUG-2 |
| C3 | Only ASCII is accepted where the grammar is ASCII; no `str.isdigit()`, `str.split()` or `int()` on unchecked text | FR-P5 |
| C4 | Grammar matches `man 5 crontab`: names only where a number is allowed, steps numeric | FR-P2, FR-P3 |
| C5 | All SQL uses `?` placeholders | SR-2 |
| C6 | Every request body is read or drained before a reply is sent | BUG-3, BUG-4 |
| C7 | Size and count limits are enforced on every path that accepts the input | SR-1 |
| C8 | A database failure during a run leaves a consistent, visible state | FR-D4, FR-D5, RR-3 |
| C9 | Routing and validation agree: every valid name is reachable through the API | FR-J2, FR-A2 |
| C10 | Cyclomatic complexity ≤ 10, `mypy --strict` clean, no dead code | MR-1 |

### (b) Scope

I chose what to review by risk: where earlier defects clustered, or where a fault would break a quality requirement.

- `parser.py`: all untrusted text enters here (RR-1).
- `scheduler.py`: time comparisons (the BUG-1 class) and exactly-once behaviour (FR-D2, FR-D5).
- `api.py`: body handling (the BUG-3/BUG-4 class) and limits (SR-1).
- `store.py`: error mapping and SQL.

I had already read `schedule.py` closely while fixing BUG-1 and BUG-2, and checked `cli.py` for C2 only. The review was done at v0.5.

### (c) Findings

For findings marked "confirmed" I reproduced the problem with a short Python snippet against `src/`.

| ID | Location | Check | Finding | Severity | Action |
|---|---|---|---|---|---|
| REV-1 (BUG-5) | `parser.py:_parse_number` | C2, C3 | `str.isdigit()` is true for `'²'`, but `int('²')` raises a plain `ValueError`, not `CronSyntaxError`. Breaks RR-1. | High | Fixed in `853efe5` (`parse` rejects non-ASCII input) |
| REV-2 (BUG-6) | `parser.py:parse`, `_parse_number` | C3 | Unicode digits are accepted (`'٣'` parses as 3), and `str.split()` splits on U+00A0. Breaks FR-P5. | Medium | Fixed in `853efe5` (ASCII check; split on `[ \t]+` only) |
| REV-3 (BUG-7) | `parser.py:_parse_item` | C4 | Steps are parsed with the field's names table, so `* * * * */MON` parses as step 1. Vixie cron forbids names in steps. | Medium | Fixed in `853efe5` (steps must be ASCII digits) |
| REV-4 | `scheduler.py:latest_due`, `_latest_in_windows` | C1 | Aware datetimes in the same zone are compared by wall time. Confirmed: London job `30 1 * * *`, `now` = 01:15 (fold=1) on 25 Oct 2026: `latest_due` returns `None` although 01:30 (fold=0) is past. | Medium (latent: `SystemClock` returns UTC) | Fixed in `853efe5` (compare in UTC) |
| REV-5 (BUG-8) | `parser.py:_parse_number`, `_parse_item` | C2 | `int()` refuses digit strings over 4,300 characters with `ValueError`. Confirmed with `'1'*5000`. Breaks RR-1; API and CLI not affected. | Low | Fixed in `e4969f8` (numbers and steps at most 4 digits) |
| REV-6 (BUG-9) | `store.py:_db`, `claim_run`; `scheduler.py:_tick_job` | C2, C8 | A job deleted between `list_jobs()` and `claim_run()` raises `IntegrityError` (confirmed), which `_tick_job` does not catch, so `tick()` raises. Breaks FR-D4. | Medium (needs a race) | Fixed in `e4969f8` (`claim_run` returns False) |
| REV-7 | `scheduler.py:_execute`, `store.py:finish_run` | C8 | If `finish_run` fails, the run stays `running`. | Low | Accepted: follows from FR-D5; logged |
| REV-8 | `store.py:delete_job` | C10 | Runs are deleted by hand despite `ON DELETE CASCADE`. | Info | Accepted: harmless |
| REV-9 | `api.py:_route` | C10 | The route table is rebuilt on every request. | Info | Accepted: costs microseconds |
| REV-10 | `api.py:_route` | C9 | A job named `upcoming` cannot be deleted (`DELETE /jobs/upcoming` returns 405). | Low | Documented; reserve the name in FR-J2 |
| REV-11 | `api.py:_create_job`, `store.py:validate_job` | C7 | The 256-character limit is checked only in `/next` (confirmed). | Low | Accepted: the 4 KiB body cap bounds the work |
| REV-12 | `api.py:_int_param` | C3 | `int()` accepts `'٣'`, `'1_0'`, `' 5 '`. | Low | Accepted: still range-checked |

Checked and clean: C5 (placeholders everywhere) and C6 (`_dispatch` reads the body before routing).

In total: 6 defects confirmed and fixed (REV-1 to REV-6; five of them are BUG-5 to BUG-9, and REV-4 was latent) and 6 accepted or informational (REV-7 to REV-12). Checklist items C1 and C6 came from bugs I had already found (BUG-1, BUG-3/4), so the review was not fully independent of my earlier testing.

### (d) Review vs static analysis vs fuzzing

| Finding | ruff, mypy --strict | Fuzzing, CI profile (400) | Fuzzing, 5,000 examples | Review |
|---|---|---|---|---|
| REV-1 `'²'` | – | – | – | ✔ |
| REV-2 U+00A0 / U+0663 | – | U+00A0 part, in one full run only | U+00A0 part only, reliably: `'\xa0@yearly'` (`evidence/v0.5-fuzz-5000-examples-before-review-fixes.txt`) | ✔ |
| REV-3 `*/MON` | – | – | – | ✔ |
| REV-4 wall-time comparison | – | – | – | ✔ |
| REV-5 > 4,300 digits | – | – | – (`st.text(max_size=80)` cannot produce it) | ✔ |
| REV-6 FK race | – | – | – | ✔ |

Static analysis found none of these: they are semantic faults, not type errors. Fuzzing found one input class, once at the CI budget and reliably only at 5,000 examples, and could never report REV-3: the fuzz tests have no oracle for "accepted but should not be". Review found the grammar, `fold` and race faults, but missed BUG-3, BUG-4 and BUG-10, which only showed when the real server ran.

## 5.2 CI pipeline construction

`.github/workflows/ci.yml` runs its stages in order of cost, each gated by `needs:`:

| Stage | Job | Content | Requirement |
|---|---|---|---|
| 1 | `static` | `ruff check`, `ruff format --check`, `mypy src` (strict, McCabe ≤ 10) | MR-1 |
| 2–5 | `tests`, matrix `ubuntu-latest` × `windows-latest`, `HYPOTHESIS_PROFILE=ci` | 2 unit; 3 integration + system; 4 property, differential, fuzz; 5 `coverage report --fail-under=95` (combined statement + branch total) | all FR, RR, SR; QR-5 |
| 6 | `performance` | `tools/bench.py`, `tools/bench_scheduler.py`, then `tools/check_targets.py --margin 2` | QR-2, QR-3 |

**Ordering.** Cheap checks run first (static, then unit, then socket/subprocess, then generated tests), so a failure stops the run early. `--cov-append` makes the stage-5 gate cover stages 2–4. `fail-fast: false` keeps one platform running when the other fails.

**Windows in the matrix.** BUG-2 and BUG-3 appeared only on Windows, so a Linux-only pipeline would pass with either reintroduced. I planned the Windows leg in test plan v3; it entered `ci.yml` in commit `cd01873` (v0.5).

**Performance margin.** Shared runners vary a lot, so a gate exactly at QR-2/QR-3 would fail at random. A 2× margin still catches a change in complexity class (the naive search was far beyond 2×). I check the exact targets on my laptop (LO4 G8).

**What the gates do not check.** The coverage gate checks the combined statement + branch total, but QR-5 is branch coverage. Both are now ≥ 95% (95% and 95.5%, LO3 3.3), but the gate alone did not show that branch coverage was at 94.8% when it first passed. The performance gate checks the named worst cases and the percentiles (QR-2 median, p99 and worst case; QR-3 p95), not `max_ms` of the random sample. QR-1 (`tools/reliability.py`) and QR-4 (`tools/loadtest.py`) are run by hand and not gated.

**Local runner.** The workflow has **not** run on GitHub, because the repository is not pushed. `ci/run_pipeline.py LABEL` runs the same stages locally, stops at the first failure and writes `evidence/ci/LABEL.log` (commit, per-stage duration and result, output tail). Those logs are my CI evidence, and they cover only the Windows leg.

## 5.3 Automation

**Automated** (every pipeline run):

- Static analysis: ruff (lint, format, complexity) and mypy `--strict`.
- Unit, integration and system tests (real socket, CLI subprocess, SQLite fault injection).
- Property, model-based, differential and fuzz tests with `HYPOTHESIS_PROFILE=ci` (400 examples; see LO2 "Instrumentation").
- Coverage gate (≥ 95%, combined statement + branch) and performance gate (2× margin).

The QR-1 reliability run (`tools/reliability.py`, 26.9 s) and the QR-4 load test (`tools/loadtest.py`) I run by hand, not in CI (`evidence/reliability.json`, `evidence/loadtest.json`).

**Still manual:** code review (it needs judgement about the specification, `fold` and races); triage of oracle disagreements such as ORC-1 and SPEC-1 (triaged cases are then encoded in `tests/differential/test_vs_croniter.py`); and choosing DST scenarios, which then run automatically.

## 5.4 Demonstrating the pipeline works

The first three local pipeline runs failed, each for a real reason, and each was fixed before the next run.

| Run | Commit | Result | Cause and fix |
|---|---|---|---|
| 1, `evidence/ci/red-coverage-gate.log` | `82abde5` | Stages 1–4 pass; **stage 5 coverage gate fails at 86%**; stage 6 not run | `cli.py` and `__main__.py` at 0%: `test_cli.py` runs the CLI as a subprocess, which coverage did not measure. Fixed in `5af4e12` by enabling coverage's subprocess patch (`patch = ["subprocess"]` under `[tool.coverage.run]` in `pyproject.toml`). |
| 2, `evidence/ci/red-coverage-94.log` | `f16be8f` | Stages 1–4 pass; **stage 5 fails at 94%** | With the CLI measured, the report showed untested error paths: an invalid `Content-Length` header in the API, and the scheduler's handling of a store failure while listing jobs or saving a result. Added three tests (four cases) in `faa2976` (`test_sr1_invalid_content_length_is_400`, `test_rr3_tick_aborts_cleanly_when_jobs_cannot_be_listed`, `test_rr3_job_runs_but_failed_status_write_is_reported`). |
| 3, `evidence/ci/green.log` | `faa2976` | **All six stages pass** | Coverage 95%. The log lists README and docs as uncommitted: only documentation was being edited during the run. |
| 4, `evidence/ci/red-demo-bug1-revert.log` | branch `demo/ci-catches-regression`, `b6ad56f` | Stages 1–2 pass; **stage 3 fails** on `test_fr_t3_after_second_occurrence_does_not_go_back_in_time`; later stages not run | Seeded regression: the BUG-1 fix reverted, to check the pipeline catches a known DST defect. The unit tests passed; only the DST integration test caught it. |
| 5, `evidence/ci/green-final.log` | `3637ce7` | **All six stages pass**, no uncommitted files; combined coverage 95%, branch-only 128/134 = 95.5% | Final run on main after the review fixes. |

Each red run stopped at the failing stage, as `needs:` does in the workflow, and the log named the
failing command and test. Run 1 exposed a gap in my measurement; run 2 showed error paths no test reached.

**What else CI would catch** (these are the tests that guard earlier fixes; only the BUG-1 row was run as a demo, run 4 above):

| Regression | Stage and tests that would fail |
|---|---|
| Revert BUG-1 (compare `candidate > after` by wall time) | Stage 3: `test_fr_t3_after_second_occurrence_does_not_go_back_in_time`, `test_runs_stay_strictly_increasing_in_real_time_across_transitions` |
| Remove `OSError` from the `except` in `schedule.py:get_zone` (BUG-2) | Stage 3, **Windows leg only**: `test_fr_t4_unknown_zone_is_rejected`, `test_sr2_injection_in_name_expr_tz_is_rejected` |
| Read the body only in `_create_job` instead of `_dispatch` (BUG-4) | Stage 3: `test_bug4_requests_with_unexpected_bodies_get_a_reply`; stage 4: `test_rr2_api_never_returns_500` |
