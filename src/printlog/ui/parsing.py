"""es-AR input parsing and the interpreted-value helpers (spec §5 *Numeric input*).

Pure functions: no NiceGUI import. Parsing checks the **format** only; ranges
are the schemas' job. Also the job modal's grams / minutes helpers, the grams
"¿Quisiste decir…?" hint and the `printed_at` date and time parsing (§5). `,` is the decimal separator and `.` the thousands
separator; a `.` that is not a valid thousands group is never read silently.
Patterns use `[0-9]`, never `\\d`, which also matches non-ASCII digits.
"""

import re
from datetime import UTC, date, datetime, time
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from printlog.ui import messages
from printlog.ui.formatting import format_ars, format_duration, format_grams, format_int

__all__ = [
    "DATE_FIELD",
    "TIME_FIELD",
    "NumberParseError",
    "PrintedAtParseError",
    "grams_helper",
    "grams_hint",
    "minutes_helper",
    "money_helper",
    "parse_decimal",
    "parse_int",
    "parse_printed_at",
    "watts_helper",
]

_INT_PART = r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)"
_INT_PART_RE = re.compile(_INT_PART)
_INT_RE = re.compile(rf"-?{_INT_PART}")
_DECIMAL_RE = re.compile(rf"-?{_INT_PART}(?:,[0-9]+)?")
_HINT_CHARS_RE = re.compile(r"[0-9.,]+")
_GRAMS_HINT_RE = re.compile(r"[0-9]{1,3}\.[0-9]{3}")
_DATE_RE = re.compile(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})")
_TIME_RE = re.compile(r"([0-9]{1,2}):([0-9]{2})")

DATE_FIELD = "date"
TIME_FIELD = "time"


class NumberParseError(ValueError):
    """Text that is not an es-AR number; `str(error)` is the Spanish message."""

    @property
    def message(self) -> str:
        return str(self.args[0])


def _error(text: str) -> NumberParseError:
    """The dot hint or the generic text, per the §5 precedence rule."""
    body = text[1:] if text.startswith("-") else text
    if _HINT_CHARS_RE.fullmatch(body):
        int_part, _, rest = body.partition(",")
        if "." in rest or ("." in int_part and not _INT_PART_RE.fullmatch(int_part)):
            return NumberParseError(messages.DECIMAL_COMMA)
    return NumberParseError(messages.INVALID_NUMBER)


def parse_decimal(text: str) -> Decimal:
    """`"1.500,5"` -> `Decimal("1500.5")`; invalid text raises `NumberParseError`."""
    text = text.strip()
    if not _DECIMAL_RE.fullmatch(text):
        raise _error(text)
    try:
        return Decimal(text.replace(".", "").replace(",", "."))
    except (InvalidOperation, ValueError):
        raise NumberParseError(messages.INVALID_NUMBER) from None


def parse_int(text: str) -> int:
    """`"20.000"` -> `20000`; any `,` or other invalid text raises `NumberParseError`."""
    text = text.strip()
    if not _INT_RE.fullmatch(text):
        raise _error(text)
    try:
        return int(text.replace(".", ""))
    except ValueError:  # e.g. more digits than Python's int-string limit
        raise NumberParseError(messages.INVALID_NUMBER) from None


def money_helper(text: str) -> str:
    """`"= $ 20.000"` for a price / wear input, rounded up like `Money`; `""` if not shown."""
    try:
        value = parse_decimal(text)
        if value < 0:
            return ""
        return "= " + format_ars(int(value.to_integral_value(rounding=ROUND_CEILING)))
    except (NumberParseError, ArithmeticError, ValueError):
        return ""


def watts_helper(text: str) -> str:
    """`"= 1.500 W"` for the watts input; `""` if not shown."""
    try:
        value = parse_int(text)
        if value < 0:
            return ""
        return "= " + format_int(value) + " W"
    except (NumberParseError, ValueError):
        return ""


def grams_helper(text: str) -> str:
    """`"= 27,2 g"` for the grams input (`Grams` rounding); `""` if not shown."""
    try:
        value = parse_decimal(text)
        if value <= 0:
            return ""
        return "= " + format_grams(value)
    except (NumberParseError, ArithmeticError, ValueError):
        return ""


def grams_hint(text: str) -> str:
    """*"¿Quisiste decir 1,234?"* for a single 3-digit `.` group (`1.234`, `0.850`); else `""`.

    The text is still read as thousands and saving is not blocked (§5 *Grams warning*).
    """
    text = text.strip()
    if not _GRAMS_HINT_RE.fullmatch(text):
        return ""
    return messages.GRAMS_HINT.format(suggestion=text.replace(".", ","))


def minutes_helper(text: str) -> str:
    """`"= 2 h 15 min"` for the minutes input; `""` for invalid, `0` or negative text."""
    try:
        value = parse_int(text)
        if value <= 0:
            return ""
        return "= " + format_duration(value)
    except (NumberParseError, ValueError):
        return ""


class PrintedAtParseError(ValueError):
    """Date and/or time text that is not valid; `errors` maps `"date"` / `"time"` to its message."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(", ".join(sorted(errors)))
        self.errors = errors


def _parse_date(text: str) -> date | None:
    match = _DATE_RE.fullmatch(text.strip())
    if match is None:
        return None
    day, month, year = (int(part) for part in match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _parse_time(text: str) -> time | None:
    match = _TIME_RE.fullmatch(text.strip())
    if match is None:
        return None
    hour, minute = (int(part) for part in match.groups())
    if hour > 23 or minute > 59:
        return None
    return time(hour, minute)


def parse_printed_at(date_text: str, time_text: str, timezone: str) -> datetime:
    """`dd/mm/aaaa` + `HH:mm` in `timezone` -> an aware datetime (`fold=0`).

    Accepted after trimming: date `d/m/aaaa` or `dd/mm/aaaa` (ASCII digits, a
    real calendar date), time `H:mm` or `HH:mm` from `00:00` to `23:59`. A DST
    gap or overlap never raises (`zoneinfo` with `fold=0`). Raises
    `PrintedAtParseError` with every invalid part; any date or time-zone
    conversion error is the date message.
    """
    day, at = _parse_date(date_text), _parse_time(time_text)
    errors: dict[str, str] = {}
    if day is None:
        errors[DATE_FIELD] = messages.INVALID_DATE
    if at is None:
        errors[TIME_FIELD] = messages.INVALID_TIME
    if day is None or at is None:
        raise PrintedAtParseError(errors)
    try:
        value = datetime.combine(day, at, tzinfo=ZoneInfo(timezone))
        value.astimezone(UTC)  # surfaces an out-of-range conversion here
    except (ArithmeticError, ValueError, LookupError):
        raise PrintedAtParseError({DATE_FIELD: messages.INVALID_DATE}) from None
    return value
