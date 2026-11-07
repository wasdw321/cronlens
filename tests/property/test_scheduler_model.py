"""Model-based (stateful) property test of the scheduler (FR-D1, FR-D2, FR-D3).

Hypothesis generates random *sequences* of operations: add a job, move the clock forward by any
amount, move it backwards, tick, restart the scheduler. After every step the real system is checked
against invariants derived from a simple model:

  I1  no (job, scheduled time) is ever executed twice                      (FR-D2)
  I2  every executed time matches the job's expression, after its creation (FR-D1)
  I3  per job, executed times are strictly increasing                      (FR-D2)
  I4  after a tick at the latest time seen so far, nothing that was due is left un-fired:
      the job's next run after its last executed time is in the future     (FR-D1, FR-D3)
"""

from __future__ import annotations

import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from cronlens.parser import parse
from cronlens.schedule import get_zone, matches, next_run
from cronlens.scheduler import Scheduler
from cronlens.store import JobStore
from tests.doubles import FakeClock, SpyRunner

T0 = datetime(2026, 3, 28, 0, 0, tzinfo=UTC)  # just before the UK spring-forward
JOB_SPECS = [
    ("every-min", "* * * * *", "UTC"),
    ("quarter", "*/15 * * * *", "UTC"),
    ("london-0130", "30 1 * * *", "Europe/London"),
    ("weekday-9", "0 9 * * MON-FRI", "America/New_York"),
    ("or-rule", "0 12 1,15 * FRI", "UTC"),
    ("leap", "0 0 29 2 *", "UTC"),
]


class SchedulerMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "jobs.db"
        self.clock = FakeClock(T0)
        self.runner = SpyRunner()
        self.store = JobStore(self.path)
        self.scheduler = Scheduler(self.store, self.clock, self.runner)
        self.created: dict[str, tuple[str, str, datetime]] = {}
        self.high_water = T0  # latest time the clock has shown

    def teardown(self) -> None:
        self.store.close()
        self.dir.cleanup()

    @rule(spec=st.sampled_from(JOB_SPECS))
    def add_job(self, spec: tuple[str, str, str]) -> None:
        name, expr, tz = spec
        if name not in self.created:
            self.store.add_job(name, expr, tz, self.clock.now())
            self.created[name] = (expr, tz, self.clock.now())

    @rule(minutes=st.integers(0, 60 * 24 * 40))
    def forward(self, minutes: int) -> None:
        self.clock.advance(timedelta(minutes=minutes))
        self.high_water = max(self.high_water, self.clock.now())

    @rule(minutes=st.integers(1, 180))
    def backward(self, minutes: int) -> None:
        self.clock.advance(-timedelta(minutes=minutes))

    @rule()
    def tick(self) -> None:
        self.scheduler.tick()
        if self.clock.now() >= self.high_water:
            self._check_nothing_left_due()

    @rule()
    def restart(self) -> None:
        self.store.close()
        self.store = JobStore(self.path)
        self.scheduler = Scheduler(self.store, self.clock, self.runner)

    def _check_nothing_left_due(self) -> None:  # I4
        now = self.clock.now()
        for name, (expr, tz, created) in self.created.items():
            fired = [t for n, t in self.runner.calls if n == name]
            since = fired[-1] if fired else created
            try:
                upcoming = next_run(expr, since, tz)
            except Exception:  # noqa: BLE001 - no run within horizon: nothing can be due
                continue
            assert upcoming.astimezone(UTC) > now.astimezone(UTC), (name, since, upcoming, now)

    @invariant()
    def no_duplicates(self) -> None:  # I1
        assert len(self.runner.calls) == len(set(self.runner.calls))

    @invariant()
    def fired_times_valid(self) -> None:  # I2, I3
        for name, (expr, tz, created) in self.created.items():
            fired = [t.astimezone(UTC) for n, t in self.runner.calls if n == name]
            assert fired == sorted(set(fired))
            parsed, zone = parse(expr), get_zone(tz)
            for t in fired:
                assert t > created
                assert matches(parsed, t.astimezone(zone).replace(tzinfo=None))


TestScheduler = SchedulerMachine.TestCase
TestScheduler.settings = settings(stateful_step_count=25)  # example count from the profile
