"""`services/printer.py` (spec §3.1 `printers`, §3.2, §5; AC-CAT-12, 16, 17)."""

from datetime import UTC, datetime

import pytest

from printlog.models import Printer
from printlog.schemas.printer import PrinterCreate, PrinterUpdate
from printlog.services import clock
from printlog.services import printer as printer_service
from printlog.services.errors import NotFoundError

FIXED_NOW = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


def make(db, name="Bambu Lab A1", power_watts=150, spare_parts_cost=500000, useful_life_hours=5000) -> Printer:
    data = PrinterCreate(
        name=name,
        power_watts=power_watts,
        spare_parts_cost=spare_parts_cost,
        useful_life_hours=useful_life_hours,
    )
    return printer_service.create_printer(db, data)


def snapshot(printer: Printer) -> tuple:
    return (
        printer.name,
        printer.power_watts,
        printer.spare_parts_cost,
        printer.useful_life_hours,
        printer.is_active,
    )


def test_empty_database_returns_empty_list(db):
    assert printer_service.list_printers(db) == []


def test_create_stores_active_printer(db, monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: FIXED_NOW)
    printer = make(db, name="  Ender 3  ", spare_parts_cost=499999.1, useful_life_hours=3000)
    db.expire_all()
    stored = db.get(Printer, printer.id)
    assert snapshot(stored) == ("Ender 3", 150, 500000, 3000, True)
    assert stored.created_at == FIXED_NOW


def test_partial_update_changes_only_fields_sent(db):
    printer = make(db)
    printer_service.update_printer(db, printer.id, PrinterUpdate(power_watts=200))
    db.expire_all()
    assert snapshot(db.get(Printer, printer.id)) == ("Bambu Lab A1", 200, 500000, 5000, True)


def test_empty_update_changes_nothing(db):
    printer = make(db)
    before = snapshot(printer)
    printer_service.update_printer(db, printer.id, PrinterUpdate())
    db.expire_all()
    assert snapshot(db.get(Printer, printer.id)) == before


def test_editing_inactive_printer_keeps_it_inactive(db):  # AC-CAT-17
    printer = make(db)
    printer_service.deactivate_printer(db, printer.id)
    printer_service.update_printer(db, printer.id, PrinterUpdate(spare_parts_cost=600000))
    printer_service.update_printer(db, printer.id, PrinterUpdate(name="Otra"))
    db.expire_all()
    assert snapshot(db.get(Printer, printer.id)) == ("Otra", 150, 600000, 5000, False)


def test_deactivate_and_reactivate(db):
    printer = make(db)
    printer_service.deactivate_printer(db, printer.id)
    db.expire_all()
    assert db.get(Printer, printer.id).is_active is False
    printer_service.reactivate_printer(db, printer.id)
    db.expire_all()
    assert db.get(Printer, printer.id).is_active is True


def test_activation_changes_are_idempotent(db):
    printer = make(db)
    printer_service.reactivate_printer(db, printer.id)
    db.expire_all()
    assert snapshot(db.get(Printer, printer.id)) == ("Bambu Lab A1", 150, 500000, 5000, True)
    printer_service.deactivate_printer(db, printer.id)
    printer_service.deactivate_printer(db, printer.id)
    db.expire_all()
    assert snapshot(db.get(Printer, printer.id)) == ("Bambu Lab A1", 150, 500000, 5000, False)


@pytest.mark.parametrize(
    "call",
    [
        lambda db: printer_service.update_printer(db, 999, PrinterUpdate(name="x")),
        lambda db: printer_service.deactivate_printer(db, 999),
        lambda db: printer_service.reactivate_printer(db, 999),
    ],
)
def test_missing_id_raises_not_found(db, call):
    with pytest.raises(NotFoundError) as exc:
        call(db)
    assert (exc.value.resource, exc.value.loc) == ("printer", "printer_id")


def test_no_delete_function():
    assert not [name for name in dir(printer_service) if "delete" in name.lower()]


def test_catalog_order(db):
    zeta = make(db, name="zeta")
    inactive = make(db, name="aaa")
    printer_service.deactivate_printer(db, inactive.id)
    bambu = make(db, name="Bambu")
    abaco = make(db, name="ábaco")
    bambu_accent = make(db, name="bambú")
    expected = [abaco.id, bambu.id, bambu_accent.id, zeta.id, inactive.id]
    assert [p.id for p in printer_service.list_printers(db)] == expected
    assert [p.id for p in printer_service.list_printers(db, active_only=True)] == expected[:-1]


def test_same_name_ordered_by_id(db):
    first = make(db, name="bambú")
    second = make(db, name="Bambu")
    assert [p.id for p in printer_service.list_printers(db)] == [first.id, second.id]
