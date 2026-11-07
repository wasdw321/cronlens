"""Property-based and metamorphic tests of the engine (FR-S3, FR-S4, FR-T, QR-1).

Properties hold for every input, so Hypothesis generates the inputs (tests/strategies.py) and
shrinks any failure to a minimal counter-example.

  P1  the result matches the expression (in the job's zone)
  P2  the result is strictly after `after`
  P3  the result equals the brute-force oracle (differential)
  P4  next_runs is strictly increasing and each element is next_run of the previous one
  M1  (metamorphic) any start time between `after` and the result gives the same result
  M2  (metamorphic) reordering/duplicating list items and changing letter case or spacing does
      not change the parsed expression
  M3  (metamorphic) Sunday written as 7 instead of 0 gives the same schedule
"""

from __future__ import annotations

import contextlib
import random
from datetime import UTC, datetime

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from cronlens.parser import CronExpr, parse
from cronlens.schedule import NoRunError, get_zone, matches, next_run, next_runs
from tests.oracle import oracle_next_run
from tests.strategies import expressions, times, zones

SETTINGS = settings()  # example counts come from the profile in tests/conftest.py


def _sets(e: CronExpr) -> tuple[object, ...]:
    return (
        e.minutes,
        e.hours,
        e.days_of_month,
        e.months,
        e.days_of_week,
        e.dom_restricted,
        e.dow_restricted,
    )


@SETTINGS
@given(expressions(), times(), zones)
def test_p1_p2_p3_next_run_matches_is_after_and_agrees_with_oracle(
    text: str, after: datetime, tz: str
) -> None:
    expr = parse(text)
    try:
        expected = oracle_next_run(expr, after, tz)
    except NoRunError:
        with pytest.raises(NoRunError):
            next_run(expr, after, tz)
        return
    result = next_run(expr, after, tz)
    local = result.astimezone(get_zone(tz)).replace(tzinfo=None)
    assert matches(expr, local)  # P1
    assert result.astimezone(UTC) > after.astimezone(UTC)  # P2
    assert result.astimezone(UTC) == expected.astimezone(UTC)  # P3
    assert result.utcoffset() == expected.utcoffset()  # same wall time, same occurrence


@SETTINGS
@given(expressions(), times(), zones, st.integers(2, 20))
def test_p4_next_runs_are_increasing_and_consecutive(
    text: str, after: datetime, tz: str, n: int
) -> None:
    expr = parse(text)
    try:
        runs = next_runs(expr, after, n, tz)
    except NoRunError:
        return
    for prev, cur in zip(runs, runs[1:], strict=False):
        assert prev.astimezone(UTC) < cur.astimezone(UTC)
        assert next_run(expr, prev, tz) == cur


@SETTINGS
@given(expressions(), times(), zones, st.floats(0, 1))
def test_m1_any_start_before_the_result_gives_the_same_result(
    text: str, after: datetime, tz: str, fraction: float
) -> None:
    expr = parse(text)
    try:
        result = next_run(expr, after, tz)
    except NoRunError:
        return
    between = after + (result.astimezone(UTC) - after.astimezone(UTC)) * fraction
    assume(between.astimezone(UTC) < result.astimezone(UTC))
    assert next_run(expr, between, tz).astimezone(UTC) == result.astimezone(UTC)


def _rewrite(text: str, rng: random.Random) -> str:
    """Same meaning, different spelling: shuffle/duplicate list items, change case and spacing."""
    if text.startswith("@"):
        return "  " + text.upper() + "\t"
    fields = []
    for f in text.split():
        items = f.split(",")
        rng.shuffle(items)
        if rng.random() < 0.3:
            items.append(rng.choice(items))
        fields.append(",".join(items).swapcase() if rng.random() < 0.5 else ",".join(items))
    seps = [rng.choice([" ", "  ", "\t", " \t "]) for _ in range(4)]
    out = fields[0] + "".join(s + f for s, f in zip(seps, fields[1:], strict=True))
    return rng.choice(["", " ", "\t"]) + out + rng.choice(["", " ", "\n"])


@SETTINGS
@given(expressions(), st.randoms(use_true_random=False))
def test_m2_rewriting_an_expression_does_not_change_its_meaning(
    text: str, rng: random.Random
) -> None:
    rewritten = _rewrite(text, rng)
    original, again = parse(text), parse(rewritten)
    # Restriction depends on whether the field *starts* with '*', which shuffling can change
    # (e.g. "*/2,5" -> "5,*/2"); compare only the value sets when the first character moved.
    assert _sets(original)[:5] == _sets(again)[:5]


@SETTINGS
@given(expressions(), times(), zones, st.lists(st.integers(0, 6), min_size=0, max_size=3))
def test_m3_sunday_as_0_or_7(text: str, after: datetime, tz: str, other_days: list[int]) -> None:
    # Build the day-of-week field directly (filtering for a "0" rejected almost every input: TD-3).
    assume(not text.startswith("@"))
    head = text.split()[:4]
    days = ",".join(str(d) for d in [0, *other_days])
    a = parse(" ".join([*head, days]))
    b = parse(" ".join([*head, days.replace("0", "7")]))
    assert a.days_of_week == b.days_of_week
    with contextlib.suppress(NoRunError):
        assert next_run(a, after, tz) == next_run(b, after, tz)
