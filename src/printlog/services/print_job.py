"""Print job service (spec §3.1 `print_jobs`, §3.2, §4.2, §1.1 *Images*).

Public API:

- `create_job(db, data, image_intent="keep", image_data=None) -> PrintJob`;
  on create, `keep` and `remove` both mean "no image"
- `update_job(db, job_id, data, image_intent="keep", image_data=None, *,
  refresh_snapshots=False) -> PrintJob`; with `refresh_snapshots=True` the
  whole production group (printer snapshots, `kwh_cost_snapshot`,
  `error_margin_percent_snapshot` and every filament line's snapshots) is
  recaptured from the job's current printer and filament rows (inactive ones
  too) and the current kWh and margin variables (`cost_variables`, decision
  D30), every
  catalog supply line from its current `supplies` row (inactive ones too),
  and the costs are recalculated (decision D15); a job whose values do not change is
  not written
- `recalculate_jobs(db, filters=None) -> int`: the same refresh for every job
  matching the `JobFilter` (`None` = all, every page) in one transaction, one
  commit; any error rolls back every job. Returns how many jobs changed
- `delete_job(db, job_id) -> None`
- `get_job(db, job_id) -> PrintJob`
- `list_jobs(db, filters=None, sort=None, page=1, page_size=10) -> JobPage`:
  one page of the matching jobs, sorted, with the total (D31, §5 *Paging,
  filters and sort*)
- `count_jobs(db, filters=None) -> int`
- `list_job_materials(db) -> list[tuple[str, str]]`: the job list's
  `Material` options, `(key, label)`
- `validate_job_state(merged) -> str | None`

A job has 1 to 16 filament lines (decision D26) and 0 to 10 supply lines
(decision D27), both loaded with the job, and two optional labour items,
**Diseño** and **Posprocesado** (decision D30), stored in the `design_*` and
`postprocess_*` columns: they are inputs, so no refresh changes them, and
`labour_cost` is computed from them on every save and refresh. Create and
update run the same
checks, first failure wins (§3.2 *Check order*): (1) printer exists, (2)
printer active, (3) each filament line in order: exists, active, not repeated
in an earlier line, (4) each supply line in order: its catalog supply exists,
is active, is not repeated in an earlier line (an **Otro** line has no
check), (5) `printed_at` not in the future, (6) `validate_job_state()`. On
update the active checks run only for an id that is not on the stored job
(the printer: one that differs from the stored one). A line error carries the
line's 0-based `index`. The ORM row is changed only after every check has
passed and the image (if any) has been processed, inside the commit step of `storage.save_with_image()`; a failed
commit is rolled back, so the session keeps no half-applied edit. Changed
filament lines are replaced by delete, flush, then insert, so the unique
constraints on `(print_job_id, position)` and `(print_job_id, filament_id)`
never see two rows at once; supply lines are updated in place, so they keep
their ids (`_write_supply_lines()`, §3.1 *Writing the lines*). Snapshots and
costs come only from `pricing.compute_job_costs()`, called by the private
`_costs()` step. Nothing recalculates saved jobs automatically: catalog and
variable changes reach a job only through an edit that changes its
printer or its set of filaments (a supply: an edit that adds its line), or
through the manual refresh above, which also recaptures every catalog supply
line (**Otro** lines keep their typed values). Log records name only job ids,
status filters and counts, never job text (no supply or **Otro** name).
"""

import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Select, and_, exists, func, or_, select
from sqlalchemy.orm import Session

from printlog.models import (
    Filament,
    PrintJob,
    PrintJobFilament,
    PrintJobSupply,
    Printer,
    Supply,
)
from printlog.config import get_settings
from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.services import clock, storage
from printlog.services.errors import DomainError, ErrorCode, NotFoundError
from printlog.services.filament import get_filament
from printlog.services.pricing import (
    CostVariables,
    JobCosts,
    JobState,
    LabourState,
    compute_job_costs,
)
from printlog.services.printer import get_printer
from printlog.services.sorting import sort_key
from printlog.services.storage import ImageIntent
from printlog.services.supply import get_supply
from printlog.services.variables import get_variables

logger = logging.getLogger(__name__)

JobStatus = Literal["OK", "FAILED"]
JobSortKey = Literal["printed_at", "total_cost", "part_name"]
PAGE_SIZES = (10, 25, 50)


@dataclass(frozen=True)
class JobFilter:
    """The job list filters (D31), combined with AND; `JobFilter()` means no filter."""

    status: JobStatus | None = None
    part_name: str = ""
    printer_id: int | None = None
    material_key: str | None = None
    date_from: date | None = None
    date_to: date | None = None


@dataclass(frozen=True)
class JobSort:
    """The job list sort (D31); ties fall back to `printed_at DESC, id DESC`."""

    key: JobSortKey = "printed_at"
    descending: bool = True


@dataclass(frozen=True)
class JobPage:
    """One page of `list_jobs()`: its jobs, the matching total and the page used."""

    items: list[PrintJob]
    total: int
    page: int

# The job columns a schema can set (the merged state is built from these,
# `filaments`, the list of `{filament_id, grams_used}` lines, `supplies`,
# the list of `{supply_id, quantity, name, unit_cost}` lines, and the labour
# items `design` / `postprocess`, each `{mode, amount, rate, minutes}` or `None`).
_LIST_FIELDS = ("filaments", "supplies")
_LABOUR_ITEMS = ("design", "postprocess")
_LABOUR_VALUES = ("mode", "amount", "rate", "minutes")
_INPUT_FIELDS = tuple(
    name for name in PrintJobUpdate.model_fields if name not in _LIST_FIELDS + _LABOUR_ITEMS
)
# The values that make a stored line equal to a computed one.
_LINE_FIELDS = (
    "position",
    "filament_id",
    "grams_used",
    "filament_label_snapshot",
    "filament_material_snapshot",
    "filament_color_snapshot",
    "filament_brand_snapshot",
    "filament_price_kg_snapshot",
)
_SUPPLY_FIELDS = ("position", "supply_id", "quantity", "name_snapshot", "unit_cost_snapshot")
# A kept supply row moves here first, so no final position clashes mid-flush.
_POSITION_OFFSET = 100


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
    """The job with `job_id` and its filament lines; `NotFoundError("print_job", "job_id")` if missing."""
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
    """Store a new job with its filament lines, snapshots, costs and optional image."""
    now = clock.now()
    merged = data.model_dump()
    if merged["printed_at"] is None:
        merged["printed_at"] = _to_minute(now)
    printer = _check_printer(db, merged["printer_id"], None)
    filaments = _check_filaments(db, merged["filaments"], set())
    supplies = _check_supplies(db, merged["supplies"], set())
    values, costs = _final_values(
        merged, now, None, printer, filaments, supplies, get_variables(db)
    )

    created: list[PrintJob] = []

    def commit(image_path: str | None) -> None:
        job = PrintJob(**values, image_path=image_path, created_at=now, updated_at=now)
        job.filament_lines = [PrintJobFilament(**line) for line in costs.line_values()]
        job.supply_lines = [PrintJobSupply(**line) for line in costs.supply_values()]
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

    `filaments` and `supplies`, when sent, replace every line of their list
    (omitted, the stored lines are kept); `design` and `postprocess`, when
    sent, replace the item (`None`: **No**). The production group, the margin
    snapshot included, is kept while the printer and the set of filament ids
    stay the same, and recaptured when either changes (§4.2), or always with
    `refresh_snapshots=True` (decision D15). A catalog supply line keeps its snapshots while the stored
    job has a line with its `supply_id` (except on a refresh); an **Otro**
    line keeps its typed values. The flag changes only the `existing_job`
    passed to the cost step, not the checks.
    """
    job = get_job(db, job_id)
    now = clock.now()
    merged = _merged_state(job)
    merged.update(data.model_dump(exclude_unset=True))
    printer = _check_printer(db, merged["printer_id"], job.printer_id)
    stored_ids = {line.filament_id for line in job.filament_lines}
    filaments = _check_filaments(db, merged["filaments"], stored_ids)
    stored_supply_ids = {line.supply_id for line in job.supply_lines if line.supply_id is not None}
    # The rows of every catalog line, so a refresh can recapture each one.
    supplies = _check_supplies(db, merged["supplies"], stored_supply_ids)
    existing_job = None if refresh_snapshots else job
    values, costs = _final_values(
        merged, now, existing_job, printer, filaments, supplies, get_variables(db)
    )

    image_unchanged = image_intent == "keep" or (
        image_intent == "remove" and job.image_path is None
    )
    lines_unchanged = _lines_equal(job, costs)
    supplies_unchanged = _supply_lines_equal(job, costs)
    fields_unchanged = all(getattr(job, name) == value for name, value in values.items())
    if (
        image_unchanged
        and fields_unchanged
        and lines_unchanged
        and supplies_unchanged
        and image_data is None
    ):
        return job

    def commit(image_path: str | None) -> None:
        try:
            for name, value in values.items():
                setattr(job, name, value)
            if not lines_unchanged:
                _replace_lines(db, job, costs)
            if not supplies_unchanged:
                _write_supply_lines(db, job, costs)
            job.image_path = image_path
            job.updated_at = now
        except BaseException:
            db.rollback()
            raise
        _commit(db)

    storage.save_with_image(image_intent, image_data, job.image_path, commit)
    logger.info("Updated print job %d", job_id)
    return job


def recalculate_jobs(db: Session, filters: JobFilter | None = None) -> int:
    """Recapture snapshots and costs of every job matching `filters` (`None`: all).

    Every matching job on every page (D31), with the `list_jobs()` where
    clause, by `id`. Only a `JobFilter` or `None` is accepted. Each job gets
    the values `update_job(..., refresh_snapshots=True)` would give it; only
    the jobs whose values change (job columns, any filament or supply line)
    are written, with `updated_at = clock.now()`. One transaction: any exception
    rolls back and no job changes. Returns the number of jobs changed.
    """
    now = clock.now()
    variables = get_variables(db)  # once per run (§4.2)
    printers: dict[int, Printer] = {}
    filaments: dict[int, Filament] = {}
    supplies: dict[int, Supply] = {}
    if filters is None:
        filters = JobFilter()
    if not isinstance(filters, JobFilter):
        raise TypeError("recalculate_jobs takes a JobFilter or None")
    query = _filtered(db, select(PrintJob), filters).order_by(PrintJob.id)
    changed = 0
    try:
        for job in db.scalars(query).all():
            if job.printer_id not in printers:
                printers[job.printer_id] = get_printer(db, job.printer_id)
            for line in job.filament_lines:
                if line.filament_id not in filaments:
                    filaments[line.filament_id] = get_filament(db, line.filament_id)
            for supply_line in job.supply_lines:
                supply_id = supply_line.supply_id
                if supply_id is not None and supply_id not in supplies:
                    supplies[supply_id] = get_supply(db, supply_id)
            costs = _costs(
                _merged_state(job), None, printers[job.printer_id], filaments, supplies, variables
            )
            values = costs.job_values()
            lines_unchanged = _lines_equal(job, costs)
            supplies_unchanged = _supply_lines_equal(job, costs)
            if (
                lines_unchanged
                and supplies_unchanged
                and all(getattr(job, name) == value for name, value in values.items())
            ):
                continue
            for name, value in values.items():
                setattr(job, name, value)
            if not lines_unchanged:
                _replace_lines(db, job, costs)
            if not supplies_unchanged:
                _write_supply_lines(db, job, costs)
            job.updated_at = now
            changed += 1
        if changed:
            db.commit()
    except BaseException:
        db.rollback()
        raise
    # Only the status: no search text, printer, material or dates (§4.2 *Bulk*).
    logger.info(
        "Recalculated %d print jobs (status filter: %s)", changed, filters.status or "all"
    )
    return changed


def delete_job(db: Session, job_id: int) -> None:
    """Delete the row and its filament and supply lines (committed first), then its image file, if any.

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
    db: Session,
    filters: JobFilter | None = None,
    sort: JobSort | None = None,
    page: int = 1,
    page_size: int = PAGE_SIZES[0],
) -> JobPage:
    """One page of the jobs matching `filters` (with their lines), sorted by `sort`.

    One `COUNT`, then one `SELECT ... LIMIT ... OFFSET` (§5 *Service*). `page`
    below 1 is taken as 1 and a page past the last is clamped to the last
    (`1` with no match); the result carries the page used.
    """
    if page_size < 1:
        raise ValueError("page_size must be positive")
    filters = filters or JobFilter()
    total = count_jobs(db, filters)
    last = max(1, math.ceil(total / page_size))
    page = min(max(page, 1), last)
    query = _filtered(db, select(PrintJob), filters).order_by(*_order_by(sort or JobSort()))
    items = list(db.scalars(query.limit(page_size).offset((page - 1) * page_size)))
    return JobPage(items=items, total=total, page=page)


def count_jobs(db: Session, filters: JobFilter | None = None) -> int:
    """How many jobs match `filters` (`None`: all)."""
    query = _filtered(db, select(func.count()).select_from(PrintJob), filters or JobFilter())
    return db.scalar(query) or 0


def job_page_of(
    db: Session,
    job_id: int,
    filters: JobFilter | None = None,
    sort: JobSort | None = None,
    page_size: int = PAGE_SIZES[0],
) -> int | None:
    """The page of `list_jobs()` that shows job `job_id`; `None` when the filters hide it.

    Counts the matching jobs that sort before it (§5 *Which page*).
    """
    if page_size < 1:
        raise ValueError("page_size must be positive")
    filters, sort = filters or JobFilter(), sort or JobSort()
    job = db.scalar(_filtered(db, select(PrintJob), filters).where(PrintJob.id == job_id))
    if job is None:
        return None
    query = _filtered(db, select(func.count()).select_from(PrintJob), filters)
    before = db.scalar(query.where(_sorts_before(job, sort))) or 0
    return before // page_size + 1


def _sorts_before(job: PrintJob, sort: JobSort) -> ColumnElement[bool]:
    """The rows that `_order_by(sort)` puts before `job`."""
    if sort.key == "printed_at":
        if sort.descending:
            return or_(
                PrintJob.printed_at > job.printed_at,
                and_(PrintJob.printed_at == job.printed_at, PrintJob.id > job.id),
            )
        return or_(
            PrintJob.printed_at < job.printed_at,
            and_(PrintJob.printed_at == job.printed_at, PrintJob.id < job.id),
        )
    column = PrintJob.total_cost if sort.key == "total_cost" else PrintJob.part_name_key
    value = job.total_cost if sort.key == "total_cost" else job.part_name_key
    first = column > value if sort.descending else column < value
    tie = or_(
        PrintJob.printed_at > job.printed_at,
        and_(PrintJob.printed_at == job.printed_at, PrintJob.id > job.id),
    )
    return or_(first, and_(column == value, tie))


def list_job_materials(db: Session) -> list[tuple[str, str]]:
    """`(key, label)` per material of every job line, grouped by `sort_key()`.

    Ordered by the key; the label is the group's spelling that sorts first
    by plain string order (§5 *Filters*).
    """
    groups: dict[str, str] = {}
    for spelling in db.scalars(select(PrintJobFilament.filament_material_snapshot).distinct()):
        key = sort_key(spelling)
        if key not in groups or spelling < groups[key]:
            groups[key] = spelling
    return sorted(groups.items())


def _filtered[T: Select[Any]](db: Session, query: T, filters: JobFilter) -> T:
    """`query` with the D31 where clause, shared by list, count and bulk refresh."""
    return query.where(*_conditions(db, filters))


def _conditions(db: Session, filters: JobFilter) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if filters.status is not None:
        conditions.append(PrintJob.status == filters.status)
    term = sort_key(filters.part_name.strip())
    if term:
        conditions.append(PrintJob.part_name_key.contains(term, autoescape=True))
    if filters.printer_id is not None:
        conditions.append(PrintJob.printer_id == filters.printer_id)
    if filters.material_key is not None:
        spellings = [
            spelling
            for spelling in db.scalars(
                select(PrintJobFilament.filament_material_snapshot).distinct()
            )
            if sort_key(spelling) == filters.material_key
        ]
        conditions.append(
            exists().where(
                PrintJobFilament.print_job_id == PrintJob.id,
                PrintJobFilament.filament_material_snapshot.in_(spellings),
            )
        )
    if filters.date_from is not None:
        conditions.append(PrintJob.printed_at >= _local_midnight(filters.date_from))
    if filters.date_to is not None:
        conditions.append(
            PrintJob.printed_at < _local_midnight(filters.date_to + timedelta(days=1))
        )
    return conditions


def _local_midnight(day: date) -> datetime:
    """00:00 of `day` in `TIMEZONE` (`fold=0`), as UTC (§1.2)."""
    local = datetime.combine(day, time(0), tzinfo=ZoneInfo(get_settings().timezone))
    return local.astimezone(UTC)


def _order_by(sort: JobSort) -> list[ColumnElement[Any]]:
    """The `ORDER BY` of `sort`; ties by `printed_at DESC, id DESC` (§5 *Sort*)."""
    if sort.key == "printed_at":
        if sort.descending:
            return [PrintJob.printed_at.desc(), PrintJob.id.desc()]
        return [PrintJob.printed_at.asc(), PrintJob.id.asc()]
    column = PrintJob.total_cost if sort.key == "total_cost" else PrintJob.part_name_key
    first = column.desc() if sort.descending else column.asc()
    return [first, PrintJob.printed_at.desc(), PrintJob.id.desc()]


def _to_minute(value: datetime) -> datetime:
    return value.replace(second=0, microsecond=0)


def _merged_state(job: PrintJob) -> dict[str, Any]:
    """The stored job as input values: the input columns, its `filaments` and
    `supplies` lines and its labour items.

    An **Otro** supply line carries its stored name and unit cost; a catalog
    line carries neither (its snapshots come from the stored line or the row).
    """
    merged = {field: getattr(job, field) for field in _INPUT_FIELDS}
    for item in _LABOUR_ITEMS:
        values = {name: getattr(job, f"{item}_{name}") for name in _LABOUR_VALUES}
        merged[item] = None if values["mode"] is None else values
    merged["filaments"] = [
        {"filament_id": line.filament_id, "grams_used": line.grams_used}
        for line in job.filament_lines
    ]
    merged["supplies"] = [
        {
            "supply_id": line.supply_id,
            "quantity": line.quantity,
            "name": line.name_snapshot if line.supply_id is None else None,
            "unit_cost": line.unit_cost_snapshot if line.supply_id is None else None,
        }
        for line in job.supply_lines
    ]
    return merged


def _check_printer(db: Session, printer_id: int, stored_id: int | None) -> Printer:
    """Checks (1) and (2): it exists, and is active unless it is the stored one."""
    printer = get_printer(db, printer_id)
    if printer_id != stored_id and not printer.is_active:
        raise DomainError(ErrorCode.INACTIVE_PRINTER, "printer_id")
    return printer


def _check_filaments(
    db: Session, lines: Sequence[Mapping[str, Any]], stored_ids: set[int]
) -> dict[int, Filament]:
    """Check (3), line by line: exists, active unless on the stored job, not repeated.

    Returns the filament rows by id.
    """
    filaments: dict[int, Filament] = {}
    for index, line in enumerate(lines):
        filament_id = line["filament_id"]
        try:
            filament = get_filament(db, filament_id)
        except NotFoundError:
            raise NotFoundError("filament", "filament_id", index=index) from None
        if filament_id not in stored_ids and not filament.is_active:
            raise DomainError(ErrorCode.INACTIVE_FILAMENT, "filament_id", index=index)
        if filament_id in filaments:
            raise DomainError(ErrorCode.DUPLICATE_FILAMENT, "filament_id", index=index)
        filaments[filament_id] = filament
    return filaments


def _check_supplies(
    db: Session, lines: Sequence[Mapping[str, Any]], stored_ids: set[int]
) -> dict[int, Supply]:
    """Check (4), line by line: exists, active unless on the stored job, not repeated.

    Only catalog lines are checked; an **Otro** line (`supply_id` `None`) has
    no catalog row. Returns the supply rows by id.
    """
    supplies: dict[int, Supply] = {}
    for index, line in enumerate(lines):
        supply_id = line["supply_id"]
        if supply_id is None:
            continue
        try:
            supply = get_supply(db, supply_id)
        except NotFoundError:
            raise NotFoundError("supply", "supply_id", index=index) from None
        if supply_id not in stored_ids and not supply.is_active:
            raise DomainError(ErrorCode.INACTIVE_SUPPLY, "supply_id", index=index)
        if supply_id in supplies:
            raise DomainError(ErrorCode.DUPLICATE_SUPPLY, "supply_id", index=index)
        supplies[supply_id] = supply
    return supplies


def _final_values(
    merged: dict[str, Any],
    now: datetime,
    existing_job: PrintJob | None,
    printer: Printer,
    filaments: Mapping[int, Filament],
    supplies: Mapping[int, Supply],
    variables: CostVariables,
) -> tuple[dict[str, Any], JobCosts]:
    """Checks (5) and (6), then the job column values to store and the costs (with the lines)."""
    if merged["printed_at"] > now:
        raise DomainError(ErrorCode.PRINTED_AT_IN_FUTURE, "printed_at")
    values = {name: merged[name] for name in _INPUT_FIELDS}
    values.update(_labour_columns(merged))
    values["failure_reason"] = validate_job_state(merged)
    costs = _costs(merged, existing_job, printer, filaments, supplies, variables)
    values.update(costs.job_values())
    return values, costs


def _labour_columns(merged: Mapping[str, Any]) -> dict[str, Any]:
    """The eight `design_*` / `postprocess_*` column values of the merged labour items.

    `None` (**No**) sets the four columns of the item to `NULL`; the schema
    already left only the columns of the item's mode set.
    """
    columns: dict[str, Any] = {}
    for item in _LABOUR_ITEMS:
        values = merged.get(item) or {}
        for name in _LABOUR_VALUES:
            columns[f"{item}_{name}"] = values.get(name)
    return columns


def _labour_state(values: Mapping[str, Any] | None) -> LabourState | None:
    if values is None:
        return None
    return LabourState(
        mode=values["mode"],
        amount=values.get("amount"),
        rate=values.get("rate"),
        minutes=values.get("minutes"),
    )


def _costs(
    merged: Mapping[str, Any],
    existing_job: PrintJob | None,
    printer: Printer,
    filaments: Mapping[int, Filament],
    supplies: Mapping[int, Supply],
    variables: CostVariables,
) -> JobCosts:
    """`compute_job_costs()` on the merged state (`existing_job=None` recaptures every snapshot)."""
    state = JobState(
        filament_lines=tuple(
            (line["filament_id"], line["grams_used"]) for line in merged["filaments"]
        ),
        print_time_minutes=merged["print_time_minutes"],
        status=merged["status"],
        printer_id=merged["printer_id"],
        supply_lines=tuple(
            # `exclude_unset` drops the omitted `name` / `unit_cost` of a sent catalog line.
            (line["supply_id"], line["quantity"], line.get("name"), line.get("unit_cost"))
            for line in merged["supplies"]
        ),
        design=_labour_state(merged.get("design")),
        postprocess=_labour_state(merged.get("postprocess")),
    )
    return compute_job_costs(state, existing_job, printer, filaments, supplies, variables)


def _lines_equal(job: PrintJob, costs: JobCosts) -> bool:
    """The stored lines equal the computed ones (order, ids, grams and snapshots)."""
    stored = [
        tuple(getattr(line, name) for name in _LINE_FIELDS) for line in job.filament_lines
    ]
    computed = [tuple(line[name] for name in _LINE_FIELDS) for line in costs.line_values()]
    return stored == computed


def _replace_lines(db: Session, job: PrintJob, costs: JobCosts) -> None:
    """Delete the stored lines, flush, then add the computed ones (§3.1 *Writing the lines*).

    The snapshots were read into `costs` before, so nothing reads a deleted row.
    """
    job.filament_lines.clear()
    db.flush()
    job.filament_lines.extend(PrintJobFilament(**line) for line in costs.line_values())


def _supply_lines_equal(job: PrintJob, costs: JobCosts) -> bool:
    """The stored supply lines equal the computed ones (order, ids, quantities and snapshots)."""
    stored = [
        tuple(getattr(line, name) for name in _SUPPLY_FIELDS) for line in job.supply_lines
    ]
    computed = [tuple(line[name] for name in _SUPPLY_FIELDS) for line in costs.supply_values()]
    return stored == computed


def _write_supply_lines(db: Session, job: PrintJob, costs: JobCosts) -> None:
    """Update the stored supply lines in place, so they keep their ids (§3.1 *Writing the lines*).

    A computed catalog line matches the stored line with its `supply_id`; the
    k-th computed **Otro** line matches the k-th stored **Otro** line. Matched
    rows keep their id and get the new values; unmatched stored rows are
    deleted, unmatched computed lines inserted. First the unmatched rows are
    deleted and every kept row moves to `position + 100`, then a flush; then
    the final values and the new rows, and a second flush, so the unique
    `(print_job_id, position)` never sees two rows at once.
    """
    stored = list(job.supply_lines)
    by_supply = {line.supply_id: line for line in stored if line.supply_id is not None}
    stored_otro = [line for line in stored if line.supply_id is None]
    otro_count = 0
    matches: list[tuple[PrintJobSupply | None, dict[str, Any]]] = []
    for values in costs.supply_values():
        if values["supply_id"] is not None:
            row = by_supply.get(values["supply_id"])
        else:
            row = stored_otro[otro_count] if otro_count < len(stored_otro) else None
            otro_count += 1
        matches.append((row, values))
    kept = {id(row) for row, _ in matches if row is not None}

    for line in stored:
        if id(line) not in kept:
            job.supply_lines.remove(line)
        else:
            line.position += _POSITION_OFFSET
    db.flush()

    final: list[PrintJobSupply] = []
    for row, values in matches:
        if row is None:
            final.append(PrintJobSupply(**values))
            continue
        for name, value in values.items():
            setattr(row, name, value)
        final.append(row)
    job.supply_lines = final
    db.flush()


def _commit(db: Session) -> None:
    """Commit; on failure roll back so the session keeps no pending change."""
    try:
        db.commit()
    except BaseException:
        db.rollback()
        raise
