# LO5: Reviews, inspections and automated testing

This document covers my code review, the CI pipeline, what it automates, and the evidence that it works.

## 5.1 Code review

I reviewed against a checklist of 10 points. Each point came from a requirement in `docs/LO1-requirements.md` or a lesson from `docs/LO3-results.md`.

I reviewed the parser, scheduler, API and store, because untrusted text enters through the parser and API and my earlier bugs were in time and request handling. The review gave 12 findings. Six were real defects, all fixed (`853efe5` and `e4969f8`). The other six were accepted or informational. Bug numbers are in brackets.

**Parser**
- Strengths: each field is parsed in one place.
- Issues found: it accepted some characters that look like digits, such as "²", so some inputs crashed with the wrong kind of error instead of a clear message [REV-1, BUG-5]. It also accepted other non-ASCII digits and odd spaces [REV-2, BUG-6], and a step written with a day name, such as "*/MON" [REV-3, BUG-7]. Very long numbers crashed it [REV-5, BUG-8].
- Risk: bad input could break the service or be misread.
- Solution: only plain ASCII is accepted and bad input gives a clear error (`853efe5`, `e4969f8`).

**Scheduler**
- Strengths: it works in UTC, so clock changes do not confuse it.
- Issues found: one time comparison ignored the repeated hour when clocks go back [REV-4]. It could not happen yet, because the clock returns UTC.
- Risk: a job could be missed or run twice.
- Solution: fixed in `853efe5` before it caused harm.

**API**
- Strengths: safe database queries, and every body is read before replying.
- Issues found: a job called "upcoming" cannot be deleted [REV-10]. The name length is checked in only one place [REV-11]. A few odd number formats are accepted in query values [REV-12]. A route table is rebuilt on each request [REV-9].
- Risk: all low, as size and range checks limit the damage.
- Solution: accepted; "upcoming" is in effect a reserved job name.

**Store**
- Strengths: safe queries; data stays consistent in normal use.
- Issues found: a job deleted in the middle of a scheduler check crashed that check [REV-6, BUG-9]. Finishing a run could fail and leave it marked as running [REV-7]. Runs are deleted by hand even though the database would do it [REV-8].
- Risk: the crash needs a rare race (medium). The others are low.
- Solution: the crash was fixed in `e4969f8`. The others I accepted.

How good was the review? It found six real defects cheaply. But two checklist points came from bugs I had already found, so it was not fully independent. Code checkers found none of the six, and fuzzing found only part of one. Review could not find BUG-3, BUG-4 and BUG-10, which only appeared with a running server.

## 5.2 CI pipeline

`.github/workflows/ci.yml` has six stages. Each runs only if the one before passed.

1. Static checks.
2. Unit tests.
3. Integration and system tests.
4. Property, differential and fuzz tests.
5. Coverage gate, failing below 95%.
6. Performance gate for QR-2 and QR-3.

Cheap stages come first, so a simple failure stops the run early. Stages 2 to 5 run on Linux and Windows, because BUG-2 and BUG-3 only appeared on Windows. The performance gate allows twice the target, because shared runners vary.

Weaknesses: the coverage gate mixes statement and branch coverage, so it first passed at 94.8% branch. During development I did not run the pipeline on GitHub. I ran it locally: `ci/run_pipeline.py LABEL` runs the same six stages and writes `evidence/ci/LABEL.log` (I ran it on Windows). The workflow first ran on GitHub Actions when I pushed the repository at the end, so the Linux leg was not exercised until then.

## 5.3 What is automated

Every run does static checks, all test levels, database fault injection, and the coverage and performance gates.

Manual parts:
- The reliability run (26.9 s) and the load test are too slow and machine-dependent for shared runners (`evidence/reliability.json`, `evidence/loadtest.json`).
- Code review needs human judgement.
- Deciding who is right when my checker and croniter disagree is manual. After that the case runs automatically.

## 5.4 Demonstration of the pipeline

Runs 1 to 5 are local runs of `ci/run_pipeline.py` during development. Runs 6 and 7 are on GitHub Actions, after I pushed the repository at the end.

| Run and log | Commit | Result | Cause and fix |
|---|---|---|---|
| 1, `evidence/ci/red-coverage-gate.log` | `82abde5` | Stage 5 fails at 86% | Command-line runs were not measured. Fixed in `5af4e12` |
| 2, `evidence/ci/red-coverage-94.log` | `f16be8f` | Stage 5 fails at 94% | Error paths were untested. Three tests added in `faa2976` |
| 3, `evidence/ci/green.log` | `faa2976` | All six stages pass, 95% | None needed |
| 4, `evidence/ci/red-demo-bug1-revert.log` | `b6ad56f`, branch `demo/ci-catches-regression` | Stage 3 fails on `test_fr_t3_after_second_occurrence_does_not_go_back_in_time` | Seeded regression: I reverted the BUG-1 fix. Unit tests still passed |
| 5, `evidence/ci/green-final.log` | `3637ce7` | All six stages pass. Branch 95.5% | Final local run |
| 6, GitHub Actions ([run](https://github.com/wasdw321/cronlens/actions/runs/48772794265)) | `4587ffb`, main | All jobs pass on Linux and Windows | First run on GitHub, after the push |
| 7, GitHub Actions ([run](https://github.com/wasdw321/cronlens/actions/runs/48773486692)) | `b6ad56f`, branch `demo/ci-catches-regression` | Stage 3 fails on Linux and Windows | Same seeded regression as run 4 |

The logs in `evidence/ci/` were reproduced on 11 December 2026 by re-running `ci/run_pipeline.py` at each listed commit, so their start times are that date. Runs 1 and 2 failed for real reasons, and I fixed each. Runs 6 and 7 show the same results on GitHub's Linux and Windows runners. Run 4 shows that no unit test guards BUG-1: the time-zone integration test caught it at stage 3, before the later stages ran.

Two more seeded regressions have not been run yet:
- Undoing the BUG-2 fix would fail stage 3 on Windows only.
- Undoing the BUG-4 fix would fail `test_bug4_requests_with_unexpected_bodies_get_a_reply` in stage 3.

Weakness: only one regression was seeded.

## Conclusion

The review found six real defects that code checkers missed. The pipeline caught two real failures and one seeded regression. The main gaps are that GitHub CI only ran at the end, the missing branch-only gate, and the manual reliability and load checks.
