# LO4: Limitations, targets and next actions

This document looks at what my testing does not cover, compares my results with the targets in `docs/LO1-requirements.md`, and lists the work needed to close the gaps.

## 4.1 Gaps and omissions in the testing process

All my tests pass, but I can see fifteen weaknesses. I call them G1 to G15.

- G1: I have no mutation testing. I dropped it to save time, and the tool I planned to use does not run on Windows. Review still found four parser bugs while coverage was 100%, so nothing measures how well my tests catch faults.
- G2: Coverage shows which code ran, not whether results were checked.
- G3: I measured coverage late and with the wrong metric. The command-line tool showed 0% at first, and the CI gate mixed two kinds of coverage. When it first went green (`evidence/ci/green.log`), branch coverage on its own was 94.8% (127 of 134), below my target, until two more tests brought it to 95.5%.
- G4: Few time zones are checked by hand. I tested London, New York and Lord Howe, and the generated property tests cover 9 zones (the reliability run uses 7 of them). Dublin's odd clock change is untested.
- G5: The reference library, croniter, cannot judge every input. For those inputs my own checker is the only check.
- G6: My own checker reuses the product's parser. A parser fault would appear on both sides, so the tests would still pass.
- G7: I test only one scheduler process, not two on one database.
- G8: I measured speed on one machine, with 8 cores and Windows 11 (`evidence/bench/v0.6-fast.json`). The CI speed gate allows twice the target.
- G9: Log messages are not checked.
- G10: My fuzzing budget was too low. With 400 examples it found one parser bug in only one local pipeline run. With 5,000 it found it every time (`evidence/v0.5-fuzz-5000-examples-before-review-fixes.txt`).
- G11: Saving data fast survives a program crash but not a power cut. No test simulates one, so a job could run twice.
- G12: The reliability result covers only my input generator and the search function. Bugs in the API or server (BUG-4, BUG-10) are outside it.
- G13: Some tests depend on timing. BUG-3 and BUG-10 only failed under load. The load test now passes 6 of 6 runs, but six runs on one machine is weak evidence (`evidence/v0.7-bug10-*.txt`).
- G14: During development the pipeline only ran locally on Windows. GitHub Actions, with its Linux leg, first ran when I pushed at the end (LO5 5.2).
- G15: Only one regression was seeded into the pipeline (LO5 5.4).

## 4.2 Target levels

I set these in LO1, each with a reason, and revised QR-1 and QR-5 once in plan v6 before the final measurements.

- QR-1, reliability: 0 disagreements in at least 10,000 random cases. This means a failure rate below 3×10⁻⁴ at 95% confidence. 12,000 cases take 26.9 s, so it is cheap to repeat.
- QR-2, search speed: median 0.5 ms or less, p99 5 ms or less, maximum 50 ms or less. The upcoming-jobs request can run it 100 times.
- QR-3, scheduler speed: one check over 1,000 jobs in 250 ms or less. The scheduler checks every 15 s.
- QR-4, load: 20 clients, 0 errors, 0 lost writes, p95 of 100 ms or less. 100 ms feels instant, and a lost write breaks a core requirement.
- QR-5, coverage: branch coverage of 95% or more. It shows untested error paths that simple line coverage hides.

## 4.3 Current testing against the targets

| Target | Actual | Verdict |
|---|---|---|
| QR-1 | croniter, UTC: 0 in 10,000, bound 2.995×10⁻⁴. Brute force, seven zones: 0 in 2,000, bound 1.5×10⁻³ | Met, barely |
| QR-2 | median 0.011 ms, p99 0.126 ms, max 27.8 ms (first run: 11.08 ms median) | Met after rework |
| QR-3 | p95 33 ms (first run: 696 ms) | Met after rework |
| QR-4 | 1,000 requests, 0 errors, 0 lost writes, p95 47.7 ms | Met, see G13 |
| QR-5 | branch 128/134 = 95.5% | Met, little margin |

For QR-3, the slowness came from one database query per job, repeated parsing and a disk sync on every save. I fixed all three.

Strengths: every target is met, with each number from a saved run in `evidence/`.

Weaknesses: three results are close to the line. The QR-1 bound only just passes, and it means something only if my generator covers real crontab forms (G12). The brute-force run shares the parser (G6). QR-5 is one branch above the line. I missed QR-2 and QR-3 at first, because I set QR-3 without measuring a prototype.

## 4.4 Actions needed to reach the targets

My estimates for one person, most valuable first:

- A1 (about 2 h): add error-injection tests for the uncovered error branches, to widen the QR-5 margin.
- A2 (about 3 h plus triage): run mutation testing on the Linux CI job and turn each surviving mutant into a test (G1).
- A3 (about 3 h): write an independent field checker from the crontab manual page (G5, G6).
- A4 (about 3 to 4 h): generate clock-change cases for every zone (G4).
- A5 (about 1 h): add odd digits and spaces to the fuzzer (G10).
- A6 (about 1 h): run the load test 50 times on CI runners (G13).
- A7 (about 1 h): check the main log lines (G9).
- A8 (about 1 h): repeat benchmarks on the Linux runner (G8).
- A9 (about 1 h): weight the generator towards common crontab forms (G12).
- A10 (about 3 h, may need a product change): test two schedulers on one database (G7).
- A11 (about 0.5 h): push from the start so GitHub Actions runs on every commit (G14).
- A12 (about 1 h): seed the BUG-2 and BUG-4 regressions on branches (G15).

To tighten QR-1 to 3×10⁻⁵ I need 100,000 clean cases. That is about 4 minutes.

## Conclusion

All five targets are met, but QR-1 and QR-5 only just. The biggest weaknesses are the shared parser in my checker (G6) and the missing mutation testing (G1). A2 and A3 address them in about six hours.
