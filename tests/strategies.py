"""Hypothesis strategies: grammar-based generators of valid cron expressions, times and zones.

Valid expressions are generated from the grammar in FR-P1..P4 (not filtered from random text), so
every generated case exercises the engine rather than the parser's error path. Generation is biased
toward known-risky values: field boundaries, days 29-31, February and the OR day rule.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from hypothesis import strategies as st

BOUNDS = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]
MONTH_NAMES = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
DAY_NAMES = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"]

# Zones chosen for their awkward rules: DST in both hemispheres, 30- and 45-minute offsets,
# a 30-minute DST shift, and the date line.
ZONES = [
    "UTC",
    "Europe/London",
    "America/New_York",
    "Australia/Lord_Howe",
    "Asia/Kolkata",
    "Asia/Kathmandu",
    "Pacific/Chatham",
    "Pacific/Apia",
    "America/Santiago",
]


@st.composite
def item(draw: st.DrawFn, position: int) -> str:
    low, high = BOUNDS[position]
    value = st.integers(low, high)
    kind = draw(st.sampled_from(["value", "range", "star_step", "range_step", "start_step"]))
    if kind == "value":
        v = draw(st.one_of(value, st.sampled_from([low, high])))
        return _maybe_name(draw, position, v)
    if kind == "star_step":
        return f"*/{draw(st.integers(1, high - low + 1))}"
    a = draw(value)
    b = draw(st.integers(a, high))
    if kind == "range":
        return f"{_maybe_name(draw, position, a)}-{_maybe_name(draw, position, b)}"
    if kind == "range_step":
        return f"{a}-{b}/{draw(st.integers(1, high - low + 1))}"
    return f"{a}/{draw(st.integers(1, high - low + 1))}"


def _maybe_name(draw: st.DrawFn, position: int, v: int) -> str:
    if position == 3 and draw(st.booleans()):
        return MONTH_NAMES[v - 1]
    if position == 4 and v < 7 and draw(st.booleans()):
        return DAY_NAMES[v]
    return str(v)


@st.composite
def field(draw: st.DrawFn, position: int) -> str:
    if draw(st.integers(0, 3)) == 0:
        return "*"
    if position == 2 and draw(st.integers(0, 5)) == 0:
        return draw(st.sampled_from(["29", "30", "31", "28-31", "*/2"]))
    if position == 3 and draw(st.integers(0, 6)) == 0:
        return "2"
    return ",".join(draw(st.lists(item(position), min_size=1, max_size=3)))


@st.composite
def expressions(draw: st.DrawFn) -> str:
    if draw(st.integers(0, 15)) == 0:
        return draw(
            st.sampled_from(["@yearly", "@annually", "@monthly", "@weekly", "@daily", "@hourly"])
        )
    return " ".join(draw(field(i)) for i in range(5))


def times(start_year: int = 2000, end_year: int = 2099) -> st.SearchStrategy[datetime]:
    base = datetime(start_year, 1, 1, tzinfo=UTC)
    span = int((datetime(end_year, 12, 31, tzinfo=UTC) - base).total_seconds())
    # Bias some draws onto exact minute boundaries, where "strictly after" bugs show up.
    seconds = st.one_of(st.integers(0, span), st.integers(0, span // 60).map(lambda m: m * 60))
    return seconds.map(lambda s: base + timedelta(seconds=s))


zones = st.sampled_from(ZONES)
