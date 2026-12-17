"""Job costs, snapshots, quote math and the es-AR number formatters (spec §4.1-§4.4).

This module is the only implementation of the cost and snapshot rules: the
job service's save path and the UI live preview both call
`compute_job_costs()`. It is pure (no DB, no settings, no OS locale) and keeps
every intermediate value as `Decimal`; monetary results are whole ARS `int`.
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
_SIXTY = Decimal("60")
_HUNDRED = Decimal("100")
_COST_DENOMINATOR = Decimal("60000")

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


@dataclass(frozen=True)
class JobState:
    """The merged final state of a job (never a partial `PATCH` body).

    `filament_lines` holds `(filament_id, grams_used)` per line, in order;
    `supply_lines` holds `(supply_id, quantity, name, unit_cost)` per line, in
    order (`name` and `unit_cost` are used only by an **Otro** line, D27).
    """

    filament_lines: tuple[tuple[int, Decimal], ...]
    print_time_minutes: int
    status: Literal["OK", "FAILED"]
    printer_id: int
    supply_lines: tuple[SupplyInput, ...]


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
    printer_wear_per_hour_snapshot: int
    kwh_cost_snapshot: int
    filament_lines: tuple[FilamentLineCosts, ...]
    production_cost: int
    price_2x: int | None
    price_3x: int | None
    price_4x: int | None
    supply_lines: tuple[SupplyLineCosts, ...]
    supplies_cost: int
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


def _ceil_div(numerator: Decimal, denominator: Decimal) -> int:
    """Exact `ceil(numerator / denominator)` for `numerator >= 0`.

    Same result as `quantize(Decimal("1"), rounding=ROUND_CEILING)` on the exact
    quotient (§4.1), but `divmod` keeps the remainder exact, so nothing is lost
    to a rounded intermediate.
    """
    quotient, remainder = divmod(numerator, denominator)
    return int(quotient) + (1 if remainder > 0 else 0)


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


def compute_job_costs(
    job_state: JobState,
    existing_job: PrintJob | None,
    printer: Printer,
    filaments: Mapping[int, Filament],
    supplies: Mapping[int, Supply],
    variables: CostVariables,
) -> JobCosts:
    """Snapshots, `production_cost`, `supplies_cost`, `total_cost` and tiers for `job_state` (§4.1, §4.2).

    `filaments` and `supplies` are the catalog rows by id (`filaments`: at
    least every id of the lines when the production group is recaptured;
    `supplies`: at least every catalog supply id not on `existing_job`).
    The production group (printer snapshots, `kwh_cost_snapshot` and every
    line's snapshots) moves together: it is kept from `existing_job` when the
    printer and the **set** of filament ids are unchanged (each line copies the
    stored line with its `filament_id`; grams and order may change), and
    recaptured from `printer`, `filaments` and `variables.kwh_cost` otherwise (create,
    `existing_job=None`, or a changed printer or filament set). The supply
    lines follow their own rule (`_supply_lines()`); `existing_job=None`
    recaptures every catalog supply line too. `is_active` is ignored here.

    `supplies_cost = Σ quantity × unit_cost_snapshot`, `total_cost =
    production_cost + supplies_cost`, and each tier is `production_cost × k +
    supplies_cost` (`None` for a `FAILED` job, D27).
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
        wear_per_hour = existing_job.printer_wear_per_hour_snapshot
        kwh = existing_job.kwh_cost_snapshot
        lines = tuple(
            _kept_line(fid, Decimal(grams), stored[fid]) for fid, grams in job_state.filament_lines
        )
    else:
        missing = [fid for fid in ids if fid not in filaments or filaments[fid].id != fid]
        if missing:
            raise ValueError("filaments do not include every filament id of job_state")
        printer_name = printer.name
        power_watts = printer.power_watts
        wear_per_hour = printer.wear_cost_per_hour
        kwh = variables.kwh_cost
        lines = tuple(
            _captured_line(fid, Decimal(grams), filaments[fid])
            for fid, grams in job_state.filament_lines
        )

    # Multiply first and divide once, so a whole-number cost stays exact (a
    # rounded `minutes / 60` would push it just above the integer and the
    # ceiling would add 1). One numerator over a common denominator of 60000,
    # and one ceiling over the whole sum, never one per line (§4.1):
    #   filament = Σ grams_i / 1000 * price_kg_i        = Σ grams_i * price_kg_i * 60 / 60000
    #   energy   = watts / 1000 * minutes / 60 * kwh    = watts * minutes * kwh / 60000
    #   wear     = minutes / 60 * wear_per_hour         = minutes * wear * 1000 / 60000
    minutes = Decimal(job_state.print_time_minutes)
    numerator = (
        sum(
            (line.grams_used * Decimal(line.filament_price_kg_snapshot) * _SIXTY for line in lines),
            Decimal(0),
        )
        + Decimal(power_watts) * minutes * Decimal(kwh)
        + minutes * Decimal(wear_per_hour) * _THOUSAND
    )
    production_cost = _ceil_div(numerator, _COST_DENOMINATOR)

    supply_lines = _supply_lines(job_state, existing_job, supplies)
    supplies_cost = sum(line.quantity * line.unit_cost_snapshot for line in supply_lines)

    if job_state.status == "OK":
        price_2x, price_3x, price_4x = (
            production_cost * f + supplies_cost for f in (2, 3, 4)
        )
    else:
        price_2x = price_3x = price_4x = None

    return JobCosts(
        printer_name_snapshot=printer_name,
        printer_power_watts_snapshot=power_watts,
        printer_wear_per_hour_snapshot=wear_per_hour,
        kwh_cost_snapshot=kwh,
        filament_lines=lines,
        production_cost=production_cost,
        price_2x=price_2x,
        price_3x=price_3x,
        price_4x=price_4x,
        supply_lines=supply_lines,
        supplies_cost=supplies_cost,
        total_cost=production_cost + supplies_cost,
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
    """Whole ARS with `.` thousands and a `"$ "` prefix: `7118` -> `"$ 7.118"`.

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
