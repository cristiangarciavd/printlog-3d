"""The `/calculator` form state, validation and result texts (spec §5 `/calculator`, D32).

No NiceGUI import: the page (`ui/calculator.py`) keeps the input texts in a
`CalculatorForm`; `validate()` parses them (es-AR, `ui/parsing.py`) and
validates a `CalculatorInput`, and `result_texts()` formats the
`compute_piece_costs()` result. No arithmetic on amounts happens here.

Supply lines and labour items use the job modal's form values
(`SupplyLineForm`, `LabourForm`) and parsers (`ui/job_form.py`), so their
texts, bounds and errors are the job modal's. The commission is validated on
its own: an invalid commission blanks only the `Con comisión` column (D32
default 4).
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import TypeAdapter, ValidationError

from printlog.schemas.calculator import CalculatorInput, CommissionPercent
from printlog.schemas.printer import USEFUL_LIFE_HOURS_DEFAULT
from printlog.services.pricing import (
    TIER_FACTORS,
    CostVariables,
    PieceCosts,
    compute_piece_costs,
)
from printlog.ui import messages
from printlog.ui.formatting import format_ars, format_int
from printlog.ui.job_form import (
    FILAMENTS,
    LABOUR_ITEMS,
    SUPPLIES,
    FilamentOption,
    LabourForm,
    PrinterOption,
    SupplyLineForm,
    _parse_labour,
    _parse_supplies,
    error_key,
    line_key,
)
from printlog.ui.parsing import NumberParseError, parse_decimal, parse_int

COMMISSION = "commission_percent"
"""Error key of `Comisión de venta (%)`."""

_COMMISSION = TypeAdapter(CommissionPercent)

# The scalar inputs: schema field -> (`CalculatorForm` attribute, parser).
SCALAR_FIELDS: dict[str, tuple[str, Callable[[str], Any]]] = {
    "print_time_minutes": ("minutes", parse_int),
    "power_watts": ("power", parse_int),
    "spare_parts_cost": ("spare_parts", parse_decimal),
    "useful_life_hours": ("useful_life", parse_int),
    "kwh_cost": ("kwh", parse_decimal),
    "error_margin_percent": ("margin", parse_int),
}
LINE_FIELDS: dict[str, tuple[str, Callable[[str], Any]]] = {
    "grams_used": ("grams", parse_decimal),
    "price_per_kg": ("price", parse_decimal),
}

# Result markers (§5 `/calculator` *Markers*), in display order.
RESULT_ROWS: tuple[tuple[str, str], ...] = (
    ("calc-material", messages.CALC_MATERIAL),
    ("calc-electricity", messages.CALC_ELECTRICITY),
    ("calc-wear", messages.CALC_WEAR),
    ("calc-error-margin", messages.CALC_ERROR_MARGIN),
    ("calc-production", messages.PREVIEW_COST),
    ("calc-supplies", messages.PREVIEW_SUPPLIES),
    ("calc-labour", messages.PREVIEW_LABOUR),
    ("calc-total", messages.PREVIEW_TOTAL),
)
TIER_COLUMNS = ("price", "profit", "commission")


def tier_marker(factor: int, column: str) -> str:
    """`calc-tier-2-price`, `calc-tier-5-commission`, ..."""
    return f"calc-tier-{factor}-{column}"


@dataclass(frozen=True)
class CalcLine:
    """One filament line: the select value (a filament id, `OTRO` or `None`) and two texts."""

    filament: int | str | None = None
    grams: str = ""
    price: str = ""


@dataclass(frozen=True)
class CalculatorForm:
    """Every input of the page as typed (selects as their value)."""

    lines: tuple[CalcLine, ...] = (CalcLine(),)
    minutes: str = ""
    printer: int | None = None
    power: str = ""
    spare_parts: str = ""
    useful_life: str = ""
    kwh: str = ""
    margin: str = ""
    supplies: tuple[SupplyLineForm, ...] = ()
    design: LabourForm = LabourForm()
    postprocess: LabourForm = LabourForm()
    commission: str = ""


def printer_texts(printer: PrinterOption) -> dict[str, str]:
    """A picked printer's pre-fill, es-AR text by `CalculatorForm` attribute."""
    return {
        "power": format_int(printer.power_watts),
        "spare_parts": format_int(printer.spare_parts_cost),
        "useful_life": format_int(printer.useful_life_hours),
    }


def opening_form(
    printers: Sequence[PrinterOption],
    filaments: Sequence[FilamentOption],
    variables: CostVariables,
) -> CalculatorForm:
    """The state the page opens with (and **Limpiar** restores).

    One line (the only active filament preselected with its price), the only
    active printer preselected with its values (else `Vida útil (h)` `5.000`),
    kWh and margin from the variables.
    """
    line = CalcLine()
    if len(filaments) == 1:
        line = CalcLine(filaments[0].id, price=format_int(filaments[0].price_per_kg))
    printer: dict[str, Any] = {"useful_life": format_int(USEFUL_LIFE_HOURS_DEFAULT)}
    if len(printers) == 1:
        printer = {"printer": printers[0].id, **printer_texts(printers[0])}
    return CalculatorForm(
        lines=(line,),
        kwh=format_int(variables.kwh_cost),
        margin=format_int(variables.error_margin_percent),
        **printer,
    )


@dataclass
class CalcResult:
    """`errors` by error key (`print_time_minutes`, `filaments.0.grams_used`,
    `supplies.0.quantity`, `design.amount`, `commission_percent`), the costs when
    every input but the commission is valid, and whether the commission is valid
    (else `costs` holds commission `0` and `Con comisión` shows `—`)."""

    errors: dict[str, str] = field(default_factory=dict)
    costs: PieceCosts | None = None
    commission_valid: bool = True

    @property
    def hint(self) -> str:
        """The hint under a result without costs: the first incomplete group decides,
        production, then supplies, then labour (§5 *The `—` state*)."""
        groups = {key.split(".")[0] for key in self.errors}
        if groups & ({FILAMENTS} | set(SCALAR_FIELDS)):
            return messages.CALC_PRODUCTION_HINT
        if SUPPLIES in groups:
            return messages.PREVIEW_SUPPLIES_HINT
        if groups & set(LABOUR_ITEMS):
            return messages.PREVIEW_LABOUR_HINT
        return messages.CALC_PRODUCTION_HINT


def _parse_into(
    data: dict[str, Any], key: str, name: str, text: str, parse: Callable[[str], Any],
    errors: dict[str, str],
) -> None:
    """Put the parsed `text` in `data[name]`; an empty text is left out (`missing`)."""
    if not text.strip():
        return
    try:
        data[name] = parse(text)
    except NumberParseError as exc:
        errors[key] = exc.message


def _commission(text: str, errors: dict[str, str]) -> int | None:
    """The commission (empty means `0`), or `None` with its error in `errors`."""
    if not text.strip():
        return 0
    try:
        return _COMMISSION.validate_python(parse_int(text))
    except NumberParseError as exc:
        errors[COMMISSION] = exc.message
    except ValidationError as exc:
        error = exc.errors()[0]
        errors[COMMISSION] = messages.validation_message({**error, "loc": (COMMISSION,)})
    return None


def validate(form: CalculatorForm, supply_costs: Mapping[int, int] | None = None) -> CalcResult:
    """Parse and validate the form; the costs come only from `compute_piece_costs()`.

    `supply_costs` is the active catalog's unit cost by supply id (a catalog
    line counts at its current cost).
    """
    errors: dict[str, str] = {}
    data: dict[str, Any] = {}
    for name, (attr, parse) in SCALAR_FIELDS.items():
        _parse_into(data, name, name, getattr(form, attr), parse, errors)
    lines = []
    for index, line in enumerate(form.lines):
        values: dict[str, Any] = {}
        for name, (attr, parse) in LINE_FIELDS.items():
            _parse_into(values, line_key(index, name), name, getattr(line, attr), parse, errors)
        lines.append(values)
    data["filaments"] = lines
    data["supplies"] = _parse_supplies(form, errors)  # type: ignore[arg-type]  # reads `.supplies`
    for item in LABOUR_ITEMS:
        data[item] = _parse_labour(getattr(form, item), item, errors)
    commission = _commission(form.commission, errors)
    commission_valid = commission is not None
    try:
        payload = CalculatorInput.model_validate(data)
    except ValidationError as exc:
        for error in exc.errors():
            key = error_key(error["loc"])
            if key is not None and key not in errors:
                errors[key] = messages.validation_message(error)
        return CalcResult(errors, commission_valid=commission_valid)
    if set(errors) - {COMMISSION}:
        return CalcResult(errors, commission_valid=commission_valid)
    payload = payload.model_copy(update={"commission_percent": commission or 0})
    costs = compute_piece_costs(payload.to_piece_inputs(supply_costs))
    return CalcResult(errors, costs, commission_valid)


def result_texts(costs: PieceCosts | None, commission_valid: bool = True) -> dict[str, str]:
    """Each result marker's text: money as `$ 1.600`, or `—` for every amount
    (only for the `Con comisión` column while the commission is invalid)."""
    texts: dict[str, str] = {}
    values: dict[str, int | None] = dict.fromkeys((m for m, _ in RESULT_ROWS), None)
    if costs is not None:
        values = {
            "calc-material": costs.material,
            "calc-electricity": costs.electricity,
            "calc-wear": costs.wear,
            "calc-error-margin": costs.error_margin,
            "calc-production": costs.production_cost,
            "calc-supplies": costs.supplies_cost,
            "calc-labour": costs.labour_cost,
            "calc-total": costs.total_cost,
        }
        for tier in costs.tiers:
            values[tier_marker(tier.factor, "price")] = tier.price
            values[tier_marker(tier.factor, "profit")] = tier.profit
            values[tier_marker(tier.factor, "commission")] = (
                tier.price_with_commission if commission_valid else None
            )
    for factor in TIER_FACTORS:
        for column in TIER_COLUMNS:
            values.setdefault(tier_marker(factor, column), None)
    for marker, value in values.items():
        texts[marker] = messages.NO_VALUE if value is None else format_ars(value)
    return texts

