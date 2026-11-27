"""Black-box system tests of the HTTP API over a real socket.

Covers FR-A1 to FR-A3, SR-1, SR-2, RR-3 and QR-4.
"""

from __future__ import annotations

import statistics
import threading
import time
from datetime import timedelta
from urllib.parse import quote

import pytest

from cronlens.scheduler import Scheduler
from tests.conftest import Api
from tests.integration.test_store import SQL_INJECTION_PAYLOADS

# --- FR-A3: health, unknown paths, methods ------------------------------------------------------


def test_fr_a3_health(api: Api) -> None:
    assert api.request("GET", "/health") == (200, {"status": "ok"})


@pytest.mark.parametrize("path", ["/", "/nope"])
def test_fr_a3_unknown_path_is_404(api: Api, path: str) -> None:
    status, body = api.request("GET", path)
    assert status == 404 and "error" in body


def test_fr_a3_wrong_method_is_405(api: Api) -> None:
    status, body = api.request("PUT", "/jobs")
    assert status == 405 and "error" in body


# --- FR-A1: /next --------------------------------------------------------------------------------


def test_fr_a1_next_runs(api: Api) -> None:
    status, body = api.request(
        "GET", "/next?expr=" + quote("0 9 * * MON-FRI") + "&after=2026-12-11T10:00:00Z&n=2"
    )
    assert status == 200
    assert body == {
        "expr": "0 9 * * MON-FRI",
        "tz": "UTC",
        "runs": ["2026-12-14T09:00:00+00:00", "2026-12-15T09:00:00+00:00"],
    }


def test_fr_a1_next_in_zone_defaults_after_to_clock(api: Api) -> None:
    status, body = api.request("GET", "/next?expr=" + quote("0 12 * * *") + "&tz=Europe/London")
    assert status == 200
    assert body["runs"] == ["2026-12-01T12:00:00+00:00"]  # fake clock: 1 Dec 10:00 UTC


@pytest.mark.parametrize(
    ("query", "message"),
    [
        ("", "expr"),
        ("expr=" + quote("0 25 * * *"), "hour"),
        ("expr=" + quote("* * * * *") + "&n=0", "n"),
        ("expr=" + quote("* * * * *") + "&n=101", "n"),
        ("expr=" + quote("* * * * *") + "&after=yesterday", "after"),
        ("expr=" + quote("* * * * *") + "&tz=Mars/Base", "zone"),
        ("expr=" + quote("0 0 30 2 *"), "no run"),
    ],
)
def test_fr_a1_invalid_queries_are_400(api: Api, query: str, message: str) -> None:
    status, body = api.request("GET", "/next?" + query)
    assert status == 400
    assert message in body["error"]


def test_sr1_n_boundary_100_accepted(api: Api) -> None:
    status, body = api.request("GET", "/next?expr=" + quote("* * * * *") + "&n=100")
    assert status == 200 and len(body["runs"]) == 100


def test_sr1_expression_length_boundary(api: Api) -> None:
    # Trailing whitespace is allowed (FR-P1), so padding gives exact lengths.
    at_limit = "0 * * * *".ljust(256)
    over_limit = "0 * * * *".ljust(257)
    assert api.request("GET", "/next?expr=" + quote(at_limit))[0] == 200
    status, body = api.request("GET", "/next?expr=" + quote(over_limit))
    assert status == 400 and "256" in body["error"]


# --- FR-A2: jobs --------------------------------------------------------------------------------


def test_fr_a2_job_lifecycle(api: Api) -> None:
    job = {"name": "backup", "expr": "0 3 * * *", "tz": "Europe/London"}
    status, body = api.request("POST", "/jobs", job)
    assert status == 201
    assert body == {**job, "created_at": "2026-12-01T10:00:00+00:00"}
    assert api.request("GET", "/jobs") == (200, {"jobs": [body]})
    assert api.request("POST", "/jobs", job)[0] == 409
    assert api.request("DELETE", "/jobs/backup") == (204, None)
    assert api.request("DELETE", "/jobs/backup")[0] == 404
    assert api.request("GET", "/jobs") == (200, {"jobs": []})


@pytest.mark.parametrize(
    "body",
    [
        {"expr": "* * * * *"},
        {"name": "j"},
        {"name": "j", "expr": "0 25 * * *"},
        {"name": 5, "expr": "* * * * *"},
        {"name": "j", "expr": "* * * * *", "tz": "Nowhere/X"},
        ["not", "an", "object"],
    ],
)
def test_fr_a2_invalid_job_is_400(api: Api, body: object) -> None:
    status, response = api.request("POST", "/jobs", body)
    assert status == 400 and response["error"]
    assert api.request("GET", "/jobs") == (200, {"jobs": []})


def test_fr_a2_malformed_json_is_400(api: Api) -> None:
    status, body = api.request("POST", "/jobs", raw=b"{not json")
    assert status == 400 and "JSON" in body["error"]


def test_sr1_body_too_large_is_413(api: Api) -> None:
    status, _ = api.request("POST", "/jobs", raw=b"{" + b" " * 4096 + b"}")
    assert status == 413


@pytest.mark.parametrize("size", [5_000, 1_000_000])
def test_bug3_oversized_body_always_gets_413_not_a_dropped_connection(api: Api, size: int) -> None:
    # Before the fix, 1 MB bodies got a connection reset in about 1 in 4 requests (BUG-3).
    for _ in range(20):
        status, body = api.request("POST", "/jobs", raw=b"{" + b" " * size + b"}")
        assert status == 413 and "4096" in body["error"]


def test_fr_a2_upcoming_merges_jobs_in_time_order(api: Api) -> None:
    api.request("POST", "/jobs", {"name": "half", "expr": "*/30 * * * *"})
    api.request("POST", "/jobs", {"name": "hour", "expr": "0 * * * *"})
    status, body = api.request("GET", "/jobs/upcoming?hours=1")
    assert status == 200
    assert body["runs"] == [
        {"job": "half", "at": "2026-12-01T10:30:00+00:00"},
        {"job": "half", "at": "2026-12-01T11:00:00+00:00"},
        {"job": "hour", "at": "2026-12-01T11:00:00+00:00"},
    ]


def test_fr_a2_upcoming_is_capped_at_100(api: Api) -> None:
    api.request("POST", "/jobs", {"name": "m", "expr": "* * * * *"})
    status, body = api.request("GET", "/jobs/upcoming?hours=744")
    assert status == 200 and len(body["runs"]) == 100


@pytest.mark.parametrize("hours", ["0", "745", "-1", "x"])
def test_sr1_upcoming_hours_bounds(api: Api, hours: str) -> None:
    status, body = api.request("GET", f"/jobs/upcoming?hours={hours}")
    assert status == 400 and "hours" in body["error"]


def test_fr_a2_run_history(api: Api) -> None:
    api.request("POST", "/jobs", {"name": "q", "expr": "*/15 * * * *"})
    api.clock.advance(timedelta(minutes=15))
    Scheduler(api.store, api.clock, lambda job, when: None).tick()
    status, body = api.request("GET", "/jobs/q/runs")
    assert status == 200
    assert body["runs"] == [
        {"scheduled_for": "2026-12-01T10:15:00+00:00", "status": "ok", "skipped": 0, "error": None}
    ]
    assert api.request("GET", "/jobs/none/runs")[0] == 404


# --- SR-2 through the API -------------------------------------------------------------------------


@pytest.mark.parametrize("payload", SQL_INJECTION_PAYLOADS)
def test_sr2_injection_through_api(api: Api, payload: str) -> None:
    api.request("POST", "/jobs", {"name": "victim", "expr": "* * * * *"})
    assert api.request("POST", "/jobs", {"name": payload, "expr": "* * * * *"})[0] == 400
    assert api.request("DELETE", "/jobs/" + quote(payload, safe=""))[0] == 404
    assert [j["name"] for j in api.request("GET", "/jobs")[1]["jobs"]] == ["victim"]


# --- RR-3: database failure ----------------------------------------------------------------------


def test_rr3_database_failure_is_503_and_server_recovers(api: Api) -> None:
    api.switch.pattern, api.switch.active = r".", True
    status, body = api.request("POST", "/jobs", {"name": "j", "expr": "* * * * *"})
    assert status == 503 and "database" in body["error"]
    assert api.request("GET", "/jobs")[0] == 503
    api.switch.active = False
    assert api.request("POST", "/jobs", {"name": "j", "expr": "* * * * *"})[0] == 201


# --- QR-4: concurrency (functional check; latency is measured by tools/loadtest.py) ------------


def test_qr4_concurrent_clients_no_errors_no_lost_writes(api: Api) -> None:
    statuses: list[int] = []
    latencies: list[float] = []
    lock = threading.Lock()

    def client(i: int) -> None:
        for k in range(10):
            t0 = time.perf_counter()
            if k % 2 == 0:
                status, _ = api.request(
                    "POST", "/jobs", {"name": f"c{i}-{k}", "expr": "*/5 * * * *"}
                )
            else:
                status, _ = api.request("GET", "/jobs/upcoming?hours=1")
            with lock:
                statuses.append(status)
                latencies.append(time.perf_counter() - t0)

    threads = [threading.Thread(target=client, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(statuses) == 200 and set(statuses) <= {200, 201}
    assert len(api.request("GET", "/jobs")[1]["jobs"]) == 100  # every write kept
    assert statistics.quantiles(latencies, n=20)[-1] < 2.0  # sanity bound, not the QR-4 target


@pytest.mark.parametrize("method", ["GET", "DELETE"])
@pytest.mark.parametrize("path", ["/next?n=0", "/health"])
def test_bug4_requests_with_unexpected_bodies_get_a_reply(api: Api, method: str, path: str) -> None:
    # Found by API fuzzing (BUG-4): a body on a GET was never read, so the error reply was
    # followed by a connection reset.
    for _ in range(10):
        status, body = api.request(method, path, raw=b"{}" * 200)
        assert status < 500


@pytest.mark.parametrize("length", ["abc", "-5"])
def test_sr1_invalid_content_length_is_400(api: Api, length: str) -> None:
    # Found uncovered by the coverage gate: a bad Content-Length header must be a 400, not a 500.
    import socket

    with socket.create_connection((api.host, api.port), timeout=5) as sock:
        sock.sendall(f"POST /jobs HTTP/1.1\r\nHost: x\r\nContent-Length: {length}\r\n\r\n".encode())
        reply = sock.recv(4096).decode()
    assert reply.startswith("HTTP/1.0 400") or reply.startswith("HTTP/1.1 400"), reply


@pytest.mark.parametrize(
    "body",
    [{"name": "j", "expr": 5}, {"name": "j", "expr": "* * * * *", "tz": 5}],
    ids=["expr-not-string", "tz-not-string"],
)
def test_fr_a2_wrong_field_types_are_400(api: Api, body: dict[str, object]) -> None:
    # Equivalence classes for field types; found missing when branch-only coverage was 94.8%.
    status, reply = api.request("POST", "/jobs", body)
    assert status == 400 and "must be a string" in reply["error"]
