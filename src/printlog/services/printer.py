"""Printer catalog service.

M1.1c only needs one read for the walking-skeleton page; schemas, create and
update, and the catalog ordering of §5 come in M2.1.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from printlog.models import Printer


def list_printers(db: Session) -> list[Printer]:
    """Every printer, active or not, by id."""
    return list(db.scalars(select(Printer).order_by(Printer.id)))
