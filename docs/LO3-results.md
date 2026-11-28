# LO3: Testing techniques, adequacy criteria and results

Final state: tag `v1.0-submission`. The suite has 193 tests (pytest, dev profile), all passing
(`evidence/coverage.txt`). Requirement IDs are from `docs/LO1-requirements.md`, defect IDs from
`docs/bug-log.md`, and the test for each requirement is in `docs/traceability.md`.

## 3.1 Range of techniques

| Technique | Where | Requirements |
|---|---|---|
| Equivalence partitioning + boundary values | `test_parser.py::test_fr_p1_*`; `test_api.py::test_sr1_*` | FR-P1–P5, FR-S4, SR-1 |
| Decision table (10 rows, from `man 5 crontab`) | `test_fr_s2_day_rule_decision_table` | FR-S2 |
| DST scenario tests on real transitions (London, New York, Lord Howe's 30-minute shift) | `tests/integration/test_timezones.py` | FR-T1–T4 |
| Test doubles: `FakeClock` stub, `SpyRunner` spy, `FaultSwitch` fault injection | `tests/doubles.py` | FR-D1–D5, RR-3 |
| Black-box system tests (real subprocess, real socket) | `tests/system/test_cli.py`, `test_api.py` | FR-C, FR-A, RR-2, RR-3, QR-4 |
| Property-based testing against the brute-force oracle | `test_p1_p2_p3_*`, `test_p4_*`; `tests/oracle.py` | FR-S3, FR-S4 |
| Metamorphic testing (M1 earlier start, M2 equivalent rewrites, M3 Sunday as 0 or 7) | `test_m1_*`, `test_m2_*`, `test_m3_sunday_as_0_or_7` | FR-S3, FR-P1, FR-P3 |
| Differential testing against croniter 7.0 (UTC) | `tests/differential/test_vs_croniter.py` | FR-S3, QR-1 |
| Grammar-aware fuzzing | `tests/fuzz/test_fuzz.py` | RR-1, RR-2 |
| Stateful model-based testing (add/advance/rewind/tick/restart, invariants I1–I4) | `SchedulerMachine` | FR-D1–D3 |
| Statistical random testing | `tools/reliability.py` | QR-1 |
| Benchmarking and load testing | `tools/bench.py`, `tools/bench_scheduler.py`, `tools/loadtest.py` | QR-2–QR-4 |
| Code review and static analysis | LO5 5.1 (REV-1 to REV-12); ruff, `mypy --strict` | RR-1, FR-D5, MR-1, MR-3 |

## 3.2 Evaluation criteria for adequacy

I fixed each criterion before the results were known (LO1, LO2 v1–v3).

| Criterion | Measure |
|---|---|
| Requirement coverage | Every requirement has at least one named test (`docs/traceability.md`) |
| Boundary completeness | Every numeric limit tested on both sides |
| Structural coverage | Branch + statement coverage ≥ 95% (QR-5) |
| Oracle agreement | 0 disagreements in ≥ 10,000 random cases (QR-1) |
| Performance | Percentiles against the QR-2/3/4 targets |
| Defect yield per technique | Which technique found each logged defect |

## 3.3 Test results

### Coverage

Final run, 193 tests (`evidence/coverage.txt`):

| Module | parser | schedule | store | `__main__` | api | scheduler | clock | cli |
|---|---|---|---|---|---|---|---|---|
| Statement + branch | 100% | 100% | 100% | 100% | 97% | 95% | 88% | 73% |

The combined statement + branch total is **95%**; this is what the CI gate
(`coverage report --fail-under=95`) checks. QR-5 is branch coverage only: **129 of 134 branches
(96.3%)**. Before the last two tests it was 127/134 (94.8%), so the gate passed while QR-5 was
narrowly missed. The two EP tests in `test_fr_a2_wrong_field_types_are_400` (expr not a string, tz
not a string) closed it (LO4 G3).

How it got there: the first gated run showed 86%, with `cli.py` and `__main__.py` at 0% because
`tests/system/test_cli.py` runs the CLI as a subprocess, which coverage did not measure. I enabled
coverage's subprocess patch in `pyproject.toml` (LO5 5.4), then added three tests (four cases) for
error paths, which brought the total to 95% at 193 tests. `cli.py` stays at 73% because the `serve`
test kills the server process, so the server loop never writes its coverage data.

### Defects found, by technique

The bug log has 16 entries: 10 product defects (BUG-1 to BUG-10), three test defects (TD-1 to TD-3),
one oracle defect (ORC-1), one requirements ambiguity (SPEC-1) and one latent fault (REV-4).

| Technique | Defects | Evidence |
|---|---|---|
| DST integration tests | BUG-1; TD-1, TD-2 | `evidence/v0.4-first-tz-run.txt`; fix `1b788f5` |
| Injection test (SR-2) | BUG-2 (Windows only) | `evidence/v0.4-first-scheduler-run.txt`; fix `7190b3f` |
| System tests over a real socket | BUG-3 (1 MB bodies: 5/20 connection resets before, 0/20 after); BUG-10 (QR-4 test: 1 of 6 runs failed before, 0 of 6 after) | `evidence/v0.4-bug3-repro-*.txt`, `evidence/v0.7-bug10-*.txt`; fixes `c4364db`, `f16be8f` |
| API fuzzing | BUG-4 (shrunk to `GET /next?n=0` with body `{}`) | `evidence/v0.5-second-oracle-run.txt`; fix `f650a17` |
| Differential testing | ORC-1, SPEC-1 | `evidence/v0.5-first-oracle-run.txt` |
| Hypothesis health check | TD-3 | same file |
| Code review | BUG-5 to BUG-9, REV-4 | fixes `853efe5`, `e4969f8` |
| Parser fuzzing | BUG-6, after review had found it (one full CI-profile run at 400 examples; reliably at 5,000) | `evidence/v0.5-fuzz-5000-examples-before-review-fixes.txt` |
| Static analysis; property, metamorphic, model-based tests | none | |

Known differences from croniter (D1 to D3, and the ORC-1 workaround) are triaged in the header of
`tests/differential/test_vs_croniter.py`; LO4 G5 covers what that leaves unchecked.

### Performance and reliability

| Req. | Version | Result | Target | Verdict |
|---|---|---|---|---|
| QR-1 | `82abde5` | croniter (UTC): 0 disagreements in 10,000 counted cases, upper bound 2.995×10⁻⁴. Brute force (seven zones): 0 in 2,000, upper bound 1.5×10⁻³ | < 3×10⁻⁴ | met, just (croniter run) |
| QR-2 | `v0.3-search` (500 cases) | median 11.08 ms, p99 742.7 ms, max 1,189 ms | 0.5 / 5 / 50 ms | missed |
| QR-2 | `v0.6-fast` (2,000 cases) | median 0.011 ms, p99 0.126 ms, max 27.8 ms | same | met |
| QR-3 | `v0.6-fast` | median 495.5 ms, p95 696 ms | ≤ 250 ms | missed |
| QR-3 | `v0.7-qr3` | median 20.2 ms, p95 33.3 ms | ≤ 250 ms | met |
| QR-4 | load test, before the BUG-10 fix | 1,000 requests, 0 errors, 0 lost writes, p95 83.5 ms | p95 ≤ 100 ms | met (history) |
| QR-4 | load test, after the BUG-10 fix | 1,000 requests, 0 errors, 0 lost writes, median 22.1 ms, p95 47.7 ms, max 64.7 ms | p95 ≤ 100 ms | met |

Sources: `evidence/reliability.json`, `evidence/bench/*.json`, `evidence/loadtest.json`.

QR-1 is reported per oracle, not pooled, because the two runs check different things. The croniter
run is UTC only. 46 generated inputs with no run inside the search horizon were replaced by new ones
and not counted; the tool keeps generating until 10,000 cases are counted. Its bound, 2.995×10⁻⁴,
just meets the target. The brute-force run uses the seven zones listed in `tools/reliability.py`,
but has only 2,000 cases, so its bound (1.5×10⁻³) is weaker, and it shares the parser with the
product (LO4 G6). Both bounds hold only for the inputs `tools/cron_gen.py` generates (LO4 G12). The first
run reported 7,387 "disagreements", all in D1, because `reliability.py` had a stale copy of the D1
filter. I fixed this harness defect by importing the filter from the differential test (`82abde5`).

## 3.4 Evaluation of results

- **Review found the most product defects, in code that was fully covered:** 5 of the 10 (BUG-5
  to BUG-9; BUG-6 also found by fuzzing), plus the latent REV-4. BUG-5 to BUG-8 are in `parser.py`,
  at 100%. `_parse_number` ran in every parser test, but no test gave it `"²"`.
  Coverage shows a line ran, not that the right inputs reached it.
- **Static analysis found nothing**: these faults are type-correct.
- **Running the real system found the platform and timing defects.** BUG-2 and BUG-3 appeared only
  on Windows; BUG-3 and BUG-10 were intermittent and only showed under load. Review missed all three.
  Likewise, when I reverted the BUG-1 fix as a seeded regression (LO5 5.4, run 4), the unit tests
  passed and only the DST integration test caught it.
- **Fuzzing depends on the budget.** At 400 examples the near-miss fuzzer failed on BUG-6 in only
  one full CI-profile run; at 5,000 examples it failed reliably. Review had found it first.
- **The oracle tests found no product defects after v0.5.** Their job was to make the QR-2 rewrite
  (`fbc26b7`) and the QR-3 change (`4f4eec4`) safe: both landed with these tests unchanged and
  passing. Their weakness is that the brute-force oracle shares the parser with the product (LO4 G6).
- **Two "failures" were in the oracles** (ORC-1, the 7,387 false disagreements), so I triaged every
  disagreement by hand before counting it.
