"""Integration tests: Scheduler + JobStore (real SQLite) + engine, with a fake clock (FR-D1 to D5).

Test doubles (tests/doubles.py): FakeClock controls time, SpyRunner observes executions,
faulty_connect injects database failures. "Restart" = a new Scheduler and JobStore on the same file.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from cronlens.scheduler import MAX_SKIPPED_RECORDED, Scheduler
from cronlens.store import JobStore
from tests.doubles import FakeClock, FaultSwitch, SpyRunner, faulty_connect

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
MIN = timedelta(minutes=1)


def at(minutes: int) -> datetime:
    return T0 + minutes * MIN


class Harness:
    def __init__(self, path: Path, switch: FaultSwitch | None = None) -> None:
        self.path = path
        self.switch = switch
        self.clock = FakeClock(T0)
        self.runner = SpyRunner()
        self.store = self._open()
        self.scheduler = Scheduler(self.store, self.clock, self.runner)

    def _open(self) -> JobStore:
        if self.switch is None:
            return JobStore(self.path)
        return JobStore(self.path, connect=faulty_connect(self.switch))

    def add(self, name: str, expr: str, tz: str = "UTC") -> None:
        self.store.add_job(name, expr, tz, self.clock.now())

    def tick_at(self, when: datetime) -> list[tuple[str, datetime]]:
        self.clock.set(when)
        before = len(self.runner.calls)
        self.scheduler.tick()
        return self.runner.calls[before:]

    def restart(self) -> None:
        self.store.close()
        self.store = self._open()
        self.scheduler = Scheduler(self.store, self.clock, self.runner)


@pytest.fixture
def h(tmp_path: Path) -> Harness:
    return Harness(tmp_path / "jobs.db")


# --- FR-D1: due jobs fire ---------------------------------------------------------------------


def test_fr_d1_job_fires_when_due_and_not_before(h: Harness) -> None:
    h.add("q", "*/15 * * * *")
    assert h.tick_at(at(14)) == []
    assert h.tick_at(at(15)) == [("q", at(15))]


def test_fr_d1_job_created_exactly_on_a_run_time_does_not_fire_for_it(h: Harness) -> None:
    h.add("q", "0 * * * *")  # created at 10:00, which matches
    assert h.tick_at(at(0)) == []
    assert h.tick_at(at(60)) == [("q", at(60))]


# --- FR-D2: exactly once ----------------------------------------------------------------------


def test_fr_d2_repeated_ticks_do_not_refire(h: Harness) -> None:
    h.add("q", "*/15 * * * *")
    assert len(h.tick_at(at(15))) == 1
    assert h.tick_at(at(15)) == []
    assert h.tick_at(at(16)) == []


def test_fr_d2_restart_does_not_refire_or_miss(h: Harness) -> None:
    h.add("q", "*/15 * * * *")
    h.tick_at(at(15))
    h.restart()
    assert h.tick_at(at(15)) == []
    assert h.tick_at(at(30)) == [("q", at(30))]


def test_fr_d2_clock_going_backwards_does_not_refire(h: Harness) -> None:
    h.add("q", "*/15 * * * *")
    h.tick_at(at(30))
    assert h.tick_at(at(10)) == []  # clock jumped back 20 minutes
    assert h.tick_at(at(30)) == []
    assert h.tick_at(at(45)) == [("q", at(45))]


# --- FR-D3: misfire coalescing ---------------------------------------------------------------


def test_fr_d3_missed_runs_fire_once_for_latest(h: Harness) -> None:
    h.add("q", "*/15 * * * *")
    assert h.tick_at(at(65)) == [("q", at(60))]  # 10:15, 10:30, 10:45 skipped
    [run] = h.store.runs("q")
    assert (run.scheduled_for, run.skipped) == (at(60), 3)


def test_fr_d3_skipped_count_is_capped(h: Harness) -> None:
    h.add("q", "* * * * *")
    assert h.tick_at(at(2 * 24 * 60)) == [("q", at(2 * 24 * 60))]  # 2879 missed
    assert h.store.runs("q")[0].skipped == MAX_SKIPPED_RECORDED


# --- FR-D4: failing jobs -----------------------------------------------------------------------


def test_fr_d4_failing_job_is_recorded_and_others_still_run(h: Harness) -> None:
    h.add("bad", "*/5 * * * *")
    h.add("good", "*/5 * * * *")
    h.runner.fail_for.add("bad")
    h.clock.set(at(5))
    report = h.scheduler.tick()
    assert sorted(name for name, _ in h.runner.calls) == ["bad", "good"]
    assert h.store.runs("bad")[0].status == "failed"
    assert "exploded" in (h.store.runs("bad")[0].error or "")
    assert h.store.runs("good")[0].status == "ok"
    assert report.failed == ["bad"]


# --- FR-D5: database failure while recording ------------------------------------------------------


def test_fr_d5_db_failure_means_not_executed_then_retried(tmp_path: Path) -> None:
    switch = FaultSwitch(pattern=r"INSERT INTO runs")
    h = Harness(tmp_path / "jobs.db", switch)
    h.add("q", "*/5 * * * *")
    switch.active = True
    h.clock.set(at(5))
    report = h.scheduler.tick()  # must not raise
    assert h.runner.calls == []
    assert report.errors and "q" in report.errors[0]
    switch.active = False
    assert h.tick_at(at(6)) == [("q", at(5))]  # retried on the next tick


def test_fr_d5_one_jobs_db_failure_does_not_block_others(tmp_path: Path) -> None:
    switch = FaultSwitch(pattern=r"INSERT INTO runs")
    h = Harness(tmp_path / "jobs.db", switch)
    h.add("a", "*/5 * * * *")
    h.add("b", "*/5 * * * *")
    switch.active, switch.remaining = True, 1  # only the first run insert (job "a") fails
    assert [name for name, _ in h.tick_at(at(5))] == ["b"]
    assert [name for name, _ in h.tick_at(at(6))] == ["a"]  # "a" retried next tick


# --- time zones through the scheduler ---------------------------------------------------------


def test_job_in_local_zone_fires_once_across_fall_back(h: Harness) -> None:
    h.clock.set(datetime(2026, 10, 24, 12, 0, tzinfo=UTC))
    h.add("night", "30 1 * * *", "Europe/London")
    # 01:30 BST = 00:30 UTC on 25 Oct; the second 01:30 (GMT) is 01:30 UTC and must not fire.
    fired = [h.tick_at(datetime(2026, 10, 25, 0, m, tzinfo=UTC)) for m in range(0, 60, 15)]
    fired += [h.tick_at(datetime(2026, 10, 25, 1, m, tzinfo=UTC)) for m in range(0, 60, 15)]
    flat = [f for tick in fired for f in tick]
    assert len(flat) == 1
    assert flat[0][1].astimezone(UTC) == datetime(2026, 10, 25, 0, 30, tzinfo=UTC)


# --- error paths found uncovered by the coverage gate (evidence/ci/red-coverage-94.log) ---------


class _StubStore:
    """Stub store that fails in a chosen method; enough of JobStore for Scheduler.tick()."""

    def __init__(self, fail_in: str) -> None:
        from cronlens.store import Job

        self.fail_in = fail_in
        self.job = Job("j", "* * * * *", "UTC", T0)

    def _maybe_fail(self, method: str) -> None:
        from cronlens.store import StoreUnavailableError

        if method == self.fail_in:
            raise StoreUnavailableError("disk on fire")

    def list_jobs(self) -> list[object]:
        self._maybe_fail("list_jobs")
        return [self.job]

    def last_scheduled_all(self) -> dict[str, datetime]:
        return {}

    def claim_run(self, *args: object) -> bool:
        return True

    def finish_run(self, *args: object) -> None:
        self._maybe_fail("finish_run")


def test_rr3_tick_aborts_cleanly_when_jobs_cannot_be_listed() -> None:
    spy = SpyRunner()
    report = Scheduler(_StubStore("list_jobs"), FakeClock(T0 + timedelta(minutes=5)), spy).tick()  # type: ignore[arg-type]
    assert spy.calls == [] and report.fired == [] and report.errors == ["*: disk on fire"]


def test_rr3_job_runs_but_failed_status_write_is_reported() -> None:
    spy = SpyRunner()
    report = Scheduler(_StubStore("finish_run"), FakeClock(T0 + timedelta(minutes=5)), spy).tick()  # type: ignore[arg-type]
    assert len(spy.calls) == 1
    assert report.errors == ["j: disk on fire"]
