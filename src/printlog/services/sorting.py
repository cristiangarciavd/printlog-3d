"""Catalog sort key (spec §5 *Catalog ordering*), shared by services and `ui/`."""

import unicodedata


def sort_key(s: str) -> str:
    """Case- and accent-insensitive key: NFKD, combining marks removed, `casefold()`."""
    decomposed = unicodedata.normalize("NFKD", s)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
