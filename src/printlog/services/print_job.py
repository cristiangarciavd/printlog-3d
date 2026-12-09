"""Print job service (spec §3.1 `print_jobs`, §3.2, §4.2, §1.1 *Images*).

Public API:

- `create_job(db, data, image_intent="keep", image_data=None) -> PrintJob`;
  on create, `keep` and `remove` both mean "no image"
- `update_job(db, job_id, data, image_intent="keep", image_data=None, *,
  refresh_snapshots=False) -> PrintJob`; with `refresh_snapshots=True` all six
  snapshots are recaptured from the job's current printer and filament rows
  (inactive ones too) and the current `DEFAULT_KWH_COST`, and the costs are
  recalculated (decision D15); a job whose values do not change is not written
- `recalculate_jobs(db, status=None) -> int`: the same refresh for every job of
  the status filter (`None` = all, no list limit) in one transaction, one
  commit; any error rolls back every job. Returns how many jobs changed
- `delete_job(db, job_id) -> None`
- `get_job(db, job_id) -> PrintJob`
- `list_jobs(db, status=None, limit=200) -> list[PrintJob]`
- `count_jobs(db, status=None) -> int`
- `validate_job_state(merged) -> str | None`

Create and update run the same checks, first failure wins: (1) printer
exists, (2) printer active, (3) filament exists, (4) filament active,
(5) `printed_at` not in the future, (6) `validate_job_state()`. On update the
active checks run only for an id that differs from the stored one. The ORM
row is changed only after every check has passed and the image (if any) has
been processed, inside the commit step of `storage.save_with_image()`; a
failed commit is rolled back, so the session keeps no half-applied edit.
Snapshots and costs come only from `pricing.compute_job_costs()`, called by
the private `_costs()` step. Nothing recalculates saved jobs automatically:
catalog and `DEFAULT_KWH_COST` changes reach a job only through an edit that
changes its printer or filament, or through the manual refresh above. Log
records name only job ids, status filters and counts, never job text.
"""

import logging
from collections.abc import Mapping
from dataclasses import asdict
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from printlog.config import get_settings
from printlog.models import Filament, PrintJob, Printer
from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.services import clock, storage
from printlog.services.errors import DomainError, ErrorCode, NotFoundError
from printlog.services.filament import get_filament
from printlog.services.pricing import JobState, compute_job_costs
from printlog.services.printer import get_printer
from printlog.services.storage import ImageIntent

logger = logging.getLogger(__name__)

JobStatus = Literal["OK", "FAILED"]
LIST_LIMIT = 200

# The job columns a schema can set (the merged state is built from these).
_INPUT_FIELDS = tuple(PrintJobUpdate.model_fields)


def validate_job_state(merged: Mapping[str, Any]) -> str | None:
    """Check the cross-field rules on the merged final state (§1.1).

    Returns the `failure_reason` to store: the trimmed reason for `FAILED`,
    `None` for `OK`. Raises `failure_reason_required` for a `FAILED` job
    without a reason.
    """
    if merged["status"] == "OK":
        return None
    reason = merged.get("failure_reason")
    if reason is None or not reason.strip():
        raise DomainError(ErrorCode.FAILURE_REASON_REQUIRED, "failure_reason")
    return reason.strip()


def get_job(db: Session, job_id: int) -> PrintJob:
    """The job with `job_id`; `NotFoundError("print_job", "job_id")` if it does not exist."""
    job = db.get(PrintJob, job_id)
    if job is None:
        raise NotFoundError("print_job", "job_id")
    return job


def create_job(
    db: Session,
    data: PrintJobCreate,
    image_intent: ImageIntent = "keep",
    image_data: bytes | None = None,
) -> PrintJob:
    """Store a new job with its snapshots, costs and optional image."""
    now = clock.now()
    merged = data.model_dump()
    if merged["printed_at"] is None:
        merged["printed_at"] = _to_minute(now)
    printer = _check_printer(db, merged["printer_id"], None)
    filament = _check_filament(db, merged["filament_id"], None)
    values = _final_values(merged, now, None, printer, filament)

    created: list[PrintJob] = []

    def commit(image_path: str | None) -> None:
        job = PrintJob(**values, image_path=image_path, created_at=now, updated_at=now)
        db.add(job)
        _commit(db)
        created.append(job)

    intent: ImageIntent = "replace" if image_intent == "replace" else "keep"
    storage.save_with_image(intent, image_data, None, commit)
    logger.info("Created print job %d", created[0].id)
    return created[0]


def update_job(
    db: Session,
    job_id: int,
    data: PrintJobUpdate,
    image_intent: ImageIntent = "keep",
    image_data: bytes | None = None,
    *,
    refresh_snapshots: bool = False,
) -> PrintJob:
    """Apply the fields sent and the image intent; a no-op writes nothing.

    Snapshots are kept while the printer and filament stay the same, and all
    six are recaptured when either changes (§4.2), or always with
    `refresh_snapshots=True` (decision D15). The flag changes only the
    `existing_job` passed to the cost step, not the checks.
    """
    job = get_job(db, job_id)
    now = clock.now()
    merged = {field: getattr(job, field) for field in _INPUT_FIELDS}
    merged.update(data.model_dump(exclude_unset=True))
    printer = _check_printer(db, merged["printer_id"], job.printer_id)
    filament = _check_filament(db, merged["filament_id"], job.filament_id)
    existing_job = None if refresh_snapshots else job
    values = _final_values(merged, now, existing_job, printer, filament)

    image_unchanged = image_intent == "keep" or (
        image_intent == "remove" and job.image_path is None
    )
    fields_unchanged = all(getattr(job, name) == value for name, value in values.items())
    if image_unchanged and fields_unchanged and image_data is None:
        return job

    def commit(image_path: str | None) -> None:
        for name, value in values.items():
            setattr(job, name, value)
        job.image_path = image_path
        job.updated_at = now
        _commit(db)

    storage.save_with_image(image_intent, image_data, job.image_path, commit)
    logger.info("Updated print job %d", job_id)
    return job


def recalculate_jobs(db: Session, status: JobStatus | None = None) -> int:
    """Recapture snapshots and costs of every job with `status` (`None`: all).

    Every matching job, not only the `LIST_LIMIT` most recent. Each job gets
    the values `update_job(..., refresh_snapshots=True)` would give it; only
    the jobs whose values change are written, with `updated_at = clock.now()`.
    One transaction: any exception rolls back and no job changes. Returns the
    number of jobs changed.
    """
    now = clock.now()
    kwh_cost = get_settings().default_kwh_cost
    printers: dict[int, Printer] = {}
    filaments: dict[int, Filament] = {}
    query = select(PrintJob).order_by(PrintJob.id)
    if status is not None:
        query = query.where(PrintJob.status == status)
    changed = 0
    try:
        for job in db.scalars(query).all():
            if job.printer_id not in printers:
                printers[job.printer_id] = get_printer(db, job.printer_id)
            if job.filament_id not in filaments:
                filaments[job.filament_id] = get_filament(db, job.filament_id)
            merged = {field: getattr(job, field) for field in _INPUT_FIELDS}
            values = _costs(
                merged, None, printers[job.printer_id], filaments[job.filament_id], kwh_cost
            )
            if all(getattr(job, name) == value for name, value in values.items()):
                continue
            for name, value in values.items():
                setattr(job, name, value)
            job.updated_at = now
            changed += 1
        if changed:
            db.commit()
    except BaseException:
        db.rollback()
        raise
    logger.info("Recalculated %d print jobs (status filter: %s)", changed, status or "all")
    return changed


def delete_job(db: Session, job_id: int) -> None:
    """Delete the row (committed first), then its image file, if any.

    A file that cannot be deleted logs one WARNING (in `storage`) and the
    delete still succeeds.
    """
    job = get_job(db, job_id)
    image_path = job.image_path
    db.delete(job)
    _commit(db)
    logger.info("Deleted print job %d", job_id)
    if image_path is not None:
        storage.delete_image(image_path)


def list_jobs(
    db: Session, status: JobStatus | None = None, limit: int = LIST_LIMIT
) -> list[PrintJob]:
    """Jobs by `printed_at DESC, id DESC`, at most `limit`; `status=None` means both."""
    query = select(PrintJob).order_by(PrintJob.printed_at.desc(), PrintJob.id.desc())
    if status is not None:
        query = query.where(PrintJob.status == status)
    return list(db.scalars(query.limit(limit)))


def count_jobs(db: Session, status: JobStatus | None = None) -> int:
    """How many jobs there are (with `status`, if given)."""
    query = select(func.count()).select_from(PrintJob)
    if status is not None:
        query = query.where(PrintJob.status == status)
    return db.scalar(query) or 0


def _to_minute(value: datetime) -> datetime:
    return value.replace(second=0, microsecond=0)


def _check_printer(db: Session, printer_id: int, stored_id: int | None) -> Printer:
    """Checks (1) and (2): it exists, and is active unless it is the stored one."""
    printer = get_printer(db, printer_id)
    if printer_id != stored_id and not printer.is_active:
        raise DomainError(ErrorCode.INACTIVE_PRINTER, "printer_id")
    return printer


def _check_filament(db: Session, filament_id: int, stored_id: int | None) -> Filament:
    """Checks (3) and (4): it exists, and is active unless it is the stored one."""
    filament = get_filament(db, filament_id)
    if filament_id != stored_id and not filament.is_active:
        raise DomainError(ErrorCode.INACTIVE_FILAMENT, "filament_id")
    return filament


def _final_values(
    merged: dict[str, Any],
    now: datetime,
    existing_job: PrintJob | None,
    printer: Printer,
    filament: Filament,
) -> dict[str, Any]:
    """Checks (5) and (6), then the column values to store (input fields and costs)."""
    if merged["printed_at"] > now:
        raise DomainError(ErrorCode.PRINTED_AT_IN_FUTURE, "printed_at")
    values = {**merged, "failure_reason": validate_job_state(merged)}
    kwh_cost = get_settings().default_kwh_cost
    values.update(_costs(values, existing_job, printer, filament, kwh_cost))
    return values


def _costs(
    merged: Mapping[str, Any],
    existing_job: PrintJob | None,
    printer: Printer,
    filament: Filament,
    kwh_cost: int,
) -> dict[str, Any]:
    """The `JobCosts` fields by column name (`existing_job=None` recaptures every snapshot)."""
    state = JobState(
        grams_used=merged["grams_used"],
        print_time_minutes=merged["print_time_minutes"],
        status=merged["status"],
        printer_id=merged["printer_id"],
        filament_id=merged["filament_id"],
    )
    return asdict(compute_job_costs(state, existing_job, printer, filament, kwh_cost))


def _commit(db: Session) -> None:
    """Commit; on failure roll back so the session keeps no pending change."""
    try:
        db.commit()
    except BaseException:
        db.rollback()
        raise
