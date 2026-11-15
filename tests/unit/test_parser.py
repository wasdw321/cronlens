"""Unit tests for the parser (FR-P1 to FR-P5).

Design: equivalence partitioning over the syntactic classes of a field (value, range, step, list,
name, macro) and boundary value analysis on each field's numeric limits.
"""

import pytest

from cronlens.parser import CronSyntaxError, parse

ALL_MIN = frozenset(range(60))
ALL_HOUR = frozenset(range(24))


# --- FR-P1: five fields, whitespace -------------------------------------------------------------


def test_fr_p1_star_expression_matches_every_value() -> None:
    e = parse("* * * * *")
    assert e.minutes == ALL_MIN
    assert e.hours == ALL_HOUR
    assert e.days_of_month == frozenset(range(1, 32))
    assert e.months == frozenset(range(1, 13))
    assert e.days_of_week == frozenset(range(7))


@pytest.mark.parametrize("text", ["  0 0 * * *", "0\t0  *\t* *"])
def test_fr_p1_extra_whitespace_is_allowed(text: str) -> None:
    assert parse(text).minutes == {0}


@pytest.mark.parametrize("text", ["", "* * * *", "* * * * * *"])
def test_fr_p1_wrong_field_count_is_rejected(text: str) -> None:
    with pytest.raises(CronSyntaxError, match="5 fields"):
        parse(text)


# --- FR-P1: boundary values for each field ----------------------------------------------------

FIELD_BOUNDS = [
    # (position, field name, lowest valid, highest valid)
    (0, "minute", 0, 59),
    (1, "hour", 0, 23),
    (2, "day-of-month", 1, 31),
    (3, "month", 1, 12),
    (4, "day-of-week", 0, 7),
]


def _expr_with(position: int, token: str) -> str:
    fields = ["*"] * 5
    fields[position] = token
    return " ".join(fields)


@pytest.mark.parametrize(("pos", "name", "lo", "hi"), FIELD_BOUNDS)
def test_fr_p1_boundaries_inside_are_accepted(pos: int, name: str, lo: int, hi: int) -> None:
    for value in (lo, lo + 1, hi - 1, hi):
        parse(_expr_with(pos, str(value)))


@pytest.mark.parametrize(("pos", "name", "lo", "hi"), FIELD_BOUNDS)
def test_fr_p1_boundaries_outside_are_rejected(pos: int, name: str, lo: int, hi: int) -> None:
    for value in (lo - 1, hi + 1):
        if value < 0:
            continue  # "-1" is a syntax error, tested separately
        with pytest.raises(CronSyntaxError, match=name):
            parse(_expr_with(pos, str(value)))


def test_fr_p1_sunday_can_be_0_or_7() -> None:
    assert parse("* * * * 0").days_of_week == {0}
    assert parse("* * * * 7").days_of_week == {0}
    assert parse("* * * * 5-7").days_of_week == {5, 6, 0}


# --- FR-P2: values, ranges, steps, lists --------------------------------------------------------


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("5", {5}),
        ("10-12", {10, 11, 12}),
        ("*/15", {0, 15, 30, 45}),
        ("10-20/5", {10, 15, 20}),
        ("50/3", {50, 53, 56, 59}),
        ("*/60", {0}),
        ("1,2,3", {1, 2, 3}),
        ("1-3,10,*/30", {0, 1, 2, 3, 10, 30}),
    ],
)
def test_fr_p2_field_syntax(token: str, expected: set[int]) -> None:
    assert parse(f"{token} * * * *").minutes == expected


@pytest.mark.parametrize(
    "token",
    [
        "5-1",
        "*/0",
        "1,,2",
        "1-",
        "1/2/3",
        "a",
    ],
)
def test_fr_p5_malformed_field_is_rejected(token: str) -> None:
    with pytest.raises(CronSyntaxError):
        parse(f"{token} * * * *")


# --- FR-P3: names ---------------------------------------------------------------------------


def test_fr_p3_month_and_day_names() -> None:
    e = parse("0 0 * JAN,mar,Dec MON-fri")
    assert e.months == {1, 3, 12}
    assert e.days_of_week == {1, 2, 3, 4, 5}


def test_fr_p3_names_only_allowed_in_their_own_field() -> None:
    with pytest.raises(CronSyntaxError, match="minute"):
        parse("JAN * * * *")
    with pytest.raises(CronSyntaxError, match="month"):
        parse("* * * MON *")


def test_fr_p3_unknown_name_is_rejected() -> None:
    with pytest.raises(CronSyntaxError, match="FOO"):
        parse("* * * FOO *")


# --- FR-P4: macros ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("macro", "equivalent"),
    [
        ("@yearly", "0 0 1 1 *"),
        ("@weekly", "0 0 * * 0"),
        ("@daily", "0 0 * * *"),
        ("@hourly", "0 * * * *"),
        ("  @HOURLY ", "0 * * * *"),
    ],
)
def test_fr_p4_macros(macro: str, equivalent: str) -> None:
    a, b = parse(macro), parse(equivalent)
    assert (a.minutes, a.hours, a.days_of_month, a.months, a.days_of_week) == (
        b.minutes,
        b.hours,
        b.days_of_month,
        b.months,
        b.days_of_week,
    )
    assert (a.dom_restricted, a.dow_restricted) == (b.dom_restricted, b.dow_restricted)


def test_fr_p4_unknown_macro_is_rejected() -> None:
    with pytest.raises(CronSyntaxError, match="@reboot"):
        parse("@reboot")


# --- FR-S2 support: which day fields count as "restricted" ------------------------------------


@pytest.mark.parametrize(
    ("dom", "dow", "dom_r", "dow_r"),
    [
        ("*", "*", False, False),
        ("1", "*", True, False),
        ("*", "1", False, True),
        ("1", "1", True, True),
    ],
)
def test_restricted_flags(dom: str, dow: str, dom_r: bool, dow_r: bool) -> None:
    e = parse(f"0 0 {dom} * {dow}")
    assert (e.dom_restricted, e.dow_restricted) == (dom_r, dow_r)


# --- FR-P5 / MR-2: error messages are actionable -----------------------------------------------


def test_fr_p5_error_names_field_and_token() -> None:
    with pytest.raises(CronSyntaxError) as info:
        parse("0 25 * * *")
    message = str(info.value)
    assert "hour" in message and "25" in message


# --- regressions for defects found in code review (REV-1..3 / BUG-5..7) --------------------------


@pytest.mark.parametrize(
    "text",
    ["\u00b2 * * * *", "0\u00a0* * * *"],
)
def test_bug5_bug6_non_ascii_input_is_a_syntax_error(text: str) -> None:
    with pytest.raises(CronSyntaxError, match="non-ASCII"):
        parse(text)


@pytest.mark.parametrize("text", ["* * * * */MON", "* * * */JAN *"])
def test_bug7_names_are_not_allowed_as_steps(text: str) -> None:
    with pytest.raises(CronSyntaxError, match="step"):
        parse(text)


@pytest.mark.parametrize("text", ["1" * 5000 + " * * * *", "*/" + "9" * 5000 + " * * * *"])
def test_bug8_huge_numbers_are_a_syntax_error(text: str) -> None:
    # Found in review (REV-5): int() refuses over 4,300 digits with a plain ValueError.
    with pytest.raises(CronSyntaxError):
        parse(text)
