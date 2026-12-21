"""Job list columns and the per-user column preferences (decision D24, #72).

`COLUMNS` is the job list's column set in list order: key, header, grid
track, alignment, and whether the user may hide it (thumbnail, `Pieza` and
`Acciones` are always shown). The pure helpers turn a stored entry into the
visible columns and the grid template; stored data is untrusted, so unknown
names are dropped and a broken entry falls back to the defaults, never an
error.

The preferences live in NiceGUI's `app.storage.general` (server side,
survives reload and logout / login; `app.storage.user` is cleared on logout
and `app.storage.browser` cannot be written from an event handler):

    general["job_list_prefs"] = {"<user_id>": {"hidden": ["x2", ...], "widths": {...}}}

`widths` (#76) maps a resizable column key to its width in px, set by
dragging the right edge of its header; writing `hidden` keeps it and writing
a width keeps `hidden`. Reading or writing them is not mutating (spec §5
*Mutating handlers*): no database access.

Resizable widths (#76): every resizable column's grid track is
`var(--jl-track-<key>, <track>)`, where `<track>` is the stored width as
`minmax(min-content, <w>px)` or else the #68 default. The drag in the browser
sets `--jl-track-<key>` and `--jl-w-<key>` on the grid (live, for the header
and every row together) and sends only the final `{column, width}` on
release. `--jl-w-<key>` is the header cell's `min-width` (so the track is at
least the width and a wider table scrolls in its container, D11) and the text
cells' `max-width` (so they fill the column and wrap inside it). A track is
never narrower than its `min-content`, so nothing overlaps (#68).

D31 keys (#137) in the same entry: `filters` (the `JobFilter` as JSON, dates
as `YYYY-MM-DD`), `sort` (`{"key", "descending"}`) and `page_size`. Writing
any key keeps the others; **Restablecer columnas** drops `hidden` and
`widths` only. Each D31 value is checked on load and an invalid one falls
back to its default alone (`stored_filters()`, `stored_sort()`,
`stored_page_size()`); the page number is never stored.
"""

import math
from collections.abc import Collection, Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from nicegui import app as nicegui_app

from printlog.services.print_job import PAGE_SIZES, JobFilter, JobSort
from printlog.ui import messages

STORAGE_KEY = "job_list_prefs"
HIDDEN = "hidden"
WIDTHS = "widths"
FILTERS = "filters"
SORT = "sort"
PAGE_SIZE = "page_size"
LIST_KEYS = (FILTERS, SORT, PAGE_SIZE)
"""The D31 keys of an entry: kept verbatim by the column writes (checked on load)."""
PART_NAME_MAX = 150
"""`Buscar pieza` `maxlength`; a longer stored text is dropped."""
_STATUSES = ("OK", "FAILED")
_SORT_KEYS = ("printed_at", "total_cost", "part_name")

# Text columns share the free width (`fr`) but never shrink below their
# longest word (`min-content`); the other columns are as wide as their widest
# value or header (`auto`), so the table fits at 1280 px (D11, #68). A hidden
# column drops its track, so the `fr` columns take the free width; `Pieza`
# (3fr) gets the largest share, then `Filamento` (2fr), so it is always the
# widest text column (owner request).
_TEXT_TRACK = "minmax(min-content, {fr}fr)"
_SIZED_TRACK = "minmax(min-content, {w}px)"

MAX_WIDTH = 600
"""The widest a resized column can be (px)."""
_TEXT_MIN = 80
"""`Pieza`, `Impresora`, `Filamento`: never narrower than this (px)."""
_MIN = 40
"""Other resizable columns (px); the header text stays on one line anyway
(headers do not wrap and a track is never below its `min-content`)."""
TEXT_CELL_MAX = "16rem"
"""A text cell's `max-width` while its column has no stored width (#68)."""


@dataclass(frozen=True)
class Column:
    key: str
    header: str
    track: str
    numeric: bool = False
    hideable: bool = True
    min_width: int | None = _MIN
    """Smallest width in px; `None`: fixed width, no drag handle (#76)."""

    @property
    def resizable(self) -> bool:
        return self.min_width is not None

    @property
    def track_var(self) -> str:
        """The CSS variable the drag sets to this column's track."""
        return f"--jl-track-{self.key}"

    @property
    def width_var(self) -> str:
        """The CSS variable holding this column's width (header `min-width`, text `max-width`)."""
        return f"--jl-w-{self.key}"


COLUMNS: tuple[Column, ...] = (
    Column("image", messages.HEADER_IMAGE, "48px", hideable=False, min_width=None),
    Column("date", messages.HEADER_DATE, "auto"),
    Column("part", messages.HEADER_PART, _TEXT_TRACK.format(fr=3), hideable=False, min_width=_TEXT_MIN),
    Column("printer", messages.HEADER_PRINTER, _TEXT_TRACK.format(fr=1.5), min_width=_TEXT_MIN),
    Column("filament", messages.HEADER_FILAMENT, _TEXT_TRACK.format(fr=2), min_width=_TEXT_MIN),
    Column("grams", messages.HEADER_GRAMS, "auto", numeric=True),
    Column("duration", messages.HEADER_DURATION, "auto", numeric=True),
    Column("status", messages.HEADER_STATUS, _TEXT_TRACK.format(fr=1.5)),
    Column("supplies", messages.HEADER_SUPPLIES, "auto", numeric=True),
    Column("cost", messages.HEADER_COST, "auto", numeric=True),
    Column("x2", messages.HEADER_2X, "auto", numeric=True),
    Column("x3", messages.HEADER_3X, "auto", numeric=True),
    Column("x4", messages.HEADER_4X, "auto", numeric=True),
    Column("x5", messages.HEADER_5X, "auto", numeric=True),
    Column("actions", messages.HEADER_ACTIONS, "auto", hideable=False, min_width=None),
)
HIDEABLE: tuple[Column, ...] = tuple(c for c in COLUMNS if c.hideable)
_HIDEABLE_KEYS = frozenset(c.key for c in HIDEABLE)
RESIZABLE: dict[str, Column] = {c.key: c for c in COLUMNS if c.resizable}


def hidden_columns(entry: object) -> frozenset[str]:
    """The hidden column keys of a stored per-user entry.

    Only `{"hidden": [<str>, ...], ...}` counts; unknown or non-hideable names
    are dropped; anything else (missing, wrong type) means nothing is hidden.
    """
    if not isinstance(entry, Mapping):
        return frozenset()
    hidden = entry.get(HIDDEN)
    if not isinstance(hidden, list):
        return frozenset()
    return frozenset(k for k in hidden if isinstance(k, str) and k in _HIDEABLE_KEYS)


def visible_columns(hidden: Iterable[str]) -> tuple[Column, ...]:
    """The shown columns in list order (the always-shown ones included)."""
    hidden = frozenset(hidden)
    return tuple(c for c in COLUMNS if not c.hideable or c.key not in hidden)


def clamp_width(column: Column, width: float) -> int:
    """`width` rounded and kept between the column's minimum and `MAX_WIDTH`."""
    assert column.min_width is not None
    return max(column.min_width, min(MAX_WIDTH, round(width)))


def _valid_width(value: object) -> float | None:
    """A positive finite number (not a bool), else `None`."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    return value


def stored_widths(entry: object) -> dict[str, int]:
    """The resizable column widths of a stored per-user entry, clamped.

    Only `{"widths": {<resizable key>: <positive number>, ...}, ...}` counts;
    anything else is dropped (a broken entry means the default widths).
    """
    if not isinstance(entry, Mapping):
        return {}
    widths = entry.get(WIDTHS)
    if not isinstance(widths, Mapping):
        return {}
    clean: dict[str, int] = {}
    for column in RESIZABLE.values():  # list order
        width = _valid_width(widths.get(column.key))
        if width is not None:
            clean[column.key] = clamp_width(column, width)
    return clean


def parse_resize(payload: object) -> tuple[str, int] | None:
    """The browser's `{column, width}` after a drag as `(key, clamped px)`.

    `None` (ignored, nothing stored) for anything else: not a mapping, an
    unknown or fixed-width column, a width that is not a positive number.
    """
    if not isinstance(payload, Mapping):
        return None
    key = payload.get("column")
    if not isinstance(key, str) or key not in RESIZABLE:
        return None
    width = _valid_width(payload.get("width"))
    if width is None:
        return None
    return key, clamp_width(RESIZABLE[key], width)


def grid_template(columns: Iterable[Column], widths: Mapping[str, float] | None = None) -> str:
    """The `grid-template-columns` value: one track per shown column.

    A resizable column's track is `var(--jl-track-<key>, <track>)` (the drag
    sets the variable); `<track>` is its stored width (clamped) as
    `minmax(min-content, <w>px)`, or the #68 default when it has none.
    """
    widths = widths or {}
    tracks = []
    for column in columns:
        if not column.resizable:
            tracks.append(column.track)
            continue
        width = _valid_width(widths.get(column.key))
        track = (
            column.track
            if width is None
            else _SIZED_TRACK.format(w=clamp_width(column, width))
        )
        tracks.append(f"var({column.track_var}, {track})")
    return " ".join(tracks)


def width_style(columns: Iterable[Column], widths: Mapping[str, float]) -> str:
    """The grid's `--jl-w-<key>: <w>px` declarations for the stored widths."""
    parts = []
    for column in columns:
        width = _valid_width(widths.get(column.key)) if column.resizable else None
        if width is not None:
            parts.append(f"{column.width_var}: {clamp_width(column, width)}px")
    return "; ".join(parts)


def updated_entry(entry: object, hidden: Iterable[str]) -> dict[str, object]:
    """A copy of `entry` with `hidden` set (list order, valid keys only).

    The valid stored widths (#76) and the D31 keys (as stored; checked on
    load) are kept; every other key is dropped.
    """
    hidden = frozenset(hidden)
    new: dict[str, object] = {HIDDEN: [c.key for c in HIDEABLE if c.key in hidden]}
    if isinstance(entry, Mapping) and isinstance(entry.get(WIDTHS), Mapping):
        new[WIDTHS] = stored_widths(entry)
    new.update(_list_keys(entry))
    return new


def _list_keys(entry: object) -> dict[str, object]:
    """The D31 keys of `entry`, as stored."""
    if not isinstance(entry, Mapping):
        return {}
    return {key: entry[key] for key in LIST_KEYS if key in entry}


def entry_with_list_key(entry: object, key: str, value: object) -> dict[str, object]:
    """A copy of `entry` with one D31 key set; `hidden`, `widths` and the other keys kept."""
    new: dict[str, object] = {}
    if isinstance(entry, Mapping):
        if HIDDEN in entry:
            new[HIDDEN] = [c.key for c in HIDEABLE if c.key in hidden_columns(entry)]
        if isinstance(entry.get(WIDTHS), Mapping):
            new[WIDTHS] = stored_widths(entry)
    new.update(_list_keys(entry))
    new[key] = value
    return new


def _parse_iso(value: object) -> date | None:
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def stored_filters(
    entry: object, printer_ids: Collection[int], material_keys: Collection[str]
) -> JobFilter:
    """The stored job list filters; each invalid value falls back to its default alone.

    `printer_ids` are the catalog printers and `material_keys` the current
    `Material` options: a stored id or key not among them is dropped.
    """
    stored = entry.get(FILTERS) if isinstance(entry, Mapping) else None
    if not isinstance(stored, Mapping):
        return JobFilter()
    status = stored.get("status")
    part_name = stored.get("part_name")
    printer_id = stored.get("printer_id")
    material_key = stored.get("material_key")
    return JobFilter(
        status=status if status in _STATUSES else None,
        part_name=(
            part_name if isinstance(part_name, str) and len(part_name) <= PART_NAME_MAX else ""
        ),
        printer_id=(
            printer_id
            if isinstance(printer_id, int)
            and not isinstance(printer_id, bool)
            and printer_id in printer_ids
            else None
        ),
        material_key=(
            material_key
            if isinstance(material_key, str) and material_key in material_keys
            else None
        ),
        date_from=_parse_iso(stored.get("date_from")),
        date_to=_parse_iso(stored.get("date_to")),
    )


def stored_sort(entry: object) -> JobSort:
    """The stored sort; an unknown key or a non-bool direction falls back to its default."""
    stored = entry.get(SORT) if isinstance(entry, Mapping) else None
    if not isinstance(stored, Mapping):
        return JobSort()
    key = stored.get("key")
    descending = stored.get("descending")
    default = JobSort()
    return JobSort(
        key=key if key in _SORT_KEYS else default.key,
        descending=descending if isinstance(descending, bool) else default.descending,
    )


def stored_page_size(entry: object) -> int:
    """The stored page size when it is one of `PAGE_SIZES`, else `10`."""
    size = entry.get(PAGE_SIZE) if isinstance(entry, Mapping) else None
    if isinstance(size, int) and not isinstance(size, bool) and size in PAGE_SIZES:
        return size
    return PAGE_SIZES[0]


def filters_json(filters: JobFilter) -> dict[str, Any]:
    """`filters` as stored (dates as `YYYY-MM-DD`)."""
    data = asdict(filters)
    for key in ("date_from", "date_to"):
        data[key] = None if data[key] is None else data[key].isoformat()
    return data


def sort_json(sort: JobSort) -> dict[str, Any]:
    return asdict(sort)


def entry_with_width(entry: object, key: str, width: int) -> dict[str, object]:
    """A copy of `entry` with the width of column `key` set (hidden columns kept)."""
    new = updated_entry(entry, hidden_columns(entry))
    new[WIDTHS] = {**stored_widths(entry), key: width}
    return new


def _all_prefs() -> Mapping[str, object]:
    stored = nicegui_app.storage.general.get(STORAGE_KEY)
    return stored if isinstance(stored, Mapping) else {}


def load_hidden(user_id: int) -> frozenset[str]:
    """The user's hidden columns from `app.storage.general` (defaults when absent or broken)."""
    try:
        return hidden_columns(_all_prefs().get(str(user_id)))
    except Exception:  # noqa: BLE001 - storage content is untrusted
        return frozenset()


def load_widths(user_id: int) -> dict[str, int]:
    """The user's stored column widths (empty when absent or broken)."""
    try:
        return stored_widths(_all_prefs().get(str(user_id)))
    except Exception:  # noqa: BLE001 - storage content is untrusted
        return {}


def save_width(user_id: int, key: str, width: int) -> None:
    """Store one column's width for the user, keeping the rest of the store."""
    prefs = {k: v for k, v in _all_prefs().items() if isinstance(k, str)}
    prefs[str(user_id)] = entry_with_width(prefs.get(str(user_id)), key, width)
    nicegui_app.storage.general[STORAGE_KEY] = prefs


def load_entry(user_id: int) -> object:
    """The user's raw entry (untrusted: the `stored_*` helpers check it)."""
    try:
        return _all_prefs().get(str(user_id))
    except Exception:  # noqa: BLE001 - storage content is untrusted
        return None


def save_list_key(user_id: int, key: str, value: object) -> None:
    """Store one D31 key (`filters`, `sort`, `page_size`) for the user, keeping the rest."""
    prefs = {k: v for k, v in _all_prefs().items() if isinstance(k, str)}
    prefs[str(user_id)] = entry_with_list_key(prefs.get(str(user_id)), key, value)
    nicegui_app.storage.general[STORAGE_KEY] = prefs


def save_hidden(user_id: int, hidden: Iterable[str]) -> None:
    """Store the user's hidden columns, keeping the other users' entries."""
    prefs = {k: v for k, v in _all_prefs().items() if isinstance(k, str)}
    prefs[str(user_id)] = updated_entry(prefs.get(str(user_id)), hidden)
    nicegui_app.storage.general[STORAGE_KEY] = prefs


def reset_prefs(user_id: int) -> None:
    """**Restablecer columnas**: every column shown, default widths; the D31 keys are kept."""
    prefs = {k: v for k, v in _all_prefs().items() if isinstance(k, str)}
    kept = _list_keys(prefs.pop(str(user_id), None))
    if kept:
        prefs[str(user_id)] = kept
    nicegui_app.storage.general[STORAGE_KEY] = prefs
