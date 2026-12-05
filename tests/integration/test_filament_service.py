"""`services/filament.py` (spec §3.1 `filaments`, §3.2, §5; AC-CAT-13, 16, 17)."""

from datetime import UTC, datetime

import pytest

from printlog.models import Filament
from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services.errors import NotFoundError

FIXED_NOW = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


def make(db, brand="Grilon3", material="PLA", color="Negro", price_per_kg=25000) -> Filament:
    data = FilamentCreate(brand=brand, material=material, color=color, price_per_kg=price_per_kg)
    return filament_service.create_filament(db, data)


def snapshot(filament: Filament) -> tuple:
    return (
        filament.brand,
        filament.material,
        filament.color,
        filament.price_per_kg,
        filament.is_active,
    )


def reload(db, filament: Filament) -> Filament:
    db.expire_all()
    return db.get(Filament, filament.id)


def test_create_stores_active_filament(db, monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: FIXED_NOW)
    filament = make(db, brand=" Grilon3 ", price_per_kg="24999.5")
    stored = reload(db, filament)
    assert snapshot(stored) == ("Grilon3", "PLA", "Negro", 25000, True)
    assert stored.created_at == FIXED_NOW


def test_partial_update_changes_only_fields_sent(db):
    filament = make(db)
    filament_service.update_filament(db, filament.id, FilamentUpdate(color="Rojo"))
    assert snapshot(reload(db, filament)) == ("Grilon3", "PLA", "Rojo", 25000, True)


def test_empty_update_changes_nothing(db):
    filament = make(db)
    filament_service.update_filament(db, filament.id, FilamentUpdate())
    assert snapshot(reload(db, filament)) == ("Grilon3", "PLA", "Negro", 25000, True)


def test_editing_inactive_filament_keeps_it_inactive(db):
    filament = make(db)
    filament_service.deactivate_filament(db, filament.id)
    filament_service.update_filament(db, filament.id, FilamentUpdate(price_per_kg=30000))
    assert snapshot(reload(db, filament)) == ("Grilon3", "PLA", "Negro", 30000, False)


def test_deactivate_and_reactivate(db):
    filament = make(db)
    filament_service.deactivate_filament(db, filament.id)
    assert reload(db, filament).is_active is False
    filament_service.reactivate_filament(db, filament.id)
    assert reload(db, filament).is_active is True


def test_activation_changes_are_idempotent(db):
    filament = make(db)
    filament_service.reactivate_filament(db, filament.id)
    assert snapshot(reload(db, filament)) == ("Grilon3", "PLA", "Negro", 25000, True)
    filament_service.deactivate_filament(db, filament.id)
    filament_service.deactivate_filament(db, filament.id)
    assert snapshot(reload(db, filament)) == ("Grilon3", "PLA", "Negro", 25000, False)


@pytest.mark.parametrize(
    "call",
    [
        lambda db: filament_service.update_filament(db, 999, FilamentUpdate(color="x")),
        lambda db: filament_service.deactivate_filament(db, 999),
        lambda db: filament_service.reactivate_filament(db, 999),
    ],
)
def test_missing_id_raises_not_found(db, call):
    with pytest.raises(NotFoundError) as exc:
        call(db)
    assert (exc.value.resource, exc.value.loc) == ("filament", "filament_id")


def test_no_delete_function():
    assert not [name for name in dir(filament_service) if "delete" in name.lower()]


def test_catalog_order(db):
    inactive = make(db, material="ABS", color="Azul", brand="A")
    filament_service.deactivate_filament(db, inactive.id)
    petg = make(db, material="petg")
    pla_negro = make(db, material="PLA", color="Negro", brand="Grilon3")
    abs_ = make(db, material="ABS")
    pla_ambar_b = make(db, material="PLA", color="ámbar", brand="Printalot")
    pla_ambar_a = make(db, material="pla", color="Ámbar", brand="grilon3")
    pla_ambar_a2 = make(db, material="PLA", color="ambar", brand="Grilon3")
    expected = [
        abs_.id,
        petg.id,
        pla_ambar_a.id,
        pla_ambar_a2.id,
        pla_ambar_b.id,
        pla_negro.id,
        inactive.id,
    ]
    assert [f.id for f in filament_service.list_filaments(db)] == expected
    assert [f.id for f in filament_service.list_filaments(db, active_only=True)] == expected[:-1]
