"""Unit tests for matching and searching (FR-S1 to FR-S5), all in UTC.

Design: a decision table for the day-of-month / day-of-week rule (FR-S2), and worked examples for
the search chosen at the boundaries where search bugs usually appear: seconds, month ends, leap
years, year ends and impossible dates.
"""

from datetime import UTC, datetime

import pytest

from cronlens.parser import parse
from cronlens.schedule import NoRunError, matches, next_run, next_runs


def utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)  # type: ignore[misc]


# 2026-12-11 is a Friday (weekday 5 in cron numbering); 2026-12-15 is a Tuesday.
FRIDAY_11TH = utc(2026, 12, 11, 4, 30)
TUESDAY_15TH = utc(2026, 12, 15, 4, 30)
MONDAY_14TH = utc(2026, 12, 14, 4, 30)


# --- FR-S2: decision table -------------------------------------------------------------------
# Columns: DOM field, DOW field, date, expected. "R" = field restricted.
DAY_RULE_TABLE = [
    # neither restricted -> every day
    ("*", "*", MONDAY_14TH, True),
    # only DOM restricted -> DOM decides
    ("15", "*", TUESDAY_15TH, True),
    ("15", "*", FRIDAY_11TH, False),
    # only DOW restricted -> DOW decides
    ("*", "5", FRIDAY_11TH, True),
    ("*", "5", TUESDAY_15TH, False),
    # both restricted -> EITHER matches (man 5 crontab example "30 4 1,15 * 5")
    ("1,15", "5", TUESDAY_15TH, True),  # DOM matches, DOW does not
    ("1,15", "5", FRIDAY_11TH, True),  # DOW matches, DOM does not
    ("1,15", "5", MONDAY_14TH, False),  # neither matches
    # a DOM field starting with "*" counts as unrestricted, so DOW alone decides
    ("*/2", "5", FRIDAY_11TH, True),
    ("*/2", "5", TUESDAY_15TH, False),
]


@pytest.mark.parametrize(("dom", "dow", "when", "expected"), DAY_RULE_TABLE)
def test_fr_s2_day_rule_decision_table(dom: str, dow: str, when: datetime, expected: bool) -> None:
    assert matches(parse(f"30 4 {dom} * {dow}"), when) is expected


# --- FR-S1: other fields --------------------------------------------------------------------


def test_fr_s1_minute_hour_month_must_all_match() -> None:
    e = parse("30 4 * 12 *")
    assert matches(e, utc(2026, 12, 11, 4, 30))
    assert not matches(e, utc(2026, 12, 11, 4, 31))
    assert not matches(e, utc(2026, 12, 11, 5, 30))
    assert not matches(e, utc(2026, 11, 11, 4, 30))


def test_fr_s1_seconds_are_ignored() -> None:
    assert matches(parse("30 4 * * *"), utc(2026, 12, 11, 4, 30, 59))


def test_fr_s1_sunday_as_7() -> None:
    assert matches(parse("0 0 * * 7"), utc(2026, 12, 13, 0, 0))  # a Sunday


# --- FR-S3: next_run --------------------------------------------------------------------------

NEXT_RUN_EXAMPLES = [
    ("* * * * *", utc(2026, 1, 1, 12, 0, 30), utc(2026, 1, 1, 12, 1)),  # seconds truncated
    ("0 * * * *", utc(2026, 1, 1, 23, 0), utc(2026, 1, 2, 0, 0)),  # day roll-over
    ("0 0 1 1 *", utc(2026, 6, 15), utc(2027, 1, 1)),  # year roll-over
    ("0 0 31 * *", utc(2026, 4, 1), utc(2026, 5, 31)),  # April has 30 days
    ("0 0 29 2 *", utc(2026, 3, 1), utc(2028, 2, 29)),  # next leap year
    ("30 4 1,15 * 5", utc(2026, 12, 11, 4, 30), utc(2026, 12, 15, 4, 30)),  # OR rule
    ("*/20 9-17 * * MON-FRI", utc(2026, 12, 11, 17, 40), utc(2026, 12, 14, 9, 0)),  # weekend
]


@pytest.mark.parametrize(("expr", "after", "expected"), NEXT_RUN_EXAMPLES)
def test_fr_s3_next_run_examples(expr: str, after: datetime, expected: datetime) -> None:
    assert next_run(expr, after) == expected


# --- FR-S4: next_runs -----------------------------------------------------------------------


def test_fr_s4_next_runs_are_consecutive_and_increasing() -> None:
    runs = next_runs("0 */6 * * *", utc(2026, 1, 1), 5)
    assert runs == [utc(2026, 1, 1, h) for h in (6, 12, 18)] + [
        utc(2026, 1, 2, 0),
        utc(2026, 1, 2, 6),
    ]


@pytest.mark.parametrize("n", [0, 1001])
def test_fr_s4_n_out_of_range_is_rejected(n: int) -> None:
    with pytest.raises(ValueError, match="n"):
        next_runs("* * * * *", utc(2026, 1, 1), n)


@pytest.mark.parametrize("n", [1, 1000])
def test_fr_s4_n_boundaries_accepted(n: int) -> None:
    assert len(next_runs("* * * * *", utc(2026, 1, 1), n)) == n


# --- FR-S5: impossible dates ------------------------------------------------------------------


@pytest.mark.parametrize("expr", ["0 0 30 2 *", "0 0 31 4 *"])
def test_fr_s5_impossible_dates_raise(expr: str) -> None:
    with pytest.raises(NoRunError):
        next_run(expr, utc(2026, 1, 1))
