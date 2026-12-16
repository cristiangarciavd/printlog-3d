"""Pure logic of the job modal (spec §5 *New / Edit Job Modal*).

No NiceGUI import: the modal (`ui/job_modal.py`) keeps the input texts in a
`JobForm` and calls these functions to fill the form, build the selector
options, compute the live preview and build the schema input.

The job, printers and filaments the modal uses are copied into plain frozen
dataclasses while the session is open (`LoadedJob.from_model()`,
`PrinterOption.from_model()`, `FilamentOption.from_model()`), so the preview
never touches an expired ORM attribute. `compute_job_costs()` reads them by
attribute name, like the ORM rows.

The modal edits one filament line (the job's first) until #93 adds the
line list: a job with more lines keeps its other lines, which are sent
unchanged after the first one whenever the first line changes.
"""

from collections.abc import Sequence
from dataclasses import dataclass, fields, replace
from datetime import datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, TypeAdapter, ValidationError

from printlog.models import Filament, Printer, PrintJob, PrintJobFilament
from printlog.schemas.print_job import (
    GramsUsed,
    PrintJobCreate,
    PrintJobUpdate,
    PrintTimeMinutes,
)
from printlog.schemas.types import Grams
from printlog.services.pricing import JobCosts, JobState, compute_job_costs, filament_label
from printlog.ui import messages
from printlog.ui.formatting import format_ars, format_grams, selector_labels
from printlog.ui.parsing import (
    NumberParseError,
    PrintedAtParseError,
    parse_decimal,
    parse_int,
    parse_printed_date,
)

OK, FAILED = "OK", "FAILED"
STATUS_OPTIONS = {OK: OK, FAILED: FAILED}
NO_VALUE = "—"

_GRAMS = TypeAdapter(Grams)
_GRAMS_USED = TypeAdapter(GramsUsed)
_MINUTES = TypeAdapter(PrintTimeMinutes)


# --- Plain copies of the rows the modal uses ---


@dataclass(frozen=True)
class PrinterOption:
    id: int
    name: str
    power_watts: int
    wear_cost_per_hour: int
    is_active: bool

    @classmethod
    def from_model(cls, printer: Printer) -> "PrinterOption":
        return cls(**{f.name: getattr(printer, f.name) for f in fields(cls)})

    @property
    def label(self) -> str:
        return self.name


@dataclass(frozen=True)
class FilamentOption:
    id: int
    material: str
    color: str
    brand: str
    price_per_kg: int
    is_active: bool

    @classmethod
    def from_model(cls, filament: Filament) -> "FilamentOption":
        return cls(**{f.name: getattr(filament, f.name) for f in fields(cls)})

    @property
    def label(self) -> str:
        return filament_label(self)  # type: ignore[arg-type]  # read by attribute name


@dataclass(frozen=True)
class LoadedLine:
    """One stored filament line (input fields and snapshots)."""

    filament_id: int
    grams_used: Decimal
    filament_label_snapshot: str
    filament_material_snapshot: str
    filament_color_snapshot: str
    filament_brand_snapshot: str
    filament_price_kg_snapshot: int

    @classmethod
    def from_model(cls, line: PrintJobFilament) -> "LoadedLine":
        return cls(**{f.name: getattr(line, f.name) for f in fields(cls)})


@dataclass(frozen=True)
class LoadedJob:
    """The edited job as read when the modal opened (input fields, snapshots and lines)."""

    id: int
    part_name: str
    printer_id: int
    print_time_minutes: int
    status: str
    failure_reason: str | None
    notes: str | None
    printed_at: datetime
    printer_name_snapshot: str
    printer_power_watts_snapshot: int
    printer_wear_per_hour_snapshot: int
    kwh_cost_snapshot: int
    filament_lines: tuple[LoadedLine, ...] = ()
    image_path: str | None = None

    @classmethod
    def from_model(cls, job: PrintJob) -> "LoadedJob":
        values = {f.name: getattr(job, f.name) for f in fields(cls) if f.name != "filament_lines"}
        lines = tuple(LoadedLine.from_model(line) for line in job.filament_lines)
        return cls(**values, filament_lines=lines)

    @property
    def filament_id(self) -> int:
        """The first line's filament (the one the modal edits)."""
        return self.filament_lines[0].filament_id

    @property
    def grams_used(self) -> Decimal:
        """The first line's grams (the one the modal edits)."""
        return self.filament_lines[0].grams_used

    @property
    def other_filament_ids(self) -> tuple[int, ...]:
        """The filaments of the lines after the first (kept as stored)."""
        return tuple(line.filament_id for line in self.filament_lines[1:])


Option = PrinterOption | FilamentOption


def selector_options(active: Sequence[Option], current: Option | None = None) -> list[Option]:
    """Active items in catalog order, plus `current` (the edited job's item) when it is inactive.

    Other inactive items are never offered (§3.2).
    """
    options = list(active)
    if current is not None and all(option.id != current.id for option in options):
        options.append(current)
    return options


def option_labels(options: Sequence[Option]) -> dict[int, str]:
    """Visible label per id (`selector_labels()`: `(#id)` for duplicates, `(inactivo)`)."""
    return selector_labels([(o.id, o.label, o.is_active) for o in options])


# --- The form ---


@dataclass(frozen=True)
class JobForm:
    """The modal's values: input texts, selector ids and status."""

    part_name: str = ""
    printer_id: int | None = None
    filament_id: int | None = None
    grams: str = ""
    minutes: str = ""
    date: str = ""
    status: str = OK
    failure_reason: str = ""
    notes: str = ""

    def with_values(self, **values: Any) -> "JobForm":
        return replace(self, **values)


def date_text(value: datetime, timezone: str) -> str:
    """`"05/12/2026"`: `value`'s date in `timezone`, as the date input shows it (D22: no time)."""
    return value.astimezone(ZoneInfo(timezone)).strftime("%d/%m/%Y")


def grams_text(value: Decimal) -> str:
    """`Decimal("27.2")` -> `"27,2"` (`format_grams` without the unit)."""
    return format_grams(value).removesuffix(" g")


def new_form(
    printers: Sequence[PrinterOption],
    filaments: Sequence[FilamentOption],
    now: datetime,
    timezone: str,
) -> JobForm:
    """Create defaults: a selector starts on its only active item, else empty; status `OK`; today."""
    return JobForm(
        printer_id=printers[0].id if len(printers) == 1 else None,
        filament_id=filaments[0].id if len(filaments) == 1 else None,
        date=date_text(now, timezone),
    )


def form_from_job(job: LoadedJob, timezone: str) -> JobForm:
    """Edit defaults: every field shows the stored value (`None` -> empty)."""
    return JobForm(
        part_name=job.part_name,
        printer_id=job.printer_id,
        filament_id=job.filament_id,
        grams=grams_text(job.grams_used),
        minutes=str(job.print_time_minutes),
        date=date_text(job.printed_at, timezone),
        status=job.status,
        failure_reason=job.failure_reason or "",
        notes=job.notes or "",
    )


# --- Live preview ---


def _valid(adapter: TypeAdapter, value: Any) -> Any:
    try:
        return adapter.validate_python(value)
    except ValidationError:
        return None


def _other_lines(existing_job: LoadedJob | None) -> list[tuple[int, Decimal]]:
    """`(filament_id, grams_used)` of the stored lines after the first (none on create)."""
    if existing_job is None:
        return []
    return [(line.filament_id, line.grams_used) for line in existing_job.filament_lines[1:]]


def preview_costs(
    form: JobForm,
    existing_job: LoadedJob | None,
    printers: Sequence[PrinterOption],
    filaments: Sequence[FilamentOption],
    kwh_cost: int,
    other_filaments: Sequence[FilamentOption] = (),
) -> JobCosts | None:
    """The costs `compute_job_costs()` gives for the form, or `None` while an input is missing.

    Grams and minutes must parse and be inside the schema range; grams are
    the value the schema stores, so the preview equals what is saved. The
    form is the first filament line; the other stored lines are added as they
    are, priced from `other_filaments` (their catalog rows) when recaptured.
    """
    printer = next((p for p in printers if p.id == form.printer_id), None)
    filament = next((f for f in filaments if f.id == form.filament_id), None)
    if printer is None or filament is None or form.status not in STATUS_OPTIONS:
        return None
    others = _other_lines(existing_job)
    if any(filament_id == filament.id for filament_id, _ in others):
        return None  # a repeated filament: the save reports `duplicate_filament`
    try:
        grams = _valid(_GRAMS_USED, parse_decimal(form.grams))
        minutes = _valid(_MINUTES, parse_int(form.minutes))
    except NumberParseError:
        return None
    if grams is None or minutes is None:
        return None
    state = JobState(
        filament_lines=((filament.id, grams), *others),
        print_time_minutes=minutes,
        status=form.status,  # type: ignore[arg-type]  # checked above
        printer_id=printer.id,
    )
    catalog = {f.id: f for f in (*other_filaments, filament)}
    try:
        return compute_job_costs(state, existing_job, printer, catalog, kwh_cost)  # type: ignore[arg-type]
    except ValueError:  # another line's filament row is missing: no preview
        return None


def preview_texts(costs: JobCosts | None) -> dict[str, str]:
    """Preview label -> value text: `—` everywhere without costs, and in the tiers of a `FAILED` job."""
    tiers = (messages.HEADER_2X, messages.HEADER_3X, messages.HEADER_4X)
    if costs is None:
        return {label: NO_VALUE for label in (messages.PREVIEW_COST, *tiers)}
    prices = (costs.price_2x, costs.price_3x, costs.price_4x)
    texts = {messages.PREVIEW_COST: format_ars(costs.production_cost)}
    texts.update(
        {label: NO_VALUE if price is None else format_ars(price) for label, price in zip(tiers, prices)}
    )
    return texts


# --- Building the schema input ---


@dataclass
class FormResult:
    """`errors` by field; else `payload`, or `None` for an edit with no change."""

    errors: dict[str, str]
    payload: BaseModel | None = None


def _parse(form: JobForm, timezone: str) -> tuple[dict[str, Any], dict[str, str]]:
    """Parsed grams, minutes and `printed_at` with the parse errors (by error key)."""
    values: dict[str, Any] = {}
    errors: dict[str, str] = {}
    try:
        values["grams_used"] = parse_decimal(form.grams)
    except NumberParseError as exc:
        errors["grams_used"] = exc.message
    try:
        values["print_time_minutes"] = parse_int(form.minutes)
    except NumberParseError as exc:
        errors["print_time_minutes"] = exc.message
    try:
        values["printed_at"] = parse_printed_date(form.date, timezone)
    except PrintedAtParseError as exc:
        errors["printed_at"] = exc.message
    return values, errors


def error_key(loc: Sequence[int | str]) -> str | None:
    """The modal input a Pydantic `loc` belongs to.

    A filament line error (`("filaments", 0, "grams_used")`) goes to that
    field of the line; an error on the whole list goes to the filament select.
    """
    if loc and loc[0] == "filaments":
        return str(loc[-1]) if len(loc) >= 3 else "filament_id"
    return next((p for p in loc if isinstance(p, str)), None)


def _validate(schema: type[BaseModel], data: dict[str, Any], errors: dict[str, str]) -> FormResult:
    """Schema errors for the fields without a parse error; any error -> no payload."""
    try:
        payload = schema.model_validate(data)
    except ValidationError as exc:
        for error in exc.errors():
            name = error_key(error["loc"])
            if name is not None and name not in errors:
                errors[name] = messages.validation_message(error)
        return FormResult(errors)
    return FormResult(errors) if errors else FormResult({}, payload)


def build_job_input(form: JobForm, timezone: str) -> FormResult:
    """Create: a `PrintJobCreate` from the form, or every error at once.

    An empty selector and empty notes are omitted (never `None`), so an empty
    selector fails with `missing`; `failure_reason` is sent only while
    `FAILED`; `printed_at` is always sent (a date parse error blocks
    the save even though an omitted `printed_at` would mean "now").
    """
    values, errors = _parse(form, timezone)
    line: dict[str, Any] = {}
    if form.filament_id is not None:
        line["filament_id"] = form.filament_id
    if "grams_used" in values:
        line["grams_used"] = values.pop("grams_used")
    data: dict[str, Any] = {
        "part_name": form.part_name,
        "status": form.status,
        **values,
        "filaments": [line],
    }
    if form.printer_id is not None:
        data["printer_id"] = form.printer_id
    if form.status == FAILED:
        data["failure_reason"] = form.failure_reason
    if form.notes.strip():
        data["notes"] = form.notes
    return _validate(PrintJobCreate, data, errors)


def _rounded_grams(value: Decimal) -> Decimal | None:
    return _valid(_GRAMS, value)


def diff_job_form(
    loaded: LoadedJob, form: JobForm, opened: JobForm, timezone: str
) -> FormResult:
    """Edit: a `PrintJobUpdate` with only the fields whose normalized value changed.

    `opened` is the form as it was when the modal opened. Texts compare
    trimmed; grams after `Grams` rounding; `filaments` (the first line from
    the form, the other stored lines unchanged) only when the first line's
    filament or rounded grams changed; `printed_at` is sent only when the
    date text differs from its opening text (an untouched date keeps the
    stored time, D22); `failure_reason` only while the form status is
    `FAILED`. No change -> `FormResult({})` (payload `None`).
    """
    values, errors = _parse(form, timezone)
    data: dict[str, Any] = {}
    if form.part_name.strip() != loaded.part_name:
        data["part_name"] = form.part_name
    for name in ("printer_id", "status"):
        if getattr(form, name) != getattr(loaded, name):
            data[name] = getattr(form, name)
    grams = values.get("grams_used")
    grams_changed = grams is not None and _rounded_grams(grams) != loaded.grams_used
    if form.filament_id != loaded.filament_id or grams_changed:
        first: dict[str, Any] = {"grams_used": loaded.grams_used if grams is None else grams}
        if form.filament_id is not None:
            first["filament_id"] = form.filament_id
        data["filaments"] = [first] + [
            {"filament_id": filament_id, "grams_used": line_grams}
            for filament_id, line_grams in _other_lines(loaded)
        ]
    minutes = values.get("print_time_minutes")
    if minutes is not None and minutes != loaded.print_time_minutes:
        data["print_time_minutes"] = minutes
    if form.date != opened.date and "printed_at" in values:
        data["printed_at"] = values["printed_at"]
    if form.status == FAILED and form.failure_reason.strip() != (loaded.failure_reason or ""):
        data["failure_reason"] = form.failure_reason
    if form.notes.strip() != (loaded.notes or ""):
        data["notes"] = form.notes
    if not errors and not data:
        return FormResult({})
    return _validate(PrintJobUpdate, data, errors)
