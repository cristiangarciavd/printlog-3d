"""es-AR numeric input parsing and the interpreted-value helpers (spec §5 *Numeric input*).

Pure functions: no NiceGUI import. Parsing checks the **format** only; ranges
are the schemas' job. `,` is the decimal separator and `.` the thousands
separator; a `.` that is not a valid thousands group is never read silently.
Patterns use `[0-9]`, never `\\d`, which also matches non-ASCII digits.
"""

import re
from decimal import ROUND_CEILING, Decimal, InvalidOperation

from printlog.ui import messages
from printlog.ui.formatting import format_ars, format_int

__all__ = [
    "NumberParseError",
    "money_helper",
    "parse_decimal",
    "parse_int",
    "watts_helper",
]

_INT_PART = r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)"
_INT_PART_RE = re.compile(_INT_PART)
_INT_RE = re.compile(rf"-?{_INT_PART}")
_DECIMAL_RE = re.compile(rf"-?{_INT_PART}(?:,[0-9]+)?")
_HINT_CHARS_RE = re.compile(r"[0-9.,]+")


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
