"""Job costs, snapshots, quote math and the es-AR number formatters (spec §4.1-§4.4).

This module is the only implementation of the cost and snapshot rules: the
job service's save path and the UI live preview both call
`compute_job_costs()`. It is pure (no DB, no settings, no OS locale) and
exact: each rounded value is one ceiling over a single integer numerator
(`divmod`), never a ceiling of a rounded intermediate (`_docs/lessons.md`
*Exact cost rounding*); monetary results are whole ARS `int`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, fields
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal, Protocol

from printlog.services.sorting import sort_key

if TYPE_CHECKING:
    from printlog.models.filament import Filament
    from printlog.models.print_job import PrintJob
    from printlog.models.printer import Printer
    from printlog.models.supply import Supply

_THOUSAND = Decimal("1000")
_HUNDRED = Decimal("100")
TIER_FACTORS = (2, 3, 4, 5)
"""The suggested-price multipliers (decision D29)."""

MULTIFILAMENT = "Multifilamento"
"""The `Filamento` summary of a job whose lines have different materials (ui.md §5)."""


SupplyInput = tuple[int | None, int, str | None, int | None]
"""`(supply_id, quantity, name, unit_cost)`: `supply_id` `None` is an **Otro** line."""


@dataclass(frozen=True)
class CostVariables:
    """The `cost_variables` row as plain values (§3.1, decision D30).

    Defined here, not with the variables service, so this module stays free
    of the ORM and Pydantic; `printlog.services.variables` re-exports it.
    """

    kwh_cost: int
    error_margin_percent: int
    labour_rate_per_hour: int


LabourMode = Literal["fixed", "hourly"]


@dataclass(frozen=True)
class LabourState:
    """One labour item (decision D30): **Monto fijo** (`amount`) or **Por hora**
    (`rate` ARS/h and `minutes`). **No** is `None` in `JobState`, not a `LabourState`."""

    mode: LabourMode
    amount: int | None = None
    rate: int | None = None
    minutes: int | None = None


@dataclass(frozen=True)
class JobState:
    """The merged final state of a job (never a partial `PATCH` body).

    `filament_lines` holds `(filament_id, grams_used)` per line, in order;
    `supply_lines` holds `(supply_id, quantity, name, unit_cost)` per line, in
    order (`name` and `unit_cost` are used only by an **Otro** line, D27);
    `design` and `postprocess` are the labour items (`None`: **No**, D30).
    """

    filament_lines: tuple[tuple[int, Decimal], ...]
    print_time_minutes: int
    status: Literal["OK", "FAILED"]
    printer_id: int
    supply_lines: tuple[SupplyInput, ...]
    design: LabourState | None = None
    postprocess: LabourState | None = None


@dataclass(frozen=True)
class FilamentLineCosts:
    """One line's input and snapshots; field names equal the `PrintJobFilament` columns."""

    filament_id: int
    grams_used: Decimal
    filament_label_snapshot: str
    filament_material_snapshot: str
    filament_color_snapshot: str
    filament_brand_snapshot: str
    filament_price_kg_snapshot: int


@dataclass(frozen=True)
class SupplyLineCosts:
    """One supply line's input and snapshots; field names equal the `PrintJobSupply` columns."""

    supply_id: int | None
    quantity: int
    name_snapshot: str
    unit_cost_snapshot: int


@dataclass(frozen=True)
class JobCosts:
    """Field names equal the `PrintJob` columns (and the `*_lines` the relationships)."""

    printer_name_snapshot: str
    printer_power_watts_snapshot: int
    printer_spare_parts_cost_snapshot: int
    printer_useful_life_hours_snapshot: int
    kwh_cost_snapshot: int
    error_margin_percent_snapshot: int
    filament_lines: tuple[FilamentLineCosts, ...]
    production_cost: int
    price_2x: int | None
    price_3x: int | None
    price_4x: int | None
    price_5x: int | None
    supply_lines: tuple[SupplyLineCosts, ...]
    supplies_cost: int
    labour_cost: int
    total_cost: int

    def job_values(self) -> dict[str, Any]:
        """The `print_jobs` column values by name (everything but the lines)."""
        values = {f.name: getattr(self, f.name) for f in fields(self)}
        del values["filament_lines"]
        del values["supply_lines"]
        return values

    def line_values(self) -> list[dict[str, Any]]:
        """The `print_job_filaments` column values of each line, `position` included."""
        return [asdict(line) | {"position": i} for i, line in enumerate(self.filament_lines)]

    def supply_values(self) -> list[dict[str, Any]]:
        """The `print_job_supplies` column values of each line, `position` included."""
        return [asdict(line) | {"position": i} for i, line in enumerate(self.supply_lines)]


@dataclass(frozen=True)
class QuoteTotals:
    subtotal: int
    discount_amount: int
    total: int


class _SummaryLine(Protocol):
    filament_label_snapshot: str
    filament_material_snapshot: str


def _ceil_div(numerator: Decimal | int, denominator: Decimal | int) -> int:
    """Exact `ceil(numerator / denominator)` for `numerator >= 0`.

    Same result as `quantize(Decimal("1"), rounding=ROUND_CEILING)` on the exact
    quotient (§4.1), but `divmod` keeps the remainder exact, so nothing is lost
    to a rounded intermediate.
    """
    quotient, remainder = divmod(numerator, denominator)
    return int(quotient) + (1 if remainder > 0 else 0)


def round_up_100(x: int) -> int:
    """The smallest multiple of `100` that is `>= x`, for a whole `x >= 0` (§4.1, D29).

    `1977` -> `2000`, `2000` -> `2000`, `1` -> `100`, `0` -> `0`. Integer
    arithmetic only.
    """
    if isinstance(x, bool) or not isinstance(x, int):
        raise TypeError(f"round_up_100 expects int, got {type(x).__name__}")
    if x < 0:
        raise ValueError("round_up_100 expects a non-negative amount")
    return -(-x // 100) * 100


def wear_per_hour_display(spare_parts_cost: int, useful_life_hours: int) -> int:
    """`ceil(R / L)`: the printers table's `Desgaste` per hour (§4.1, D30; display only).

    The cost always uses the exact `R / L`.
    """
    return _ceil_div(spare_parts_cost, useful_life_hours)


def _tenths(grams: Decimal) -> int:
    """Grams in tenths, a whole number (grams have one decimal, §3.1)."""
    tenths = Decimal(grams) * 10
    if tenths != tenths.to_integral_value():
        raise ValueError("grams_used has more than one decimal")
    return int(tenths)


def labour_cost(design: LabourState | None, postprocess: LabourState | None) -> int:
    """`ceil(design + post-processing)`: one ceiling over both items (§4.1 *Labour*, D30).

    A fixed item is its `amount`, an hourly one `rate × minutes / 60`; the
    sum is `ceil((60 · Σ amounts + Σ rate · minutes) / 60)` (E14: `50`, not `51`).
    """
    numerator = 0
    for item in (design, postprocess):
        if item is None:
            continue
        if item.mode == "fixed":
            if item.amount is None:
                raise ValueError("a fixed labour item needs an amount")
            numerator += 60 * item.amount
        elif item.mode == "hourly":
            if item.rate is None or item.minutes is None:
                raise ValueError("an hourly labour item needs a rate and minutes")
            numerator += item.rate * item.minutes
        else:
            raise ValueError(f"unknown labour mode {item.mode!r}")
    return _ceil_div(numerator, 60)


def filament_label(filament: Filament) -> str:
    """`"{material} {color} ({brand})"` (spec §3.1 `filament_label_snapshot`)."""
    return f"{filament.material} {filament.color} ({filament.brand})"


def filament_summary(lines: Sequence[_SummaryLine]) -> str:
    """The `Filamento` text of a job (ui.md §5 *`Filamento` summary*, decision D26).

    One line: its label snapshot. Two or more: the first line's material when
    every material is equal under `sort_key()` (`PLA` + `pla` -> `PLA`), else
    `Multifilamento`.
    """
    if not lines:
        raise ValueError("a job has at least one filament line")
    if len(lines) == 1:
        return lines[0].filament_label_snapshot
    first = lines[0].filament_material_snapshot
    if all(sort_key(line.filament_material_snapshot) == sort_key(first) for line in lines):
        return first
    return MULTIFILAMENT


class _MaterialLine(Protocol):
    filament_material_snapshot: str


def material_types(lines: Sequence[_MaterialLine]) -> str:
    """The `Filamentos` value of the quote PDF and modal (spec §4.4, decision D28).

    Every line's material in `position` order without repeats, joined with
    `", "`. Materials equal under `sort_key()` are one, shown with the first
    line's text (`PLA` + `pla` -> `PLA`). No colours or brands, also for one line.
    """
    if not lines:
        raise ValueError("a job has at least one filament line")
    seen: set[str] = set()
    materials: list[str] = []
    for line in lines:
        key = sort_key(line.filament_material_snapshot)
        if key not in seen:
            seen.add(key)
            materials.append(line.filament_material_snapshot)
    return ", ".join(materials)


def _captured_line(filament_id: int, grams: Decimal, filament: Filament) -> FilamentLineCosts:
    return FilamentLineCosts(
        filament_id=filament_id,
        grams_used=grams,
        filament_label_snapshot=filament_label(filament),
        filament_material_snapshot=filament.material,
        filament_color_snapshot=filament.color,
        filament_brand_snapshot=filament.brand,
        filament_price_kg_snapshot=filament.price_per_kg,
    )


def _kept_line(filament_id: int, grams: Decimal, stored: Any) -> FilamentLineCosts:
    return FilamentLineCosts(
        filament_id=filament_id,
        grams_used=grams,
        filament_label_snapshot=stored.filament_label_snapshot,
        filament_material_snapshot=stored.filament_material_snapshot,
        filament_color_snapshot=stored.filament_color_snapshot,
        filament_brand_snapshot=stored.filament_brand_snapshot,
        filament_price_kg_snapshot=stored.filament_price_kg_snapshot,
    )


def _supply_lines(
    job_state: JobState, existing_job: PrintJob | None, supplies: Mapping[int, Supply]
) -> tuple[SupplyLineCosts, ...]:
    """Each supply line's snapshots (§4.2 *Snapshot groups*), independent of the production group.

    A catalog line keeps the stored snapshots of the stored line with its
    `supply_id`, else takes the current catalog name and unit cost; an **Otro**
    line takes its typed name and unit cost.
    """
    stored = (
        {line.supply_id: line for line in existing_job.supply_lines if line.supply_id is not None}
        if existing_job is not None
        else {}
    )
    catalog_ids = [line[0] for line in job_state.supply_lines if line[0] is not None]
    if len(set(catalog_ids)) != len(catalog_ids):
        raise ValueError("job_state repeats a supply id")
    lines = []
    for supply_id, quantity, name, unit_cost in job_state.supply_lines:
        if supply_id is None:
            if name is None or unit_cost is None:
                raise ValueError("an Otro supply line needs a name and a unit cost")
            lines.append(SupplyLineCosts(None, quantity, name, unit_cost))
        elif supply_id in stored:
            kept = stored[supply_id]
            lines.append(
                SupplyLineCosts(supply_id, quantity, kept.name_snapshot, kept.unit_cost_snapshot)
            )
        else:
            supply = supplies.get(supply_id)
            if supply is None or supply.id != supply_id:
                raise ValueError("supplies do not include every new supply id of job_state")
            lines.append(SupplyLineCosts(supply_id, quantity, supply.name, supply.unit_cost))
    return tuple(lines)


@dataclass(frozen=True)
class PieceInputs:
    """A piece as raw, already validated values (§4.1 *Calculator*, decision D32).

    `filament_lines` holds `(grams, price_kg)` per line (grams rounded up to
    `0.1`, 1-16 lines); `supply_lines` holds `(quantity, unit_cost)` (0-10
    lines); `design` / `postprocess` are the labour items (`None`: **No**).
    `commission_percent` (`c`) must be `0..99`; the other bounds are the
    caller's (`CalculatorInput`, or `compute_job_costs()`), not re-checked here.
    """

    filament_lines: tuple[tuple[Decimal, int], ...]
    minutes: int
    watts: int
    spare_parts_cost: int
    useful_life_hours: int
    kwh_cost: int
    error_margin_percent: int
    supply_lines: tuple[tuple[int, int], ...] = ()
    design: LabourState | None = None
    postprocess: LabourState | None = None
    commission_percent: int = 0


@dataclass(frozen=True)
class TierCosts:
    """One suggested tier: `price = round_up_100(production_cost · factor + supplies + labour)`,
    `profit = price − total_cost`, and the price grossed up for the commission (D32)."""

    factor: int
    price: int
    profit: int
    price_with_commission: int


@dataclass(frozen=True)
class PieceCosts:
    """The calculator's result (§4.1 *Calculator*, decision D32).

    `material`, `electricity`, `wear` and `error_margin` are display terms,
    each one exact ceiling of its own term; they are used in no other value
    and need not add up to `production_cost` (E21).
    """

    material: int
    electricity: int
    wear: int
    error_margin: int
    production_cost: int
    supplies_cost: int
    labour_cost: int
    total_cost: int
    tiers: tuple[TierCosts, ...]


def price_with_commission(price: int, commission_percent: int) -> int:
    """`round_up_100(ceil(price · 100 / (100 − c)))` (§4.1 *Calculator*, D32).

    The listed price that leaves `price` after the channel keeps `c %`
    (gross-up). Integer arithmetic only; `c` outside `0..99` raises `ValueError`.
    """
    if (
        isinstance(commission_percent, bool)
        or not isinstance(commission_percent, int)
        or not 0 <= commission_percent <= 99
    ):
        raise ValueError("commission_percent must be a whole number from 0 to 99")
    return round_up_100(-(-price * 100 // (100 - commission_percent)))


def compute_piece_costs(inputs: PieceInputs) -> PieceCosts:
    """Costs, tiers, profit and commission of one piece from raw values (§4.1, D32).

    The only implementation of the cost arithmetic: `compute_job_costs()`
    takes its numbers from here. `production_cost` is one exact ceiling over a
    single integer numerator (§4.1 *Implementation*), `labour_cost` one
    ceiling over both items; never `float`.
    """
    # Validate the commission first, so a bad value gives no result at all.
    price_with_commission(0, inputs.commission_percent)

    # One integer numerator over the common denominator 6.000.000 · L, and one
    # ceiling over the whole sum, never one per line or per term (§4.1
    # *Implementation*). With `t_i` the grams in tenths and `m` the minutes:
    #   M  = Σ t_i · p_i / 10000            = L · Σ t_i · p_i · 6 / (60000 · L)
    #   E  = W / 1000 · m / 60 · kwh        = L · W · m · kwh / (60000 · L)
    #   Wr = R / L · m / 60                 = R · m · 1000 / (60000 · L)
    #   (M + E + Wr) · (100 + f) / 100      -> denominator 6.000.000 · L
    life = inputs.useful_life_hours
    minutes = inputs.minutes
    material_6 = sum(_tenths(grams) * price_kg * 6 for grams, price_kg in inputs.filament_lines)
    energy = inputs.watts * minutes * inputs.kwh_cost
    wear = inputs.spare_parts_cost * minutes * 1000
    base = life * (material_6 + energy) + wear  # (M + E + Wr) · 60000 · L
    production_cost = _ceil_div(
        base * (100 + inputs.error_margin_percent), 6_000_000 * life
    )

    supplies_cost = sum(quantity * unit_cost for quantity, unit_cost in inputs.supply_lines)
    labour = labour_cost(inputs.design, inputs.postprocess)
    total_cost = production_cost + supplies_cost + labour

    tiers = []
    for k in TIER_FACTORS:
        price = round_up_100(production_cost * k + supplies_cost + labour)
        tiers.append(
            TierCosts(
                factor=k,
                price=price,
                profit=price - total_cost,
                price_with_commission=price_with_commission(price, inputs.commission_percent),
            )
        )

    return PieceCosts(
        material=_ceil_div(material_6, 60_000),
        electricity=_ceil_div(energy, 60_000),
        wear=_ceil_div(wear, 60_000 * life),
        error_margin=_ceil_div(base * inputs.error_margin_percent, 6_000_000 * life),
        production_cost=production_cost,
        supplies_cost=supplies_cost,
        labour_cost=labour,
        total_cost=total_cost,
        tiers=tuple(tiers),
    )


def compute_job_costs(
    job_state: JobState,
    existing_job: PrintJob | None,
    printer: Printer,
    filaments: Mapping[int, Filament],
    supplies: Mapping[int, Supply],
    variables: CostVariables,
) -> JobCosts:
    """Snapshots, costs and tiers for `job_state` (§4.1, §4.2; D26, D27, D29, D30).

    `filaments` and `supplies` are the catalog rows by id (`filaments`: at
    least every id of the lines when the production group is recaptured;
    `supplies`: at least every catalog supply id not on `existing_job`).
    The production group (printer snapshots: name, power, `R`, `L`;
    `kwh_cost_snapshot`, `error_margin_percent_snapshot` and every line's
    snapshots) moves together: it is kept from `existing_job` when the
    printer and the **set** of filament ids are unchanged (each line copies the
    stored line with its `filament_id`; grams and order may change), and
    recaptured from `printer`, `filaments` and `variables` (kWh and margin)
    otherwise (create, `existing_job=None`, or a changed printer or filament
    set). The supply lines follow their own rule (`_supply_lines()`);
    `existing_job=None` recaptures every catalog supply line too. The labour
    items are inputs taken from `job_state`; `variables.labour_rate_per_hour`
    is never used here. `is_active` is ignored.

    `production_cost = ceil((M + E + R/L·h) · (100 + f) / 100)` (one ceiling),
    `supplies_cost = Σ quantity × unit_cost_snapshot`, `labour_cost` one
    ceiling (`labour_cost()`), `total_cost` their sum, and each tier
    `round_up_100(production_cost × k + supplies_cost + labour_cost)` for
    `k = 2..5` (`None` for a `FAILED` job).
    """
    if printer.id != job_state.printer_id:
        raise ValueError("printer does not match job_state.printer_id")
    ids = [filament_id for filament_id, _ in job_state.filament_lines]
    if not ids:
        raise ValueError("job_state has no filament line")
    if len(set(ids)) != len(ids):
        raise ValueError("job_state repeats a filament id")

    stored = (
        {line.filament_id: line for line in existing_job.filament_lines}
        if existing_job is not None
        else {}
    )
    keep = (
        existing_job is not None
        and existing_job.printer_id == job_state.printer_id
        and set(stored) == set(ids)
    )
    if keep:
        assert existing_job is not None
        printer_name = existing_job.printer_name_snapshot
        power_watts = existing_job.printer_power_watts_snapshot
        spare_parts = existing_job.printer_spare_parts_cost_snapshot
        useful_life = existing_job.printer_useful_life_hours_snapshot
        kwh = existing_job.kwh_cost_snapshot
        margin = existing_job.error_margin_percent_snapshot
        lines = tuple(
            _kept_line(fid, Decimal(grams), stored[fid]) for fid, grams in job_state.filament_lines
        )
    else:
        missing = [fid for fid in ids if fid not in filaments or filaments[fid].id != fid]
        if missing:
            raise ValueError("filaments do not include every filament id of job_state")
        printer_name = printer.name
        power_watts = printer.power_watts
        spare_parts = printer.spare_parts_cost
        useful_life = printer.useful_life_hours
        kwh = variables.kwh_cost
        margin = variables.error_margin_percent
        lines = tuple(
            _captured_line(fid, Decimal(grams), filaments[fid])
            for fid, grams in job_state.filament_lines
        )
    if useful_life < 1:
        raise ValueError("useful_life_hours must be at least 1")

    supply_lines = _supply_lines(job_state, existing_job, supplies)
    # The arithmetic is compute_piece_costs()'s (§4.2, decision D32); the
    # snapshot rule above stays here.
    piece = compute_piece_costs(
        PieceInputs(
            filament_lines=tuple(
                (line.grams_used, line.filament_price_kg_snapshot) for line in lines
            ),
            minutes=job_state.print_time_minutes,
            watts=power_watts,
            spare_parts_cost=spare_parts,
            useful_life_hours=useful_life,
            kwh_cost=kwh,
            error_margin_percent=margin,
            supply_lines=tuple((line.quantity, line.unit_cost_snapshot) for line in supply_lines),
            design=job_state.design,
            postprocess=job_state.postprocess,
        )
    )

    if job_state.status == "OK":
        price_2x, price_3x, price_4x, price_5x = (tier.price for tier in piece.tiers)
    else:
        price_2x = price_3x = price_4x = price_5x = None

    return JobCosts(
        printer_name_snapshot=printer_name,
        printer_power_watts_snapshot=power_watts,
        printer_spare_parts_cost_snapshot=spare_parts,
        printer_useful_life_hours_snapshot=useful_life,
        kwh_cost_snapshot=kwh,
        error_margin_percent_snapshot=margin,
        filament_lines=lines,
        production_cost=piece.production_cost,
        price_2x=price_2x,
        price_3x=price_3x,
        price_4x=price_4x,
        price_5x=price_5x,
        supply_lines=supply_lines,
        supplies_cost=piece.supplies_cost,
        labour_cost=piece.labour_cost,
        total_cost=piece.total_cost,
    )


def filament_line_cost(grams_used: Decimal, price_kg: int) -> int:
    """One line's display cost `ceil(grams × price_kg / 1000)` (§4.1, decision D26).

    Shown only in the job list's filament info dialog; never stored. The line
    costs of a job may add up to more than the filament part of
    `production_cost`, which has a single ceiling (E3: `1` + `1` vs `1`).
    """
    return _ceil_div(grams_used * Decimal(price_kg), _THOUSAND)


def compute_quote(unit_price: int, quantity: int, discount_percent: int) -> QuoteTotals:
    """Quote totals (§4.1 *Quote*); the ceiling on `total` favors the business."""
    subtotal = unit_price * quantity
    total = _ceil_div(Decimal(subtotal) * (_HUNDRED - Decimal(discount_percent)), _HUNDRED)
    return QuoteTotals(subtotal=subtotal, discount_amount=subtotal - total, total=total)


def format_ars(amount: int) -> str:
    """Whole ARS with `.` thousands and a `"$ "` prefix: `8280` -> `"$ 8.280"`.

    Pure Python, no OS locale. Only non-negative `int` (not `bool`) is accepted.
    """
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise TypeError(f"format_ars expects int, got {type(amount).__name__}")
    if amount < 0:
        raise ValueError("format_ars expects a non-negative amount")
    return "$ " + format_int(amount)


def format_int(n: int) -> str:
    """Whole number with `.` thousands, no decimals: `1500` -> `"1.500"`.

    Pure Python, no OS locale. Used by the quote PDF (`Cantidad`) and, through
    `ui/formatting.py`, by the UI.
    """
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError(f"format_int expects int, got {type(n).__name__}")
    sign = "-" if n < 0 else ""
    return sign + f"{abs(n):,}".replace(",", ".")
