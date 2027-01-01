"""The `/calculator` page (spec §5 `/calculator`, decision D32).

A what-if calculator for one piece: the same cost model as a job, through
`pricing.compute_piece_costs()` (`ui/calculator_form.py`); nothing is saved.
On load it reads the active printers, filaments and supplies and the
variables in one short session; after that no handler touches the database: none writes, none
is `@require_user`, there is no `InFlightGuard`, and nothing is logged. A
reload drops every input (D32 decision 3).

Markers (line `i` 0-based): `calc-filament_id-{i}`, `calc-grams-{i}`,
`calc-grams-helper-{i}`, `calc-grams-hint-{i}`, `calc-price-{i}`,
`calc-price-helper-{i}`, `calc-filament-remove-{i}`, `calc-filament-add`;
`calc-time-mode`, `calc-time-hours`, `calc-time-minutes`, `calc-minutes`,
`calc-minutes-helper` (the print time, D33, `ui/print_time.py`); `calc-printer`, `calc-power`,
`calc-spare-parts` (+ `-helper`), `calc-useful-life`, `calc-wear-helper`,
`calc-kwh` (+ `-helper`), `calc-margin` (+ `-helper`); `calc-supply_id-{i}`,
`calc-supply-quantity-{i}`, `calc-supply-name-{i}`, `calc-supply-unit_cost-{i}`,
`calc-supply-total-{i}`, `calc-supply-remove-{i}`, `calc-supply-add`;
`calc-{item}-mode`, `calc-{item}-amount`, `calc-{item}-rate`,
`calc-{item}-minutes`, `calc-{item}-total` (`{item}` = `design`,
`postprocess`); `calc-commission` (+ `-helper`); the result
(`ui/calculator_form.RESULT_ROWS`, `calc-tier-{k}-{price|profit|commission}`),
`calc-hint`, `calc-clear`. Lines are marked again after a removal (`.mark()`
replaces markers).

**Insumos** and **Mano de obra** reuse the job modal's row and block
(`_SupplyRow`, `_LabourBlock`, `ui/job_modal.py`) with `calc-` markers.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from nicegui import ui
from starlette.responses import RedirectResponse

from printlog.database import db_session
from printlog.schemas.print_job import FILAMENT_LINES_MAX, SUPPLY_LINES_MAX
from printlog.services import filament as filament_service
from printlog.services import printer as printer_service
from printlog.services import supply as supply_service
from printlog.services import variables as variables_service
from printlog.services.pricing import TIER_FACTORS, CostVariables
from printlog.ui import layout, messages
from printlog.ui.auth_guard import LOGIN_PATH, check_current_session
from printlog.ui.calculator_form import (
    COMMISSION,
    RESULT_ROWS,
    CalcLine,
    CalculatorForm,
    opening_form,
    printer_texts,
    result_texts,
    tier_marker,
    validate,
)
from printlog.ui.catalogs import wear_hint
from printlog.ui.formatting import format_int
from printlog.ui.job_form import (
    FIXED,
    HOURLY,
    LABOUR_ITEMS,
    NO,
    OTRO,
    FilamentOption,
    PrinterOption,
    SupplyOption,
    labour_key,
    line_key,
    option_labels,
    supply_key,
    supply_total_text,
)
from printlog.ui.job_modal import _LabourBlock, _SupplyRow
from printlog.ui.parsing import grams_helper, grams_hint, money_helper
from printlog.ui.print_time import PrintTimeInput
from printlog.ui.variables_section import percent_helper

CALCULATOR_PATH = "/calculator"

_HELPER = "text-caption text-grey-7"
_SECTION = "text-subtitle1 text-weight-medium"
_AMOUNT = "text-right text-weight-medium"
# A long amount wraps inside its cell, never overflows the card (§5 *Resultado*).
_WRAP = "overflow-wrap: anywhere; min-width: 0"


@dataclass(frozen=True)
class _Options:
    printers: list[PrinterOption]
    filaments: list[FilamentOption]
    variables: CostVariables
    supplies: list[SupplyOption] = field(default_factory=list)


_LABOUR_TITLES = {"design": messages.LABOUR_DESIGN, "postprocess": messages.LABOUR_POSTPROCESS}
_LABOUR_MODES = {
    NO: messages.LABOUR_NO, FIXED: messages.LABOUR_FIXED, HOURLY: messages.LABOUR_HOURLY
}


def _read_options() -> _Options:
    """Active printers, filaments and supplies (catalog order) and the variables, in one session."""
    with db_session() as db:
        printers = [
            PrinterOption.from_model(p) for p in printer_service.list_printers(db, active_only=True)
        ]
        filaments = [
            FilamentOption.from_model(f)
            for f in filament_service.list_filaments(db, active_only=True)
        ]
        supplies = [
            SupplyOption.from_model(s) for s in supply_service.list_supplies(db, active_only=True)
        ]
        variables = variables_service.get_variables(db)
    return _Options(printers, filaments, variables, supplies)


@dataclass(eq=False)
class _LineRow:
    container: ui.row
    select: ui.select
    grams: ui.input
    grams_helper: ui.label
    grams_hint: ui.label
    price: ui.input
    price_helper: ui.label
    remove: ui.button

    def mark(self, index: int) -> None:
        self.select.mark(f"calc-filament_id-{index}")
        self.grams.mark(f"calc-grams-{index}")
        self.grams_helper.mark(f"calc-grams-helper-{index}")
        self.grams_hint.mark(f"calc-grams-hint-{index}")
        self.price.mark(f"calc-price-{index}")
        self.price_helper.mark(f"calc-price-helper-{index}")
        self.remove.mark(f"calc-filament-remove-{index}")

    def value(self) -> CalcLine:
        return CalcLine(self.select.value, self.grams.value or "", self.price.value or "")


class CalculatorPage:
    """The inputs, the live **Resultado** card and **Limpiar**."""

    def __init__(self, options: _Options) -> None:
        self.printers = {p.id: p for p in options.printers}
        self.filaments = {f.id: f for f in options.filaments}
        self.filament_labels: dict[Any, str] = {
            **option_labels(options.filaments),  # type: ignore[arg-type]
            OTRO: messages.CALC_OTRO,
        }
        self.opening = opening_form(options.printers, options.filaments, options.variables)
        self.supplies = options.supplies
        self.supply_costs = {s.id: s.unit_cost for s in options.supplies}
        self.supply_labels: dict[Any, str] = {
            **option_labels(options.supplies),  # type: ignore[arg-type]
            OTRO: messages.SUPPLY_OTRO,
        }
        self.labour_rate = options.variables.labour_rate_per_hour
        self.rows: list[_LineRow] = []
        self.supply_rows: list[_SupplyRow] = []
        self.labour: dict[str, _LabourBlock] = {}
        self._placeholders: dict[ui.select, str] = {}
        # Inputs edited at least once: only they show an error (§5 *Bounds*).
        self._touched: set[int] = set()
        self._filling = False
        with ui.column().classes("w-full q-pa-md gap-2"):
            ui.label(messages.NAV_CALCULATOR).classes("text-h5")
            ui.label(messages.CALC_HINT).classes("text-grey-8")
            with ui.row().classes("w-full no-wrap items-start gap-6"):
                with ui.column().classes("col gap-4"):
                    self._build_filaments()
                    self._build_time()
                    self._build_printer(options)
                    self._build_supplies()
                    self._build_labour()
                    self._build_commission()
                self._build_result()
        self._fill(self.opening)

    # --- Building ---

    def _input(self, label: str, marker: str) -> ui.input:
        # No auto validation: it would clear the error the change handler just set.
        element = ui.input(label).classes("w-full").without_auto_validation().mark(marker)
        element.on_value_change(lambda: self._on_input(element))
        return element

    def _select(
        self, options: dict[Any, str], label: str, placeholder: str,
        on_change: Callable[[], None],
    ) -> ui.select:
        select = ui.select(options, label=label).classes("w-full").props("stack-label")
        self._placeholders[select] = placeholder
        self._update_placeholder(select)
        select.on_value_change(on_change)
        return select

    def _build_filaments(self) -> None:
        with ui.card().classes("w-full"):
            ui.label(messages.CALC_FILAMENTS).classes(_SECTION)
            self.lines_box = ui.column().classes("w-full gap-1")
            self.add_button = ui.button(
                messages.ADD_FILAMENT, icon="add", on_click=self._on_add_line
            ).props("flat dense no-caps").mark("calc-filament-add")

    def _add_row(self) -> _LineRow:
        """An empty line at the end of the list (marked by the caller)."""
        with self.lines_box, ui.row().classes("w-full no-wrap items-start gap-4") as container:
            with ui.column().classes("col gap-0"):
                select = ui.select(
                    self.filament_labels, label=messages.HEADER_FILAMENT
                ).classes("w-full").props("stack-label")
            with ui.column().classes("col gap-0"):
                grams = ui.input(messages.JOB_GRAMS).classes("w-full").without_auto_validation()
                helper = ui.label().classes(_HELPER)
                hint = ui.label().classes("text-caption text-warning")
            with ui.column().classes("col gap-0"):
                price = ui.input(messages.FILAMENT_PRICE).classes("w-full").without_auto_validation()
                price_helper = ui.label().classes(_HELPER)
            remove = ui.button(icon="close").props(
                f'flat round dense aria-label="{messages.REMOVE_FILAMENT}"'
            ).classes("q-mt-sm")
            remove.tooltip(messages.REMOVE_FILAMENT)
        row = _LineRow(container, select, grams, helper, hint, price, price_helper, remove)
        self._placeholders[select] = messages.CHOOSE_FILAMENT
        self._update_placeholder(select)
        select.on_value_change(lambda: self._on_filament(row))
        grams.on_value_change(lambda: self._on_input(grams))
        price.on_value_change(lambda: self._on_input(price))
        remove.on_click(lambda: self._on_remove_line(row))
        self.rows.append(row)
        return row

    def _build_time(self) -> None:
        with ui.card().classes("w-full"):
            self.time = PrintTimeInput("calc", _SECTION, self._on_input, self._on_time_convert)
        self.time.load_mode()

    def _build_printer(self, options: _Options) -> None:
        with ui.card().classes("w-full"):
            ui.label(messages.CALC_PRINTER_AND_POWER).classes(_SECTION)
            self.printer = self._select(
                option_labels(options.printers),  # type: ignore[arg-type]
                messages.HEADER_PRINTER,
                messages.CHOOSE_PRINTER,
                self._on_printer,
            ).props("clearable").mark("calc-printer")
            with ui.row().classes("w-full no-wrap items-start gap-4"):
                with ui.column().classes("col gap-0"):
                    self.power = self._input(messages.PRINTER_POWER, "calc-power")
                with ui.column().classes("col gap-0"):
                    self.spare_parts = self._input(messages.PRINTER_SPARE_PARTS, "calc-spare-parts")
                    self.spare_parts_helper = ui.label().classes(_HELPER).mark(
                        "calc-spare-parts-helper"
                    )
                with ui.column().classes("col gap-0"):
                    self.useful_life = self._input(messages.PRINTER_USEFUL_LIFE, "calc-useful-life")
            self.wear_helper = ui.label().classes(_HELPER).mark("calc-wear-helper")
            with ui.row().classes("w-full no-wrap items-start gap-4"):
                with ui.column().classes("col gap-0"):
                    self.kwh = self._input(messages.VARIABLES_KWH, "calc-kwh")
                    self.kwh_helper = ui.label().classes(_HELPER).mark("calc-kwh-helper")
                with ui.column().classes("col gap-0"):
                    self.margin = self._input(messages.VARIABLES_MARGIN, "calc-margin")
                    self.margin_helper = ui.label().classes(_HELPER).mark("calc-margin-helper")

    def _build_supplies(self) -> None:
        """**Insumos** (D27, as the job modal): 0 to 10 lines, **Agregar insumo**."""
        with ui.card().classes("w-full"):
            ui.label(messages.JOB_SUPPLIES).classes(_SECTION)
            self.supplies_box = ui.column().classes("w-full gap-1")
            self.add_supply_button = ui.button(
                messages.ADD_SUPPLY, icon="add", on_click=self._on_add_supply
            ).props("flat dense no-caps").mark("calc-supply-add")

    def _add_supply_row(self) -> _SupplyRow:
        """An empty supply line at the end of the list (marked by the caller)."""
        with self.supplies_box, ui.column().classes("w-full gap-0") as container:
            with ui.row().classes("w-full no-wrap items-start gap-4"):
                with ui.column().classes("col gap-0"):
                    select = ui.select(
                        self.supply_labels, label=messages.JOB_SUPPLY
                    ).classes("w-full").props("stack-label")
                with ui.column().classes("gap-0").style("width: 9rem"):
                    quantity = ui.input(messages.JOB_SUPPLY_QUANTITY).classes(
                        "w-full"
                    ).without_auto_validation()
                    total = ui.label().classes(_HELPER)
                remove = ui.button(icon="close").props(
                    f'flat round dense aria-label="{messages.REMOVE_SUPPLY}"'
                ).classes("q-mt-sm")
                remove.tooltip(messages.REMOVE_SUPPLY)
            with ui.row().classes("w-full no-wrap items-start gap-4") as otro:
                name = ui.input(messages.SUPPLY_NAME).classes("col").without_auto_validation()
                with ui.column().classes("col gap-0"):
                    unit_cost = ui.input(messages.SUPPLY_UNIT_COST).classes(
                        "w-full"
                    ).without_auto_validation()
                    unit_cost_helper = ui.label().classes(_HELPER)
        row = _SupplyRow(
            None, container, select, quantity, total, otro, name, unit_cost, unit_cost_helper,
            remove,
        )
        self._placeholders[select] = messages.CHOOSE_SUPPLY
        self._update_placeholder(select)
        select.on_value_change(self._on_select)
        for element in (quantity, name, unit_cost):
            element.on_value_change(lambda _, element=element: self._on_input(element))
        remove.on_click(lambda: self._on_remove_supply(row))
        self.supply_rows.append(row)
        return row

    def _build_labour(self) -> None:
        """**Mano de obra** (D30, as the job modal): `Diseño` and `Posprocesado`."""
        with ui.card().classes("w-full"):
            ui.label(messages.JOB_LABOUR).classes(_SECTION)
            for item in LABOUR_ITEMS:
                self.labour[item] = self._labour_block(item)

    def _labour_block(self, item: str) -> _LabourBlock:
        ui.label(_LABOUR_TITLES[item]).classes("text-caption text-grey-8")
        mode = ui.toggle(_LABOUR_MODES, value=NO).props("no-caps").mark(f"calc-{item}-mode")
        with ui.column().classes("w-full gap-0") as fixed:
            amount = self._input(messages.LABOUR_AMOUNT, f"calc-{item}-amount")
            amount_helper = ui.label().classes(_HELPER).mark(f"calc-{item}-amount-helper")
        with ui.column().classes("w-full gap-0") as hourly:
            with ui.row().classes("w-full no-wrap items-start gap-4"):
                with ui.column().classes("col gap-0"):
                    rate = self._input(messages.LABOUR_RATE, f"calc-{item}-rate")
                    rate_helper = ui.label().classes(_HELPER).mark(f"calc-{item}-rate-helper")
                with ui.column().classes("col gap-0"):
                    minutes = self._input(messages.LABOUR_MINUTES, f"calc-{item}-minutes")
                    minutes_helper = ui.label().classes(_HELPER).mark(
                        f"calc-{item}-minutes-helper"
                    )
            total = ui.label().classes(_HELPER).mark(f"calc-{item}-total")
        block = _LabourBlock(
            item, mode, fixed, amount, amount_helper, hourly, rate, rate_helper, minutes,
            minutes_helper, total,
        )
        mode.on_value_change(lambda: self._on_labour_mode(block))
        return block

    def _build_commission(self) -> None:
        with ui.card().classes("w-full"):
            ui.label(messages.CALC_COMMISSION).classes(_SECTION)
            with ui.column().classes("w-full gap-0"):
                self.commission = self._input(messages.CALC_COMMISSION_INPUT, "calc-commission")
                self.commission_helper = ui.label().classes(_HELPER).mark(
                    "calc-commission-helper"
                )
            ui.label(messages.CALC_COMMISSION_HINT).classes(_HELPER)

    def _build_result(self) -> None:
        """**Resultado**: sticky while the inputs scroll (§5 *Layout*)."""
        self.values: dict[str, ui.label] = {}
        with ui.card().classes("gap-2").style(
            "position: sticky; top: 72px; width: 400px; flex-shrink: 0"
        ).mark("calc-result"):
            with ui.row().classes("w-full items-center no-wrap"):
                ui.label(messages.CALC_RESULT).classes(_SECTION)
                ui.space()
                ui.button(
                    messages.CALC_CLEAR, icon="restart_alt", on_click=self.clear
                ).props("flat dense no-caps").mark("calc-clear")
            with ui.element("div").classes("w-full gap-x-6 gap-y-1").style(
                "display: grid; grid-template-columns: auto minmax(0, 1fr)"
            ):
                for marker, label in RESULT_ROWS:
                    ui.label(label).classes(
                        "text-weight-bold" if marker in ("calc-production", "calc-total") else ""
                    )
                    self.values[marker] = ui.label().classes(_AMOUNT).style(_WRAP).mark(marker)
                    if marker == "calc-error-margin":
                        ui.label(messages.CALC_ROUNDING_NOTE).classes(_HELPER).style(
                            "grid-column: 1 / -1"
                        ).mark("calc-rounding-note")
            with ui.element("div").classes("w-full gap-x-4 gap-y-1 q-mt-sm").style(
                "display: grid; grid-template-columns: auto repeat(3, minmax(0, 1fr))"
            ).mark("calc-tiers"):
                ui.element("div")  # the tier column has no header (in-flow, AGENTS.md)
                for title in (messages.CALC_PRICE, messages.CALC_PROFIT, messages.CALC_WITH_COMMISSION):
                    ui.label(title).classes("text-right text-caption text-grey-8")
                for factor in TIER_FACTORS:
                    ui.label(f"{factor}x").classes("text-weight-medium")
                    for column in ("price", "profit", "commission"):
                        marker = tier_marker(factor, column)
                        self.values[marker] = ui.label().classes(_AMOUNT).style(_WRAP).mark(marker)
            self.hint = ui.label(messages.CALC_PRODUCTION_HINT).classes(_HELPER).mark("calc-hint")

    # --- State ---

    def form(self) -> CalculatorForm:
        return CalculatorForm(
            lines=tuple(row.value() for row in self.rows),
            minutes=self.time.minutes_text(),
            printer=self.printer.value,
            power=self.power.value or "",
            spare_parts=self.spare_parts.value or "",
            useful_life=self.useful_life.value or "",
            kwh=self.kwh.value or "",
            margin=self.margin.value or "",
            supplies=tuple(row.value() for row in self.supply_rows),
            design=self.labour["design"].value(),
            postprocess=self.labour["postprocess"].value(),
            commission=self.commission.value or "",
        )

    def _fill(self, form: CalculatorForm) -> None:
        """Set every input to `form` (on open and by **Limpiar**); clears the errors."""
        self._filling = True
        try:
            for row in self.rows:
                self._placeholders.pop(row.select, None)
            self.rows = []
            self.lines_box.clear()
            for line in form.lines:
                row = self._add_row()
                row.select.value = line.filament
                row.grams.value = line.grams
                row.price.value = line.price
            self._after_lines_change()
            self.time.fill(form.minutes)  # the mode is kept (D33)
            self.printer.value = form.printer
            self.power.value = form.power
            self.spare_parts.value = form.spare_parts
            self.useful_life.value = form.useful_life
            self.kwh.value = form.kwh
            self.margin.value = form.margin
            for row in self.supply_rows:
                self._placeholders.pop(row.select, None)
            self.supply_rows = []
            self.supplies_box.clear()
            self._after_supplies_change()
            for item, block in self.labour.items():
                block.fill(getattr(form, item))  # also forgets the rate pre-fill
            self.commission.value = form.commission
        finally:
            self._filling = False
        self._touched.clear()
        self.refresh()

    def _scalar_inputs(self) -> dict[str, ui.input]:
        return {
            "power_watts": self.power,
            "spare_parts_cost": self.spare_parts,
            "useful_life_hours": self.useful_life,
            "kwh_cost": self.kwh,
            "error_margin_percent": self.margin,
            COMMISSION: self.commission,
        }

    def _update_placeholder(self, select: ui.select) -> None:
        """The placeholder (`display-value`) only while nothing is selected."""
        if select.value is None:
            select.props["display-value"] = self._placeholders[select]
        else:
            select.props.pop("display-value", None)

    def refresh(self) -> None:
        """Helpers, the errors of edited inputs, and the live result."""
        for row in self.rows:
            self._update_placeholder(row.select)
            row.grams_helper.text = grams_helper(row.grams.value or "")
            row.grams_hint.text = grams_hint(row.grams.value or "")
            row.price_helper.text = money_helper(row.price.value or "")
        self._update_placeholder(self.printer)
        self.time.refresh_helper()
        self.spare_parts_helper.text = money_helper(self.spare_parts.value or "")
        self.wear_helper.text = wear_hint(self.spare_parts.value or "", self.useful_life.value or "")
        self.kwh_helper.text = money_helper(self.kwh.value or "")
        self.margin_helper.text = percent_helper(self.margin.value or "")
        self.commission_helper.text = percent_helper(self.commission.value or "")
        for supply in self.supply_rows:
            self._update_placeholder(supply.select)
            supply.otro.set_visibility(supply.select.value == OTRO)
            supply.unit_cost_helper.text = money_helper(supply.unit_cost.value or "")
            supply.total.text = supply_total_text(supply.value(), None, self.supplies)
        for block in self.labour.values():
            block.refresh()

        result = validate(self.form(), self.supply_costs)
        targets: dict[str, ui.input] = dict(self._scalar_inputs())
        for index, row in enumerate(self.rows):
            targets[line_key(index, "grams_used")] = row.grams
            targets[line_key(index, "price_per_kg")] = row.price
        for index, supply in enumerate(self.supply_rows):
            targets[supply_key(index, "quantity")] = supply.quantity
            targets[supply_key(index, "name")] = supply.name
            targets[supply_key(index, "unit_cost")] = supply.unit_cost
        for item, block in self.labour.items():
            targets[labour_key(item, "amount")] = block.amount
            targets[labour_key(item, "rate")] = block.rate
            targets[labour_key(item, "minutes")] = block.minutes
        for key, element in targets.items():
            shown = result.errors.get(key) if id(element) in self._touched else None
            if element.error != shown:
                element.error = shown
        time_touched = any(id(e) in self._touched for e in self.time.inputs())
        split = self.time.split_errors(require=True)
        self.time.show_errors(
            result.errors.get("print_time_minutes") if time_touched else None,
            split if time_touched else {},
        )
        for marker, text in result_texts(result.costs, result.commission_valid).items():
            self.values[marker].text = text
        self.hint.text = result.hint
        self.hint.set_visibility(result.costs is None)

    # --- Handlers (none touches the database) ---

    def _on_input(self, element: ui.input) -> None:
        if self._filling:
            return
        self._touched.add(id(element))
        self.refresh()

    def _on_time_convert(
        self, old: tuple[ui.input, ...], new: tuple[ui.input, ...]
    ) -> None:
        """An accepted toggle: the edited state of the old inputs carries over to the new
        ones, so an error shows at once (D33)."""
        edited = any(id(e) in self._touched for e in old)
        for element in (*old, *new):
            self._touched.discard(id(element))
        if edited:
            self._touched.update(id(e) for e in new)
        self.refresh()

    def _on_filament(self, row: _LineRow) -> None:
        """A picked filament writes its `$/kg` into `Precio ($/kg)`; `Otro` keeps the text."""
        if self._filling:
            return
        filament = self.filaments.get(row.select.value)  # type: ignore[arg-type]
        if filament is not None:
            row.price.value = format_int(filament.price_per_kg)
        self.refresh()

    def _on_printer(self) -> None:
        """A picked printer writes W, spare parts and useful life; clearing keeps them."""
        if self._filling:
            return
        printer = self.printers.get(self.printer.value)  # type: ignore[arg-type]
        if printer is not None:
            texts = printer_texts(printer)
            self.power.value = texts["power"]
            self.spare_parts.value = texts["spare_parts"]
            self.useful_life.value = texts["useful_life"]
        self.refresh()

    def _on_select(self) -> None:
        if not self._filling:
            self.refresh()

    def _on_labour_mode(self, block: _LabourBlock) -> None:
        """The first switch to `Por hora` with an empty `Tarifa ($/h)` pre-fills the
        labour rate variable read on open (as the job modal; **Limpiar** resets it)."""
        if self._filling:
            return
        rate_empty = not (block.rate.value or "").strip()
        if block.mode.value == HOURLY and rate_empty and not block.prefilled:
            block.prefilled = True
            self._filling = True  # a pre-fill is not an edit: no error shows for it
            try:
                block.rate.value = format_int(self.labour_rate)
            finally:
                self._filling = False
        self.refresh()

    def _after_supplies_change(self) -> None:
        """Markers by index, **Agregar insumo** below 10."""
        for index, row in enumerate(self.supply_rows):
            row.select.mark(f"calc-supply_id-{index}")
            row.quantity.mark(f"calc-supply-quantity-{index}")
            row.name.mark(f"calc-supply-name-{index}")
            row.unit_cost.mark(f"calc-supply-unit_cost-{index}")
            row.total.mark(f"calc-supply-total-{index}")
            row.remove.mark(f"calc-supply-remove-{index}")
        self.add_supply_button.set_enabled(len(self.supply_rows) < SUPPLY_LINES_MAX)

    def _on_add_supply(self) -> None:
        if len(self.supply_rows) >= SUPPLY_LINES_MAX:
            return
        self._add_supply_row()
        self._after_supplies_change()
        self.refresh()

    def _on_remove_supply(self, row: _SupplyRow) -> None:
        if row not in self.supply_rows:
            return
        self.supply_rows.remove(row)
        self._placeholders.pop(row.select, None)
        for element in (row.quantity, row.name, row.unit_cost):
            self._touched.discard(id(element))
        row.container.delete()
        self._after_supplies_change()
        self.refresh()

    def _after_lines_change(self) -> None:
        """Markers by index, remove icons while 2+ lines, **Agregar filamento** below 16."""
        for index, row in enumerate(self.rows):
            row.mark(index)
            row.remove.set_visibility(len(self.rows) >= 2)
        self.add_button.set_enabled(len(self.rows) < FILAMENT_LINES_MAX)

    def _on_add_line(self) -> None:
        if len(self.rows) >= FILAMENT_LINES_MAX:
            return
        self._add_row()
        self._after_lines_change()
        self.refresh()

    def _on_remove_line(self, row: _LineRow) -> None:
        if row not in self.rows or len(self.rows) < 2:
            return
        self.rows.remove(row)
        self._placeholders.pop(row.select, None)
        self._touched.discard(id(row.grams))
        self._touched.discard(id(row.price))
        row.container.delete()
        self._after_lines_change()
        self.refresh()

    def clear(self) -> None:
        """**Limpiar**: back to the opening state, no confirmation; reads nothing."""
        self._fill(self.opening)


async def calculator_page() -> RedirectResponse | None:
    user = await check_current_session()
    if user is None:  # the middleware already checked; a race with a revoke lands here
        return RedirectResponse(LOGIN_PATH, status_code=303)
    options = _read_options()
    layout.header()
    CalculatorPage(options)
    return None
