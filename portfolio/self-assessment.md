# Self-assessment (Microsoft Form answers)

Portfolio: `portfolio/portfolio.pdf`. Level wording is from the grading scheme: 3 "sound", 4 "excellent ... carried out thoroughly and this is evidenced", 5 "exceptional ... approaches that go beyond those taught in the course ... provide significant improvement".

## Weights

| LO | Weight | Reason |
|---|---|---|
| LO1 Requirements and strategy | 20% | Solid and complete; nothing beyond the course. |
| LO2 Test plan and instrumentation | 15% | Plan is strong, but the instrumentation is ordinary logging plus test doubles. |
| LO3 Techniques, coverage, yield | 25% | Strongest part: differential, metamorphic, model-based and fuzz testing found real defects. |
| LO4 Limitations and statistics | 20% | Statistical reliability bound and profiling-driven fixes. Some targets were set without a measurement behind them. |
| LO5 Review and CI | 20% | Checklist review found 5 bugs; the pipeline has caught real failures, but only locally and only on Windows. |
| **Total** | **100%** | |

## Scores

### LO1 (weight 20)

| | Score | Justification |
|---|---|---|
| 1.1 | 4 | Excellent: 40 requirements in `docs/LO1-requirements.md`, covering functional, five measurable QRs with numeric targets, robustness, security and qualitative MR. Not 5: nothing here goes beyond the course. |
| 1.2 | 4 | Excellent: LO1 §1.2 assigns every requirement to unit, integration (real `zoneinfo`, real SQLite) or system (subprocess, real socket), and `docs/traceability.md` confirms each one at that level. |
| 1.3 | 4 | Excellent: each requirement group has a technique matched to its risk (decision table for FR-S2, model-based test for FR-D2, statistical testing for QR-1), mapped in `docs/traceability.md`. |
| 1.4 | 4 | Excellent: weaknesses were recorded before testing (LO1 §1.4), and two of them were later confirmed (ORC-1, SPEC-1). |
| **LO1** | **16/20** | |

### LO2 (weight 15)

| | Score | Justification |
|---|---|---|
| 2.1 | 4 | Excellent: the plan predates the code (`v0.1-plan`) and has six versions tied to tags with evidence. Failing-test-first commits are visible in `git log`. |
| 2.2 | 4 | Excellent: `docs/LO2-test-plan.md` names concrete plan mistakes (QR-3 set without a prototype, no review step in v1, the BUG-3 symptom fix) alongside what worked. |
| 2.3 | 3 | Sound: structured logs in `api.py` and `scheduler.py` plus `FakeClock`, `SpyRunner` and `FaultyConnection` in `tests/doubles.py` are clearly presented. The product instrumentation itself is basic: no counters and no tick timing. |
| 2.4 | 4 | Excellent: three concrete gaps, each tied to a consequence (the QR-3 miss needed profiling; logs are not asserted; no tick duration), with a fix (A8). |
| **LO2** | **15/20** | |

### LO3 (weight 25)

| | Score | Justification |
|---|---|---|
| 3.1 | 5 | Exceptional: beyond the course techniques, I used differential testing against croniter, metamorphic relations, Hypothesis property and stateful model-based tests, and grammar-aware fuzzing. These found BUG-4, ORC-1 and SPEC-1, and they are what made the QR-2 and QR-3 rewrites safe (`fbc26b7`, `4f4eec4`). |
| 3.2 | 4 | Excellent: criteria were fixed before the results, including defect yield per technique. Not 5: the planned fault-detection criterion (mutation score) was never measured. |
| 3.3 | 4 | Excellent: 255 passing tests, every defect traced to the technique that found it and its fixing commit (`docs/bug-log.md`), and performance results as percentiles in `evidence/`. Final branch coverage 95% (`evidence/ci/green.log`). |
| 3.4 | 4 | Excellent: the evaluation is backed by evidence. Review found the most entries (6 of 16), four of them in `parser.py` at 100% coverage, and the oracles' own failures (ORC-1, 7,387 false disagreements) were triaged rather than counted. |
| **LO3** | **17/20** | |

### LO4 (weight 20)

| | Score | Justification |
|---|---|---|
| 4.1 | 4 | Excellent: eleven gaps G1–G11 in `docs/LO4-limitations.md`, each with why it matters and evidence (no mutation testing, common-mode oracle, power-loss durability). |
| 4.2 | 3 | Sound: every target is numeric and was fixed before measurement. Some motivations are thin, and QR-3's 250 ms had no prototype behind it. |
| 4.3 | 5 | Exceptional: QR-1 is reported as a statistical bound (0 disagreements in 12,000 cases, 95% upper bound 2.5×10⁻⁴, `evidence/reliability.json`) with its assumptions stated. The QR-3 miss (p95 696 ms) was diagnosed by profiling and fixed to 33.3 ms. Both go beyond pass/fail testing. |
| 4.4 | 4 | Excellent: ranked actions A1–A10 with effort estimates and the gap or target each closes, including the case count needed for a 3×10⁻⁵ bound. |
| **LO4** | **16/20** | |

### LO5 (weight 20)

| | Score | Justification |
|---|---|---|
| 5.1 | 4 | Excellent: risk-based review against a 10-item checklist traced to requirements and past bugs. 12 findings, each confirmed; 5 became BUG-5–9. Review is compared with static analysis and fuzzing on the same findings. |
| 5.2 | 3 | Sound: `.github/workflows/ci.yml` is staged cheapest first, has an OS matrix justified by BUG-2/3, and its performance gate has a stated margin. It has never run on GitHub, and only the Windows leg has been exercised locally. |
| 5.3 | 4 | Excellent: static analysis, all test levels, fault injection, coverage and performance gates are automated, and the manual steps are justified. |
| 5.4 | 4 | Excellent: real (not staged) red runs stopped at the right stage: the coverage gate at 86% (`evidence/ci/red-coverage-gate.log`) and again at 94% (`evidence/ci/red-coverage-94.log`), followed by a green run (`evidence/ci/green.log`, commit `faa2976`, all six stages pass). If the green log is missing, this drops to 3. |
| **LO5** | **15/20** | |

## Weighted total

| LO | Score /20 | Weight | Contribution (score/20 × weight) |
|---|---|---|---|
| LO1 | 16 | 20 | 16.00 |
| LO2 | 15 | 15 | 11.25 |
| LO3 | 17 | 25 | 21.25 |
| LO4 | 16 | 20 | 16.00 |
| LO5 | 15 | 20 | 15.00 |
| **Total** | | 100 | **79.5** |

Two 5s (3.1, 4.3), fifteen 4s and three 3s (2.3, 4.2, 5.2). The 5s rest on evidence an auditor can check in the repo: `tests/differential/`, `tests/property/test_scheduler_model.py`, `evidence/reliability.json` and `evidence/bench/scheduler-v0.7-batched.json`.
