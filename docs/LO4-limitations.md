# LO4: Limitations, targets and next actions

The targets are the ones fixed in `docs/LO1-requirements.md` before testing. Results are from
`docs/LO3-results.md` and the `evidence/` folder.

## 4.1 Gaps and omissions in the testing

| # | Gap | Why it matters | Evidence |
|---|---|---|---|
| G1 | **No mutation testing.** I dropped it in plan v6 to keep within the time available; mutmut 3 also needs `fork()`, which Windows does not have. | QR-5 has no measure of whether the tests would notice a fault. Review found BUG-5 to BUG-8 in `parser.py` at 100% coverage, which is what mutation testing is meant to expose. | `docs/bug-log.md`; `evidence/coverage.txt` |
| G2 | **Coverage is not correctness.** | The coverage figure says what ran, not what was checked (LO3 3.4). | LO3 3.4 |
| G3 | **CLI not measured by coverage until the end.** `cli.py` and `__main__.py` showed 0% because `test_cli.py` runs them in a subprocess. Fixed by enabling coverage's subprocess patch in `pyproject.toml`. Also, found on review: the CI gate (`coverage report --fail-under=95`) measured a different metric from QR-5. The gate checks the combined statement + branch total; QR-5 is branch coverage only. | Until the fix, the 86% total under-reported what was tested and could hide a CLI branch that really is untested. When the gate first passed, branch-only coverage was 94.8% (127/134), so QR-5 was narrowly missed while CI was green. Two field-type tests brought it to 96.3% (129/134). `cli.py` stays at 73% because the killed `serve` process never writes coverage data. | `evidence/ci/red-coverage-gate.log`; `evidence/coverage.txt` (Branch and BrPart columns) |
| G4 | **DST tested on a handful of zones.** Hand-written cases cover London, New York and Lord Howe; properties sample 9 zones (`tests/strategies.py`). | Zones with unusual rules, such as Europe/Dublin's negative DST, are not covered, and the 9 sampled zones get no hand-checked expected values. | `tests/integration/test_timezones.py` |
| G5 | **croniter cannot judge every input.** ORC-1 is a croniter bug, D1 and D3 are excluded divergences, and D2 limits the comparison to UTC. | For day fields containing `*` (D1), day-of-week steps reaching 7 (D3) and any non-UTC zone, the only check is my own oracle. | `tests/differential/test_vs_croniter.py` header |
| G6 | **Common-mode failure in the brute-force oracle.** `tests/oracle.py` uses the product's parser (`CronExpr`), `matches()` and `get_zone()`. | A parser or matching defect would appear in both, and the property tests would still pass. | `tests/oracle.py` docstring |
| G7 | **One scheduler process only.** No tests for two scheduler instances on one database or clock skew between processes. | Out of scope (single process), but a user running two `cronlens serve` processes is plausible. | LO1 scope |
| G8 | **Performance measured on one machine** (8 cores, Windows 11). The CI gate allows 2× the target (`tools/check_targets.py --margin 2`). | Results may not transfer to slower hardware, and the CI gate only catches large regressions. | `machine` field in `evidence/bench/v0.6-fast.json` |
| G9 | **Logs are not asserted.** No test checks the `cronlens.api` or `cronlens.scheduler` log lines. | A missing or changed log line would go unnoticed. | LO2 "Instrumentation gaps" |
| G10 | **Fuzzing budget too low for some defects.** At 400 examples the near-miss fuzzer failed on the BUG-6 input class in only one full CI-profile run; at 5,000 examples it failed reliably (LO3 3.4). | Normal CI runs would mostly miss that class of input. | `evidence/v0.5-fuzz-5000-examples-before-review-fixes.txt` |
| G11 | **Durability trade-off.** QR-3 was met by SQLite WAL + `synchronous=NORMAL`, which survives a process crash but not power loss. No test simulates power loss. | A run recorded just before a power cut could be lost, then repeated (FR-D2). | `src/cronlens/store.py`; commit `4f4eec4` |
| G12 | **The QR-1 bound rests on assumptions.** It assumes the cases are independent, and it is conditional on the input distribution of `tools/cron_gen.py`. The croniter run is UTC only and leaves out the D1 and D3 cases; the brute-force run covers seven zones but shares the parser (G6). | If the generator under-samples the forms people actually write, the bound says less about real use. It holds for this input distribution only, and only for `next_run`: real defects such as BUG-4 (API body handling) and BUG-10 (listen backlog) lie outside anything the oracle comparison exercises. | `tools/reliability.py` docstring |
| G13 | **Timing-dependent tests.** BUG-3 and BUG-10 were intermittent and only failed under load. The QR-4 test now passes 6/6, but six runs on one machine is weak evidence; the load test was re-run after the BUG-10 fix (`evidence/loadtest.json`). | Another concurrency defect could still pass most runs. | `evidence/v0.7-bug10-*.txt` |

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
| QR-1 | croniter: 0 disagreements in 10,000 counted cases, UTC only (46 no-run inputs were replaced by new ones and not counted), 95% upper bound 2.995×10⁻⁴. Brute-force oracle: 0 in 2,000 cases across seven zones, bound 1.5×10⁻³ (weaker, and it shares the parser, G6) | Met, just: 2.995×10⁻⁴ < 3×10⁻⁴, for the croniter run only and with the G12 assumptions |
| QR-2 | median 0.011 ms, p99 0.126 ms, max 27.8 ms at `v0.6-fast`; 11.08 / 742.7 / 1,189 ms at `v0.3-search` | Met after rework |
| QR-3 | p95 33.3 ms at `v0.7-qr3`; 696 ms at `v0.6-fast` | Met after rework, with the G11 trade-off |
| QR-4 | After the BUG-10 fix: 1,000 requests from 20 clients, 0 errors, 0 lost writes, median 22.1 ms, p95 47.7 ms, max 64.7 ms (`evidence/loadtest.json`). The earlier p95 of 83.5 ms predates BUG-10 | Met, but see G13 |
| QR-5 | Branch only: 94.8% (127/134) when the gate first passed, 96.3% (129/134) after adding EP tests for wrong field types (`test_fr_a2_wrong_field_types_are_400`). The combined statement + branch total, which the CI gate checks, is 95%. Per module: parser, schedule, store, `__main__` 100%; api 97%; scheduler 95%; clock 88%; cli 73% | Met after adding the field-type EP tests; narrowly missed before them (G3) |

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
| A6 | Run the QR-4 test 50 times on the Linux and Windows CI runners | G13 | ~1 h |
| A7 | Assert key log lines with `caplog` (tick summary, `job=… not run`, API `status=`) | G9 | ~1 h |
| A8 | Repeat `tools/bench.py` and `tools/bench_scheduler.py` on the Linux CI runner and record both machines | G8 | ~1 h |
| A9 | Weight `tools/cron_gen.py` towards common crontab forms and report QR-1 for that distribution too | G12 | ~1 h |
| A10 | If multi-instance use comes into scope: run two schedulers on one database in the stateful model test and check I1 (no double run) | G7 | ~3 h, may need a product change |

QR-5 is now met (branch 96.3%), so A1 would add margin rather than close a gap; A2 adds the
fault-detection measure QR-5 lacks. A3 to A10 strengthen the oracles and test inputs rather than move a target figure.
