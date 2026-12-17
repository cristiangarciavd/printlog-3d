"""Pure logic of the job modal (spec §5 *New / Edit Job Modal*).

No NiceGUI import: the modal (`ui/job_modal.py`) keeps the input texts in a
`JobForm` and calls these functions to fill the form, build the selector
options, compute the live preview and build the schema input.

The job, printers and filaments the modal uses are copied into plain frozen
dataclasses while the session is open (`LoadedJob.from_model()`,
`PrinterOption.from_model()`, `FilamentOption.from_model()`), so the preview
never touches an expired ORM attribute. `compute_job_costs()` reads them by
attribute name, like the ORM rows.

The filament lines (D26) are a tuple of `LineForm` (filament id and grams
text) in the form; errors on a line use the key `line_key(i, field)`
(`"filaments.1.grams_used"`) and errors on the whole list the key
`FILAMENTS` (spec §1.1 *Line-indexed errors*).

The supply lines (D27) are a tuple of `SupplyLineForm` (the select's value,
an id or `OTRO`, and the quantity, name and unit cost texts); their errors
use `supply_key(i, field)` (`"supplies.0.quantity"`) and `SUPPLIES`.

The labour items (D30) are a `LabourForm` each (`JobForm.design`,
`JobForm.postprocess`): the mode and only the texts of that mode; their
errors use `labour_key(item, field)` (`"design.amount"`).
"""

from collections.abc import Callable, Mapping, Sequence, Set
from dataclasses import dataclass, fields, replace
from datetime import datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, TypeAdapter, ValidationError

from printlog.models import Filament, Printer, PrintJob, PrintJobFilament, PrintJobSupply
from printlog.models import Supply
from printlog.schemas.print_job import (
    GramsUsed,
    LabourAmount,
    LabourMinutes,
    LabourRate,
    PrintJobCreate,
    PrintJobUpdate,
    PrintTimeMinutes,
    SupplyQuantity,
)
from printlog.schemas.supply import Name as SupplyName
from printlog.schemas.supply import UnitCost
from printlog.schemas.types import Grams
from printlog.services.pricing import (
    CostVariables,
    JobCosts,
    JobState,
    LabourState,
    SupplyInput,
    compute_job_costs,
    filament_label,
    labour_cost,
)
from printlog.ui import messages
from printlog.ui.formatting import format_ars, format_grams, format_int, selector_labels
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
_SUPPLY_QUANTITY = TypeAdapter(SupplyQuantity)
_SUPPLY_NAME = TypeAdapter(SupplyName)
_UNIT_COST = TypeAdapter(UnitCost)
_LABOUR_AMOUNT = TypeAdapter(LabourAmount)
_LABOUR_RATE = TypeAdapter(LabourRate)
_LABOUR_MINUTES = TypeAdapter(LabourMinutes)


# --- Plain copies of the rows the modal uses ---


@dataclass(frozen=True)
class PrinterOption:
    id: int
    name: str
    power_watts: int
    spare_parts_cost: int
    useful_life_hours: int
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
class SupplyOption:
    id: int
    name: str
    unit_cost: int
    is_active: bool

    @classmethod
    def from_model(cls, supply: Supply) -> "SupplyOption":
        return cls(**{f.name: getattr(supply, f.name) for f in fields(cls)})

    @property
    def label(self) -> str:
        return self.name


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
class LoadedSupplyLine:
    """One stored supply line (input fields and snapshots; `supply_id` `None`: **Otro**)."""

    supply_id: int | None
    quantity: int
    name_snapshot: str
    unit_cost_snapshot: int

    @classmethod
    def from_model(cls, line: PrintJobSupply) -> "LoadedSupplyLine":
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
    printer_spare_parts_cost_snapshot: int
    printer_useful_life_hours_snapshot: int
    kwh_cost_snapshot: int
    error_margin_percent_snapshot: int
    filament_lines: tuple[LoadedLine, ...] = ()
    image_path: str | None = None
    supply_lines: tuple[LoadedSupplyLine, ...] = ()
    # The labour items (D30), read by `labour()`.
    design_mode: str | None = None
    design_amount: int | None = None
    design_rate: int | None = None
    design_minutes: int | None = None
    postprocess_mode: str | None = None
    postprocess_amount: int | None = None
    postprocess_rate: int | None = None
    postprocess_minutes: int | None = None

    @classmethod
    def from_model(cls, job: PrintJob) -> "LoadedJob":
        line_fields = ("filament_lines", "supply_lines")
        values = {f.name: getattr(job, f.name) for f in fields(cls) if f.name not in line_fields}
        lines = tuple(LoadedLine.from_model(line) for line in job.filament_lines)
        supplies = tuple(LoadedSupplyLine.from_model(line) for line in job.supply_lines)
        return cls(**values, filament_lines=lines, supply_lines=supplies)

    def labour(self, item: str) -> LabourState | None:
        """The stored labour item `design` or `postprocess` (`None`: **No**)."""
        mode = getattr(self, f"{item}_mode")
        if mode is None:
            return None
        return LabourState(
            mode=mode,
            amount=getattr(self, f"{item}_amount"),
            rate=getattr(self, f"{item}_rate"),
            minutes=getattr(self, f"{item}_minutes"),
        )

    @property
    def supply_inputs(self) -> tuple[SupplyInput, ...]:
        """The stored supply lines as `JobState.supply_lines` (Otro: name and unit cost)."""
        return tuple(
            (line.supply_id, line.quantity, None, None)
            if line.supply_id is not None
            else (None, line.quantity, line.name_snapshot, line.unit_cost_snapshot)
            for line in self.supply_lines
        )

    @property
    def supply_ids(self) -> tuple[int, ...]:
        """The catalog supplies of the stored supply lines, in `position` order."""
        return tuple(line.supply_id for line in self.supply_lines if line.supply_id is not None)

    def supply_snapshot(self, supply_id: int) -> int | None:
        """The stored unit-cost snapshot of the catalog line with `supply_id`, if any (§4.2)."""
        return next(
            (line.unit_cost_snapshot for line in self.supply_lines if line.supply_id == supply_id),
            None,
        )

    @property
    def filament_ids(self) -> tuple[int, ...]:
        """The lines' filaments in `position` order."""
        return tuple(line.filament_id for line in self.filament_lines)


Option = PrinterOption | FilamentOption | SupplyOption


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

FILAMENTS = "filaments"
"""Error key of an error on the whole filament list (`too_short`, `too_long`)."""


SUPPLIES = "supplies"
"""Error key of an error on the whole supply list (`too_long`)."""

OTRO = "otro"
"""The supply select's value for an **Otro** line (sent as `supply_id` `None`)."""


NO = "no"
"""A labour item's toggle value for **No** (sent as `null`; `fixed` / `hourly` are the modes)."""

FIXED, HOURLY = "fixed", "hourly"
LABOUR_ITEMS = ("design", "postprocess")
"""The `PrintJobCreate` / `PrintJobUpdate` keys of the two labour items (D30)."""


def labour_key(item: str, field: str) -> str:
    """Error key of `field` on labour item `item`: `"design.amount"`."""
    return f"{item}.{field}"


def line_key(index: int, field: str) -> str:
    """Error key of `field` on filament line `index` (0-based): `"filaments.1.grams_used"`."""
    return f"{FILAMENTS}.{index}.{field}"


def supply_key(index: int, field: str) -> str:
    """Error key of `field` on supply line `index` (0-based): `"supplies.0.quantity"`."""
    return f"{SUPPLIES}.{index}.{field}"


@dataclass(frozen=True)
class LineForm:
    """One filament line's values: the select's id and the grams text."""

    filament_id: int | None = None
    grams: str = ""


@dataclass(frozen=True)
class SupplyLineForm:
    """One supply line's values: the select's value (a supply id, `OTRO` or `None`) and its texts.

    The modal fills `name` and `unit_cost` only while the line is `OTRO`, so
    the text an input keeps after switching to a catalog supply is neither
    compared (spec §5 *Unsaved changes*) nor sent.
    """

    supply_id: int | str | None = None
    quantity: str = ""
    name: str = ""
    unit_cost: str = ""

    @property
    def is_otro(self) -> bool:
        return self.supply_id == OTRO


@dataclass(frozen=True)
class LabourForm:
    """One labour item's values: the toggle (`NO`, `FIXED`, `HOURLY`) and its texts.

    The modal fills only the texts of the chosen mode (`amount` for `FIXED`,
    `rate` and `minutes` for `HOURLY`), so the text an input keeps after a
    mode switch is neither compared (spec §5 *Unsaved changes*) nor sent.
    """

    mode: str = NO
    amount: str = ""
    rate: str = ""
    minutes: str = ""


@dataclass(frozen=True)
class JobForm:
    """The modal's values: input texts, selector ids, filament lines and status.

    `lines` compares as a list of (filament, grams text), and `supplies` as a
    list of supply line texts, so adding a line or removing one is a change
    and adding an empty line then removing it is not (spec §5 *Unsaved changes*).
    """

    part_name: str = ""
    printer_id: int | None = None
    lines: tuple[LineForm, ...] = (LineForm(),)
    minutes: str = ""
    date: str = ""
    status: str = OK
    failure_reason: str = ""
    notes: str = ""
    supplies: tuple[SupplyLineForm, ...] = ()
    design: LabourForm = LabourForm()
    postprocess: LabourForm = LabourForm()

    def labour(self, item: str) -> LabourForm:
        """The labour item `design` or `postprocess`."""
        return getattr(self, item)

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
    """Create defaults: a selector starts on its only active item, else empty; one
    filament line; no supply line; status `OK`; today."""
    return JobForm(
        printer_id=printers[0].id if len(printers) == 1 else None,
        lines=(LineForm(filaments[0].id if len(filaments) == 1 else None),),
        date=date_text(now, timezone),
    )


def form_from_job(job: LoadedJob, timezone: str) -> JobForm:
    """Edit defaults: every field shows the stored value (`None` -> empty); one
    line per stored line (filaments and supplies), in `position` order."""
    return JobForm(
        part_name=job.part_name,
        printer_id=job.printer_id,
        lines=tuple(
            LineForm(line.filament_id, grams_text(line.grams_used)) for line in job.filament_lines
        ),
        minutes=str(job.print_time_minutes),
        date=date_text(job.printed_at, timezone),
        status=job.status,
        failure_reason=job.failure_reason or "",
        notes=job.notes or "",
        supplies=tuple(_supply_line_form(line) for line in job.supply_lines),
        design=_labour_form(job.labour("design")),
        postprocess=_labour_form(job.labour("postprocess")),
    )


def _labour_form(item: LabourState | None) -> LabourForm:
    """A stored labour item as the modal shows it (`7000` -> `"7.000"`, minutes as typed)."""
    if item is None:
        return LabourForm()
    if item.mode == FIXED:
        return LabourForm(FIXED, amount=format_int(item.amount or 0))
    return LabourForm(HOURLY, rate=format_int(item.rate or 0), minutes=str(item.minutes or ""))


def _supply_line_form(line: LoadedSupplyLine) -> SupplyLineForm:
    quantity = format_int(line.quantity)
    if line.supply_id is not None:
        return SupplyLineForm(line.supply_id, quantity)
    return SupplyLineForm(OTRO, quantity, line.name_snapshot, format_int(line.unit_cost_snapshot))


# --- Live preview ---


def _valid(adapter: TypeAdapter, value: Any) -> Any:
    try:
        return adapter.validate_python(value)
    except ValidationError:
        return None


def _parsed(adapter: TypeAdapter, parse: Callable[[str], Any], text: str) -> Any:
    """`text` parsed and inside the schema range, else `None`."""
    try:
        return _valid(adapter, parse(text))
    except NumberParseError:
        return None


def _production_inputs(
    form: JobForm, printers: Sequence[PrinterOption], catalog: Mapping[int, FilamentOption]
) -> tuple[PrinterOption, tuple[tuple[int, Decimal], ...], int] | None:
    """The printer, the filament lines and the minutes, or `None` while one is missing.

    Every line needs a known filament and grams inside the schema range; a
    filament repeated on two lines gives `None` (the save reports
    `duplicate_filament`).
    """
    printer = next((p for p in printers if p.id == form.printer_id), None)
    if printer is None or form.status not in STATUS_OPTIONS or not form.lines:
        return None
    lines: list[tuple[int, Decimal]] = []
    for line in form.lines:
        grams = _parsed(_GRAMS_USED, parse_decimal, line.grams)
        if line.filament_id not in catalog or grams is None:
            return None
        lines.append((line.filament_id, grams))
    minutes = _parsed(_MINUTES, parse_int, form.minutes)
    if minutes is None or len({filament_id for filament_id, _ in lines}) != len(lines):
        return None
    return printer, tuple(lines), minutes


def _supply_input(line: SupplyLineForm, known: Set[int]) -> SupplyInput | None:
    """One supply line as `JobState.supply_lines` input, or `None` while an input is missing.

    `known` are the catalog supplies the line may name: the catalog rows
    passed in and the edited job's stored ones (they keep their snapshots).
    """
    quantity = _parsed(_SUPPLY_QUANTITY, parse_int, line.quantity)
    if quantity is None:
        return None
    if line.is_otro:
        name = _valid(_SUPPLY_NAME, line.name)
        unit_cost = _parsed(_UNIT_COST, parse_decimal, line.unit_cost)
        if name is None or unit_cost is None:
            return None
        return None, quantity, name, unit_cost
    if line.supply_id not in known:
        return None
    return line.supply_id, quantity, None, None  # type: ignore[return-value]  # an id here


def _supply_inputs(form: JobForm, known: Set[int]) -> tuple[SupplyInput, ...] | None:
    """Every supply line's input, or `None` while one is missing or a catalog supply repeats
    (the save reports `duplicate_supply`)."""
    inputs = []
    for line in form.supplies:
        item = _supply_input(line, known)
        if item is None:
            return None
        inputs.append(item)
    ids = [item[0] for item in inputs if item[0] is not None]
    return tuple(inputs) if len(set(ids)) == len(ids) else None


def _labour_state(form: LabourForm) -> LabourState | None | bool:
    """One labour item as `JobState` input (`None`: **No**), or `False` while an input of
    its mode is empty or invalid."""
    if form.mode == FIXED:
        amount = _parsed(_LABOUR_AMOUNT, parse_decimal, form.amount)
        return False if amount is None else LabourState(FIXED, amount=amount)
    if form.mode == HOURLY:
        rate = _parsed(_LABOUR_RATE, parse_decimal, form.rate)
        minutes = _parsed(_LABOUR_MINUTES, parse_int, form.minutes)
        if rate is None or minutes is None:
            return False
        return LabourState(HOURLY, rate=rate, minutes=minutes)
    return None


def _labour_inputs(form: JobForm) -> dict[str, LabourState | None] | None:
    """`{"design": ..., "postprocess": ...}`, or `None` while a labour input is missing."""
    items = {item: _labour_state(form.labour(item)) for item in LABOUR_ITEMS}
    if any(state is False for state in items.values()):
        return None
    return items  # type: ignore[return-value]  # no `False` left


def labour_total_text(form: LabourForm) -> str:
    """A **Por hora** item's `= $ 2.500` helper (`ceil(rate · minutes / 60)`, display
    only), or `""` while an input is not valid or the item is not hourly."""
    state = _labour_state(form)
    if not isinstance(state, LabourState) or state.mode != HOURLY:
        return ""
    return "= " + format_ars(labour_cost(state, None))


def _known_supplies(existing_job: LoadedJob | None, supplies: Sequence[SupplyOption]) -> set[int]:
    stored = set(existing_job.supply_ids) if existing_job is not None else set()
    return stored | {s.id for s in supplies}


def preview_costs(
    form: JobForm,
    existing_job: LoadedJob | None,
    printers: Sequence[PrinterOption],
    filaments: Sequence[FilamentOption],
    variables: CostVariables,
    supplies: Sequence[SupplyOption] = (),
) -> JobCosts | None:
    """The costs `compute_job_costs()` gives for the form, or `None` while an input is missing.

    `filaments` and `supplies` are the catalog rows the lines may name (by
    id). Every value is the one the schema stores (grams and unit costs after
    rounding), so the preview equals what is saved: the production group and
    the catalog supply lines keep `existing_job`'s snapshots by the §4.2 rules.
    """
    catalog = {f.id: f for f in filaments}
    production = _production_inputs(form, printers, catalog)
    supply_catalog = {s.id: s for s in supplies}
    supply_lines = _supply_inputs(form, _known_supplies(existing_job, supplies))
    labour = _labour_inputs(form)
    if production is None or supply_lines is None or labour is None:
        return None
    printer, lines, minutes = production
    state = JobState(
        filament_lines=lines,
        print_time_minutes=minutes,
        status=form.status,  # type: ignore[arg-type]  # checked above
        printer_id=printer.id,
        supply_lines=supply_lines,
        design=labour["design"],
        postprocess=labour["postprocess"],
    )
    return compute_job_costs(state, existing_job, printer, catalog, supply_catalog, variables)  # type: ignore[arg-type]


def preview_hint(
    form: JobForm,
    printers: Sequence[PrinterOption],
    filaments: Sequence[FilamentOption],
    existing_job: LoadedJob | None = None,
    supplies: Sequence[SupplyOption] = (),
) -> str:
    """The hint under a preview without costs: the first group with a missing input
    decides, production, then supplies, then labour (AC-JOB-71, AC-JOB-74)."""
    if _production_inputs(form, printers, {f.id: f for f in filaments}) is None:
        return messages.PREVIEW_HINT
    if _supply_inputs(form, _known_supplies(existing_job, supplies)) is None:
        return messages.PREVIEW_SUPPLIES_HINT
    return messages.PREVIEW_LABOUR_HINT


def preview_margin(
    form: JobForm, existing_job: LoadedJob | None, variables: CostVariables
) -> int:
    """The error margin the job would be saved with (§4.2): the edited job's snapshot
    while the printer and the set of filaments are unchanged, else the variable.

    `compute_job_costs()` applies the same rule; this one also answers while the
    preview has no costs.
    """
    if existing_job is None or form.printer_id != existing_job.printer_id:
        return variables.error_margin_percent
    if {line.filament_id for line in form.lines} != set(existing_job.filament_ids):
        return variables.error_margin_percent
    return existing_job.error_margin_percent_snapshot


def margin_text(margin: int) -> str:
    """*"Incluye 15 % de margen de error."*"""
    return messages.PREVIEW_MARGIN.format(f=margin)


def supply_total_text(
    line: SupplyLineForm, existing_job: LoadedJob | None, supplies: Sequence[SupplyOption]
) -> str:
    """A line's `= $ 300` helper (quantity × unit cost), or `""` while either is not valid.

    A catalog line's unit cost is the stored snapshot while the job has its
    supply (§4.2), else the current catalog cost; **Otro** uses the typed one.
    """
    quantity = _parsed(_SUPPLY_QUANTITY, parse_int, line.quantity)
    unit_cost: int | None = None
    if line.is_otro:
        unit_cost = _parsed(_UNIT_COST, parse_decimal, line.unit_cost)
    elif isinstance(line.supply_id, int):
        if existing_job is not None:
            unit_cost = existing_job.supply_snapshot(line.supply_id)
        if unit_cost is None:
            unit_cost = next((s.unit_cost for s in supplies if s.id == line.supply_id), None)
    if quantity is None or unit_cost is None:
        return ""
    return "= " + format_ars(quantity * unit_cost)


def preview_texts(costs: JobCosts | None) -> dict[str, str]:
    """Preview label -> value text: `—` everywhere without costs, and in the tiers of a `FAILED` job."""
    tiers = (messages.HEADER_2X, messages.HEADER_3X, messages.HEADER_4X, messages.HEADER_5X)
    rows = (
        messages.PREVIEW_COST, messages.PREVIEW_SUPPLIES, messages.PREVIEW_LABOUR,
        messages.PREVIEW_TOTAL,
    )
    if costs is None:
        return {label: NO_VALUE for label in (*rows, *tiers)}
    prices = (costs.price_2x, costs.price_3x, costs.price_4x, costs.price_5x)
    values = (costs.production_cost, costs.supplies_cost, costs.labour_cost, costs.total_cost)
    texts = {label: format_ars(value) for label, value in zip(rows, values)}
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


def _parse_supplies(form: JobForm, errors: dict[str, str]) -> list[dict[str, Any]]:
    """The supply line dicts; parse errors go to `errors`.

    A line holds `supply_id` when chosen (`None` for `OTRO`) and `quantity`
    when its text is not empty and parses; an `OTRO` line also holds `name`
    and, likewise, `unit_cost`. A missing key fails the schema with `missing`
    (*"Completá este campo."* / *"Elegí una opción."*). A catalog line never
    holds `name` or `unit_cost`, so `otro_field_not_allowed` cannot come from
    the UI.
    """
    supplies: list[dict[str, Any]] = []
    for index, line in enumerate(form.supplies):
        item: dict[str, Any] = {}
        texts = {"quantity": (line.quantity, parse_int)}
        if line.is_otro:
            item["supply_id"] = None
            item["name"] = line.name
            texts["unit_cost"] = (line.unit_cost, parse_decimal)
        elif line.supply_id is not None:
            item["supply_id"] = line.supply_id
        for field, (text, parse) in texts.items():
            if not text.strip():
                continue
            try:
                item[field] = parse(text)
            except NumberParseError as exc:
                errors[supply_key(index, field)] = exc.message
        supplies.append(item)
    return supplies


def _parse_labour(form: LabourForm, item: str, errors: dict[str, str]) -> dict[str, Any] | None:
    """The labour item dict (`None` for **No**); parse errors go to `errors`.

    It holds `mode` and, for each text of that mode that is not empty and
    parses, its value; a missing key fails the schema with `missing`
    (*"Completá este campo."*). The other mode's texts are never sent, so
    `labour_field_not_allowed` cannot come from the UI.
    """
    if form.mode not in (FIXED, HOURLY):
        return None
    texts = (
        {"amount": (form.amount, parse_decimal)}
        if form.mode == FIXED
        else {"rate": (form.rate, parse_decimal), "minutes": (form.minutes, parse_int)}
    )
    data: dict[str, Any] = {"mode": form.mode}
    for field, (text, parse) in texts.items():
        if not text.strip():
            continue
        try:
            data[field] = parse(text)
        except NumberParseError as exc:
            errors[labour_key(item, field)] = exc.message
    return data


def _parse(
    form: JobForm, timezone: str
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], dict[str, str]]:
    """Parsed minutes and `printed_at`, the filament and supply lines and the parse errors
    (by error key).

    Each filament line dict holds `filament_id` when chosen and `grams_used`
    when its text parses; a missing key then fails the schema with `missing`.
    """
    values: dict[str, Any] = {}
    errors: dict[str, str] = {}
    lines: list[dict[str, Any]] = []
    for index, line in enumerate(form.lines):
        item: dict[str, Any] = {}
        if line.filament_id is not None:
            item["filament_id"] = line.filament_id
        try:
            item["grams_used"] = parse_decimal(line.grams)
        except NumberParseError as exc:
            errors[line_key(index, "grams_used")] = exc.message
        lines.append(item)
    try:
        values["print_time_minutes"] = parse_int(form.minutes)
    except NumberParseError as exc:
        errors["print_time_minutes"] = exc.message
    try:
        values["printed_at"] = parse_printed_date(form.date, timezone)
    except PrintedAtParseError as exc:
        errors["printed_at"] = exc.message
    return values, lines, _parse_supplies(form, errors), errors


def error_key(loc: Sequence[int | str]) -> str | None:
    """The error key a Pydantic `loc` belongs to.

    A line error (`("filaments", 1, "grams_used")`, `("supplies", 0,
    "quantity")`) goes to that field of the line (`line_key(1, "grams_used")`,
    `supply_key(0, "quantity")`); an error on the whole list (`("filaments",)`,
    `too_short` / `too_long`) goes to `FILAMENTS` / `SUPPLIES`, shown under
    the section title. A labour field (`("design", "amount")`) goes to
    `labour_key("design", "amount")`.
    """
    if len(loc) >= 2 and loc[0] in LABOUR_ITEMS and isinstance(loc[1], str):
        return labour_key(str(loc[0]), loc[1])
    if loc and loc[0] in (FILAMENTS, SUPPLIES):
        if len(loc) >= 3 and isinstance(loc[1], int) and isinstance(loc[2], str):
            return f"{loc[0]}.{loc[1]}.{loc[2]}"
        return str(loc[0])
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
    values, lines, supplies, errors = _parse(form, timezone)
    data: dict[str, Any] = {
        "part_name": form.part_name,
        "status": form.status,
        **values,
        "filaments": lines,
        "supplies": supplies,
    }
    if form.printer_id is not None:
        data["printer_id"] = form.printer_id
    if form.status == FAILED:
        data["failure_reason"] = form.failure_reason
    if form.notes.strip():
        data["notes"] = form.notes
    for item in LABOUR_ITEMS:
        labour = _parse_labour(form.labour(item), item, errors)
        if labour is not None:
            data[item] = labour
    return _validate(PrintJobCreate, data, errors)


def _lines_changed(lines: Sequence[dict[str, Any]], loaded: LoadedJob) -> bool:
    """The parsed lines differ from the stored ones (ids, order, rounded grams).

    An incomplete line (no filament or unparsed grams) counts as changed.
    """
    stored = [(line.filament_id, line.grams_used) for line in loaded.filament_lines]
    parsed = []
    for line in lines:
        if "filament_id" not in line or "grams_used" not in line:
            return True
        parsed.append((line["filament_id"], _valid(_GRAMS, line["grams_used"])))
    return parsed != stored


def _supplies_changed(supplies: Sequence[dict[str, Any]], loaded: LoadedJob) -> bool:
    """The parsed supply lines differ from the stored ones (ids, order, quantities, and for
    **Otro** the trimmed name and the rounded unit cost).

    An incomplete line (no supply or a missing value) counts as changed.
    """
    parsed = []
    for line in supplies:
        if "supply_id" not in line or "quantity" not in line:
            return True
        if line["supply_id"] is None:
            if "unit_cost" not in line:
                return True
            name, unit_cost = line["name"].strip(), _valid(_UNIT_COST, line["unit_cost"])
            parsed.append((None, line["quantity"], name, unit_cost))
        else:
            parsed.append((line["supply_id"], line["quantity"], None, None))
    return parsed != list(loaded.supply_inputs)


def _labour_changed(labour: dict[str, Any] | None, stored: LabourState | None) -> bool:
    """The parsed labour item differs from the stored one (mode and, after `Money`
    rounding, its values). An incomplete or invalid item counts as changed."""
    if labour is None or stored is None:
        return (labour is None) != (stored is None)
    adapters = (
        {"amount": _LABOUR_AMOUNT}
        if labour["mode"] == FIXED
        else {"rate": _LABOUR_RATE, "minutes": _LABOUR_MINUTES}
    )
    values = {}
    for field, adapter in adapters.items():
        value = _valid(adapter, labour[field]) if field in labour else None
        if value is None:
            return True
        values[field] = value
    return LabourState(labour["mode"], **values) != stored


def diff_job_form(
    loaded: LoadedJob, form: JobForm, opened: JobForm, timezone: str
) -> FormResult:
    """Edit: a `PrintJobUpdate` with only the fields whose normalized value changed.

    `opened` is the form as it was when the modal opened. Texts compare
    trimmed; `filaments` (every line, a full replacement) only when the
    parsed list (ids, order, grams after `Grams` rounding) differs from the
    loaded one, or a line is incomplete (so its error shows); `supplies` likewise
    (`_supplies_changed()`); `printed_at` is sent only when the
    date text differs from its opening text (an untouched date keeps the
    stored time, D22); `failure_reason` only while the form status is
    `FAILED`; a labour item whole, only when its mode or a value of that mode
    changed (`None` for **No**, D30). No change -> `FormResult({})` (payload `None`).
    """
    values, lines, supplies, errors = _parse(form, timezone)
    data: dict[str, Any] = {}
    if form.part_name.strip() != loaded.part_name:
        data["part_name"] = form.part_name
    for name in ("printer_id", "status"):
        if getattr(form, name) != getattr(loaded, name):
            data[name] = getattr(form, name)
    if _lines_changed(lines, loaded):
        data["filaments"] = lines
    if _supplies_changed(supplies, loaded):
        data["supplies"] = supplies
    minutes = values.get("print_time_minutes")
    if minutes is not None and minutes != loaded.print_time_minutes:
        data["print_time_minutes"] = minutes
    if form.date != opened.date and "printed_at" in values:
        data["printed_at"] = values["printed_at"]
    if form.status == FAILED and form.failure_reason.strip() != (loaded.failure_reason or ""):
        data["failure_reason"] = form.failure_reason
    if form.notes.strip() != (loaded.notes or ""):
        data["notes"] = form.notes
    for item in LABOUR_ITEMS:
        labour = _parse_labour(form.labour(item), item, errors)
        if _labour_changed(labour, loaded.labour(item)):
            data[item] = labour
    if not errors and not data:
        return FormResult({})
    return _validate(PrintJobUpdate, data, errors)
