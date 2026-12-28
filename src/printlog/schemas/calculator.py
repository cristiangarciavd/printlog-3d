"""The `/calculator` form schema (spec §5 `/calculator` *Bounds*, decision D32).

Reuses the job and catalog field types, so every input has the job's or the
catalog's limit. Nothing here is stored: `CalculatorInput.to_piece_inputs()`
builds the `PieceInputs` of `services/pricing.compute_piece_costs()`.
"""

from collections.abc import Mapping
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from printlog.schemas.cost_variables import KwhCost
from printlog.schemas.filament import PricePerKg
from printlog.schemas.print_job import (
    FILAMENT_LINES_MAX,
    FILAMENT_LINES_MIN,
    GramsUsed,
    LabourItem,
    PrintTimeMinutes,
    SupplyLines,
)
from printlog.schemas.printer import PowerWatts, SparePartsCost, UsefulLifeHours
from printlog.schemas.types import Percent
from printlog.services.pricing import LabourState, PieceInputs

COMMISSION_PERCENT_MAX = 99

CommissionPercent = Annotated[StrictInt, Field(ge=0, le=COMMISSION_PERCENT_MAX)]
"""A whole percentage, `0` to `99` (D32); decimals are rejected, never rounded."""


class CalculatorFilamentLine(BaseModel):
    """One filament line: only grams and price count (the select is a pre-fill)."""

    model_config = ConfigDict(extra="forbid")

    grams_used: GramsUsed
    price_per_kg: PricePerKg


CalculatorFilamentLines = Annotated[
    list[CalculatorFilamentLine],
    Field(min_length=FILAMENT_LINES_MIN, max_length=FILAMENT_LINES_MAX),
]


def _labour_state(item: LabourItem | None) -> LabourState | None:
    if item is None:
        return None
    return LabourState(item.mode, item.amount, item.rate, item.minutes)


class CalculatorInput(BaseModel):
    """The calculator form (§5 `/calculator` *Bounds*); flat except the lines."""

    model_config = ConfigDict(extra="forbid")

    filaments: CalculatorFilamentLines
    print_time_minutes: PrintTimeMinutes
    power_watts: PowerWatts
    spare_parts_cost: SparePartsCost
    useful_life_hours: UsefulLifeHours
    kwh_cost: KwhCost
    error_margin_percent: Percent
    supplies: SupplyLines = []
    design: LabourItem | None = None
    postprocess: LabourItem | None = None
    commission_percent: CommissionPercent = 0

    def to_piece_inputs(self, supply_costs: Mapping[int, int] | None = None) -> PieceInputs:
        """The `PieceInputs` of this form (§4.1 *Calculator*).

        `supply_costs` is the catalog unit cost by supply id, resolved by the
        page; an **Otro** line uses its own `unit_cost`.
        """
        costs = supply_costs or {}
        supply_lines = []
        for line in self.supplies:
            unit_cost = line.unit_cost if line.supply_id is None else costs[line.supply_id]
            supply_lines.append((line.quantity, unit_cost))
        return PieceInputs(
            filament_lines=tuple((line.grams_used, line.price_per_kg) for line in self.filaments),
            minutes=self.print_time_minutes,
            watts=self.power_watts,
            spare_parts_cost=self.spare_parts_cost,
            useful_life_hours=self.useful_life_hours,
            kwh_cost=self.kwh_cost,
            error_margin_percent=self.error_margin_percent,
            supply_lines=tuple(supply_lines),  # type: ignore[arg-type]
            design=_labour_state(self.design),
            postprocess=_labour_state(self.postprocess),
            commission_percent=self.commission_percent,
        )
