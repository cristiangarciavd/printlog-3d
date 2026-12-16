"""Database errors never put bound values in logs (#84, spec §1.1 *No customer data*)."""

import logging

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, insert, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.pool import StaticPool

from printlog import database
from tests.helpers import assert_no_markers

MARKER = "marker-customer-text-84"
HIDDEN = "[SQL parameters hidden due to hide_parameters=True]"

logger = logging.getLogger(__name__)


@pytest.fixture
def engine():
    built = database.build_engine("sqlite://", poolclass=StaticPool)
    yield built
    built.dispose()


def _log_and_check(caplog, error: Exception) -> None:
    # Control: the marker was really bound, so only hiding keeps it out of the text.
    assert MARKER in repr(error.params)
    assert MARKER not in str(error)
    assert HIDDEN in str(error)
    caplog.set_level(logging.DEBUG)
    try:
        raise error
    except Exception:
        logger.exception("Saving failed")
    assert caplog.records[-1].exc_info is not None
    assert_no_markers(caplog, [MARKER])


def test_build_engine_hides_parameters(engine):
    assert engine.hide_parameters is True


def test_build_engine_ignores_a_caller_override():
    built = database.build_engine("sqlite://", hide_parameters=False)
    assert built.hide_parameters is True
    built.dispose()


def test_operational_error_logs_no_bound_value(engine, caplog):
    with engine.connect() as conn:
        with pytest.raises(OperationalError) as caught:
            conn.execute(text("INSERT INTO missing_table (name) VALUES (:name)"), {"name": MARKER})
    _log_and_check(caplog, caught.value)


@pytest.mark.parametrize("values", [{"id": 2, "name": MARKER}, {"id": 2, "name": None, "notes": MARKER}])
def test_integrity_error_logs_no_bound_value(engine, caplog, values):
    # Duplicate unique value, then a NOT NULL violation; the marker is a bound value.
    metadata = MetaData()
    parts = Table(
        "parts",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("name", String, unique=True, nullable=False),
        Column("notes", String),
    )
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(insert(parts).values(id=1, name=MARKER))
    with engine.connect() as conn:
        with pytest.raises(IntegrityError) as caught:
            conn.execute(insert(parts).values(**values))
    _log_and_check(caplog, caught.value)
