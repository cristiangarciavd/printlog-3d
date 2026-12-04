"""AC-DB-06: `UTCDateTime`."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import Column, Integer, MetaData, Table, insert, select, text
from sqlalchemy.exc import StatementError

from printlog.models.types import UTCDateTime
from printlog.services import clock

metadata = MetaData()
events = Table(
    "events",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("printed_at", UTCDateTime),
)


@pytest.fixture
def conn(engine):
    metadata.create_all(engine)
    with engine.begin() as connection:
        yield connection


def test_naive_bind_raises_value_error(conn):
    with pytest.raises(StatementError) as exc:
        conn.execute(insert(events).values(id=1, printed_at=datetime(2026, 12, 2, 10, 0)))
    assert isinstance(exc.value.orig, ValueError)


def test_aware_value_round_trips_as_utc(conn):
    local = datetime(2026, 12, 2, 10, 0, tzinfo=timezone(timedelta(hours=-3)))
    conn.execute(insert(events).values(id=1, printed_at=local))
    value = conn.execute(select(events.c.printed_at)).scalar_one()
    assert value == datetime(2026, 12, 2, 13, 0, tzinfo=UTC)
    assert value.tzinfo is UTC
    assert isinstance(value > clock.now(), bool)  # aware vs aware: no TypeError


def test_naive_value_read_from_sqlite_is_utc(conn):
    conn.execute(text("INSERT INTO events (id, printed_at) VALUES (1, '2026-12-02 13:00:00')"))
    value = conn.execute(select(events.c.printed_at)).scalar_one()
    assert value == datetime(2026, 12, 2, 13, 0, tzinfo=UTC)
    assert value.tzinfo is UTC


def test_none_passes_through(conn):
    conn.execute(insert(events).values(id=1, printed_at=None))
    assert conn.execute(select(events.c.printed_at)).scalar_one() is None
