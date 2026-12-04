from datetime import UTC, datetime, timedelta

from printlog.services import clock


def test_now_is_aware_utc():
    value = clock.now()
    assert value.tzinfo is not None
    assert value.utcoffset() == timedelta(0)


def test_now_can_be_patched(monkeypatch):
    fixed = datetime(2026, 12, 2, 13, 0, tzinfo=UTC)
    monkeypatch.setattr(clock, "now", lambda: fixed)
    assert clock.now() == fixed
