"""`services/printer.py` read for the walking skeleton (M1.1c)."""

from printlog.models import Printer
from printlog.services import clock
from printlog.services import printer as printer_service


def test_empty_database_returns_empty_list(db):
    assert printer_service.list_printers(db) == []


def test_returns_every_printer(db):
    for name in ("Ender 3", "Prusa MK4"):
        db.add(Printer(name=name, power_watts=150, wear_cost_per_hour=100, created_at=clock.now()))
    db.commit()
    assert [p.name for p in printer_service.list_printers(db)] == ["Ender 3", "Prusa MK4"]
