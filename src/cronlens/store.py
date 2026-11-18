"""Persistent job store on SQLite (FR-J1 to FR-J3, SR-2, RR-3).

All SQL uses ``?`` placeholders (SR-2). Times are stored as UTC ISO-8601 strings with a fixed
format, so they sort correctly as text. One connection is shared by all threads and guarded by a
lock, which is enough for the API's modest concurrency (QR-4).
"""

from __future__ import annotations

import re
import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cronlens.parser import CronSyntaxError, parse
from cronlens.schedule import UnknownZoneError, get_zone

NAME_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,64}")

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    name       TEXT PRIMARY KEY,
    expr       TEXT NOT NULL,
    tz         TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    job           TEXT NOT NULL REFERENCES jobs(name) ON DELETE CASCADE,
    scheduled_for TEXT NOT NULL,
    fired_at      TEXT NOT NULL,
    status        TEXT NOT NULL,
    skipped       INTEGER NOT NULL,
    error         TEXT,
    PRIMARY KEY (job, scheduled_for)
);
"""


class InvalidJobError(ValueError):
    """The job's name, expression or time zone is invalid (FR-J1, FR-J2)."""


class DuplicateJobError(Exception):
    """A job with this name already exists (FR-J1)."""


class StoreUnavailableError(Exception):
    """The database failed (RR-3). The operation had no effect."""


@dataclass(frozen=True)
class Job:
    name: str
    expr: str
    tz: str
    created_at: datetime


@dataclass(frozen=True)
class Run:
    job: str
    scheduled_for: datetime
    fired_at: datetime
    status: str  # "running", "ok" or "failed"
    skipped: int
    error: str | None


def _to_text(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _from_text(text: str) -> datetime:
    return datetime.fromisoformat(text)


def validate_job(name: str, expr: str, tz: str) -> None:
    """Raise InvalidJobError unless name, expression and zone are all valid."""
    if not NAME_PATTERN.fullmatch(name):
        raise InvalidJobError(f"invalid job name {name!r}: use 1-64 of A-Z a-z 0-9 _ . -")
    try:
        parse(expr)
        get_zone(tz)
    except (CronSyntaxError, UnknownZoneError) as exc:
        raise InvalidJobError(str(exc)) from exc


class JobStore:
    def __init__(self, path: str | Path, connect: Callable[..., Any] = sqlite3.connect) -> None:
        self._conn = connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._db() as db:
            db.executescript(SCHEMA)
            db.execute("PRAGMA foreign_keys = ON")
        # WAL + synchronous=NORMAL: a commit survives a process crash (FR-D2's failure model)
        # but not power loss; cuts the per-commit fsync that dominated a tick (QR-3, v0.7).
        with self._lock:
            self._conn.execute("PRAGMA journal_mode = WAL")
            self._conn.execute("PRAGMA synchronous = NORMAL")

    @contextmanager
    def _db(self) -> Iterator[Any]:
        """Serialise access and turn any SQLite failure into StoreUnavailableError."""
        with self._lock:
            try:
                with self._conn:  # commits on success, rolls back on error
                    yield self._conn
            except sqlite3.IntegrityError:
                raise
            except sqlite3.Error as exc:
                raise StoreUnavailableError(f"database error: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --- jobs -----------------------------------------------------------------------------

    def add_job(self, name: str, expr: str, tz: str, created_at: datetime) -> Job:
        validate_job(name, expr, tz)
        try:
            with self._db() as db:
                db.execute(
                    "INSERT INTO jobs (name, expr, tz, created_at) VALUES (?, ?, ?, ?)",
                    (name, expr, tz, _to_text(created_at)),
                )
        except sqlite3.IntegrityError as exc:
            raise DuplicateJobError(f"job {name!r} already exists") from exc
        return Job(name, expr, tz, created_at.astimezone(UTC))

    def get_job(self, name: str) -> Job | None:
        with self._db() as db:
            row = db.execute(
                "SELECT name, expr, tz, created_at FROM jobs WHERE name = ?", (name,)
            ).fetchone()
        return None if row is None else Job(row[0], row[1], row[2], _from_text(row[3]))

    def list_jobs(self) -> list[Job]:
        with self._db() as db:
            rows = db.execute(
                "SELECT name, expr, tz, created_at FROM jobs ORDER BY name"
            ).fetchall()
        return [Job(r[0], r[1], r[2], _from_text(r[3])) for r in rows]

    def delete_job(self, name: str) -> bool:
        with self._db() as db:
            db.execute("DELETE FROM runs WHERE job = ?", (name,))
            cursor = db.execute("DELETE FROM jobs WHERE name = ?", (name,))
        return bool(cursor.rowcount)

    # --- runs -----------------------------------------------------------------------------

    def last_scheduled_all(self) -> dict[str, datetime]:
        """Latest recorded scheduled time for every job with runs: one query per tick (QR-3)."""
        with self._db() as db:
            rows = db.execute("SELECT job, MAX(scheduled_for) FROM runs GROUP BY job").fetchall()
        return {name: _from_text(text) for name, text in rows}

    def last_scheduled(self, name: str) -> datetime | None:
        with self._db() as db:
            row = db.execute(
                "SELECT MAX(scheduled_for) FROM runs WHERE job = ?", (name,)
            ).fetchone()
        return None if row[0] is None else _from_text(row[0])

    def claim_run(
        self, name: str, scheduled_for: datetime, fired_at: datetime, skipped: int
    ) -> bool:
        """Record a run *before* it executes. False if it was already recorded (FR-D2)."""
        try:
            with self._db() as db:
                cursor = db.execute(
                    "INSERT INTO runs (job, scheduled_for, fired_at, status, skipped) "
                    "VALUES (?, ?, ?, 'running', ?) ON CONFLICT DO NOTHING",
                    (name, _to_text(scheduled_for), _to_text(fired_at), skipped),
                )
        except sqlite3.IntegrityError:
            return False  # job deleted after the scheduler listed it (BUG-9): nothing to run
        return bool(cursor.rowcount == 1)

    def finish_run(
        self, name: str, scheduled_for: datetime, status: str, error: str | None = None
    ) -> None:
        with self._db() as db:
            db.execute(
                "UPDATE runs SET status = ?, error = ? WHERE job = ? AND scheduled_for = ?",
                (status, error, name, _to_text(scheduled_for)),
            )

    def runs(self, name: str) -> list[Run]:
        with self._db() as db:
            rows = db.execute(
                "SELECT job, scheduled_for, fired_at, status, skipped, error FROM runs "
                "WHERE job = ? ORDER BY scheduled_for",
                (name,),
            ).fetchall()
        return [Run(r[0], _from_text(r[1]), _from_text(r[2]), r[3], r[4], r[5]) for r in rows]
