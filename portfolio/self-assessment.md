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
| 1.1 | 4 | Carried out thoroughly and evidenced: 40 requirements in `docs/LO1-requirements.md`, covering functional, five measurable QRs with numeric targets, robustness, security and qualitative MR. Not 5: nothing here goes beyond the course. |
| 1.2 | 4 | LO1 §1.2 assigns every requirement to unit, integration (real `zoneinfo`, real SQLite) or system (subprocess, real socket), and `docs/traceability.md` confirms each one at that level. |
| 1.3 | 4 | Each requirement group has a technique matched to its risk (decision table for FR-S2, model-based test for FR-D2, statistical testing for QR-1), mapped in `docs/traceability.md`. |
| 1.4 | 4 | I recorded the weaknesses before testing (LO1 §1.4), and two of them were later confirmed (ORC-1, SPEC-1). |
| **LO1** | **16/20** | |

### LO2 (weight 15)

| | Score | Justification |
|---|---|---|
| 2.1 | 4 | The plan predates the code (`v0.1-plan`) and has six versions tied to tags with evidence, so it was carried out thoroughly. Failing-test-first commits are visible in `git log`. |
| 2.2 | 4 | `docs/LO2-test-plan.md` names concrete plan mistakes (QR-3 set without a prototype, no review step in v1, the BUG-3 symptom fix) alongside what worked. |
| 2.3 | 4 | The instrumentation table in LO2 lists each instrument (structured logs in `api.py` and `scheduler.py`; `FakeClock`, `SpyRunner`, `FaultSwitch` + `FaultyConnection` in `tests/doubles.py`; Hypothesis profiles; coverage; benchmarks; the CI log) with what it observes, the requirement it serves and how it is switched on. Not 5: the product instrumentation itself is basic, with no counters and no tick timing. |
| 2.4 | 4 | Three concrete gaps, each tied to a consequence (the QR-3 miss needed profiling; logs are not asserted; no tick duration), with a fix (A7, `caplog`). |
| **LO2** | **16/20** | |

### LO3 (weight 25)

| | Score | Justification |
|---|---|---|
| 3.1 | 4 | A thorough, evidenced range: on top of partitions, boundaries, a decision table and DST scenarios, I used differential testing against croniter, metamorphic relations, Hypothesis property and stateful model-based tests, and grammar-aware fuzzing. These found BUG-4, ORC-1 and SPEC-1, and they made the QR-2 and QR-3 rewrites safe (`fbc26b7`, `4f4eec4`). Not 5: these techniques are taught in the course. |
| 3.2 | 4 | Criteria were fixed before the results, including defect yield per technique. Not 5: the planned fault-detection criterion (mutation score) was never measured. |
| 3.3 | 4 | 257 passing tests, every defect traced to the technique that found it and its fixing commit (`docs/bug-log.md`), and performance results as percentiles in `evidence/`. Branch coverage 95.5% (128/134); combined statement + branch 95% (`evidence/coverage.txt`). |
| 3.4 | 4 | The evaluation rests on the evidence: review found 5 of the 10 product defects (BUG-5 to BUG-9; BUG-6 also found by fuzzing) plus the latent REV-4, four of them in `parser.py` at 100% coverage, and the oracles' own failures (ORC-1, 7,387 false disagreements) were triaged rather than counted. |
| **LO3** | **16/20** | |

### LO4 (weight 20)

| | Score | Justification |
|---|---|---|
| 4.1 | 4 | Thirteen gaps G1–G13 in `docs/LO4-limitations.md`, each with why it matters and evidence (no mutation testing, common-mode oracle, power-loss durability, a coverage gate that measured a different metric from QR-5). |
| 4.2 | 3 | Sound: every target is numeric and was fixed before measurement. Some motivations are thin, and QR-3's 250 ms had no prototype behind it. |
| 4.3 | 4 | QR-1 is reported per oracle as a statistical bound with its assumptions stated: 0 disagreements in 10,000 UTC cases against croniter, 95% upper bound 2.995×10⁻⁴, which just meets < 3×10⁻⁴; 0 in 2,000 cases against the brute-force oracle, a weaker 1.5×10⁻³ (`evidence/reliability.json`). The QR-3 miss (p95 696 ms) was diagnosed by profiling and fixed to 33.3 ms. Not 5: the rule-of-three bound is standard and profiling is taught in the course. |
| 4.4 | 4 | Ranked actions A1–A10 with effort estimates and the gap or target each closes, including the case count needed for a 3×10⁻⁵ bound. |
| **LO4** | **15/20** | |

### LO5 (weight 20)

| | Score | Justification |
|---|---|---|
| 5.1 | 4 | Risk-based review against a 10-item checklist traced to requirements and past bugs, carried out thoroughly: 6 defects confirmed and fixed (REV-1–6, five of which became BUG-5–9), 6 accepted or informational (REV-7–12). Review is compared with static analysis and fuzzing on the same findings. Checklist items C1 and C6 came from bugs I had already found, so the review was not fully independent. |
| 5.2 | 3 | `.github/workflows/ci.yml` is staged cheapest first, has an OS matrix justified by BUG-2/3, and its performance gate has a stated margin. It has never run on GitHub, and only the Windows leg has been exercised locally. The coverage gate checks the combined total rather than QR-5's branch metric, and QR-1 and QR-4 are not gated. |
| 5.3 | 4 | Static analysis, all test levels, fault injection, coverage and performance gates are automated, and the manual steps are justified. |
| 5.4 | 4 | Red runs that were not staged stopped at the right stage: the coverage gate at 86% (`evidence/ci/red-coverage-gate.log`) and again at 94% (`evidence/ci/red-coverage-94.log`), followed by a green run (`evidence/ci/green.log`, commit `faa2976`, all six stages pass). A seeded regression (the BUG-1 fix reverted, `evidence/ci/red-demo-bug1-revert.log`) failed at stage 3 on the DST integration test, as intended. |
| **LO5** | **15/20** | |

## Weighted total

| LO | Score /20 | Weight | Contribution (score/20 × weight) |
|---|---|---|---|
| LO1 | 16 | 20 | 16.00 |
| LO2 | 16 | 15 | 12.00 |
| LO3 | 16 | 25 | 20.00 |
| LO4 | 15 | 20 | 15.00 |
| LO5 | 15 | 20 | 15.00 |
| **Total** | | 100 | **78.0** |

No 5s, eighteen 4s and two 3s (4.2, 5.2). I did not claim 5 anywhere: the techniques I used beyond the basics are taught in the course, and the QR-1 bound is the standard rule of three.
