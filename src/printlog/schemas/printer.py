"""Printer input schemas (spec §3.1 `printers`, §1.1 *Validation Boundary*).

`spare_parts_cost` (`R`) and `useful_life_hours` (`L`) replace the wear per
hour (decision D30); both are required on create (no schema default).
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from printlog.schemas.types import Money, NotNull, TrimmedStr

NAME_MAX_LENGTH = 100
POWER_WATTS_MIN = 1
POWER_WATTS_MAX = 10000
SPARE_PARTS_COST_MAX = 500_000_000
USEFUL_LIFE_HOURS_MIN = 1
USEFUL_LIFE_HOURS_MAX = 100_000
USEFUL_LIFE_HOURS_DEFAULT = 5000
"""The opening text of `Vida útil (h)` in **Nueva impresora** (UI only, not a schema default)."""

Name = Annotated[TrimmedStr, Field(min_length=1, max_length=NAME_MAX_LENGTH)]
PowerWatts = Annotated[StrictInt, Field(ge=POWER_WATTS_MIN, le=POWER_WATTS_MAX)]
SparePartsCost = Annotated[Money, Field(le=SPARE_PARTS_COST_MAX)]
UsefulLifeHours = Annotated[
    StrictInt, Field(ge=USEFUL_LIFE_HOURS_MIN, le=USEFUL_LIFE_HOURS_MAX)
]


class PrinterCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    power_watts: PowerWatts
    spare_parts_cost: SparePartsCost
    useful_life_hours: UsefulLifeHours


class PrinterUpdate(BaseModel):
    """Partial edit: only the fields sent are applied (`model_dump(exclude_unset=True)`)."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[Name | None, NotNull] = None
    power_watts: Annotated[PowerWatts | None, NotNull] = None
    spare_parts_cost: Annotated[SparePartsCost | None, NotNull] = None
    useful_life_hours: Annotated[UsefulLifeHours | None, NotNull] = None
