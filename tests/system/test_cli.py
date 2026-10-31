"""Black-box system tests of the command-line tool, run as a real subprocess (FR-C1, FR-C2)."""

from __future__ import annotations

import http.client
import json
import subprocess
import sys
from pathlib import Path

import pytest


def cronlens(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "cronlens", *args],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


# --- FR-C1 ----------------------------------------------------------------------------------


def test_fr_c1_next_prints_one_iso_time_per_line() -> None:
    result = cronlens("next", "0 9 * * MON-FRI", "--after", "2026-12-11T10:00:00+00:00", "-n", "3")
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "2026-12-14T09:00:00+00:00",
        "2026-12-15T09:00:00+00:00",
        "2026-12-16T09:00:00+00:00",
    ]
    assert result.stderr == ""


def test_fr_c1_next_in_time_zone() -> None:
    result = cronlens("next", "30 1 * * *", "--after", "2026-10-24T12:00", "--tz", "Europe/London")
    assert result.returncode == 0
    assert result.stdout.strip() == "2026-10-25T01:30:00+01:00"


def test_fr_c1_next_defaults_to_now() -> None:
    result = cronlens("next", "* * * * *")
    assert result.returncode == 0 and len(result.stdout.splitlines()) == 1


# --- FR-C2 ----------------------------------------------------------------------------------


def test_fr_c2_validate_ok() -> None:
    result = cronlens("validate", "*/5 9-17 * * MON-FRI")
    assert result.returncode == 0
    assert "valid" in result.stdout


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["validate", "0 25 * * *"], "hour"),
        (["next", "* * * * *", "--after", "not-a-date"], "after"),
        (["next", "* * * * *", "--tz", "Mars/Base"], "zone"),
        (["next", "0 0 30 2 *"], "no run"),
    ],
)
def test_fr_c2_errors_exit_2_with_message_on_stderr(args: list[str], message: str) -> None:
    result = cronlens(*args)
    assert result.returncode == 2
    assert result.stdout == ""
    assert message in result.stderr


def test_fr_c2_unknown_command_exits_2() -> None:
    assert cronlens("explode").returncode == 2


# --- serve: the whole system as one real process -----------------------------------------------


def test_serve_starts_real_server_process(tmp_path: Path) -> None:
    proc = subprocess.Popen(
        [sys.executable, "-m", "cronlens", "serve", "--db", str(tmp_path / "j.db"), "--port", "0"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None
        line = proc.stdout.readline()
        assert line.startswith("listening on http://127.0.0.1:")
        port = int(line.strip().rsplit(":", 1)[1])
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("POST", "/jobs", body=json.dumps({"name": "j", "expr": "@hourly"}))
        assert conn.getresponse().status == 201
        conn.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)
