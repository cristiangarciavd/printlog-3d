"""Catalog table filters and paging (spec §5 `/catalogs` *Paging and filters*, D31).

The catalog services return the whole sorted list (*Catalog ordering*); these
pure helpers filter it and cut one page in Python (catalogs are small), so the
order inside the filtered list is the service order. Items are plain rows
(mappings) as the `/catalogs` tables keep them.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from printlog.services.sorting import sort_key

T = TypeVar("T")

ALL, ACTIVE, INACTIVE = "all", "active", "inactive"
STATUSES = (ALL, ACTIVE, INACTIVE)
TEXT_MAX_LENGTH = 100

Row = Mapping[str, Any]


@dataclass(frozen=True)
class Page(Generic[T]):
    """One page of a list: its `items`, the `total` before slicing and the clamped `page`."""

    items: list[T]
    total: int
    page: int


def page_count(total: int, page_size: int) -> int:
    """How many pages `total` items fill (at least 1)."""
    return max(1, math.ceil(total / page_size))


def paginate(items: Sequence[T], page: int, page_size: int) -> Page[T]:
    """Page `page` (1-based) of `items`; `page` is clamped to `1..page_count`."""
    page = min(max(1, page), page_count(len(items), page_size))
    start = (page - 1) * page_size
    return Page(list(items[start : start + page_size]), len(items), page)


def page_of(index: int, page_size: int) -> int:
    """The 1-based page that shows the item at 0-based `index`."""
    return index // page_size + 1


def _status_matches(row: Row, status: str) -> bool:
    if status == ACTIVE:
        return bool(row["is_active"])
    if status == INACTIVE:
        return not row["is_active"]
    return True


def _text_matches(needle: str, haystacks: Iterable[str]) -> bool:
    return not needle or any(needle in sort_key(h) for h in haystacks)


def _needle(text: str | None) -> str:
    return sort_key((text or "").strip())


def filter_by_name(rows: Iterable[Row], text: str | None, status: str) -> list[Row]:
    """Printers and supplies: `text` a substring of `name` (under `sort_key()`), AND `status`."""
    needle = _needle(text)
    return [r for r in rows if _status_matches(r, status) and _text_matches(needle, [r["name"]])]


def filament_label(row: Row) -> str:
    """`"{material} {color} {brand}"`, the text search also looks at (`pla rojo`)."""
    return f"{row['material']} {row['color']} {row['brand']}"


def filter_filaments(
    rows: Iterable[Row], text: str | None, status: str, material_key: str | None
) -> list[Row]:
    """Filaments: `text` a substring of `material`, `color`, `brand` or the label;
    `material_key` (a `sort_key()` of the material) and `status`, combined with AND."""
    needle = _needle(text)
    return [
        r
        for r in rows
        if _status_matches(r, status)
        and (material_key is None or sort_key(r["material"]) == material_key)
        and _text_matches(needle, [r["material"], r["color"], r["brand"], filament_label(r)])
    ]


def material_options(materials: Iterable[str]) -> dict[str, str]:
    """`{key: label}`: the distinct materials grouped by `sort_key()`, ordered by
    the key, each labelled with its spelling that sorts first by plain string order."""
    groups: dict[str, str] = {}
    for material in materials:
        key = sort_key(material)
        groups[key] = min(groups.get(key, material), material)
    return {key: groups[key] for key in sorted(groups)}
