"""The job create / edit modal on `/` (spec §5 *New / Edit Job Modal*).

One `JobModal` per page, built once outside the list container that
`Dashboard.reload()` re-renders. Opening it is not mutating: the job and the
selector options are read on the loop in one `db_session()` and copied into
plain dataclasses (`ui/job_form.py`), so the live preview never lazy-loads.

**Guardar** is guarded by an `InFlightGuard` (outer) and `@require_user`;
the service call runs in `run.io_bound` through `_save_job()`, which opens
its own session. A save closes the modal inside the guarded action, and a
click that finds the modal closed does nothing (§5 *No double submit*).
The modal is guarded by `guard_unsaved_changes()` (D17). In the edit modal
**Guardar** is disabled while `is_dirty()` is false (D20, `_sync_save_button()`);
the create modal keeps it enabled.

Markers: `job-dialog`, one per input (`job-part_name`, `job-printer_id`,
`job-date` (date only, D22), `job-status`, `job-failure_reason`,
`job-notes`), the print time (D33, `ui/print_time.py`: `job-time-mode`,
`job-time-hours`, `job-time-minutes`, `job-minutes`, `job-minutes-helper`), the filament lines
(per line `i`, 0-based: `job-filament_id-{i}`, `job-grams-{i}`,
`job-grams-helper-{i}`, `job-grams-hint-{i}`, `job-filament-remove-{i}`;
`job-filament-add`, and `job-filaments-error` for a list error under the
`Filamentos` title), the supply lines (per line `i`: `job-supply_id-{i}`,
`job-supply-quantity-{i}`, `job-supply-name-{i}`, `job-supply-unit_cost-{i}`,
`job-supply-total-{i}`, `job-supply-remove-{i}`; `job-supply-add`, and
`job-supplies-error` under the `Insumos` title), the labour items (with
`{item}` = `design` or `postprocess`: `job-{item}-mode`, `job-{item}-amount`,
`job-{item}-amount-helper`, `job-{item}-rate`, `job-{item}-rate-helper`,
`job-{item}-minutes`, `job-{item}-minutes-helper`, `job-{item}-total`), the
preview (`job-preview-cost`, `job-preview-margin`, `job-preview-supplies`,
`job-preview-labour`, `job-preview-total`, `job-preview-2x` / `3x` / `4x` /
`5x`, `job-preview-hint`),
`job-cancel`, `job-save`, the discard confirmation `job-discard`, the
`job-image-slot` with the image input (`ui/image_input.py`, its own markers).

The image intent (`ImageState.to_service()`) goes to the service with the
job input on **Guardar**; an edit with no field change but a `replace` or
`remove` intent is a real update (an empty `PrintJobUpdate`). Closing the
modal drops the pending image bytes.

The edit preview uses the loaded job's snapshots while the printer and the
set of filaments are unchanged; recalculating one job with current prices is
the job list's row action (D23, `ui/dashboard.py`).

**Filamentos** (D26): one `_LineRow` per filament line. Adding or removing a
line is not mutating; a removed row is deleted and the rows after it are
marked again with their new index. Each line offers the active filaments plus
the filament it had when the modal opened (`_LineRow.own`); a line added
later offers only the active ones.

**Insumos** (D27): one `_SupplyRow` per supply line, 0 to 10, built the same
way. The select offers the active supplies, the line's own supply from when
the modal opened, then `Otro`; `Nombre` and `Costo unitario ($)` are shown
only for `Otro` and keep their text while hidden (it is neither compared nor
sent, `SupplyLineForm`).

**Mano de obra** (D30): one `_LabourBlock` per item, a toggle `No` /
`Monto fijo` / `Por hora` and the inputs of each mode, shown only for that
mode; hidden texts are kept and neither compared nor sent (`LabourForm`). The
first switch to `Por hora` with an empty `Tarifa ($/h)` pre-fills it with the
labour rate variable read when the modal opened.
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from nicegui import run, ui
from pydantic import BaseModel, ValidationError

from printlog.config import get_settings
from printlog.database import db_session
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services import supply as supply_service
from printlog.services import variables as variables_service
from printlog.schemas.print_job import FILAMENT_LINES_MAX, SUPPLY_LINES_MAX, PrintJobUpdate
from printlog.services.errors import DomainError, NotFoundError
from printlog.services.pricing import CostVariables
from printlog.services.storage import ImageIntent
from printlog.ui import messages
from printlog.ui.auth_guard import require_user
from printlog.ui.dialogs import guard_unsaved_changes
from printlog.ui.image_input import KEEP, ImageInput
from printlog.ui.inflight import InFlightGuard
from printlog.ui.job_form import (
    FAILED,
    FILAMENTS,
    FIXED,
    HOURLY,
    LABOUR_ITEMS,
    NO,
    OK,
    OTRO,
    STATUS_OPTIONS,
    SUPPLIES,
    FilamentOption,
    JobForm,
    LabourForm,
    LineForm,
    LoadedJob,
    PrinterOption,
    SupplyLineForm,
    SupplyOption,
    error_key,
    labour_key,
    labour_total_text,
    line_key,
    margin_text,
    build_job_input,
    diff_job_form,
    form_from_job,
    new_form,
    option_labels,
    preview_costs,
    preview_hint,
    preview_margin,
    preview_texts,
    selector_options,
    supply_key,
    supply_total_text,
)
from printlog.ui.formatting import format_int
from printlog.ui.parsing import grams_helper, grams_hint, minutes_helper, money_helper
from printlog.ui.print_time import SPLIT_ERROR_KEYS, PrintTimeInput

logger = logging.getLogger(__name__)

_PREVIEW_MARKERS = {
    messages.PREVIEW_COST: "job-preview-cost",
    messages.PREVIEW_SUPPLIES: "job-preview-supplies",
    messages.PREVIEW_LABOUR: "job-preview-labour",
    messages.PREVIEW_TOTAL: "job-preview-total",
    messages.HEADER_2X: "job-preview-2x",
    messages.HEADER_3X: "job-preview-3x",
    messages.HEADER_4X: "job-preview-4x",
    messages.HEADER_5X: "job-preview-5x",
}
_LABOUR_TITLES = {"design": messages.LABOUR_DESIGN, "postprocess": messages.LABOUR_POSTPROCESS}
_LABOUR_MODES = {
    NO: messages.LABOUR_NO, FIXED: messages.LABOUR_FIXED, HOURLY: messages.LABOUR_HOURLY
}
_HELPER = "text-caption text-grey-7"
_LINE_FIELDS = ("filament_id", "grams_used")
_SUPPLY_FIELDS = ("supply_id", "quantity", "name", "unit_cost")


def _save_job(
    job_id: int | None,
    payload: BaseModel,
    image_intent: ImageIntent = "keep",
    image_data: bytes | None = None,
) -> int:
    """Worker (`run.io_bound`): create or update the job and its image in its own session.

    Returns the job's id (the new one after a create).
    """
    with db_session() as db:
        if job_id is None:
            return job_service.create_job(db, payload, image_intent, image_data).id  # type: ignore[arg-type]
        return job_service.update_job(db, job_id, payload, image_intent, image_data).id  # type: ignore[arg-type]


@dataclass
class _Options:
    """What the modal's selectors offer, read when it opens."""

    printers: list[PrinterOption]
    filaments: list[FilamentOption]  # the active ones, in catalog order
    owns: dict[int, FilamentOption]  # the edited job's line filaments
    supplies: list[SupplyOption]  # the active ones, in catalog order
    supply_owns: dict[int, SupplyOption]  # the edited job's catalog supplies
    variables: CostVariables  # the `cost_variables` row (D30)


def _read_options(loaded: LoadedJob | None = None) -> _Options:
    """Active printers (plus the edited job's printer when inactive), active
    filaments and supplies in catalog order, the rows of the job's line
    filaments and catalog supplies by id (active or not; a missing one is left
    out), and the cost variables (a missing row raises, D30)."""
    printers, filaments, owns = _read_printers_and_filaments(
        None if loaded is None else loaded.printer_id,
        () if loaded is None else loaded.filament_ids,
    )
    with db_session() as db:
        variables = variables_service.get_variables(db)
        supplies = [
            SupplyOption.from_model(s) for s in supply_service.list_supplies(db, active_only=True)
        ]
        supply_owns: dict[int, SupplyOption] = {}
        for supply_id in () if loaded is None else loaded.supply_ids:
            try:
                supply_owns[supply_id] = SupplyOption.from_model(
                    supply_service.get_supply(db, supply_id)
                )
            except NotFoundError:
                pass
    return _Options(printers, filaments, owns, supplies, supply_owns, variables)


def _read_printers_and_filaments(
    current_printer_id: int | None = None,
    line_filament_ids: Sequence[int] = (),
) -> tuple[list[PrinterOption], list[FilamentOption], dict[int, FilamentOption]]:
    """Active printers (plus the edited job's printer when inactive), active
    filaments in catalog order, and the rows of the job's line filaments by id
    (active or not; a missing one is left out)."""
    with db_session() as db:
        printers = [
            PrinterOption.from_model(p) for p in printer_service.list_printers(db, active_only=True)
        ]
        filaments = [
            FilamentOption.from_model(f)
            for f in filament_service.list_filaments(db, active_only=True)
        ]
        current_printer = None
        if current_printer_id is not None:
            try:
                current_printer = PrinterOption.from_model(
                    printer_service.get_printer(db, current_printer_id)
                )
            except NotFoundError:
                pass
        owns: dict[int, FilamentOption] = {}
        for filament_id in line_filament_ids:
            try:
                owns[filament_id] = FilamentOption.from_model(
                    filament_service.get_filament(db, filament_id)
                )
            except NotFoundError:
                pass
    return selector_options(printers, current_printer), filaments, owns  # type: ignore[return-value]


@dataclass(eq=False)
class _LineRow:
    """One filament line's elements; `own` is the filament the line had when the modal opened."""

    own: FilamentOption | None
    container: ui.row
    select: ui.select
    grams: ui.input
    helper: ui.label
    hint: ui.label
    remove: ui.button

    def mark(self, index: int) -> None:
        self.select.mark(f"job-filament_id-{index}")
        self.grams.mark(f"job-grams-{index}")
        self.helper.mark(f"job-grams-helper-{index}")
        self.hint.mark(f"job-grams-hint-{index}")
        self.remove.mark(f"job-filament-remove-{index}")

    def value(self) -> LineForm:
        return LineForm(self.select.value, self.grams.value or "")


@dataclass(eq=False)
class _SupplyRow:
    """One supply line's elements; `own` is the supply the line had when the modal opened."""

    own: SupplyOption | None
    container: ui.column
    select: ui.select
    quantity: ui.input
    total: ui.label
    otro: ui.row
    name: ui.input
    unit_cost: ui.input
    unit_cost_helper: ui.label
    remove: ui.button

    def mark(self, index: int) -> None:
        self.select.mark(f"job-supply_id-{index}")
        self.quantity.mark(f"job-supply-quantity-{index}")
        self.name.mark(f"job-supply-name-{index}")
        self.unit_cost.mark(f"job-supply-unit_cost-{index}")
        self.total.mark(f"job-supply-total-{index}")
        self.remove.mark(f"job-supply-remove-{index}")

    def value(self) -> SupplyLineForm:
        """The line's values; name and unit cost only while `Otro` (the hidden text is not sent)."""
        quantity = self.quantity.value or ""
        if self.select.value != OTRO:
            return SupplyLineForm(self.select.value, quantity)
        return SupplyLineForm(OTRO, quantity, self.name.value or "", self.unit_cost.value or "")


@dataclass(eq=False)
class _LabourBlock:
    """One labour item's elements (D30); `prefilled`: the rate was pre-filled since opening."""

    item: str
    mode: ui.toggle
    fixed: ui.column
    amount: ui.input
    amount_helper: ui.label
    hourly: ui.column
    rate: ui.input
    rate_helper: ui.label
    minutes: ui.input
    minutes_helper: ui.label
    total: ui.label
    prefilled: bool = False

    def value(self) -> LabourForm:
        """The mode and only its texts (the hidden ones are not sent)."""
        mode = self.mode.value or NO
        if mode == FIXED:
            return LabourForm(FIXED, amount=self.amount.value or "")
        if mode == HOURLY:
            return LabourForm(HOURLY, rate=self.rate.value or "", minutes=self.minutes.value or "")
        return LabourForm()

    def fill(self, form: LabourForm) -> None:
        self.amount.value = form.amount
        self.rate.value = form.rate
        self.minutes.value = form.minutes
        self.mode.value = form.mode
        self.prefilled = False

    def refresh(self) -> None:
        """The mode's inputs shown, the others hidden; the helpers."""
        mode = self.mode.value or NO
        self.fixed.set_visibility(mode == FIXED)
        self.hourly.set_visibility(mode == HOURLY)
        self.amount_helper.text = money_helper(self.amount.value or "")
        self.rate_helper.text = money_helper(self.rate.value or "")
        self.minutes_helper.text = minutes_helper(self.minutes.value or "")
        self.total.text = labour_total_text(self.value())

    def show_errors(self, errors: dict[str, str]) -> None:
        self.amount.error = errors.get(labour_key(self.item, "amount"))
        self.rate.error = errors.get(labour_key(self.item, "rate"))
        self.minutes.error = errors.get(labour_key(self.item, "minutes"))


class JobModal:
    """The dialog, its inputs and handlers; `reload_list()` re-reads the list keeping the filter.

    `show_created(job_id)`, when given, replaces the reload after a create: it
    shows the page of the new job (D31 *Which page*) and returns the notify
    text, or `None` when the reload failed (it notified already).
    """

    def __init__(
        self,
        reload_list: Callable[[], bool],
        show_created: Callable[[int], str | None] | None = None,
    ) -> None:
        self.reload_list = reload_list
        self.show_created = show_created
        self.loaded: LoadedJob | None = None
        self.opened = JobForm()
        self.printers: list[PrinterOption] = []
        self.filaments: list[FilamentOption] = []  # the active ones, in catalog order
        self.owns: dict[int, FilamentOption] = {}  # the edited job's line filaments
        self.supplies: list[SupplyOption] = []  # the active ones, in catalog order
        self.supply_owns: dict[int, SupplyOption] = {}  # the edited job's catalog supplies
        self.variables: CostVariables | None = None  # read when the modal opens (D30)
        self.rows: list[_LineRow] = []
        self.supply_rows: list[_SupplyRow] = []
        self.labour: dict[str, _LabourBlock] = {}
        self._opening = False
        self._placeholders: dict[ui.select, str] = {}
        self._build()

    # --- Building ---

    def _build(self) -> None:
        with ui.dialog().mark("job-dialog") as self.dialog, ui.card().classes(
            "w-full no-wrap q-pa-none gap-0"
        ).style(
            "max-width: 640px; max-height: calc(100vh - 48px); "
            "display: flex; flex-direction: column"
        ):
            self.title = ui.label().classes("text-h6 q-px-md q-pt-md q-pb-sm")
            with ui.column().classes("w-full no-wrap q-px-md gap-2").style(
                "flex: 1 1 auto; min-height: 0; overflow-y: auto"
            ).mark("job-body"):
                self._build_inputs()
                with ui.column().classes("w-full gap-1").mark("job-image-slot") as self.image_slot:
                    self.image = ImageInput(on_change=self._sync_save_button)
                self._build_preview()
            with ui.row().classes("w-full justify-end q-pa-md"):
                ui.button(messages.CANCEL, on_click=lambda: self.request_close()).props(
                    "flat"
                ).mark("job-cancel")
                self.save_button = ui.button(messages.SAVE, on_click=self._on_save).mark("job-save")
        self.save_guard = InFlightGuard(self.save_button)
        self.request_close = guard_unsaved_changes(self.dialog, self.is_dirty, marker="job-discard")
        self.dialog.on_value_change(lambda e: None if e.value else self.image.discard())

    def _build_inputs(self) -> None:
        self.part = ui.input(messages.HEADER_PART).classes("w-full").mark("job-part_name")
        self.part.on_value_change(lambda: self._on_change(self.part))
        self.printer = self._select(messages.HEADER_PRINTER, messages.CHOOSE_PRINTER, "job-printer_id")
        self._build_filaments()
        self._build_supplies()
        self._build_labour()
        self.time = PrintTimeInput(
            "job", "text-caption text-grey-8", self._on_time_input, self._on_time_convert
        )
        with ui.row().classes("w-full no-wrap gap-4"):
            self.date = self._date_input()
            ui.element("div").classes("col")
        self.date.on_value_change(lambda: self._on_change(self.date))
        ui.label(messages.HEADER_STATUS).classes("text-caption text-grey-8")
        self.status = ui.toggle(STATUS_OPTIONS, value=OK).mark("job-status")
        self.status.on_value_change(self._on_status_change)
        self.reason = ui.textarea(messages.JOB_FAILURE_REASON).classes("w-full").props(
            "autogrow"
        ).mark("job-failure_reason")
        self.reason.on_value_change(lambda: self._on_change(self.reason))
        self.notes = ui.textarea(messages.JOB_NOTES).classes("w-full").props("autogrow").mark(
            "job-notes"
        )
        self.notes.on_value_change(lambda: self._on_change(self.notes))

    def _select(
        self, label: str, placeholder: str, marker: str, options: dict[int, str] | None = None,
        value: int | None = None,
    ) -> ui.select:
        select = ui.select(options or {}, label=label, value=value).classes("w-full").props(
            "stack-label"
        ).mark(marker)
        self._placeholders[select] = placeholder
        self._update_placeholder(select)
        select.on_value_change(lambda: self._on_change(select))
        return select

    def _build_filaments(self) -> None:
        """**Filamentos**: the title, a list error under it, the lines and **Agregar filamento**."""
        with ui.column().classes("w-full gap-1").mark("job-filaments"):
            ui.label(messages.JOB_FILAMENTS).classes("text-subtitle2")
            self.filaments_error = ui.label().classes("text-caption text-negative").mark(
                "job-filaments-error"
            )
            self.lines_box = ui.column().classes("w-full gap-1")
            self.add_button = ui.button(
                messages.ADD_FILAMENT, icon="add", on_click=self._on_add_line
            ).props("flat dense no-caps").mark("job-filament-add")

    def _add_row(self, own: FilamentOption | None, line: LineForm) -> _LineRow:
        """A line's elements at the end of the list (marked by the caller)."""
        labels = option_labels(selector_options(self.filaments, own))  # type: ignore[arg-type]
        value = line.filament_id if line.filament_id in labels else None
        with self.lines_box, ui.row().classes("w-full no-wrap items-start gap-4") as container:
            with ui.column().classes("col gap-0"):
                select = self._select(
                    messages.HEADER_FILAMENT, messages.CHOOSE_FILAMENT, "", labels, value
                )
            with ui.column().classes("col gap-0"):
                grams = ui.input(messages.JOB_GRAMS, value=line.grams).classes("w-full")
                helper = ui.label().classes(_HELPER)
                hint = ui.label().classes("text-caption text-warning")
            remove = ui.button(icon="close").props(
                f'flat round dense aria-label="{messages.REMOVE_FILAMENT}"'
            ).classes("q-mt-sm")
            remove.tooltip(messages.REMOVE_FILAMENT)
        row = _LineRow(own, container, select, grams, helper, hint, remove)
        grams.on_value_change(lambda: self._on_change(grams))
        remove.on_click(lambda: self._on_remove_line(row))
        self.rows.append(row)
        return row

    def _set_lines(self, lines: Sequence[LineForm], owns: Sequence[FilamentOption | None]) -> None:
        """Replace every line row (on open)."""
        for row in self.rows:
            self._placeholders.pop(row.select, None)
        self.rows = []
        self.lines_box.clear()
        for line, own in zip(lines, owns):
            self._add_row(own, line)
        self._after_lines_change()

    def _after_lines_change(self) -> None:
        """Markers by index, remove buttons while 2+ lines, **Agregar filamento** below 16."""
        for index, row in enumerate(self.rows):
            row.mark(index)
            row.remove.set_visibility(len(self.rows) >= 2)
        self.add_button.set_enabled(len(self.rows) < FILAMENT_LINES_MAX)
        self.filaments_error.text = ""
        self.filaments_error.set_visibility(False)

    def _on_add_line(self) -> None:
        """**Agregar filamento** (not mutating): an empty line with the active filaments only."""
        if len(self.rows) >= FILAMENT_LINES_MAX:
            return
        self._add_row(None, LineForm())
        self._after_lines_change()
        self._on_change(None)

    def _on_remove_line(self, row: _LineRow) -> None:
        """The line's remove icon (not mutating); the last line cannot be removed."""
        if row not in self.rows or len(self.rows) < 2:
            return
        self.rows.remove(row)
        self._placeholders.pop(row.select, None)
        row.container.delete()
        self._after_lines_change()
        self._on_change(None)

    # --- Supply lines (D27) ---

    def _build_supplies(self) -> None:
        """**Insumos**: the title, a list error under it, the lines and **Agregar insumo**."""
        with ui.column().classes("w-full gap-1").mark("job-supplies"):
            ui.label(messages.JOB_SUPPLIES).classes("text-subtitle2")
            self.supplies_error = ui.label().classes("text-caption text-negative").mark(
                "job-supplies-error"
            )
            self.supplies_box = ui.column().classes("w-full gap-1")
            self.add_supply_button = ui.button(
                messages.ADD_SUPPLY, icon="add", on_click=self._on_add_supply
            ).props("flat dense no-caps").mark("job-supply-add")

    def _supply_labels(self, own: SupplyOption | None) -> dict[Any, str]:
        """The active supplies (plus `own`) with their suffixes, then `Otro` last."""
        labels: dict[Any, str] = option_labels(selector_options(self.supplies, own))  # type: ignore[arg-type]
        labels[OTRO] = messages.SUPPLY_OTRO
        return labels

    def _add_supply_row(self, own: SupplyOption | None, line: SupplyLineForm) -> _SupplyRow:
        """A supply line's elements at the end of the list (marked by the caller)."""
        labels = self._supply_labels(own)
        value = line.supply_id if line.supply_id in labels else None
        with self.supplies_box, ui.column().classes("w-full gap-0") as container:
            with ui.row().classes("w-full no-wrap items-start gap-4"):
                with ui.column().classes("col gap-0"):
                    select = self._select(
                        messages.JOB_SUPPLY, messages.CHOOSE_SUPPLY, "", labels, value
                    )
                with ui.column().classes("gap-0").style("width: 9rem"):
                    quantity = ui.input(
                        messages.JOB_SUPPLY_QUANTITY, value=line.quantity
                    ).classes("w-full")
                    total = ui.label().classes(_HELPER)
                remove = ui.button(icon="close").props(
                    f'flat round dense aria-label="{messages.REMOVE_SUPPLY}"'
                ).classes("q-mt-sm")
                remove.tooltip(messages.REMOVE_SUPPLY)
            with ui.row().classes("w-full no-wrap items-start gap-4") as otro:
                name = ui.input(messages.SUPPLY_NAME, value=line.name).classes("col")
                with ui.column().classes("col gap-0"):
                    unit_cost = ui.input(
                        messages.SUPPLY_UNIT_COST, value=line.unit_cost
                    ).classes("w-full")
                    unit_cost_helper = ui.label().classes(_HELPER)
        row = _SupplyRow(
            own, container, select, quantity, total, otro, name, unit_cost, unit_cost_helper, remove
        )
        for element in (quantity, name, unit_cost):
            element.on_value_change(lambda _, element=element: self._on_change(element))
        remove.on_click(lambda: self._on_remove_supply(row))
        self.supply_rows.append(row)
        return row

    def _set_supply_lines(
        self, lines: Sequence[SupplyLineForm], owns: Sequence[SupplyOption | None]
    ) -> None:
        """Replace every supply line row (on open)."""
        for row in self.supply_rows:
            self._placeholders.pop(row.select, None)
        self.supply_rows = []
        self.supplies_box.clear()
        for line, own in zip(lines, owns):
            self._add_supply_row(own, line)
        self._after_supplies_change()

    def _after_supplies_change(self) -> None:
        """Markers by index, **Agregar insumo** below 10, the list error cleared."""
        for index, row in enumerate(self.supply_rows):
            row.mark(index)
        self.add_supply_button.set_enabled(len(self.supply_rows) < SUPPLY_LINES_MAX)
        self.supplies_error.text = ""
        self.supplies_error.set_visibility(False)

    def _on_add_supply(self) -> None:
        """**Agregar insumo** (not mutating): an empty line with the active supplies and `Otro`."""
        if len(self.supply_rows) >= SUPPLY_LINES_MAX:
            return
        self._add_supply_row(None, SupplyLineForm())
        self._after_supplies_change()
        self._on_change(None)

    def _on_remove_supply(self, row: _SupplyRow) -> None:
        """A supply line's remove icon (not mutating); every line can be removed."""
        if row not in self.supply_rows:
            return
        self.supply_rows.remove(row)
        self._placeholders.pop(row.select, None)
        row.container.delete()
        self._after_supplies_change()
        self._on_change(None)

    # --- Labour (D30) ---

    def _build_labour(self) -> None:
        """**Mano de obra**: the title and one block per item."""
        with ui.column().classes("w-full gap-1").mark("job-labour"):
            ui.label(messages.JOB_LABOUR).classes("text-subtitle2")
            for item in LABOUR_ITEMS:
                self.labour[item] = self._labour_block(item)

    def _labour_block(self, item: str) -> _LabourBlock:
        ui.label(_LABOUR_TITLES[item]).classes("text-caption text-grey-8")
        mode = ui.toggle(_LABOUR_MODES, value=NO).props("no-caps").mark(f"job-{item}-mode")
        with ui.column().classes("w-full gap-0") as fixed:
            amount = ui.input(messages.LABOUR_AMOUNT).classes("w-full").mark(f"job-{item}-amount")
            amount_helper = ui.label().classes(_HELPER).mark(f"job-{item}-amount-helper")
        with ui.column().classes("w-full gap-0") as hourly:
            with ui.row().classes("w-full no-wrap items-start gap-4"):
                with ui.column().classes("col gap-0"):
                    rate = ui.input(messages.LABOUR_RATE).classes("w-full").mark(f"job-{item}-rate")
                    rate_helper = ui.label().classes(_HELPER).mark(f"job-{item}-rate-helper")
                with ui.column().classes("col gap-0"):
                    minutes = ui.input(messages.LABOUR_MINUTES).classes("w-full").mark(
                        f"job-{item}-minutes"
                    )
                    minutes_helper = ui.label().classes(_HELPER).mark(f"job-{item}-minutes-helper")
            total = ui.label().classes(_HELPER).mark(f"job-{item}-total")
        block = _LabourBlock(
            item, mode, fixed, amount, amount_helper, hourly, rate, rate_helper, minutes,
            minutes_helper, total,
        )
        mode.on_value_change(lambda: self._on_labour_mode(block))
        for element in (amount, rate, minutes):
            element.on_value_change(lambda _, element=element: self._on_change(element))
        return block

    def _on_labour_mode(self, block: _LabourBlock) -> None:
        """A labour mode switch (not mutating): the first switch to `Por hora` with an
        empty `Tarifa ($/h)` pre-fills the labour rate variable read on open."""
        if self._opening:
            return
        rate_empty = not (block.rate.value or "").strip()
        if block.mode.value == HOURLY and rate_empty and not block.prefilled:
            block.prefilled = True
            if self.variables is not None:
                block.rate.value = format_int(self.variables.labour_rate_per_hour)
        self._on_change(None)

    def _supply_catalog(self) -> list[SupplyOption]:
        """Every supply row a line may name: the job's own ones and the active ones."""
        return [*self.supply_owns.values(), *self.supplies]

    def _date_input(self) -> ui.input:
        """`Fecha de impresión`: `dd/mm/aaaa` text with a date picker (Quasar mask `DD/MM/YYYY`)."""
        with ui.input(messages.JOB_DATE).classes("col").mark("job-date") as field:
            with ui.menu().props("no-parent-event") as menu:
                ui.date(mask="DD/MM/YYYY").bind_value(field)
            with field.add_slot("append"):
                ui.icon("event").classes("cursor-pointer").on("click", menu.open)
        return field

    def _build_preview(self) -> None:
        self.preview_values: dict[str, ui.label] = {}
        with ui.element("div").classes("gap-x-6 gap-y-1 q-mt-sm").style(
            "display: grid; grid-template-columns: auto auto; justify-content: start"
        ).mark("job-preview"):
            for label, marker in _PREVIEW_MARKERS.items():
                ui.label(label)
                self.preview_values[label] = ui.label().classes("text-right text-weight-medium").mark(
                    marker
                )
                if label == messages.PREVIEW_COST:
                    self.preview_margin = ui.label().classes(_HELPER).style(
                        "grid-column: 1 / -1"
                    ).mark("job-preview-margin")
        self.preview_hint = ui.label(messages.PREVIEW_HINT).classes(_HELPER).mark(
            "job-preview-hint"
        )

    # --- Form state ---

    def _error_inputs(self) -> dict[str, Any]:
        return {
            "part_name": self.part,
            "printer_id": self.printer,
            "printed_at": self.date,
            "failure_reason": self.reason,
            "notes": self.notes,
        }

    def form(self) -> JobForm:
        """The modal's current values."""
        return JobForm(
            part_name=self.part.value or "",
            printer_id=self.printer.value,
            lines=tuple(row.value() for row in self.rows),
            supplies=tuple(row.value() for row in self.supply_rows),
            design=self.labour["design"].value(),
            postprocess=self.labour["postprocess"].value(),
            minutes=self.time.minutes_text(),
            date=self.date.value or "",
            status=self.status.value or OK,
            failure_reason=self.reason.value or "",
            notes=self.notes.value or "",
        )

    def is_dirty(self) -> bool:
        """Any text, selector, status, the date, the filament lines (as a list of
        filament and grams text) or the supply lines (`SupplyLineForm`) differ
        from their opening value, or an image is pending, or **Quitar imagen**
        is pending (D17)."""
        return self.form() != self.opened or self.image.state.is_changed()

    def _set_options(self) -> None:
        """Printer options, and each line's: the active filaments (supplies, then `Otro`)
        plus its own."""
        pairs: list[tuple[ui.select, dict[Any, str]]] = [(self.printer, option_labels(self.printers))]  # type: ignore[arg-type]
        pairs += [
            (row.select, option_labels(selector_options(self.filaments, row.own)))  # type: ignore[arg-type]
            for row in self.rows
        ]
        pairs += [(row.select, self._supply_labels(row.own)) for row in self.supply_rows]
        for select, labels in pairs:
            value = select.value if select.value in labels else None
            select.set_options(labels, value=value)
            self._update_placeholder(select)

    def _catalog(self) -> list[FilamentOption]:
        """Every filament row a line may name: the job's own ones and the active ones."""
        return [*self.owns.values(), *self.filaments]

    def _update_placeholder(self, select: ui.select) -> None:
        """Show the placeholder (`display-value`) only while nothing is selected.

        Quasar's `QSelect` has no `placeholder` without `use-input`.
        """
        if select.value is None:
            select.props["display-value"] = self._placeholders[select]
        else:
            select.props.pop("display-value", None)

    def _fill(self, form: JobForm) -> None:
        self.part.value = form.part_name
        self.printer.value = form.printer_id
        self.time.fill(form.minutes)
        self.date.value = form.date
        self.status.value = form.status
        self.reason.value = form.failure_reason
        self.notes.value = form.notes
        self._opening = True
        try:
            for item, block in self.labour.items():
                block.fill(form.labour(item))
        finally:
            self._opening = False

    def show_errors(self, errors: dict[str, str]) -> None:
        """Each message under its input (any `printed_at` error under the date input),
        a line error under that line's field, a list error under `Filamentos` / `Insumos`."""
        for key, element in self._error_inputs().items():
            element.error = errors.get(key)
        self.time.show_errors(
            errors.get("print_time_minutes"),
            {k: v for k, v in errors.items() if k in SPLIT_ERROR_KEYS.values()},
        )
        for index, row in enumerate(self.rows):
            row.select.error = errors.get(line_key(index, "filament_id"))
            row.grams.error = errors.get(line_key(index, "grams_used"))
        self.filaments_error.text = errors.get(FILAMENTS, "")
        self.filaments_error.set_visibility(bool(self.filaments_error.text))
        for index, row in enumerate(self.supply_rows):
            row.select.error = errors.get(supply_key(index, "supply_id"))
            row.quantity.error = errors.get(supply_key(index, "quantity"))
            row.name.error = errors.get(supply_key(index, "name"))
            row.unit_cost.error = errors.get(supply_key(index, "unit_cost"))
        self.supplies_error.text = errors.get(SUPPLIES, "")
        self.supplies_error.set_visibility(bool(self.supplies_error.text))
        for block in self.labour.values():
            block.show_errors(errors)

    # --- Change handlers (not mutating) ---

    def _on_change(self, element: Any) -> None:
        """An input changed (`None`: a line was added or removed)."""
        if element is not None:
            element.error = None
        if isinstance(element, ui.select):
            self._update_placeholder(element)
        for row in self.rows:
            row.helper.text = grams_helper(row.grams.value or "")
            row.hint.text = grams_hint(row.grams.value or "")
        self.time.refresh_helper()
        for row in self.supply_rows:
            row.otro.set_visibility(row.select.value == OTRO)
            row.unit_cost_helper.text = money_helper(row.unit_cost.value or "")
            row.total.text = supply_total_text(row.value(), self.loaded, self._supply_catalog())
        for block in self.labour.values():
            block.refresh()
        self.refresh_preview()
        self._sync_save_button()

    def _on_time_input(self, element: ui.input) -> None:
        """A typed print time: as any input (a split field's edit cleared both errors)."""
        self._on_change(element)

    def _on_time_convert(self, _old: tuple[ui.input, ...], _new: tuple[ui.input, ...]) -> None:
        """An accepted toggle: errors cleared, new ones show on **Guardar**."""
        self._on_change(None)

    def _on_status_change(self) -> None:
        self.reason.set_visibility(self.status.value == FAILED)
        self.refresh_preview()
        self._sync_save_button()

    def _sync_save_button(self) -> None:
        """D20: in the edit modal **Guardar** is enabled only while the form is dirty
        and no save is in flight; the create modal keeps it enabled."""
        create = self.loaded is None
        self.save_button.set_enabled(
            create or (self.is_dirty() and not self.save_guard.in_flight)
        )

    def refresh_preview(self) -> None:
        costs = (
            None
            if self.variables is None
            else preview_costs(
                self.form(),
                self.loaded,
                self.printers,
                self._catalog(),
                self.variables,
                self._supply_catalog(),
            )
        )
        for label, text in preview_texts(costs).items():
            self.preview_values[label].text = text
        if costs is not None:
            margin: int | None = costs.error_margin_percent_snapshot
        elif self.variables is not None:
            margin = preview_margin(self.form(), self.loaded, self.variables)
        else:
            margin = None
        self.preview_margin.text = "" if margin is None else margin_text(margin)
        self.preview_margin.set_visibility(margin is not None)
        if costs is not None:
            self.preview_hint.set_visibility(False)
            return
        self.preview_hint.text = preview_hint(
            self.form(), self.printers, self._catalog(), self.loaded, self._supply_catalog()
        )
        self.preview_hint.set_visibility(True)

    # --- Opening (not mutating) ---

    def _open(self, loaded: LoadedJob | None, form: JobForm) -> None:
        self.loaded = loaded
        self.title.text = messages.NEW_JOB if loaded is None else messages.EDIT_JOB
        self.printer.set_value(None)
        self._set_options()
        owns = [None] * len(form.lines) if loaded is None else [
            self.owns.get(filament_id) for filament_id in loaded.filament_ids
        ]
        self._set_lines(form.lines, owns)
        supply_owns = [
            self.supply_owns.get(line.supply_id) if isinstance(line.supply_id, int) else None
            for line in form.supplies
        ]
        self._set_supply_lines(form.supplies, supply_owns)
        self.time.load_mode()
        self._fill(form)
        self.show_errors({})
        self._on_status_change()
        self._on_change(self.part)
        self.opened = self.form()
        if loaded is None:
            self.image.open(None, None)
        else:
            self.image.open(loaded.id, loaded.image_path)
        self._sync_save_button()  # after `opened` and the image state are set
        self.dialog.open()

    def open_create(self) -> None:
        """**Nueva impresión**: defaults per §5 (single active item preselected, `OK`, now)."""
        try:
            self._use_options(_read_options())
        except Exception:
            logger.exception("Reading the job modal options failed")
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        settings = get_settings()
        self._open(None, new_form(self.printers, self.filaments, clock.now(), settings.timezone))

    def open_edit(self, job_id: int) -> None:
        """**Editar**: the job read again; `NOT_FOUND` and a list reload if it no longer exists."""
        with self.dialog:  # stable slot: the reload deletes the clicked row button
            try:
                with db_session() as db:
                    loaded = LoadedJob.from_model(job_service.get_job(db, job_id))
                self._use_options(_read_options(loaded))
            except NotFoundError:
                self._job_not_found()
                return
            except Exception:
                logger.exception("Reading print job %d failed", job_id)
                ui.notify(messages.UNEXPECTED_ERROR, type="negative")
                return
            self._open(loaded, form_from_job(loaded, get_settings().timezone))

    def _use_options(self, options: _Options) -> None:
        self.printers, self.filaments, self.owns = options.printers, options.filaments, options.owns
        self.supplies, self.supply_owns = options.supplies, options.supply_owns
        self.variables = options.variables

    def _job_not_found(self) -> None:
        self.dialog.close()
        self.reload_list()
        ui.notify(messages.NOT_FOUND, type="negative")

    # --- Saving (mutating) ---

    async def _on_save(self) -> None:
        if not self.dialog.value:  # a queued click after the modal closed
            return
        await self.save_guard.run(self.save)
        self._sync_save_button()  # the guard's `finally` re-enabled the button

    @require_user
    async def save(self) -> None:
        if not self.dialog.value:
            return
        loaded = self.loaded
        timezone = get_settings().timezone
        if loaded is None:
            result = build_job_input(self.form(), timezone)
        else:
            result = diff_job_form(loaded, self.form(), self.opened, timezone)
        errors = dict(result.errors)
        split = self.time.split_errors(require=True)
        if split:  # the UI checks of the split pair replace the schema's
            errors.pop("print_time_minutes", None)
            errors.update({SPLIT_ERROR_KEYS[k]: v for k, v in split.items()})
        self.show_errors(errors)
        if errors:
            return
        image_intent, image_data = self.image.state.to_service()
        payload = result.payload
        if payload is None:
            if (image_intent, image_data) == KEEP:
                self.dialog.close()  # edit with no change: no write, no notify
                return
            payload = PrintJobUpdate()  # only the image changes
        job_id = None if loaded is None else loaded.id
        try:
            saved_id = await run.io_bound(_save_job, job_id, payload, image_intent, image_data)
        except ValidationError as exc:
            self.show_errors(_validation_errors(exc))
            return
        except DomainError as exc:
            self._domain_error(exc)
            return
        except NotFoundError as exc:
            self._not_found(exc)
            return
        except Exception as exc:  # noqa: BLE001 - AC-ERR-05: never customer text in logs
            logger.error("Saving print job %s failed: %s", job_id or "(new)", type(exc).__name__)
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        self.dialog.close()  # inside the guarded action (§5 *No double submit*)
        if loaded is None and self.show_created is not None and isinstance(saved_id, int):
            message = self.show_created(saved_id)
            if message is not None:
                ui.notify(message, type="positive")
            return
        if self.reload_list():
            ui.notify(messages.JOB_CREATED if loaded is None else messages.JOB_SAVED, type="positive")

    def _field_key(self, field: str | None, index: int | None) -> str | None:
        """The error key of a service error's field (a line field needs its line index)."""
        if field in _LINE_FIELDS:
            return line_key(index, field) if index is not None and index < len(self.rows) else None
        if field in _SUPPLY_FIELDS:
            in_range = index is not None and index < len(self.supply_rows)
            return supply_key(index, field) if in_range else None  # type: ignore[arg-type]
        known = field in self._error_inputs() or field == "print_time_minutes"
        return field if known else None

    def _domain_error(self, exc: DomainError) -> None:
        message = messages.ERROR_MESSAGES.get(exc.code, messages.UNEXPECTED_ERROR)
        key = self._field_key(exc.field, exc.index)
        if exc.field == "image":  # the pending image stays, so it can be removed
            self.image.show_error(message)
        elif key is not None:
            self.show_errors({key: message})
        else:
            ui.notify(message, type="negative")

    def _not_found(self, exc: NotFoundError) -> None:
        """A referenced printer, filament or supply is gone: the message under it, the
        options re-read; else the job itself is gone."""
        key = self._field_key(exc.loc, exc.index)
        if exc.loc not in ("printer_id", "filament_id", "supply_id") or key is None:
            self._job_not_found()
            return
        try:
            self._use_options(_read_options(self.loaded))
        except Exception:
            logger.exception("Reading the job modal options failed")
        self._set_options()
        self.refresh_preview()
        self.show_errors({key: messages.NOT_FOUND})


def _validation_errors(exc: ValidationError) -> dict[str, str]:
    errors: dict[str, str] = {}
    for error in exc.errors():
        name = error_key(error["loc"])
        if name is not None and name not in errors:
            errors[name] = messages.validation_message(error)
    return errors
