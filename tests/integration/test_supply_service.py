"""`services/supply.py` (spec §3.1 `supplies`, §3.2, §5; D27; AC-CAT-30, 32, 33)."""

from datetime import UTC, datetime

import pytest

from printlog.models import Supply
from printlog.schemas.supply import SupplyCreate, SupplyUpdate
from printlog.services import clock
from printlog.services import supply as supply_service
from printlog.services.errors import NotFoundError

FIXED_NOW = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


def make(db, name="Imán 10 mm", unit_cost=150) -> Supply:
    return supply_service.create_supply(db, SupplyCreate(name=name, unit_cost=unit_cost))


def snapshot(supply: Supply) -> tuple:
    return (supply.name, supply.unit_cost, supply.is_active)


def reload(db, supply: Supply) -> Supply:
    db.expire_all()
    return db.get(Supply, supply.id)


def test_create_stores_active_supply(db, monkeypatch):
    # AC-CAT-30
    monkeypatch.setattr(clock, "now", lambda: FIXED_NOW)
    supply = make(db, name=" Imán 10 mm ", unit_cost="1500.4")
    stored = reload(db, supply)
    assert snapshot(stored) == ("Imán 10 mm", 1501, True)
    assert stored.created_at == FIXED_NOW


def test_zero_cost_is_valid(db):
    assert snapshot(reload(db, make(db, unit_cost=0))) == ("Imán 10 mm", 0, True)


def test_get_supply(db):
    supply = make(db)
    assert supply_service.get_supply(db, supply.id) is supply


def test_partial_update_changes_only_fields_sent(db):
    supply = make(db)
    supply_service.update_supply(db, supply.id, SupplyUpdate(unit_cost=200))
    assert snapshot(reload(db, supply)) == ("Imán 10 mm", 200, True)


def test_empty_update_changes_nothing(db):
    supply = make(db)
    supply_service.update_supply(db, supply.id, SupplyUpdate())
    assert snapshot(reload(db, supply)) == ("Imán 10 mm", 150, True)


def test_editing_inactive_supply_keeps_it_inactive(db):
    # AC-CAT-32
    supply = make(db)
    supply_service.deactivate_supply(db, supply.id)
    supply_service.update_supply(db, supply.id, SupplyUpdate(name="Imán 12 mm"))
    assert snapshot(reload(db, supply)) == ("Imán 12 mm", 150, False)


def test_deactivate_and_reactivate(db):
    supply = make(db)
    supply_service.deactivate_supply(db, supply.id)
    assert reload(db, supply).is_active is False
    supply_service.reactivate_supply(db, supply.id)
    assert reload(db, supply).is_active is True


def test_activation_changes_are_idempotent(db):
    # AC-CAT-32: deactivating twice is a no-op with no error
    supply = make(db)
    supply_service.reactivate_supply(db, supply.id)
    assert snapshot(reload(db, supply)) == ("Imán 10 mm", 150, True)
    supply_service.deactivate_supply(db, supply.id)
    supply_service.deactivate_supply(db, supply.id)
    assert snapshot(reload(db, supply)) == ("Imán 10 mm", 150, False)


@pytest.mark.parametrize(
    "call",
    [
        lambda db: supply_service.get_supply(db, 999),
        lambda db: supply_service.update_supply(db, 999, SupplyUpdate(name="x")),
        lambda db: supply_service.deactivate_supply(db, 999),
        lambda db: supply_service.reactivate_supply(db, 999),
    ],
)
def test_missing_id_raises_not_found(db, call):
    with pytest.raises(NotFoundError) as exc:
        call(db)
    assert (exc.value.resource, exc.value.loc) == ("supply", "supply_id")


def test_no_delete_function():
    assert not [name for name in dir(supply_service) if "delete" in name.lower()]


def test_catalog_order(db):
    # AC-CAT-33 (list half): case- and accent-insensitive, ties by id
    inactive = make(db, name="Abrazadera")
    supply_service.deactivate_supply(db, inactive.id)
    iman = make(db, name="Iman")
    iman_accent = make(db, name="imán")
    caja = make(db, name="Caja")
    expected = [caja.id, iman.id, iman_accent.id, inactive.id]
    assert [s.id for s in supply_service.list_supplies(db)] == expected
    assert [s.id for s in supply_service.list_supplies(db, active_only=True)] == expected[:-1]
