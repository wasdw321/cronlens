"""JSON HTTP API (FR-A1 to FR-A3, SR-1, RR-2, RR-3). Standard library only."""

from __future__ import annotations

import heapq
import json
import logging
import time
from datetime import datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from cronlens.clock import Clock
from cronlens.parser import CronSyntaxError, parse
from cronlens.schedule import NoRunError, UnknownZoneError, next_run, next_runs
from cronlens.store import DuplicateJobError, InvalidJobError, JobStore, StoreUnavailableError

log = logging.getLogger("cronlens.api")

MAX_EXPR_LENGTH = 256  # SR-1
MAX_N = 100
MAX_HOURS = 744  # 31 days
MAX_UPCOMING = 100
MAX_BODY = 4096
MAX_DRAIN = 8 * 1024 * 1024  # larger bodies are not read; the connection is closed


class ApiError(Exception):
    def __init__(self, status: HTTPStatus, message: str) -> None:
        super().__init__(message)
        self.status = status


def _bad(message: str) -> ApiError:
    return ApiError(HTTPStatus.BAD_REQUEST, message)


def _int_param(query: dict[str, list[str]], name: str, default: int, low: int, high: int) -> int:
    raw = query.get(name, [str(default)])[0]
    try:
        value = int(raw)
    except ValueError:
        raise _bad(f"{name} must be an integer, got {raw!r}") from None
    if not low <= value <= high:
        raise _bad(f"{name} must be between {low} and {high}, got {value}")
    return value


def _iso(t: datetime) -> str:
    return t.isoformat()


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # The default listen backlog is 5: with 20 clients connecting at once, Windows refused
    # connections (BUG-10, found by the QR-4 concurrency test).
    request_queue_size = 128


class Handler(BaseHTTPRequestHandler):
    store: JobStore
    clock: Clock
    server_version = "cronlens"
    _body: bytes = b""

    # --- plumbing ---------------------------------------------------------------------------

    def _send(self, status: HTTPStatus, body: Any = None) -> None:
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(status)
        if body is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _dispatch(self, method: str) -> None:
        started = time.perf_counter()
        status = HTTPStatus.INTERNAL_SERVER_ERROR
        self._body = b""
        try:
            # Read the whole body first, for every method, before any reply can be sent:
            # replying with unread data makes the OS reset the connection (BUG-3, BUG-4).
            self._body = self._read_body()
            status, body = self._route(method)
            self._send(status, body)
        except ApiError as exc:
            status = exc.status
            self._send(status, {"error": str(exc)})
        except StoreUnavailableError as exc:
            status = HTTPStatus.SERVICE_UNAVAILABLE
            self._send(status, {"error": str(exc)})
        except Exception:  # RR-2: never drop the connection
            log.exception("unhandled error for %s %s", method, self.path)
            self._send(status, {"error": "internal error"})
        finally:
            log.info(
                "method=%s path=%s status=%d ms=%.2f",
                method,
                self.path,
                status,
                (time.perf_counter() - started) * 1000,
            )

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass  # replaced by the structured log line in _dispatch

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_DELETE(self) -> None:  # noqa: N802
        self._dispatch("DELETE")

    def do_PUT(self) -> None:  # noqa: N802
        self._dispatch("PUT")

    # --- routing ----------------------------------------------------------------------------

    def _route(self, method: str) -> tuple[HTTPStatus, Any]:
        url = urlsplit(self.path)
        parts = [unquote(p) for p in url.path.split("/") if p]
        query = parse_qs(url.query, keep_blank_values=True)
        routes: dict[tuple[str, ...], dict[str, Any]] = {
            ("health",): {"GET": lambda: (HTTPStatus.OK, {"status": "ok"})},
            ("next",): {"GET": lambda: self._next(query)},
            ("jobs",): {"GET": self._list_jobs, "POST": self._create_job},
            ("jobs", "upcoming"): {"GET": lambda: self._upcoming(query)},
        }
        if len(parts) == 2 and parts[0] == "jobs" and parts[1] != "upcoming":
            routes[tuple(parts)] = {"DELETE": lambda: self._delete_job(parts[1])}
        if len(parts) == 3 and parts[0] == "jobs" and parts[2] == "runs":
            routes[tuple(parts)] = {"GET": lambda: self._runs(parts[1])}
        handlers = routes.get(tuple(parts))
        if handlers is None:
            raise ApiError(HTTPStatus.NOT_FOUND, f"no such path {url.path!r}")
        if method not in handlers:
            raise ApiError(HTTPStatus.METHOD_NOT_ALLOWED, f"{method} not allowed on {url.path}")
        result: tuple[HTTPStatus, Any] = handlers[method]()
        return result

    # --- endpoints --------------------------------------------------------------------------

    def _next(self, query: dict[str, list[str]]) -> tuple[HTTPStatus, Any]:
        expr = query.get("expr", [""])[0]
        if not expr:
            raise _bad("expr is required")
        if len(expr) > MAX_EXPR_LENGTH:
            raise _bad(f"expr is longer than {MAX_EXPR_LENGTH} characters")
        tz = query.get("tz", ["UTC"])[0]
        n = _int_param(query, "n", 1, 1, MAX_N)
        after = self.clock.now()
        if "after" in query:
            try:
                after = datetime.fromisoformat(query["after"][0])
            except ValueError:
                raise _bad(f"after is not an ISO-8601 time: {query['after'][0]!r}") from None
        try:
            runs = next_runs(parse(expr), after, n, tz)
        except (CronSyntaxError, UnknownZoneError, NoRunError) as exc:
            raise _bad(str(exc)) from None
        return HTTPStatus.OK, {"expr": expr, "tz": tz, "runs": [_iso(r) for r in runs]}

    def _read_body(self) -> bytes:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.close_connection = True
            raise _bad("invalid Content-Length") from None
        if length < 0:
            self.close_connection = True
            raise _bad("invalid Content-Length")
        if length > MAX_BODY:
            # Drain (capped, SR-1) then refuse; see BUG-3.
            self._drain(min(length, MAX_DRAIN))
            self.close_connection = True
            raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"body over {MAX_BODY} bytes")
        return self.rfile.read(length) if length else b""

    def _read_json(self) -> Any:
        try:
            return json.loads(self._body or b"null")
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise _bad("body is not valid JSON") from None

    def _drain(self, remaining: int) -> None:
        while remaining > 0:
            chunk = self.rfile.read(min(remaining, 65536))
            if not chunk:
                return
            remaining -= len(chunk)

    def _create_job(self) -> tuple[HTTPStatus, Any]:
        body = self._read_json()
        if not isinstance(body, dict):
            raise _bad("body must be a JSON object")
        name, expr, tz = body.get("name"), body.get("expr"), body.get("tz", "UTC")
        if not isinstance(name, str):
            raise _bad("name is required and must be a string")
        if not isinstance(expr, str):
            raise _bad("expr is required and must be a string")
        if not isinstance(tz, str):
            raise _bad("tz must be a string")
        try:
            job = self.store.add_job(name, expr, tz, self.clock.now())
        except InvalidJobError as exc:
            raise _bad(str(exc)) from None
        except DuplicateJobError as exc:
            raise ApiError(HTTPStatus.CONFLICT, str(exc)) from None
        return HTTPStatus.CREATED, _job_json(job)

    def _list_jobs(self) -> tuple[HTTPStatus, Any]:
        return HTTPStatus.OK, {"jobs": [_job_json(j) for j in self.store.list_jobs()]}

    def _delete_job(self, name: str) -> tuple[HTTPStatus, Any]:
        if not self.store.delete_job(name):
            raise ApiError(HTTPStatus.NOT_FOUND, f"no job named {name!r}")
        return HTTPStatus.NO_CONTENT, None

    def _runs(self, name: str) -> tuple[HTTPStatus, Any]:
        if self.store.get_job(name) is None:
            raise ApiError(HTTPStatus.NOT_FOUND, f"no job named {name!r}")
        runs = [
            {
                "scheduled_for": _iso(r.scheduled_for),
                "status": r.status,
                "skipped": r.skipped,
                "error": r.error,
            }
            for r in self.store.runs(name)
        ]
        return HTTPStatus.OK, {"runs": runs}

    def _upcoming(self, query: dict[str, list[str]]) -> tuple[HTTPStatus, Any]:
        hours = _int_param(query, "hours", 24, 1, MAX_HOURS)
        now = self.clock.now()
        until = now + timedelta(hours=hours)
        streams = [
            _job_runs(job.name, job.expr, job.tz, now, until) for job in self.store.list_jobs()
        ]
        merged = heapq.merge(*streams)  # each stream is already in time order
        runs = []
        for at, name in merged:
            runs.append({"job": name, "at": _iso(at)})
            if len(runs) == MAX_UPCOMING:
                break
        return HTTPStatus.OK, {"runs": runs}


def _job_runs(name: str, expr: str, tz: str, after: datetime, until: datetime) -> Any:
    t = after
    while True:
        try:
            t = next_run(expr, t, tz)
        except NoRunError:
            return
        if t > until:
            return
        yield t, name


def _job_json(job: Any) -> dict[str, str]:
    return {"name": job.name, "expr": job.expr, "tz": job.tz, "created_at": _iso(job.created_at)}


def make_server(store: JobStore, clock: Clock, host: str, port: int) -> ThreadingHTTPServer:
    """Build (but do not start) a threaded server bound to ``host:port`` (port 0 = any free)."""
    handler = type("BoundHandler", (Handler,), {"store": store, "clock": clock})
    return _Server((host, port), handler)
