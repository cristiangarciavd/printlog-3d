"""The single source of "now" (spec §1.1 *Clock*). Tests patch `now()`."""

from datetime import UTC, datetime


def now() -> datetime:
    """The current time as an aware UTC datetime."""
    return datetime.now(UTC)
