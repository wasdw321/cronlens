"""Integration tests: the search combined with the real IANA zone database (FR-T1 to FR-T4).

Scenarios use real 2026 transitions:
* Europe/London: clocks go forward 29 Mar 01:00 -> 02:00, back 25 Oct 02:00 -> 01:00.
* America/New_York: forward 8 Mar 02:00 -> 03:00.
* Australia/Lord_Howe: a 30-minute shift; forward 4 Oct 02:00 -> 02:30, back 5 Apr 02:00 -> 01:30.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from cronlens.schedule import UnknownZoneError, next_run, next_runs

LONDON = ZoneInfo("Europe/London")
NEW_YORK = ZoneInfo("America/New_York")
LORD_HOWE = ZoneInfo("Australia/Lord_Howe")


def local(zone: ZoneInfo, *args: int, fold: int = 0) -> datetime:
    return datetime(*args, tzinfo=zone, fold=fold)  # type: ignore[misc]


# --- FR-T1: evaluation in local wall-clock time ------------------------------------------------


def test_fr_t1_default_zone_is_utc() -> None:
    result = next_run("0 9 * * *", datetime(2026, 6, 1, tzinfo=UTC))
    assert result.utcoffset() == timedelta(0)
    assert (result.hour, result.day) == (9, 1)


def test_fr_t1_result_is_in_requested_zone() -> None:
    result = next_run("0 9 * * *", datetime(2026, 5, 31, 22, 0, tzinfo=UTC), tz="Asia/Tokyo")
    assert result == local(ZoneInfo("Asia/Tokyo"), 2026, 6, 1, 9, 0)
    assert result.astimezone(UTC) == datetime(2026, 6, 1, 0, 0, tzinfo=UTC)


def test_fr_t1_naive_after_is_read_as_local_time() -> None:
    assert next_run("0 9 * * *", datetime(2026, 6, 1, 8, 0), tz=LONDON) == local(
        LONDON, 2026, 6, 1, 9, 0
    )


def test_fr_t1_summer_and_winter_offsets() -> None:
    summer = next_run("0 12 * * *", datetime(2026, 7, 1, tzinfo=UTC), tz=LONDON)
    winter = next_run("0 12 * * *", datetime(2026, 12, 1, tzinfo=UTC), tz=LONDON)
    assert summer.astimezone(UTC).hour == 11
    assert winter.astimezone(UTC).hour == 12


# --- FR-T2: spring-forward gap ----------------------------------------------------------------


def test_fr_t2_london_nonexistent_time_is_skipped() -> None:
    result = next_run("30 1 * * *", local(LONDON, 2026, 3, 28, 12, 0), tz=LONDON)
    assert result == local(LONDON, 2026, 3, 30, 1, 30)  # 29 March 01:30 does not exist


def test_fr_t2_lord_howe_half_hour_gap() -> None:
    # 02:00-02:29 does not exist on 4 Oct; 02:45 does.
    assert next_run("15 2 * * *", local(LORD_HOWE, 2026, 10, 3, 12), tz=LORD_HOWE) == local(
        LORD_HOWE, 2026, 10, 5, 2, 15
    )
    assert next_run("45 2 * * *", local(LORD_HOWE, 2026, 10, 3, 12), tz=LORD_HOWE) == local(
        LORD_HOWE, 2026, 10, 4, 2, 45
    )


def test_fr_t2_hourly_job_has_no_run_in_the_gap() -> None:
    runs = next_runs("0 * * * *", local(LONDON, 2026, 3, 29, 0, 30), 2, tz=LONDON)
    # 00:00 GMT -> next is 01:00 (does not exist) -> skipped -> 02:00 BST
    assert runs == [local(LONDON, 2026, 3, 29, 2, 0), local(LONDON, 2026, 3, 29, 3, 0)]
    # Subtract in UTC: same-zone subtraction in Python uses wall time (TD-2).
    elapsed = runs[0].astimezone(UTC) - local(LONDON, 2026, 3, 29, 0, 30).astimezone(UTC)
    assert elapsed == timedelta(minutes=30)


# --- FR-T3: fall-back overlap ------------------------------------------------------------------


def test_fr_t3_repeated_time_runs_once_at_first_occurrence() -> None:
    runs = next_runs("30 1 * * *", local(LONDON, 2026, 10, 24, 12), 2, tz=LONDON)
    assert runs[0] == local(LONDON, 2026, 10, 25, 1, 30, fold=0)  # 01:30 BST
    assert runs[0].astimezone(UTC) == datetime(2026, 10, 25, 0, 30, tzinfo=UTC)
    assert runs[1] == local(LONDON, 2026, 10, 26, 1, 30)  # not 01:30 GMT on the 25th


def test_fr_t3_after_second_occurrence_does_not_go_back_in_time() -> None:
    after = local(LONDON, 2026, 10, 25, 1, 15, fold=1)  # 01:15 GMT, the second 01:15
    result = next_run("30 1 * * *", after, tz=LONDON)
    assert result > after
    assert result == local(LONDON, 2026, 10, 26, 1, 30)


def test_fr_t3_lord_howe_half_hour_overlap() -> None:
    runs = next_runs("45 1 * * *", local(LORD_HOWE, 2026, 4, 4, 12), 2, tz=LORD_HOWE)
    assert runs[0] == local(LORD_HOWE, 2026, 4, 5, 1, 45, fold=0)
    assert runs[1] == local(LORD_HOWE, 2026, 4, 6, 1, 45)


# --- FR-T4: unknown zones -----------------------------------------------------------------------


@pytest.mark.parametrize("tz", ["Mars/Olympus_Mons", "", "../etc/passwd", 'a"b'])
def test_fr_t4_unknown_zone_is_rejected(tz: str) -> None:
    with pytest.raises(UnknownZoneError, match="time zone"):
        next_run("* * * * *", datetime(2026, 1, 1, tzinfo=UTC), tz=tz)
