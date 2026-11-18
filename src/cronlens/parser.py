"""Parse 5-field cron expressions (Vixie-cron dialect, see ``man 5 crontab``)."""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass

MAX_DIGITS = 4  # no field value or useful step needs more digits


class CronSyntaxError(ValueError):
    """Raised for any invalid cron expression. The message names the field and the token."""


@dataclass(frozen=True)
class FieldSpec:
    name: str
    low: int
    high: int
    names: dict[str, int]


MONTH_NAMES = {
    name: i + 1
    for i, name in enumerate(
        ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    )
}
DAY_NAMES = {name: i for i, name in enumerate(["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"])}

FIELDS = (
    FieldSpec("minute", 0, 59, {}),
    FieldSpec("hour", 0, 23, {}),
    FieldSpec("day-of-month", 1, 31, {}),
    FieldSpec("month", 1, 12, MONTH_NAMES),
    FieldSpec("day-of-week", 0, 7, DAY_NAMES),
)

MACROS = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}


@dataclass(frozen=True)
class CronExpr:
    """A parsed expression: the set of allowed values for each field."""

    source: str
    minutes: frozenset[int]
    hours: frozenset[int]
    days_of_month: frozenset[int]
    months: frozenset[int]
    days_of_week: frozenset[int]  # 0 = Sunday ... 6 = Saturday (7 is folded into 0)
    dom_restricted: bool
    dow_restricted: bool


@functools.lru_cache(maxsize=4096)  # CronExpr is frozen, so sharing is safe (QR-3)
def parse(text: str) -> CronExpr:
    """Parse ``text`` into a :class:`CronExpr` or raise :class:`CronSyntaxError`."""
    # ASCII only (BUG-6): str.strip()/split() would also accept non-ASCII whitespace such as
    # U+00A0, and str.isdigit() accepts non-ASCII digits such as U+0663.
    if not text.isascii():
        raise CronSyntaxError(f"non-ASCII character in {text!r}")
    stripped = text.strip(" \t\r\n")
    if stripped.startswith("@"):
        macro = stripped.lower()
        if macro not in MACROS:
            raise CronSyntaxError(f"unknown macro {stripped!r}")
        stripped = MACROS[macro]
    parts = re.split(r"[ \t]+", stripped) if stripped else []
    if len(parts) != 5:
        raise CronSyntaxError(f"expected 5 fields, got {len(parts)} in {text!r}")
    values = [_parse_field(part, spec) for part, spec in zip(parts, FIELDS, strict=True)]
    dow = frozenset(0 if d == 7 else d for d in values[4])
    return CronExpr(
        source=text,
        minutes=values[0],
        hours=values[1],
        days_of_month=values[2],
        months=values[3],
        days_of_week=dow,
        dom_restricted=not parts[2].startswith("*"),
        dow_restricted=not parts[4].startswith("*"),
    )


def _parse_field(text: str, spec: FieldSpec) -> frozenset[int]:
    result: set[int] = set()
    for item in text.split(","):
        if item == "":
            raise CronSyntaxError(f"{spec.name}: empty list item in {text!r}")
        result.update(_parse_item(item, spec))
    return frozenset(result)


def _parse_item(item: str, spec: FieldSpec) -> range:
    base, slash, step_text = item.partition("/")
    step = 1
    if slash:
        # Digits only: names are not steps (BUG-7); length cap stops int() overflow (BUG-8).
        if not step_text.isdigit() or len(step_text) > MAX_DIGITS:
            raise CronSyntaxError(f"{spec.name}: invalid step {step_text!r}")
        step = int(step_text)
        if step == 0:
            raise CronSyntaxError(f"{spec.name}: step must be at least 1 in {item!r}")
    if base == "*":
        low, high = spec.low, spec.high
    elif "-" in base:
        low_text, _, high_text = base.partition("-")
        low = _parse_number(low_text, spec)
        high = _parse_number(high_text, spec)
        if low > high:
            raise CronSyntaxError(f"{spec.name}: range start is after its end in {item!r}")
    else:
        low = _parse_number(base, spec)
        high = spec.high if slash else low
    return range(low, high + 1, step)


def _parse_number(
    token: str, spec: FieldSpec, what: str = "value", check_range: bool = True
) -> int:
    upper = token.upper()
    if upper in spec.names:
        return spec.names[upper]
    if not token.isdigit() or len(token) > MAX_DIGITS:  # BUG-8: huge numbers
        raise CronSyntaxError(f"{spec.name}: invalid {what} {token!r}")
    value = int(token)
    if check_range and not spec.low <= value <= spec.high:
        raise CronSyntaxError(f"{spec.name}: {what} {value} is outside {spec.low}-{spec.high}")
    return value
