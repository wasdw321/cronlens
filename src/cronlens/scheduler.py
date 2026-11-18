"""Fire due jobs exactly once each (FR-D1 to FR-D5)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from cronlens.clock import Clock
from cronlens.schedule import NoRunError, next_run
from cronlens.store import Job, JobStore, StoreUnavailableError

log = logging.getLogger("cronlens.scheduler")

MAX_SKIPPED_RECORDED = 1000  # FR-D3: skipped counts above this are recorded as this value
# When more than MAX_SKIPPED_RECORDED runs were missed, the latest one is found by searching
# windows of increasing size ending at "now", instead of stepping through every missed run.
_WINDOWS = [timedelta(hours=1), timedelta(days=1), timedelta(days=32), timedelta(days=367)]

Runner = Callable[[Job, datetime], None]


@dataclass
class TickReport:
    fired: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Due:
    scheduled_for: datetime
    skipped: int


def latest_due(job: Job, since: datetime, now: datetime) -> Due | None:
    """The most recent run of ``job`` in (since, now], and how many earlier ones were missed."""
    latest: datetime | None = None
    count = 0
    t = since
    try:
        while count <= MAX_SKIPPED_RECORDED:
            t = next_run(job.expr, t, job.tz)
            if t.astimezone(UTC) > now.astimezone(UTC):  # REV-4: compare in UTC
                break
            latest, count = t, count + 1
        else:
            latest = _latest_in_windows(job, since, now)
    except NoRunError:
        pass
    if latest is None:
        return None
    return Due(latest, min(count - 1, MAX_SKIPPED_RECORDED))


def _latest_in_windows(job: Job, since: datetime, now: datetime) -> datetime | None:
    for window in _WINDOWS:
        t = max(since, now - window)
        latest = None
        while (t := next_run(job.expr, t, job.tz)).astimezone(UTC) <= now.astimezone(UTC):
            latest = t
        if latest is not None:
            return latest
    return None  # pragma: no cover - a job with >1000 missed runs has one within a year


class Scheduler:
    def __init__(self, store: JobStore, clock: Clock, runner: Runner) -> None:
        self._store = store
        self._clock = clock
        self._runner = runner

    def tick(self) -> TickReport:
        """Fire every job that is due now. Never raises for a single job's problem."""
        now = self._clock.now()
        report = TickReport()
        try:
            jobs = self._store.list_jobs()
            last = self._store.last_scheduled_all()
        except StoreUnavailableError as exc:
            log.error("tick aborted: cannot list jobs: %s", exc)
            report.errors.append(f"*: {exc}")
            return report
        for job in jobs:
            self._tick_job(job, last.get(job.name), now, report)
        log.info(
            "tick now=%s fired=%d failed=%d errors=%d",
            now.isoformat(),
            len(report.fired),
            len(report.failed),
            len(report.errors),
        )
        return report

    def _tick_job(self, job: Job, last: datetime | None, now: datetime, report: TickReport) -> None:
        try:
            since = last or job.created_at
            due = latest_due(job, since, now)
            if due is None:
                return
            # FR-D5: record before running; if the record fails, do not run.
            if not self._store.claim_run(job.name, due.scheduled_for, now, due.skipped):
                return
        except StoreUnavailableError as exc:
            log.error("job=%s not run: %s", job.name, exc)
            report.errors.append(f"{job.name}: {exc}")
            return
        self._execute(job, due, report)

    def _execute(self, job: Job, due: Due, report: TickReport) -> None:
        status, error = "ok", None
        try:
            self._runner(job, due.scheduled_for)
            report.fired.append(job.name)
        except Exception as exc:  # FR-D4: a failing job must not stop the others
            status, error = "failed", f"{type(exc).__name__}: {exc}"
            report.failed.append(job.name)
        log.info(
            "job=%s scheduled_for=%s status=%s skipped=%d",
            job.name,
            due.scheduled_for.isoformat(),
            status,
            due.skipped,
        )
        try:
            self._store.finish_run(job.name, due.scheduled_for, status, error)
        except StoreUnavailableError as exc:
            log.error("job=%s ran but status not saved: %s", job.name, exc)
            report.errors.append(f"{job.name}: {exc}")
