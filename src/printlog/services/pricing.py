"""Job costs, snapshots, quote math and the es-AR number formatters (spec §4.1-§4.4).

This module is the only implementation of the cost and snapshot rules: the
job service's save path and the UI live preview both call
`compute_job_costs()`. It is pure (no DB, no settings, no OS locale) and keeps
every intermediate value as `Decimal`; monetary results are whole ARS `int`.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from printlog.models.filament import Filament
    from printlog.models.print_job import PrintJob
    from printlog.models.printer import Printer

_THOUSAND = Decimal("1000")
_SIXTY = Decimal("60")
_HUNDRED = Decimal("100")
_COST_DENOMINATOR = Decimal("60000")


@dataclass(frozen=True)
class JobState:
    """The merged final state of a job (never a partial `PATCH` body)."""

    grams_used: Decimal
    print_time_minutes: int
    status: Literal["OK", "FAILED"]
    printer_id: int
    filament_id: int


@dataclass(frozen=True)
class JobCosts:
    """Field names equal the `PrintJob` columns, so they can be copied by name."""

    printer_name_snapshot: str
    filament_label_snapshot: str
    filament_price_kg_snapshot: int
    printer_power_watts_snapshot: int
    printer_wear_per_hour_snapshot: int
    kwh_cost_snapshot: int
    production_cost: int
    price_2x: int | None
    price_3x: int | None
    price_4x: int | None


@dataclass(frozen=True)
class QuoteTotals:
    subtotal: int
    discount_amount: int
    total: int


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


def compute_job_costs(
    job_state: JobState,
    existing_job: PrintJob | None,
    printer: Printer,
    filament: Filament,
    kwh_cost: int,
) -> JobCosts:
    """Snapshots, `production_cost` and tier prices for `job_state` (§4.2).

    The six snapshots move together: they are copied from `existing_job` when
    it keeps the same printer and filament, and recaptured from `printer`,
    `filament` and `kwh_cost` otherwise (create, or either item changed).
    `is_active` is ignored here.
    """
    if printer.id != job_state.printer_id or filament.id != job_state.filament_id:
        raise ValueError(
            "printer/filament do not match job_state.printer_id/filament_id"
        )

    keep = (
        existing_job is not None
        and existing_job.printer_id == job_state.printer_id
        and existing_job.filament_id == job_state.filament_id
    )
    if keep:
        assert existing_job is not None
        printer_name = existing_job.printer_name_snapshot
        label = existing_job.filament_label_snapshot
        price_kg = existing_job.filament_price_kg_snapshot
        power_watts = existing_job.printer_power_watts_snapshot
        wear_per_hour = existing_job.printer_wear_per_hour_snapshot
        kwh = existing_job.kwh_cost_snapshot
    else:
        printer_name = printer.name
        label = filament_label(filament)
        price_kg = filament.price_per_kg
        power_watts = printer.power_watts
        wear_per_hour = printer.wear_cost_per_hour
        kwh = kwh_cost

    # Multiply first and divide once, so a whole-number cost stays exact (a
    # rounded `minutes / 60` would push it just above the integer and the
    # ceiling would add 1). Over a common denominator of 60000:
    #   filament = grams / 1000 * price_kg               = grams * price_kg * 60 / 60000
    #   energy   = watts / 1000 * minutes / 60 * kwh     = watts * minutes * kwh / 60000
    #   wear     = minutes / 60 * wear_per_hour          = minutes * wear * 1000 / 60000
    grams = Decimal(job_state.grams_used)
    minutes = Decimal(job_state.print_time_minutes)
    numerator = (
        grams * Decimal(price_kg) * _SIXTY
        + Decimal(power_watts) * minutes * Decimal(kwh)
        + minutes * Decimal(wear_per_hour) * _THOUSAND
    )
    production_cost = _ceil_div(numerator, _COST_DENOMINATOR)

    if job_state.status == "OK":
        price_2x, price_3x, price_4x = (production_cost * f for f in (2, 3, 4))
    else:
        price_2x = price_3x = price_4x = None

    return JobCosts(
        printer_name_snapshot=printer_name,
        filament_label_snapshot=label,
        filament_price_kg_snapshot=price_kg,
        printer_power_watts_snapshot=power_watts,
        printer_wear_per_hour_snapshot=wear_per_hour,
        kwh_cost_snapshot=kwh,
        production_cost=production_cost,
        price_2x=price_2x,
        price_3x=price_3x,
        price_4x=price_4x,
    )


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
