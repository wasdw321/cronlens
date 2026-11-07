"""Fuzz tests for robustness (RR-1, RR-2).

Two generators: arbitrary Unicode text (finds crashes on input nobody would write), and
grammar-aware mutation of valid expressions (finds crashes on input that is *almost* valid, which
random text rarely reaches).
"""

from __future__ import annotations

import http.client
import json
from urllib.parse import quote

from hypothesis import given, settings
from hypothesis import strategies as st

from cronlens.parser import CronSyntaxError, parse
from tests.conftest import Api
from tests.strategies import expressions

FUZZ = settings()  # profile in tests/conftest.py

# Characters that matter to the grammar, plus look-alikes: Unicode digits, superscripts,
# full-width forms, separators, signs.
NEAR_MISS_ALPHABET = list("0123456789*/-,@ \t\nABCDEFGHIJKLMNOPQRSTUVWXYZ") + [
    "²",
    "٣",
    "१",
    "０",
    "Ⅻ",
    " ",
    " ",
    "+",
    ".",
    "#",
    "?",
    "L",
    "W",
    "\x00",
]


def _check_parse(text: str) -> None:
    try:
        expr = parse(text)
    except CronSyntaxError:
        return
    # If accepted, every value must be in range (no silent acceptance of garbage).
    assert expr.minutes <= set(range(60)) and expr.hours <= set(range(24))
    assert expr.days_of_month <= set(range(1, 32)) and expr.months <= set(range(1, 13))
    assert expr.days_of_week <= set(range(7))
    assert all(ch.isascii() for ch in text), f"accepted non-ASCII input {text!r}"


@FUZZ
@given(st.text(max_size=80))
def test_rr1_arbitrary_text_only_raises_cron_syntax_error(text: str) -> None:
    _check_parse(text)


@st.composite
def near_misses(draw: st.DrawFn) -> str:
    chars = list(draw(expressions()))
    for _ in range(draw(st.integers(1, 3))):
        op = draw(st.sampled_from(["insert", "delete", "replace"]))
        pos = draw(st.integers(0, len(chars)))
        if op == "insert":
            chars.insert(pos, draw(st.sampled_from(NEAR_MISS_ALPHABET)))
        elif chars and pos < len(chars):
            if op == "delete":
                del chars[pos]
            else:
                chars[pos] = draw(st.sampled_from(NEAR_MISS_ALPHABET))
    return "".join(chars)


@FUZZ
@given(near_misses())
def test_rr1_near_miss_expressions_only_raise_cron_syntax_error(text: str) -> None:
    _check_parse(text)


# --- RR-2: the API never answers 500 and always answers with JSON --------------------------------

paths = st.sampled_from(["/next", "/jobs", "/jobs/upcoming", "/health", "/jobs/x", "/jobs/x/runs"])
params = st.dictionaries(
    st.sampled_from(["expr", "after", "tz", "n", "hours"]),
    st.one_of(st.text(max_size=40), near_misses(), st.integers(-5, 2000).map(str)),
    max_size=4,
)


@settings()
@given(
    method=st.sampled_from(["GET", "POST", "DELETE"]),
    path=paths,
    query=params,
    body=st.one_of(
        st.none(), st.text(max_size=60), st.dictionaries(st.text(max_size=8), st.text(max_size=20))
    ),
)
def test_rr2_api_never_returns_500(
    api: Api, method: str, path: str, query: dict[str, str], body: object
) -> None:
    qs = "&".join(f"{quote(k)}={quote(v)}" for k, v in query.items())
    conn = http.client.HTTPConnection(api.host, api.port, timeout=10)
    raw = None if body is None else (body if isinstance(body, str) else json.dumps(body))
    conn.request(method, f"{path}?{qs}", body=raw.encode() if raw is not None else None)
    response = conn.getresponse()
    data = response.read()
    conn.close()
    assert response.status < 500, (response.status, data)
    if data:
        json.loads(data)
