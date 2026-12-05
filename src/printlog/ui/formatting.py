"""es-AR display formats and the selector label builder (spec §5).

Pure functions: no NiceGUI import and no OS locale, so services' tests can
import them without a UI. Money is `services.pricing.format_ars`, re-exported
here; `ui/` has no second currency formatter.
"""

import re
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from decimal import ROUND_CEILING, Decimal, localcontext
from zoneinfo import ZoneInfo

from printlog.config import get_settings
from printlog.services.pricing import format_ars
from printlog.services.sorting import sort_key
from printlog.ui import messages

__all__ = [
    "FAILURE_REASON_PREVIEW_LENGTH",
    "failure_reason_preview",
    "format_ars",
    "format_datetime",
    "format_duration",
    "format_grams",
    "format_int",
    "selector_labels",
]

FAILURE_REASON_PREVIEW_LENGTH = 60
_ELLIPSIS = "\u2026"
_WHITESPACE = re.compile(r"\s+")


def _thousands(digits: int) -> str:
    """A non-negative `int` with `.` as the thousands separator."""
    return f"{digits:,}".replace(",", ".")


def format_int(n: int) -> str:
    """Whole number with `.` thousands, no decimals: `1500` -> `"1.500"`."""
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError(f"format_int expects int, got {type(n).__name__}")
    sign = "-" if n < 0 else ""
    return sign + _thousands(abs(n))


def format_grams(value: Decimal | int) -> str:
    """One decimal, `,` decimal, `.` thousands, `" g"`: `Decimal("1500")` -> `"1.500,0 g"`.

    More than one decimal rounds up (`ROUND_CEILING`), like the `Grams`
    schema type, so the input helper shows the value that would be saved.
    """
    if isinstance(value, bool) or not isinstance(value, Decimal | int):
        raise TypeError(f"format_grams expects Decimal or int, got {type(value).__name__}")
    value = Decimal(value)
    if not value.is_finite():
        raise ValueError("format_grams expects a finite value")
    with localcontext() as ctx:
        ctx.prec = max(ctx.prec, value.adjusted() + 3)
        tenths = int(value.quantize(Decimal("0.1"), rounding=ROUND_CEILING) * 10)
    sign = "-" if tenths < 0 else ""
    whole, tenth = divmod(abs(tenths), 10)
    return f"{sign}{_thousands(whole)},{tenth} g"


def format_duration(minutes: int) -> str:
    """`"45 min"`, `"2 h"`, `"2 h 15 min"`; never days (`20160` -> `"336 h"`)."""
    if isinstance(minutes, bool) or not isinstance(minutes, int):
        raise TypeError(f"format_duration expects int, got {type(minutes).__name__}")
    if minutes < 0:
        raise ValueError("format_duration expects a non-negative number of minutes")
    hours, rest = divmod(minutes, 60)
    if hours == 0:
        return f"{rest} min"
    if rest == 0:
        return f"{hours} h"
    return f"{hours} h {rest} min"


def format_datetime(value: datetime) -> str:
    """`dd/mm/aaaa HH:mm` (24 h) in `TIMEZONE`; a naive datetime raises `ValueError`."""
    if not isinstance(value, datetime):
        raise TypeError(f"format_datetime expects datetime, got {type(value).__name__}")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("format_datetime expects a timezone-aware datetime")
    local = value.astimezone(ZoneInfo(get_settings().timezone))
    return local.strftime("%d/%m/%Y %H:%M")


def failure_reason_preview(reason: str) -> str:
    """D12 list line: whitespace runs collapsed, then cut to 60 chars plus `…`."""
    collapsed = _WHITESPACE.sub(" ", reason).strip()
    if len(collapsed) <= FAILURE_REASON_PREVIEW_LENGTH:
        return collapsed
    return collapsed[:FAILURE_REASON_PREVIEW_LENGTH] + _ELLIPSIS


def selector_labels(options: Sequence[tuple[int, str, bool]]) -> dict[int, str]:
    """Visible selector label per id, for `(id, base_label, is_active)` in display order.

    `base_label` is `printer.name` or `pricing.filament_label(filament)`. A
    label gets `" (#{id})"` when two or more options in this call share the
    same `sort_key()`; an inactive option then gets `" (inactivo)"`. The base
    label's original text is kept. The returned dict keeps the input order.
    """
    counts = Counter(sort_key(base) for _, base, _ in options)
    labels: dict[int, str] = {}
    for option_id, base, is_active in options:
        label = base
        if counts[sort_key(base)] > 1:
            label += f" (#{option_id})"
        if not is_active:
            label += f" ({messages.INACTIVE})"
        labels[option_id] = label
    return labels
