# Traceability: requirement → tests

Every requirement in `LO1-requirements.md` has at least one test. Where possible I started test
names with the requirement ID, so `pytest -k fr_d2` runs every test for FR-D2.

| Req. | Level | Technique | Tests |
|---|---|---|---|
| FR-P1 | unit | EP + BVA | `tests/unit/test_parser.py::test_fr_p1_*` (boundaries of all 5 fields) |
| FR-P2 | unit | EP | `test_fr_p2_field_syntax`, `test_fr_p5_malformed_field_is_rejected` |
| FR-P3 | unit | EP | `test_fr_p3_*`; property M2 (case changes) |
| FR-P4 | unit | EP | `test_fr_p4_*` |
| FR-P5 | unit + fuzz | EP, fuzzing | `test_fr_p5_*`; `tests/fuzz/test_fuzz.py::test_rr1_*` |
| FR-S1 | unit | examples | `tests/unit/test_schedule.py::test_fr_s1_*` |
| FR-S2 | unit | decision table | `test_fr_s2_day_rule_decision_table` (10 rows); differential D1 triage |
| FR-S3 | unit + property + differential | examples, P1–P3, M1, croniter | `test_fr_s3_*`; `tests/property/test_engine_properties.py`; `tests/differential/test_vs_croniter.py` |
| FR-S4 | unit + property | BVA (n = 0, 1, 1000, 1001), P4 | `test_fr_s4_*`; `test_p4_*` |
| FR-S5 | unit + property | examples | `test_fr_s5_impossible_dates_raise`; P3 (oracle also raises) |
| FR-T1–T4 | integration | DST scenarios on real transitions | `tests/integration/test_timezones.py`; properties run in 9 awkward zones |
| FR-J1–J3 | integration | EP + BVA (names), persistence | `tests/integration/test_store.py::test_fr_j*` |
| FR-D1 | integration + model | fake clock, stateful model | `tests/integration/test_scheduler.py::test_fr_d1_*`; `tests/property/test_scheduler_model.py` (I2, I4) |
| FR-D2 | integration + model | restart, clock-backwards, stateful model | `test_fr_d2_*`; model invariants I1, I3 |
| FR-D3 | integration | coalescing incl. cap | `test_fr_d3_*` |
| FR-D4 | integration | spy runner | `test_fr_d4_*` |
| FR-D5 | integration | fault injection | `test_fr_d5_*` |
| FR-C1–C2 | system | subprocess black box | `tests/system/test_cli.py` |
| FR-A1–A3 | system | real socket black box | `tests/system/test_api.py::test_fr_a*` |
| QR-1 | statistical | random testing: 10,000 UTC cases vs `croniter`; separately, 2,000 cases in seven zones vs brute-force oracle | `tools/reliability.py` → `evidence/reliability.json` |
| QR-2 | benchmark | percentiles | `tools/bench.py` → `evidence/bench/*.json`; CI performance gate |
| QR-3 | benchmark | 1,000-job tick | `tools/bench_scheduler.py` → `evidence/bench/scheduler-*.json` |
| QR-4 | system + load | concurrent clients | `test_qr4_concurrent_clients_no_errors_no_lost_writes` (found BUG-10); `tools/loadtest.py` → `evidence/loadtest.json` |
| QR-5 | adequacy | branch coverage | branch figure from `evidence/coverage.txt` (129/134, 96.3%); the CI gate (`coverage report --fail-under=95`) checks the combined statement + branch total |
| RR-1 | fuzz | random + grammar-aware near-miss text | `tests/fuzz/test_fuzz.py::test_rr1_*` |
| RR-2 | fuzz + system | API fuzzing | `test_rr2_api_never_returns_500`; `test_bug3_*`, `test_bug4_*` |
| RR-3 | integration + system | fault injection | `test_rr3_*` (store and API) |
| SR-1 | system | BVA on every limit | `test_sr1_*` (256/257 chars, n 100/101, hours 744/745, 4 KiB body) |
| SR-2 | integration + system | injection payloads | `test_sr2_*` (store and API) |
| MR-1 | static | ruff, mypy --strict, complexity ≤ 10 | CI stage 1 |
| MR-2 | unit | message content | `test_fr_p5_error_names_field_and_token`; every `match=` in error tests |
| MR-3 | review | checklist | `docs/LO5-review-and-ci.md` |
