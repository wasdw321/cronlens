# LO3 Test Results

Every automated test in `tests/` is listed below by file. All 193 test cases (101 test functions plus the model test) pass in the final local pipeline run (`evidence/ci/green-final.log`) and on GitHub Actions (LO5 5.4). Coverage is 95% (`evidence/coverage.txt`). The analysis is in `docs/LO3-results.md`, and this file maps every requirement to its tests.

## Unit tests: parser (`tests/unit/test_parser.py`)

| Test | What it checks | Requirement | Result |
|---|---|---|---|
| `test_fr_p1_star_expression_matches_every_value` | all stars → every value in every field | FR-P1 | Pass |
| `test_fr_p1_extra_whitespace_is_allowed` (2 cases) | extra spaces or tabs → still parsed | FR-P1 | Pass |
| `test_fr_p1_wrong_field_count_is_rejected` (3 cases) | empty, 4 fields, 6 fields → error | FR-P1 | Pass |
| `test_fr_p1_boundaries_inside_are_accepted` (5 cases) | lowest and highest values → accepted | FR-P1 | Pass |
| `test_fr_p1_boundaries_outside_are_rejected` (5 cases) | one past each limit → error naming field | FR-P1 | Pass |
| `test_fr_p1_sunday_can_be_0_or_7` | Sunday as 0, 7 or in a range → Sunday | FR-P1 | Pass |
| `test_fr_p2_field_syntax` (8 cases) | single values, ranges, steps, lists → the right minutes | FR-P2 | Pass |
| `test_fr_p5_malformed_field_is_rejected` (6 cases) | backwards range, zero step, empty list item → error | FR-P2, FR-P5 | Pass |
| `test_fr_p3_month_and_day_names` | mixed-case names → correct numbers | FR-P3 | Pass |
| `test_fr_p3_names_only_allowed_in_their_own_field` | a month name in the minute field → error | FR-P3 | Pass |
| `test_fr_p3_unknown_name_is_rejected` | a made-up month name → error naming it | FR-P3 | Pass |
| `test_fr_p4_macros` (5 cases) | shortcuts like hourly → same as long form | FR-P4 | Pass |
| `test_fr_p4_unknown_macro_is_rejected` | an unknown shortcut → error naming it | FR-P4 | Pass |
| `test_restricted_flags` (4 cases) | star or number in day fields → right flags | FR-S2 (support) | Pass |
| `test_fr_p5_error_names_field_and_token` | hour 25 → message names the hour and 25 | FR-P5, MR-2 | Pass |
| `test_bug5_bug6_non_ascii_input_is_a_syntax_error` (2 cases) | superscript digit or odd space → syntax error | FR-P5, RR-1 | Pass |
| `test_bug7_names_are_not_allowed_as_steps` (2 cases) | a name used as a step → error | FR-P2, FR-P5 | Pass |
| `test_bug8_huge_numbers_are_a_syntax_error` (2 cases) | a 5,000-digit number → syntax error | FR-P5, RR-1 | Pass |

## Unit tests: schedule (`tests/unit/test_schedule.py`)

| Test | What it checks | Requirement | Result |
|---|---|---|---|
| `test_fr_s2_day_rule_decision_table` (10 cases) | one row per day-rule case → match or not | FR-S2 | Pass |
| `test_fr_s1_minute_hour_month_must_all_match` | one field wrong → no match | FR-S1 | Pass |
| `test_fr_s1_seconds_are_ignored` | a time with seconds → still matches | FR-S1 | Pass |
| `test_fr_s1_sunday_as_7` | Sunday written as 7 → matches a Sunday | FR-S1 | Pass |
| `test_fr_s3_next_run_examples` (7 cases) | month end, leap day, year end → exact next time | FR-S3 | Pass |
| `test_fr_s4_next_runs_are_consecutive_and_increasing` | every 6 hours, 5 runs → 06:00 to 06:00 next day | FR-S4 | Pass |
| `test_fr_s4_n_out_of_range_is_rejected` (2 cases) | 0 or 1001 runs → error | FR-S4 | Pass |
| `test_fr_s4_n_boundaries_accepted` (2 cases) | 1 or 1000 runs → that many results | FR-S4 | Pass |
| `test_fr_s5_impossible_dates_raise` (2 cases) | 30 February, 31 April → "no run" error | FR-S5 | Pass |

## Integration tests: time zones (`tests/integration/test_timezones.py`)

| Test | What it checks | Requirement | Result |
|---|---|---|---|
| `test_fr_t1_default_zone_is_utc` | no zone given → UTC | FR-T1 | Pass |
| `test_fr_t1_result_is_in_requested_zone` | 09:00 in Tokyo → 00:00 UTC | FR-T1 | Pass |
| `test_fr_t1_naive_after_is_read_as_local_time` | no-zone start time, London → London time | FR-T1 | Pass |
| `test_fr_t1_summer_and_winter_offsets` | noon in London, July and December → 11:00 and 12:00 UTC | FR-T1 | Pass |
| `test_fr_t2_london_nonexistent_time_is_skipped` | skipped clock-forward time → runs next day | FR-T2 | Pass |
| `test_fr_t2_lord_howe_half_hour_gap` | 30-minute gap → times in the gap skipped | FR-T2 | Pass |
| `test_fr_t2_hourly_job_has_no_run_in_the_gap` | hourly job on clock-forward day → no run in gap | FR-T2 | Pass |
| `test_fr_t3_repeated_time_runs_once_at_first_occurrence` | time that happens twice → runs once, the first time | FR-T3 | Pass |
| `test_fr_t3_after_second_occurrence_does_not_go_back_in_time` | start in the second repeat → result is later (BUG-1) | FR-T3, FR-S3 | Pass |
| `test_fr_t3_lord_howe_half_hour_overlap` | 30-minute repeat → first one only | FR-T3 | Pass |
| `test_fr_t4_unknown_zone_is_rejected` (4 cases) | fake, empty, nasty names → unknown-zone error (BUG-2) | FR-T4 | Pass |

## Integration tests: scheduler (`tests/integration/test_scheduler.py`)

| Test | What it checks | Requirement | Result |
|---|---|---|---|
| `test_fr_d1_job_fires_when_due_and_not_before` | every-15-minutes job → fires at 15, not at 14 | FR-D1 | Pass |
| `test_fr_d1_job_created_exactly_on_a_run_time_does_not_fire_for_it` | job made on a matching minute → not fired | FR-D1 | Pass |
| `test_fr_d2_repeated_ticks_do_not_refire` | two ticks at the same time → one run | FR-D2 | Pass |
| `test_fr_d2_restart_does_not_refire_or_miss` | restart after a run → no repeat, none missed | FR-D2 | Pass |
| `test_fr_d2_clock_going_backwards_does_not_refire` | clock jumps back 20 minutes → no repeat | FR-D2 | Pass |
| `test_fr_d3_missed_runs_fire_once_for_latest` | 3 missed runs → one run, 3 skipped | FR-D3 | Pass |
| `test_fr_d3_skipped_count_is_capped` | 2,879 missed → one run, skipped count capped | FR-D3 | Pass |
| `test_fr_d4_failing_job_is_recorded_and_others_still_run` | one job fails → marked failed, other job runs | FR-D4 | Pass |
| `test_fr_d5_db_failure_means_not_executed_then_retried` | write fails → job not run, retried next tick | FR-D5 | Pass |
| `test_fr_d5_one_jobs_db_failure_does_not_block_others` | one job's write fails → others still run | FR-D5 | Pass |
| `test_job_in_local_zone_fires_once_across_fall_back` | London job on the repeated hour → one run | FR-D2, FR-T3 | Pass |
| `test_rr3_tick_aborts_cleanly_when_jobs_cannot_be_listed` | store cannot list jobs → error reported, no crash | RR-3 | Pass |
| `test_rr3_job_runs_but_failed_status_write_is_reported` | status write fails after a run → error reported | RR-3 | Pass |

## Integration tests: store (`tests/integration/test_store.py`)

| Test | What it checks | Requirement | Result |
|---|---|---|---|
| `test_fr_j1_add_get_list_delete` | add, get, list, delete → values intact | FR-J1 | Pass |
| `test_fr_j1_invalid_job_rejected_and_not_stored` (3 cases) | bad hour, 4 fields, bad zone → error, nothing saved | FR-J1 | Pass |
| `test_fr_j1_duplicate_name_rejected` | same name twice → rejected | FR-J1 | Pass |
| `test_fr_j2_valid_names` (2 cases) | names of 1 and 64 characters → accepted | FR-J2 | Pass |
| `test_fr_j2_invalid_names` (5 cases) | empty, too long, space, slash, non-ASCII → rejected | FR-J2 | Pass |
| `test_fr_j3_jobs_and_runs_survive_reopen` | reopen the database → data still there | FR-J3 | Pass |
| `test_claim_run_is_exactly_once` | claim the same run twice → second claim refused | FR-D2 | Pass |
| `test_sr2_injection_in_name_expr_tz_is_rejected` (3 cases) | SQL attack text in name, expression or zone → rejected | SR-2 | Pass |
| `test_sr2_injection_in_stored_text_is_stored_literally` (3 cases) | attack text in stored text → saved as plain text | SR-2 | Pass |
| `test_rr3_write_failure_raises_store_unavailable` | database write fails → "store unavailable" error | RR-3 | Pass |
| `test_bug9_claim_for_a_job_deleted_meanwhile_returns_false` | claim for a deleted job → false, no crash | FR-D4 | Pass |

## System tests: API (`tests/system/test_api.py`)

| Test | What it checks | Requirement | Result |
|---|---|---|---|
| `test_fr_a3_health` | health check → 200 and "ok" | FR-A3 | Pass |
| `test_fr_a3_unknown_path_is_404` (2 cases) | unknown paths → 404 | FR-A3 | Pass |
| `test_fr_a3_wrong_method_is_405` | wrong method on jobs → 405 | FR-A3 | Pass |
| `test_fr_a1_next_runs` | weekday 9:00, 2 runs → two exact times | FR-A1 | Pass |
| `test_fr_a1_next_in_zone_defaults_after_to_clock` | no start time, London → uses the fake clock | FR-A1 | Pass |
| `test_fr_a1_invalid_queries_are_400` (7 cases) | missing, bad or impossible input → 400 | FR-A1 | Pass |
| `test_sr1_n_boundary_100_accepted` | 100 runs requested → 200 with 100 runs | SR-1 | Pass |
| `test_sr1_expression_length_boundary` | 256 characters → 200; 257 → 400 | SR-1 | Pass |
| `test_fr_a2_job_lifecycle` | create 201, duplicate 409, delete 204, again 404 | FR-A2 | Pass |
| `test_fr_a2_invalid_job_is_400` (6 cases) | missing, bad or wrong-type fields → 400 | FR-A2 | Pass |
| `test_fr_a2_malformed_json_is_400` | broken JSON → 400 | FR-A2 | Pass |
| `test_sr1_body_too_large_is_413` | body over 4 KiB → 413 | SR-1 | Pass |
| `test_bug3_oversized_body_always_gets_413_not_a_dropped_connection` (2 cases) | 5 KB and 1 MB bodies, repeated → always 413 | RR-2, SR-1 | Pass |
| `test_fr_a2_upcoming_merges_jobs_in_time_order` | two jobs, 1 hour → three runs in order | FR-A2 | Pass |
| `test_fr_a2_upcoming_is_capped_at_100` | every-minute job over 744 hours → 100 runs | FR-A2, SR-1 | Pass |
| `test_sr1_upcoming_hours_bounds` (4 cases) | hours 0, 745, -1, "x" → 400 | SR-1 | Pass |
| `test_fr_a2_run_history` | tick, then history → one ok run; unknown job 404 | FR-A2 | Pass |
| `test_sr2_injection_through_api` (3 cases) | attack text as a name → 400, other job safe | SR-2 | Pass |
| `test_rr3_database_failure_is_503_and_server_recovers` | database fails → 503, then recovers | RR-3 | Pass |
| `test_qr4_concurrent_clients_no_errors_no_lost_writes` | 20 clients, 200 requests → no errors, all 100 writes kept | QR-4 | Pass |
| `test_bug4_requests_with_unexpected_bodies_get_a_reply` (4 cases) | GET or DELETE with a body → a reply, no reset | RR-2 | Pass |
| `test_sr1_invalid_content_length_is_400` (2 cases) | bad length header → 400 | SR-1 | Pass |
| `test_fr_a2_wrong_field_types_are_400` (2 cases) | expression or zone not text → 400 | FR-A2 | Pass |

## System tests: CLI (`tests/system/test_cli.py`)

| Test | What it checks | Requirement | Result |
|---|---|---|---|
| `test_fr_c1_next_prints_one_iso_time_per_line` | weekday 9:00, 3 runs → three lines, exit 0 | FR-C1 | Pass |
| `test_fr_c1_next_in_time_zone` | London zone → time with the right offset | FR-C1 | Pass |
| `test_fr_c1_next_defaults_to_now` | no start time → one line, exit 0 | FR-C1 | Pass |
| `test_fr_c2_validate_ok` | valid expression → exit 0, "valid" | FR-C2 | Pass |
| `test_fr_c2_errors_exit_2_with_message_on_stderr` (4 cases) | bad hour, date, zone → exit 2 with message | FR-C2 | Pass |
| `test_fr_c2_unknown_command_exits_2` | unknown command → exit 2 | FR-C2 | Pass |
| `test_serve_starts_real_server_process` | start the server → it listens and accepts a new job | FR-A2 (whole system) | Pass |

## Property, metamorphic and model tests (`tests/property/`)

| Test | What it checks | Requirement | Result |
|---|---|---|---|
| `test_p1_p2_p3_next_run_matches_is_after_and_agrees_with_oracle` | random inputs → matches, is later, equals slow checker | FR-S3, FR-S5, FR-T1 to FR-T3 | Pass |
| `test_p4_next_runs_are_increasing_and_consecutive` | random inputs, 2 to 20 runs → increasing, none skipped | FR-S4 | Pass |
| `test_m1_any_start_before_the_result_gives_the_same_result` | earlier start → same result | FR-S3 | Pass |
| `test_m2_rewriting_an_expression_does_not_change_its_meaning` | equivalent rewrite → same schedule | FR-P3 | Pass |
| `test_m3_sunday_as_0_or_7` | Sunday as 0 or 7 → same schedule | FR-P1 | Pass |
| `TestScheduler::runTest` (`SchedulerMachine`) | random add, clock moves, restart → I1 to I4 hold | FR-D1, FR-D2 | Pass |

## Differential and fuzz tests

| Test | What it checks | Requirement | Result |
|---|---|---|---|
| `test_next_run_agrees_with_croniter_in_utc` | random inputs in UTC → same as croniter (known D1 to D3 skipped) | FR-S2, FR-S3 | Pass |
| `test_rr1_arbitrary_text_only_raises_cron_syntax_error` | any text → a result or a syntax error, nothing else | RR-1, FR-P5 | Pass |
| `test_rr1_near_miss_expressions_only_raise_cron_syntax_error` | near-valid text → a result or a syntax error only | RR-1, FR-P5 | Pass |
| `test_rr2_api_never_returns_500` | random requests → never a server error | RR-2 | Pass |

## Requirements tested outside pytest

- QR-1: `tools/reliability.py` (`evidence/reliability.json`)
- QR-2: `tools/bench.py` (`evidence/bench/*.json`), also the CI speed gate
- QR-3: `tools/bench_scheduler.py` (`evidence/bench/scheduler-*.json`)
- QR-4: `tools/loadtest.py` (`evidence/loadtest.json`), plus the functional test above
- QR-5: branch coverage 128/134 (95.5%) from `evidence/coverage.txt`; the CI gate checks the combined 95%
- MR-1: ruff, `mypy --strict` and the complexity limit of 10 in CI stage 1
- MR-3: review checklist in `docs/LO5-review-and-ci.md`
