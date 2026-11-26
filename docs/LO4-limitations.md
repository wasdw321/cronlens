# LO4: Limitations, targets and next actions

The targets are the ones fixed in `docs/LO1-requirements.md` before testing. Results are from
`docs/LO3-results.md` and the `evidence/` folder.

## 4.1 Gaps and omissions in the testing

| # | Gap | Why it matters | Evidence |
|---|---|---|---|
| G1 | **No mutation testing.** I dropped it in plan v6 to keep within the time available; mutmut 3 also needs `fork()`, which Windows does not have. | QR-5 has no measure of whether the tests would notice a fault. Review found BUG-5 to BUG-8 in `parser.py` at 100% coverage, which is what mutation testing is meant to expose. | `docs/bug-log.md`; `evidence/coverage.txt` |
| G2 | **Coverage is not correctness.** | The coverage figure says what ran, not what was checked (LO3 3.4). | LO3 3.4 |
| G3 | **CLI not measured by coverage until the end.** `cli.py` and `__main__.py` showed 0% because `test_cli.py` runs them in a subprocess. Fixed by enabling coverage's subprocess patch in `pyproject.toml`. | Until the fix, the 86% total under-reported what was tested and could hide a CLI branch that really is untested. Final total 95%; `cli.py` stays at 73% because the killed `serve` process never writes coverage data. | `evidence/ci/red-coverage-gate.log` |
| G4 | **DST tested on a handful of zones.** Hand-written cases cover London, New York and Lord Howe; properties sample 9 zones (`tests/strategies.py`). | Zones with unusual rules, such as Europe/Dublin's negative DST, are not covered, and the 9 sampled zones get no hand-checked expected values. | `tests/integration/test_timezones.py` |
| G5 | **croniter cannot judge every input.** ORC-1 is a croniter bug, D1 and D3 are excluded divergences, and D2 limits the comparison to UTC. | For day fields containing `*` (D1), day-of-week steps reaching 7 (D3) and any non-UTC zone, the only check is my own oracle. | `tests/differential/test_vs_croniter.py` header |
| G6 | **Common-mode failure in the brute-force oracle.** `tests/oracle.py` uses the product's parser (`CronExpr`), `matches()` and `get_zone()`. | A parser or matching defect would appear in both, and the property tests would still pass. | `tests/oracle.py` docstring |
| G7 | **One scheduler process only.** No tests for two scheduler instances on one database or clock skew between processes. | Out of scope (single process), but a user running two `cronlens serve` processes is plausible. | LO1 scope |
| G8 | **Performance measured on one machine** (8 cores, Windows 11). The CI gate allows 2× the target (`tools/check_targets.py --margin 2`). | Results may not transfer to slower hardware, and the CI gate only catches large regressions. | `machine` field in `evidence/bench/v0.6-fast.json` |
| G9 | **Logs are not asserted.** No test checks the `cronlens.api` or `cronlens.scheduler` log lines. | A missing or changed log line would go unnoticed. | LO2 "Instrumentation gaps" |
| G10 | **Fuzzing budget too low for some defects.** At 400 examples the near-miss fuzzer rarely hits the BUG-6 input class (LO3 3.4). | Normal CI runs would mostly miss that class of input. | `evidence/v0.5-fuzz-5000-examples-before-review-fixes.txt` |
| G11 | **Durability trade-off.** QR-3 was met by SQLite WAL + `synchronous=NORMAL`, which survives a process crash but not power loss. No test simulates power loss. | A run recorded just before a power cut could be lost, then repeated (FR-D2). | `src/cronlens/store.py`; commit `4f4eec4` |
| G12 | **The QR-1 bound rests on assumptions.** It assumes the cases are independent and that the inputs from `tools/cron_gen.py` are like real use. The croniter run is UTC only and leaves out the D1 and D3 cases. | If the generator under-samples the forms people actually write, the bound says less about real use. It holds for this input distribution only. | `tools/reliability.py` docstring |
| G13 | **Timing-dependent tests.** BUG-3 and BUG-10 were intermittent and only failed under load. The QR-4 test now passes 6/6, but six runs on one machine is weak evidence; `evidence/loadtest.json` was recorded before the BUG-10 fix. | Another concurrency defect could still pass most runs. | `evidence/v0.7-bug10-*.txt` |

## 4.2 Target levels

| Req. | Target (LO1) |
|---|---|
| QR-1 | 0 disagreements in ≥ 10,000 random cases ⇒ failure rate < 3×10⁻⁴ per call (95% confidence) |
| QR-2 | `next_run` median ≤ 0.5 ms, p99 ≤ 5 ms, worst ≤ 50 ms |
| QR-3 | one `tick()` over 1,000 jobs ≤ 250 ms |
| QR-4 | 20 clients: 0 errors, 0 lost writes, p95 ≤ 100 ms |
| QR-5 | branch coverage ≥ 95% |

## 4.3 Attained vs target

| Req. | Attained | Verdict |
|---|---|---|
| QR-1 | 0 disagreements in 10,000 cases vs croniter (46 no-run cases replaced, not counted) and 0 in 2,000 vs brute force; combined upper bound 2.5×10⁻⁴ | Met (with the G12 assumptions) |
| QR-2 | median 0.011 ms, p99 0.126 ms, max 27.8 ms at `v0.6-fast`; 11.08 / 742.7 / 1,189 ms at `v0.3-search` | Met after rework |
| QR-3 | p95 33.3 ms at `v0.7-qr3`; 696 ms at `v0.6-fast` | Met after rework, with the G11 trade-off |
| QR-4 | 0 errors, 0 lost writes, p95 83.5 ms | Met, but see G13 |
| QR-5 | 86% before the subprocess fix; parser, schedule, store 100%; api 94%; scheduler 89%; clock 88%. Final total 95%; `cli.py` stays at 73% because the killed `serve` process never writes coverage data. | Met, with no margin (`evidence/ci/green.log`) |

QR-2 and QR-3 were missed on first measurement and met only after profiling. I set QR-3 without
measuring a prototype; LO2 records that as a planning mistake.

## 4.4 Actions needed to meet the targets

In priority order. Effort is my estimate for one person.

| # | Action | Closes | Effort |
|---|---|---|---|
| A1 | Add `FaultSwitch` tests for the uncovered error branches: `api.py` 88–90, 164–169, 187, 200, 252–253; `scheduler.py` 50–51, 63, 81–84, 104, 128–130 | QR-5 | ~2 h |
| A2 | Run mutmut on the `ubuntu-latest` CI job over `parser.py`, `schedule.py`, `scheduler.py`; turn survivors into new tests or "equivalent mutant" notes | G1 | ~2–3 h, plus triage |
| A3 | Give `tests/oracle.py` its own field expansion written from `man 5 crontab`, so it no longer shares the parser and `matches()` | G6, G5 | ~3 h |
| A4 | Generate DST cases from `zoneinfo` transition data for every zone in one year, checking only invariants (strictly increasing, no run in a gap, one run per overlap) | G4 | ~3–4 h |
| A5 | Add non-ASCII digits and whitespace to the near-miss strategy in `tests/fuzz/test_fuzz.py`, so 400 examples hit the BUG-6 class | G10 | ~1 h |
| A6 | Run the QR-4 test 50 times on the Linux and Windows CI runners and re-run `tools/loadtest.py` after the BUG-10 fix | G13 | ~1 h |
| A7 | Assert key log lines with `caplog` (tick summary, `job=… not run`, API `status=`) | G9 | ~1 h |
| A8 | Repeat `tools/bench.py` and `tools/bench_scheduler.py` on the Linux CI runner and record both machines | G8 | ~1 h |
| A9 | Weight `tools/cron_gen.py` towards common crontab forms and report QR-1 for that distribution too | G12 | ~1 h |
| A10 | If multi-instance use comes into scope: run two schedulers on one database in the stateful model test and check I1 (no double run) | G7 | ~3 h, may need a product change |

A1 is for whatever QR-5 gap remains after the subprocess fix; A2 adds the fault-detection measure
QR-5 lacks. A3 to A10 strengthen the oracles and test inputs rather than move a target figure.
