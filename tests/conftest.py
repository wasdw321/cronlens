"""Shared fixtures. `api`: a real HTTP server on a real socket (system and fuzz tests)."""

from __future__ import annotations

import http.client
import json
import os
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, settings

from cronlens.api import make_server
from cronlens.store import JobStore
from tests.doubles import FakeClock, FaultSwitch, faulty_connect

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)

# Hypothesis profiles: how many generated cases each property/fuzz test runs.
# dev = quick local runs; ci = every push; nightly = scheduled deep run; mutation = per mutant
# (fixed seed so a mutant is judged on the same inputs every time).
_COMMON = {
    "deadline": None,
    "suppress_health_check": [HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
}
settings.register_profile("dev", max_examples=100, **_COMMON)
settings.register_profile("ci", max_examples=400, **_COMMON)
settings.register_profile("nightly", max_examples=5000, **_COMMON)
settings.register_profile("mutation", max_examples=150, derandomize=True, **_COMMON)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))


@dataclass
class Api:
    host: str
    port: int
    clock: FakeClock
    store: JobStore
    switch: FaultSwitch

    def request(
        self, method: str, path: str, body: Any = None, raw: bytes | None = None
    ) -> tuple[int, Any]:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=10)
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        headers = {"Content-Type": "application/json"} if data is not None else {}
        conn.request(method, path, body=data, headers=headers)
        response = conn.getresponse()
        payload = response.read()
        conn.close()
        return response.status, (json.loads(payload) if payload else None)


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Api]:
    switch = FaultSwitch()
    store = JobStore(tmp_path / "jobs.db", connect=faulty_connect(switch))
    clock = FakeClock(T0)
    server = make_server(store, clock, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    yield Api(str(host), int(port), clock, store, switch)
    server.shutdown()
    server.server_close()
    store.close()
