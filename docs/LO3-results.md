# LO3: Testing techniques, adequacy criteria and results

This document covers my techniques, how I judged my testing, and what the results show. Figures come from tag `v1.0-submission`. `docs/LO3-test-results.md` lists every test.

## 3.1 Range of techniques

- Boundary values: field ranges and request limits have clear edges, so I tested both sides (`test_parser.py::test_fr_p1_*`, `test_api.py::test_sr1_*`).
- Decision table: the day rule has 10 cases, so `test_fr_s2_day_rule_decision_table` has one row for each.
- Time-zone scenarios: clock-change faults only show on real change days. I used London, New York and Lord Howe (30-minute shift) (`tests/integration/test_timezones.py`).
- Test doubles: a fake clock, a spy and a fault switch make the scheduler repeatable and let me force failures (`tests/doubles.py`).
- Black-box system tests: I ran the command line and API as a real program, which finds faults unit tests cannot see (`tests/system/test_cli.py`, `tests/system/test_api.py`).
- Property-based testing: a slow but simple checker verifies the scheduler's answers on generated expressions (`tests/oracle.py`).
- Metamorphic testing: some rules need no checker. A different start time or an equivalent rewrite must give the same answer (`test_m1_*` to `test_m3_*`).
- Differential testing: the library croniter does the same job independently, so I compare against it in UTC (`tests/differential/test_vs_croniter.py`).
- Fuzzing: the parser and API take untrusted input, so I fed them odd text (`tests/fuzz/test_fuzz.py`).
- Model-based testing: `SchedulerMachine` runs long random sequences of adding, moving the clock and restarting.
- Statistical and load tests: QR-1 is a failure-rate target (`tools/reliability.py`). QR-2 to QR-4 are speed targets (`tools/bench.py`, `tools/bench_scheduler.py`, `tools/loadtest.py`).
- Code review and static analysis: these find faults no input reaches (LO5 5.1).

I carried out every technique planned in LO1 except mutation testing, which I dropped in plan v6 (LO4 G1).

## 3.2 Evaluation criteria for the adequacy of the testing

I fixed each criterion before I had results (LO1, LO2).

- Requirement coverage: every requirement has at least one named test or check (MR-1 and MR-3 are checked by the linter, type checker and review).
- Boundary completeness: every number limit is tested on both sides, because off-by-one mistakes hide there.
- Branch coverage of at least 95% (QR-5): branches expose untested error paths. The CI gate mixes lines and branches, so I report QR-5 separately.
- Agreement with a second opinion: no disagreements in at least 10,000 random cases (QR-1).
- Speed: I measured percentiles against QR-2 to QR-4, because one timing hides slow cases.
- Defects per technique: this shows which ones paid off.

## 3.3 Results of testing

All 193 test cases (101 test functions plus the model test) pass (`evidence/coverage.txt`, `evidence/ci/green-final.log`).

**Coverage** (`evidence/coverage.txt`):

- Parser, schedule, store and `__main__` are at 100%. The api is at 97%, scheduler 95%, clock 88% and cli 73%.
- The combined total is 95%, so the gate passes.
- Branch-only coverage (QR-5) is 128 of 134 (95.5%). Before two field-type tests it was 127/134 (94.8%), so I had narrowly missed QR-5 while the gate passed.
- My first gated run showed 86%, because the command-line subprocess was unmeasured. Measuring it and adding three error-path tests gave 95%.
- The cli stays at 73% because the `serve` test kills the server before coverage is saved.

**Speed and reliability** (`evidence/reliability.json`, `evidence/bench/*.json`, `evidence/loadtest.json`):

- QR-1 (`82abde5`): against croniter in UTC there were 0 disagreements in 10,000 cases. The upper bound is 2.995×10⁻⁴ against a target below 3×10⁻⁴, so it is met, only just. Against my slow checker in the reliability tool's seven zones there were 0 in 2,000 (bound 1.5×10⁻³).
- QR-2: median, p99 and max went from 11.08 / 742.7 / 1,189 ms (`v0.3-search`) to 0.011 / 0.126 / 27.8 ms (`v0.6-fast`). The targets are 0.5 / 5 / 50 ms. Missed first, then met.
- QR-3: median 495.5 ms and p95 696 ms at `v0.6-fast`, then 20.2 ms and 33.3 ms at `v0.7-qr3`. The target is 250 ms or less. Missed first, then met.
- QR-4: 1,000 requests, 0 errors, 0 lost writes. An earlier run (`evidence/loadtest.json` in 83064e7) gave p95 83.5 ms at 354 requests/s; the final run gave 47.7 ms at 817 requests/s. The target is 100 ms or less, met both times.

**Seeded regression.** When I put the BUG-1 fault back (LO5 5.4, run 4), all unit tests passed and only the time-zone integration test failed.

## 3.4 Evaluation of the results

**Defects found.** Hashes are fix commits. BUG is a product fault, TD a test fault, ORC a croniter fault, SPEC a requirement fault.

| ID | Found by | Problem | Fixed in commit |
|---|---|---|---|
| BUG-1 | `test_fr_t3_after_second_occurrence_does_not_go_back_in_time`, `evidence/v0.4-first-tz-run.txt` | In London's repeated hour the next run could come before the start time. | `1b788f5` |
| TD-1 | Test failure, `evidence/v0.4-first-tz-run.txt` | My expected answer was wrong. | `1b788f5` |
| TD-2 | Test failure, `evidence/v0.4-first-tz-run.txt` | My gap test measured 1.5 hours instead of 30 minutes. | `1b788f5` |
| BUG-2 | `test_sr2_injection_in_name_expr_tz_is_rejected` (Windows only), `evidence/v0.4-first-scheduler-run.txt` | A quote mark in a zone name crashed the program on Windows. | `7190b3f` |
| BUG-3 | `test_sr1_body_too_large_is_413`, intermittent and hard to repeat (0/15 whole-file runs, `evidence/v0.4-bug3-flaky-before.txt`), so I wrote a repro: `evidence/v0.4-bug3-repro-before.txt` (5/20 resets), `evidence/v0.4-bug3-repro-after.txt` (0/20) | The server rejected a big request without reading it, so clients lost the reply. | `c4364db` |
| BUG-4 | Fuzzing `test_rr2_api_never_returns_500`, `evidence/v0.5-second-oracle-run.txt` | Any request with an unread body got its reply followed by a dropped connection. | `f650a17` |
| ORC-1 | Differential testing, `evidence/v0.5-first-oracle-run.txt` | croniter mishandles a one-value range, so the checker was wrong. | No product fix (test changed) |
| TD-3 | Hypothesis health check, `evidence/v0.5-first-oracle-run.txt` | My Sunday test threw away too many generated inputs. | No product fix (test changed) |
| SPEC-1 | Differential testing, `evidence/v0.5-first-oracle-run.txt` | My requirement never said whether the last day of the week is 6 or 7. | No code fix (FR-P2 clarified) |
| BUG-5 | Code review REV-1 | A superscript digit passed the digit check but crashed the number conversion. | `853efe5` |
| BUG-6 | Code review REV-2, parser fuzzing (`evidence/v0.5-fuzz-5000-examples-before-review-fixes.txt`) | Non-ASCII digits and odd spaces were accepted as valid input. | `853efe5` |
| BUG-7 | Code review REV-3 | A day name was accepted as a step, which is not valid. | `853efe5` |
| REV-4 | Code review | One function compared times the same risky way as BUG-1. | `853efe5` |
| BUG-8 | Code review REV-5 | A 5,000-digit number crashed instead of giving a clean error. | `e4969f8` |
| BUG-9 | Code review REV-6 | A job deleted during a tick stopped other due jobs from running. | `e4969f8` |
| BUG-10 | `test_qr4_concurrent_clients_no_errors_no_lost_writes`, intermittent; `evidence/v0.7-bug10-before.txt` (1 of 6 failed), `evidence/v0.7-bug10-after.txt` (0 of 6) | The server's waiting queue was too short, so a busy machine turned some of 20 clients away. | `f16be8f` |

Yield by technique: example tests found BUG-1 to BUG-3, fuzzing BUG-4 (and part of BUG-6), code review BUG-5 to BUG-9, the load test BUG-10, and differential testing ORC-1 and SPEC-1. Static analysis, property, metamorphic and model-based tests found none.

**Strengths**

- Review found 5 of the 10 product defects (BUG-5 to BUG-9). Four were in the parser, which has 100% coverage. No test gave it a superscript digit. Coverage shows a line ran, not that the right input did.
- Running the real system found platform and timing faults review missed. BUG-2 and BUG-3 only appeared on Windows, and BUG-3 and BUG-10 only under load.
- The checker tests found no product defects after v0.5. They did make the QR-2 rewrite (`fbc26b7`) and QR-3 change (`4f4eec4`) safe, because both landed with the tests unchanged and passing.

**Weaknesses**

- Fuzzing depends on how many examples it runs. At 400 it caught BUG-6 in only one full local pipeline run. At 5,000 it caught it reliably.
- croniter is compared in UTC only, and the known differences D1 and D3 are skipped.
- My slow checker shares the parser with the product, so a parser fault would fool both. The first QR-1 run gave 7,387 false disagreements from an out-of-date filter, so I now check every disagreement by hand.

## Summary

Every requirement has a passing test or check, and every number target is met at the final version. This does not prove cronlens has no faults. The QR-1 bounds only hold for inputs from `tools/cron_gen.py`, the multi-zone result rests on 2,000 cases, and the cli is at 73%. LO4 covers how I would close these gaps.
