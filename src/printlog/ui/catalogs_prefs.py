"""`/catalogs` per-user preferences: the last tab and each table's filters (D31).

Stored in NiceGUI's `app.storage.general` (like `job_list_prefs`,
`ui/column_prefs.py`), the pages are not stored:

    general["catalog_list_prefs"] = {"<user_id>": {
        "tab": "variables" | "filaments" | "supplies",
        "printers": {"text": str, "status": "all" | "active" | "inactive"},
        "filaments": {"text": str, "status": ..., "material_key": str | None},
        "supplies": {"text": str, "status": ...},
    }}

Stored data is untrusted: each value is checked on load and an invalid one
falls back to its default alone (the filaments `material_key` is checked
against the current options by the page). Every write re-reads the user's
entry and replaces only its own key, so two browser tabs of one user keep
each other's keys. Reading or writing is not mutating (no database access).
"""

from collections.abc import Mapping
from typing import Any

from nicegui import app as nicegui_app

from printlog.services.catalog_list import ALL, STATUSES, TEXT_MAX_LENGTH

STORAGE_KEY = "catalog_list_prefs"
TAB = "tab"
TABS = ("variables", "filaments", "supplies")
TABLES = ("printers", "filaments", "supplies")
TEXT, STATUS, MATERIAL_KEY = "text", "status", "material_key"


def default_filters(table: str) -> dict[str, Any]:
    filters: dict[str, Any] = {TEXT: "", STATUS: ALL}
    if table == "filaments":
        filters[MATERIAL_KEY] = None
    return filters


def clean_tab(value: object) -> str | None:
    """`value` if it is a known tab key, else `None`."""
    return value if isinstance(value, str) and value in TABS else None


def clean_filters(table: str, value: object) -> dict[str, Any]:
    """A table's stored filters, each invalid value replaced by its default."""
    filters = default_filters(table)
    if not isinstance(value, Mapping):
        return filters
    text = value.get(TEXT)
    if isinstance(text, str) and len(text) <= TEXT_MAX_LENGTH:
        filters[TEXT] = text
    status = value.get(STATUS)
    if isinstance(status, str) and status in STATUSES:
        filters[STATUS] = status
    if table == "filaments":
        material_key = value.get(MATERIAL_KEY)
        if isinstance(material_key, str):
            filters[MATERIAL_KEY] = material_key
    return filters


def _all_prefs() -> Mapping[str, object]:
    stored = nicegui_app.storage.general.get(STORAGE_KEY)
    return stored if isinstance(stored, Mapping) else {}


def _entry(user_id: int) -> Mapping[str, object]:
    entry = _all_prefs().get(str(user_id))
    return entry if isinstance(entry, Mapping) else {}


def load_tab(user_id: int) -> str | None:
    """The user's stored tab, or `None` (missing or invalid)."""
    try:
        return clean_tab(_entry(user_id).get(TAB))
    except Exception:  # noqa: BLE001 - storage content is untrusted
        return None


def load_filters(user_id: int, table: str) -> dict[str, Any]:
    """The user's stored filters of `table` (defaults when missing or broken)."""
    try:
        return clean_filters(table, _entry(user_id).get(table))
    except Exception:  # noqa: BLE001 - storage content is untrusted
        return default_filters(table)


def _save(user_id: int, key: str, value: object) -> None:
    prefs = {k: v for k, v in _all_prefs().items() if isinstance(k, str)}
    entry = {k: v for k, v in _entry(user_id).items() if isinstance(k, str)}
    entry[key] = value
    prefs[str(user_id)] = entry
    nicegui_app.storage.general[STORAGE_KEY] = prefs


def save_tab(user_id: int, tab: str) -> None:
    """Store the user's last tab (an unknown key is ignored)."""
    if clean_tab(tab) is not None:
        _save(user_id, TAB, tab)


def save_filters(user_id: int, table: str, filters: Mapping[str, Any]) -> None:
    """Store the filters of one table, keeping the user's other keys."""
    _save(user_id, table, clean_filters(table, filters))
