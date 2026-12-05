"""Filament catalog service (spec §3.1 `filaments`, §3.2, §5 *Catalog ordering*).

Services take schema objects and commit their own changes. There is no delete:
filaments are deactivated instead (§3.2).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from printlog.models import Filament
from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.services import clock
from printlog.services.errors import NotFoundError
from printlog.services.sorting import sort_key


def create_filament(db: Session, data: FilamentCreate) -> Filament:
    """Store a new active filament."""
    filament = Filament(**data.model_dump(), is_active=True, created_at=clock.now())
    db.add(filament)
    db.commit()
    return filament


def get_filament(db: Session, filament_id: int) -> Filament:
    """The filament with `filament_id`; `NotFoundError` if it does not exist."""
    filament = db.get(Filament, filament_id)
    if filament is None:
        raise NotFoundError("filament", "filament_id")
    return filament


def update_filament(db: Session, filament_id: int, data: FilamentUpdate) -> Filament:
    """Apply only the fields sent; `is_active` is left as is."""
    filament = get_filament(db, filament_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(filament, field, value)
    db.commit()
    return filament


def deactivate_filament(db: Session, filament_id: int) -> Filament:
    """Mark the filament inactive; a no-op if it already is (AC-CAT-16)."""
    return _set_active(db, filament_id, False)


def reactivate_filament(db: Session, filament_id: int) -> Filament:
    """Mark the filament active; a no-op if it already is (AC-CAT-16)."""
    return _set_active(db, filament_id, True)


def _set_active(db: Session, filament_id: int, active: bool) -> Filament:
    filament = get_filament(db, filament_id)
    if filament.is_active != active:
        filament.is_active = active
        db.commit()
    return filament


def list_filaments(db: Session, *, active_only: bool = False) -> list[Filament]:
    """Active filaments first, then inactive; each group by material, color, brand, id (§5)."""
    query = select(Filament)
    if active_only:
        query = query.where(Filament.is_active.is_(True))
    return sorted(
        db.scalars(query),
        key=lambda f: (
            not f.is_active,
            sort_key(f.material),
            sort_key(f.color),
            sort_key(f.brand),
            f.id,
        ),
    )
