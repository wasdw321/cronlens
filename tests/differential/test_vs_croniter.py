"""Differential testing against an independent implementation: the `croniter` library (QR-1).

Unlike tests/oracle.py, croniter shares no code with cronlens, so it can catch a misreading of the
specification that my own oracle would share.

Known, triaged divergences (excluded; the triage is recorded in docs/bug-log.md, ORC-1 and SPEC-1):
* D1 Which day fields are "restricted": Vixie cron (and FR-S2) look at whether the field
  *starts* with "*", so "*/2" is unrestricted and "1,*/2" is restricted. croniter instead treats
  any field other than plain "*" as restricted for "*/2", and a field merely *containing* "*"
  (e.g. "1,*/2") as unrestricted. Confirmed against `man 5 crontab`; croniter is the one that
  differs. Excluded whenever a day field contains "*" but is not exactly "*".
* D2 Time zones: croniter's DST handling differs from FR-T2/FR-T3, so comparisons are in UTC only.
* D3 Day-of-week steps that reach 7, e.g. "1/2" or "3-7/2": the day-of-week field runs 0-7
  (FR-P1, as in Vixie cron), so "1/2" is {1,3,5,7} and 7 is Sunday. croniter stops at 6 and
  gives {1,3,5}. Found by this test; FR-P2 was clarified (SPEC-1 in docs/bug-log.md).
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
from tests.strategies import DAY_NAMES, MONTH_NAMES, expressions, times

_NAMES = [
    {n: str(i + 1) for i, n in enumerate(MONTH_NAMES)},  # month field
    {n: str(i) for i, n in enumerate(DAY_NAMES)},  # day-of-week field
]


def _for_croniter(text: str) -> str:
    """Same meaning, croniter-safe spelling (ORC-1): names -> numbers, then "a-a[/n]" -> "a"."""
    if text.startswith("@"):
        return text
    fields = text.split()
    for position, names in ((3, _NAMES[0]), (4, _NAMES[1])):
        fields[position] = re.sub(
            r"[A-Za-z]{3}", lambda m, names=names: names[m.group(0).upper()], fields[position]
        )
    return " ".join(re.sub(r"(?<![\w-])(\d+)-\1(?:/\d+)?(?![\w-])", r"\1", f) for f in fields)


def _starred_but_restricting(field: str) -> bool:
    return "*" in field and field != "*"


def _dow_step_reaches_7(dow: str) -> bool:
    """True if a stepped day-of-week item (other than */n) includes the value 7 (D3)."""
    for item in dow.split(","):
        base, slash, step = item.partition("/")
        if not slash or base == "*":
            continue
        low_text, dash, high_text = base.partition("-")
        low = int(_NAMES[1].get(low_text.upper(), low_text))
        high = int(_NAMES[1].get(high_text.upper(), high_text)) if dash else 7
        if high == 7 and (7 - low) % int(step) == 0:
            return True
    return False


def _known_divergence(text: str) -> bool:
    if text.startswith("@"):
        return False
    dom, dow = text.split()[2], text.split()[4]
    if _dow_step_reaches_7(dow):
        return True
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
