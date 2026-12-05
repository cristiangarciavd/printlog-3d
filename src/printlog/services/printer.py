"""Printer catalog service (spec §3.1 `printers`, §3.2, §5 *Catalog ordering*).

Services take schema objects and commit their own changes. There is no delete:
printers are deactivated instead (§3.2).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from printlog.models import Printer
from printlog.schemas.printer import PrinterCreate, PrinterUpdate
from printlog.services import clock
from printlog.services.errors import NotFoundError
from printlog.services.sorting import sort_key


def create_printer(db: Session, data: PrinterCreate) -> Printer:
    """Store a new active printer."""
    printer = Printer(**data.model_dump(), is_active=True, created_at=clock.now())
    db.add(printer)
    db.commit()
    return printer


def get_printer(db: Session, printer_id: int) -> Printer:
    """The printer with `printer_id`; `NotFoundError` if it does not exist."""
    printer = db.get(Printer, printer_id)
    if printer is None:
        raise NotFoundError("printer", "printer_id")
    return printer


def update_printer(db: Session, printer_id: int, data: PrinterUpdate) -> Printer:
    """Apply only the fields sent; `is_active` is left as is."""
    printer = get_printer(db, printer_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(printer, field, value)
    db.commit()
    return printer


def deactivate_printer(db: Session, printer_id: int) -> Printer:
    """Mark the printer inactive; a no-op if it already is (AC-CAT-16)."""
    return _set_active(db, printer_id, False)


def reactivate_printer(db: Session, printer_id: int) -> Printer:
    """Mark the printer active; a no-op if it already is (AC-CAT-16)."""
    return _set_active(db, printer_id, True)


def _set_active(db: Session, printer_id: int, active: bool) -> Printer:
    printer = get_printer(db, printer_id)
    if printer.is_active != active:
        printer.is_active = active
        db.commit()
    return printer


def list_printers(db: Session, *, active_only: bool = False) -> list[Printer]:
    """Active printers first, then inactive; each group by name and id (§5)."""
    query = select(Printer)
    if active_only:
        query = query.where(Printer.is_active.is_(True))
    return sorted(
        db.scalars(query), key=lambda p: (not p.is_active, sort_key(p.name), p.id)
    )
