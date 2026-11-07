"""Differential testing against an independent implementation: the `croniter` library (QR-1).

Unlike tests/oracle.py, croniter shares no code with cronlens, so it can catch a misreading of the
specification that my own oracle would share.

Known, triaged divergences (excluded, see docs/LO3-results.md "Oracle triage"):
* D1 Day fields like "*/2": Vixie cron (and FR-S2) treat a field starting with "*" as
  unrestricted, so the day rule uses AND; croniter treats "*/2" as restricted and uses OR.
  Confirmed against `man 5 crontab`; croniter is the one that differs.
* D2 Time zones: croniter's DST handling differs from FR-T2/FR-T3, so comparisons are in UTC only.
* ORC-1 (a defect in croniter 7.0.0, found by this test): a single-value range such as "3-3" or
  "3-3/1" is expanded to "*". Worked around by rewriting "a-a" to "a" before calling croniter,
  which keeps the meaning identical, rather than by excluding those inputs.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from croniter import CroniterBadDateError, croniter
from hypothesis import assume, given, settings

from cronlens.parser import parse
from cronlens.schedule import NoRunError, next_run
from tests.strategies import expressions, times


def _for_croniter(text: str) -> str:
    """Rewrite single-value ranges "a-a[/n]" to "a" (same meaning) to avoid croniter bug ORC-1."""
    return re.sub(r"(?<![\w-])(\w+)-\1(?:/\d+)?(?![\w-])", r"\1", text)


def _starred_but_restricting(field: str) -> bool:
    return field.startswith("*") and field != "*"


def _known_divergence(text: str) -> bool:
    if text.startswith("@"):
        return False
    dom, dow = text.split()[2], text.split()[4]
    return (_starred_but_restricting(dom) and dow != "*") or (
        _starred_but_restricting(dow) and dom != "*"
    )


@settings()  # profile in tests/conftest.py
@given(expressions(), times(2000, 2090))
def test_next_run_agrees_with_croniter_in_utc(text: str, after: datetime) -> None:
    assume(not _known_divergence(text))
    try:
        ours: datetime | None = next_run(parse(text), after)
    except NoRunError:
        ours = None
    try:
        theirs: datetime | None = croniter(_for_croniter(text), after).get_next(datetime)
    except CroniterBadDateError:
        theirs = None
    if ours is None:
        # FR-S5: we give up after 9 years; croniter must not have found anything sooner.
        assert theirs is None or theirs - after > timedelta(days=365 * 8), (text, theirs)
        return
    if theirs is None:
        return  # croniter has its own, shorter, search limit
    assert ours == theirs, f"{text!r} after {after.isoformat()}: ours={ours} croniter={theirs}"
