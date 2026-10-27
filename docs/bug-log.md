# Bug log

Every defect found, in the order found: what it was, **which technique found it**, and the commit that
fixed it. `BUG-n` = defect in the product code; `TD-n` = defect in a test (a wrong expected value or a
wrong check). Test defects are logged too, because they show where the test oracle itself was weak.

| ID | Found in | Found by (technique) | Defect | Fix |
|---|---|---|---|---|
| BUG-1 | v0.3 → v0.4 | DST scenario test (integration), `test_fr_t3_after_second_occurrence_does_not_go_back_in_time` | `next_run` compared the candidate with `after` using `>` on two datetimes in the same zone. Python compares those by wall-clock time and ignores `fold`, so inside the London fall-back hour 01:30 (first occurrence) was judged to be *after* 01:15 (second occurrence): the result went back in time, violating FR-S3/FR-T3. | Compare instants in UTC. |
| TD-1 | v0.4 | Test failure, investigated | `test_fr_t1_result_is_in_requested_zone` expected 09:00 Tokyo on 1 June, but `after` was exactly 09:00 Tokyo, and FR-S3 says *strictly* after. The expected value was wrong, not the code. | Moved `after` one hour earlier. |
| TD-2 | v0.4 | Test failure, investigated | The gap test measured elapsed time by subtracting two London datetimes. Same Python pitfall as BUG-1: same-zone subtraction uses wall time, giving 1.5 h instead of 30 min. | Subtract in UTC. Added to the review checklist (`docs/LO5-review.md`) as a rule: never compare or subtract aware datetimes without converting to UTC. |
| BUG-2 | v0.5 | Security test (SR-2), `test_sr2_injection_in_name_expr_tz_is_rejected` | `get_zone` caught `ZoneInfoNotFoundError` and `ValueError`, but on Windows `zoneinfo` turns the zone name into a file path, and a name containing `"` (from an SQL-injection payload) raises `OSError` instead. The error escaped as an unexpected exception: a crash path (RR-1/RR-2) reachable from user input. | Also catch `OSError`; regression cases added to `test_fr_t4_unknown_zone_is_rejected`. A test written for one requirement (SR-2) found a defect against another (FR-T4). |
