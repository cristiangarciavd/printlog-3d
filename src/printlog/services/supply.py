"""Supply catalog service (spec §3.1 `supplies`, §3.2, §5 *Catalog ordering*; D27).

Services take schema objects and commit their own changes. There is no delete:
supplies are deactivated instead (§3.2).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from printlog.models import Supply
from printlog.schemas.supply import SupplyCreate, SupplyUpdate
from printlog.services import clock
from printlog.services.errors import NotFoundError
from printlog.services.sorting import sort_key


def create_supply(db: Session, data: SupplyCreate) -> Supply:
    """Store a new active supply."""
    supply = Supply(**data.model_dump(), is_active=True, created_at=clock.now())
    db.add(supply)
    db.commit()
    return supply


def get_supply(db: Session, supply_id: int) -> Supply:
    """The supply with `supply_id`; `NotFoundError` if it does not exist."""
    supply = db.get(Supply, supply_id)
    if supply is None:
        raise NotFoundError("supply", "supply_id")
    return supply


def update_supply(db: Session, supply_id: int, data: SupplyUpdate) -> Supply:
    """Apply only the fields sent; `is_active` is left as is."""
    supply = get_supply(db, supply_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(supply, field, value)
    db.commit()
    return supply


def deactivate_supply(db: Session, supply_id: int) -> Supply:
    """Mark the supply inactive; a no-op if it already is (AC-CAT-32)."""
    return _set_active(db, supply_id, False)


def reactivate_supply(db: Session, supply_id: int) -> Supply:
    """Mark the supply active; a no-op if it already is (AC-CAT-32)."""
    return _set_active(db, supply_id, True)


def _set_active(db: Session, supply_id: int, active: bool) -> Supply:
    supply = get_supply(db, supply_id)
    if supply.is_active != active:
        supply.is_active = active
        db.commit()
    return supply


def list_supplies(db: Session, *, active_only: bool = False) -> list[Supply]:
    """Active supplies first, then inactive; each group by name and id (§5)."""
    query = select(Supply)
    if active_only:
        query = query.where(Supply.is_active.is_(True))
    return sorted(
        db.scalars(query), key=lambda s: (not s.is_active, sort_key(s.name), s.id)
    )
