"""Cost variables service (spec §3.1 `cost_variables`, decision D30).

Public API:

- `ensure_variables() -> None`: seeds the one row if it is missing, in its
  **own** short session (bootstrap step 6b, §1.1 *App lifecycle*)
- `get_variables(db) -> CostVariables`: reads the row in the caller's
  session; never inserts, raises `MissingVariablesError` if it is missing
- `update_variables(db, data) -> bool`: writes only when a value differs

Editing the variables never touches a job (§4.2): a job takes the current
values only when its production group is (re)captured. Log records carry no
values.
"""

import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from printlog.config import get_settings
from printlog.database import db_session
from printlog.models import CostVariablesRow
from printlog.schemas.cost_variables import CostVariablesUpdate
from printlog.services import clock
from printlog.services.pricing import CostVariables

__all__ = [
    "CostVariables",
    "MissingVariablesError",
    "SEED_ERROR_MARGIN_PERCENT",
    "SEED_LABOUR_RATE_PER_HOUR",
    "ensure_variables",
    "get_variables",
    "update_variables",
]

logger = logging.getLogger(__name__)

VARIABLES_ID = 1
SEED_ERROR_MARGIN_PERCENT = 15
SEED_LABOUR_RATE_PER_HOUR = 5000


class MissingVariablesError(RuntimeError):
    """The `cost_variables` row is missing; a restart seeds it again (§3.1)."""


def ensure_variables() -> None:
    """Insert the row from `DEFAULT_KWH_COST`, `15` and `5000` if it is missing.

    Runs in its own `db_session()`, never the caller's, so a primary key clash
    (another process seeding at the same moment) rolls back only this
    session; the row then exists and the call returns without raising. Logs
    one `INFO` line `Seeded cost variables` when it inserts.
    """
    with db_session() as db:
        if db.get(CostVariablesRow, VARIABLES_ID) is not None:
            return
        db.add(
            CostVariablesRow(
                id=VARIABLES_ID,
                kwh_cost=get_settings().default_kwh_cost,
                error_margin_percent=SEED_ERROR_MARGIN_PERCENT,
                labour_rate_per_hour=SEED_LABOUR_RATE_PER_HOUR,
                updated_at=clock.now(),
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return
    logger.info("Seeded cost variables")


def _row(db: Session) -> CostVariablesRow:
    # Always one SELECT: a row another session changed is read fresh.
    row = db.get(CostVariablesRow, VARIABLES_ID, populate_existing=True)
    if row is None:
        raise MissingVariablesError("the cost_variables row is missing")
    return row


def get_variables(db: Session) -> CostVariables:
    """The variables row as a `CostVariables`; `MissingVariablesError` if there is none."""
    row = _row(db)
    return CostVariables(
        kwh_cost=row.kwh_cost,
        error_margin_percent=row.error_margin_percent,
        labour_rate_per_hour=row.labour_rate_per_hour,
    )


def update_variables(db: Session, data: CostVariablesUpdate) -> bool:
    """Apply the fields sent; write and set `updated_at` only when a value differs.

    Returns whether it wrote. Never touches a job (§4.2).
    """
    row = _row(db)
    changes = {
        name: value
        for name, value in data.model_dump(exclude_unset=True).items()
        if getattr(row, name) != value
    }
    if not changes:
        return False
    for name, value in changes.items():
        setattr(row, name, value)
    row.updated_at = clock.now()
    try:
        db.commit()
    except BaseException:
        db.rollback()
        raise
    logger.info("Updated cost variables")
    return True
