"""Command-line interface (FR-C1, FR-C2)."""

from __future__ import annotations

import argparse
import logging
import sys
import threading
from datetime import UTC, datetime

from cronlens.api import make_server
from cronlens.clock import SystemClock
from cronlens.parser import CronSyntaxError, parse
from cronlens.schedule import NoRunError, UnknownZoneError, next_runs
from cronlens.scheduler import Scheduler
from cronlens.store import Job, JobStore

EXIT_USAGE = 2


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="cronlens", description="Cron expressions and scheduling.")
    sub = ap.add_subparsers(dest="command", required=True)
    nxt = sub.add_parser("next", help="print the next run times of an expression")
    nxt.add_argument("expr")
    nxt.add_argument("--after", help="ISO-8601 start time (default: now)")
    nxt.add_argument("--tz", default="UTC", help="IANA time zone (default: UTC)")
    nxt.add_argument("-n", type=int, default=1, help="how many runs (1-1000)")
    val = sub.add_parser("validate", help="check an expression")
    val.add_argument("expr")
    srv = sub.add_parser("serve", help="run the HTTP API and the scheduler")
    srv.add_argument("--db", required=True)
    srv.add_argument("--host", default="127.0.0.1")
    srv.add_argument("--port", type=int, default=8080)
    srv.add_argument("--tick-seconds", type=float, default=15.0)
    return ap


def _cmd_next(args: argparse.Namespace) -> None:
    after = datetime.now(UTC)
    if args.after is not None:
        try:
            after = datetime.fromisoformat(args.after)
        except ValueError:
            raise ValueError(f"--after is not an ISO-8601 time: {args.after!r}") from None
    for run in next_runs(parse(args.expr), after, args.n, args.tz):
        print(run.isoformat())


def _log_runner(job: Job, scheduled_for: datetime) -> None:
    logging.getLogger("cronlens.jobs").info("RUN job=%s scheduled_for=%s", job.name, scheduled_for)


def _cmd_serve(args: argparse.Namespace) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    store = JobStore(args.db)
    clock = SystemClock()
    server = make_server(store, clock, args.host, args.port)
    scheduler = Scheduler(store, clock, _log_runner)
    stop = threading.Event()

    def loop() -> None:
        while not stop.wait(args.tick_seconds):
            scheduler.tick()

    threading.Thread(target=loop, daemon=True).start()
    host, port = str(server.server_address[0]), int(server.server_address[1])
    print(f"listening on http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    finally:
        stop.set()
        server.server_close()
        store.close()


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "next":
            _cmd_next(args)
        elif args.command == "validate":
            parse(args.expr)
            print(f"valid: {args.expr}")
        else:
            _cmd_serve(args)
    except (CronSyntaxError, UnknownZoneError, NoRunError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    return 0
