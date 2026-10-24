"""Hand-written test doubles shared by integration and system tests.

* FakeClock  - a stub: the test decides what time it is.
* SpyRunner  - a spy: records every job execution; can be told to fail for chosen jobs.
* faulty_connect - fault injection: a sqlite3.connect replacement whose connection raises
  sqlite3.OperationalError for statements matching a pattern, while a switch is on.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from cronlens.store import Job


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self._now = start

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta

    def set(self, when: datetime) -> None:
        self._now = when


@dataclass
class SpyRunner:
    calls: list[tuple[str, datetime]] = field(default_factory=list)
    fail_for: set[str] = field(default_factory=set)

    def __call__(self, job: Job, scheduled_for: datetime) -> None:
        self.calls.append((job.name, scheduled_for))
        if job.name in self.fail_for:
            raise RuntimeError(f"job {job.name} exploded")


@dataclass
class FaultSwitch:
    """Controls a FaultyConnection: while `active`, SQL matching `pattern` fails.

    If `remaining` is set, only that many matching statements fail; later ones succeed.
    """

    pattern: str = r"^\s*INSERT"
    active: bool = False
    remaining: int | None = None
    failures: int = 0

    def check(self, sql: str) -> None:
        if not (self.active and re.search(self.pattern, sql, re.IGNORECASE)):
            return
        if self.remaining is not None:
            if self.remaining == 0:
                return
            self.remaining -= 1
        self.failures += 1
        raise sqlite3.OperationalError("disk I/O error (injected)")


class FaultyConnection:
    """Wraps a real sqlite3.Connection and injects failures on demand."""

    def __init__(self, real: sqlite3.Connection, switch: FaultSwitch) -> None:
        self._real = real
        self._switch = switch

    def execute(self, sql: str, params: Any = ()) -> sqlite3.Cursor:
        self._switch.check(sql)
        return self._real.execute(sql, params)

    def executescript(self, sql: str) -> sqlite3.Cursor:
        return self._real.executescript(sql)

    def __enter__(self) -> FaultyConnection:
        self._real.__enter__()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._real.__exit__(*exc)

    def close(self) -> None:
        self._real.close()


def faulty_connect(switch: FaultSwitch) -> Any:
    def connect(path: str, **kwargs: Any) -> FaultyConnection:
        return FaultyConnection(sqlite3.connect(path, **kwargs), switch)

    return connect
