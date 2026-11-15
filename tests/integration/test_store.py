"""Integration tests: JobStore on a real SQLite file (FR-J1 to FR-J3, SR-2, RR-3)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cronlens.store import DuplicateJobError, InvalidJobError, JobStore, StoreUnavailableError
from tests.doubles import FaultSwitch, faulty_connect

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)

SQL_INJECTION_PAYLOADS = [
    "x'; DROP TABLE jobs; --",
    "' OR '1'='1",
    'a"); DELETE FROM runs; --',
]


@pytest.fixture
def store(tmp_path: Path) -> JobStore:
    return JobStore(tmp_path / "jobs.db")


# --- FR-J1: valid jobs, invalid jobs, duplicates ------------------------------------------------


def test_fr_j1_add_get_list_delete(store: JobStore) -> None:
    store.add_job("backup", "0 3 * * *", "Europe/London", T0)
    job = store.get_job("backup")
    assert job is not None
    assert (job.name, job.expr, job.tz, job.created_at) == (
        "backup",
        "0 3 * * *",
        "Europe/London",
        T0,
    )
    assert [j.name for j in store.list_jobs()] == ["backup"]
    assert store.delete_job("backup") is True
    assert store.delete_job("backup") is False
    assert store.get_job("backup") is None


@pytest.mark.parametrize(
    ("expr", "tz", "message"),
    [
        ("0 25 * * *", "UTC", "hour"),
        ("* * * *", "UTC", "5 fields"),
        ("* * * * *", "Nowhere/X", "zone"),
    ],
)
def test_fr_j1_invalid_job_rejected_and_not_stored(
    store: JobStore, expr: str, tz: str, message: str
) -> None:
    with pytest.raises(InvalidJobError, match=message):
        store.add_job("job", expr, tz, T0)
    assert store.list_jobs() == []


def test_fr_j1_duplicate_name_rejected(store: JobStore) -> None:
    store.add_job("job", "* * * * *", "UTC", T0)
    with pytest.raises(DuplicateJobError):
        store.add_job("job", "0 0 * * *", "UTC", T0)
    job = store.get_job("job")
    assert job is not None and job.expr == "* * * * *"  # original unchanged


# --- FR-J2: names (equivalence classes + boundaries) ------------------------------------------


@pytest.mark.parametrize("name", ["a", "A" * 64])
def test_fr_j2_valid_names(store: JobStore, name: str) -> None:
    store.add_job(name, "* * * * *", "UTC", T0)


@pytest.mark.parametrize("name", ["", "A" * 65, "has space", "a/b", "ünïcode"])
def test_fr_j2_invalid_names(store: JobStore, name: str) -> None:
    with pytest.raises(InvalidJobError, match="name"):
        store.add_job(name, "* * * * *", "UTC", T0)


# --- FR-J3: persistence -----------------------------------------------------------------------


def test_fr_j3_jobs_and_runs_survive_reopen(tmp_path: Path) -> None:
    first = JobStore(tmp_path / "jobs.db")
    first.add_job("job", "*/5 * * * *", "UTC", T0)
    assert first.claim_run("job", T0, T0, skipped=0)
    first.close()
    second = JobStore(tmp_path / "jobs.db")
    assert second.get_job("job") is not None
    assert second.last_scheduled("job") == T0


# --- run records --------------------------------------------------------------------------


def test_claim_run_is_exactly_once(store: JobStore) -> None:
    store.add_job("job", "* * * * *", "UTC", T0)
    assert store.claim_run("job", T0, T0, skipped=0) is True
    assert store.claim_run("job", T0, T0, skipped=0) is False
    store.finish_run("job", T0, "ok")
    [run] = store.runs("job")
    assert (run.status, run.scheduled_for, run.skipped) == ("ok", T0, 0)


# --- SR-2: SQL injection ----------------------------------------------------------------------


@pytest.mark.parametrize("payload", SQL_INJECTION_PAYLOADS)
def test_sr2_injection_in_name_expr_tz_is_rejected(store: JobStore, payload: str) -> None:
    store.add_job("victim", "* * * * *", "UTC", T0)
    for args in [(payload, "* * * * *", "UTC"), ("j", payload, "UTC"), ("j", "* * * * *", payload)]:
        with pytest.raises(InvalidJobError):
            store.add_job(*args, T0)
    assert store.get_job(payload) is None
    assert [j.name for j in store.list_jobs()] == ["victim"]


@pytest.mark.parametrize("payload", SQL_INJECTION_PAYLOADS)
def test_sr2_injection_in_stored_text_is_stored_literally(store: JobStore, payload: str) -> None:
    store.add_job("victim", "* * * * *", "UTC", T0)
    store.claim_run("victim", T0, T0, skipped=0)
    store.finish_run("victim", T0, "failed", error=payload)
    assert store.runs("victim")[0].error == payload
    assert [j.name for j in store.list_jobs()] == ["victim"]


# --- RR-3: database failures surface as StoreUnavailableError ----------------------------------


def test_rr3_write_failure_raises_store_unavailable(tmp_path: Path) -> None:
    switch = FaultSwitch()
    store = JobStore(tmp_path / "jobs.db", connect=faulty_connect(switch))
    switch.active = True
    with pytest.raises(StoreUnavailableError):
        store.add_job("job", "* * * * *", "UTC", T0)
    switch.active = False
    store.add_job("job", "* * * * *", "UTC", T0)  # recovers once the fault clears
    assert switch.failures == 1


def test_bug9_claim_for_a_job_deleted_meanwhile_returns_false(store: JobStore) -> None:
    # Found in review (REV-6): the scheduler lists jobs, then claims runs. If the job is deleted
    # in between, the foreign key fails; the tick must not crash.
    store.add_job("gone", "* * * * *", "UTC", T0)
    store.delete_job("gone")
    assert store.claim_run("gone", T0, T0, 0) is False
