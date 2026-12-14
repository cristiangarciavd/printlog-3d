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

`widths` is reserved for the resizable columns of #76; this module keeps it
untouched when it writes `hidden`. Reading or writing them is not mutating
(spec §5 *Mutating handlers*): no database access.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from nicegui import app as nicegui_app

from printlog.ui import messages

STORAGE_KEY = "job_list_prefs"
HIDDEN = "hidden"
WIDTHS = "widths"

# Text columns share the free width (`fr`) but never shrink below their
# longest word (`min-content`); the other columns are as wide as their widest
# value or header (`auto`), so the table fits at 1280 px (D11, #68). A hidden
# column drops its track, so the `fr` columns take the free width; `Pieza`
# (3fr) gets the largest share, then `Filamento` (2fr), so it is always the
# widest text column (owner request).
_TEXT_TRACK = "minmax(min-content, {fr}fr)"


@dataclass(frozen=True)
class Column:
    key: str
    header: str
    track: str
    numeric: bool = False
    hideable: bool = True


COLUMNS: tuple[Column, ...] = (
    Column("image", messages.HEADER_IMAGE, "48px", hideable=False),
    Column("date", messages.HEADER_DATE, "auto"),
    Column("part", messages.HEADER_PART, _TEXT_TRACK.format(fr=3), hideable=False),
    Column("printer", messages.HEADER_PRINTER, _TEXT_TRACK.format(fr=1.5)),
    Column("filament", messages.HEADER_FILAMENT, _TEXT_TRACK.format(fr=2)),
    Column("grams", messages.HEADER_GRAMS, "auto", numeric=True),
    Column("duration", messages.HEADER_DURATION, "auto", numeric=True),
    Column("status", messages.HEADER_STATUS, _TEXT_TRACK.format(fr=1.5)),
    Column("cost", messages.HEADER_COST, "auto", numeric=True),
    Column("x2", messages.HEADER_2X, "auto", numeric=True),
    Column("x3", messages.HEADER_3X, "auto", numeric=True),
    Column("x4", messages.HEADER_4X, "auto", numeric=True),
    Column("actions", messages.HEADER_ACTIONS, "auto", hideable=False),
)
HIDEABLE: tuple[Column, ...] = tuple(c for c in COLUMNS if c.hideable)
_HIDEABLE_KEYS = frozenset(c.key for c in HIDEABLE)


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


def grid_template(columns: Iterable[Column]) -> str:
    """The `grid-template-columns` value: one track per shown column."""
    return " ".join(c.track for c in columns)


def updated_entry(entry: object, hidden: Iterable[str]) -> dict[str, object]:
    """A copy of `entry` with `hidden` set (list order, valid keys only).

    A valid `widths` mapping (#76) is kept; every other key is dropped.
    """
    hidden = frozenset(hidden)
    new: dict[str, object] = {HIDDEN: [c.key for c in HIDEABLE if c.key in hidden]}
    if isinstance(entry, Mapping) and isinstance(entry.get(WIDTHS), Mapping):
        new[WIDTHS] = dict(entry[WIDTHS])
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


def save_hidden(user_id: int, hidden: Iterable[str]) -> None:
    """Store the user's hidden columns, keeping the other users' entries."""
    prefs = {k: v for k, v in _all_prefs().items() if isinstance(k, str)}
    prefs[str(user_id)] = updated_entry(prefs.get(str(user_id)), hidden)
    nicegui_app.storage.general[STORAGE_KEY] = prefs


def reset_prefs(user_id: int) -> None:
    """**Restablecer columnas**: drop the user's entry (every column shown, default widths)."""
    prefs = {k: v for k, v in _all_prefs().items() if isinstance(k, str) and k != str(user_id)}
    nicegui_app.storage.general[STORAGE_KEY] = prefs
