"""Printer input schemas (spec §3.1 `printers`, §1.1 *Validation Boundary*)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from printlog.schemas.types import Money, NotNull, TrimmedStr

NAME_MAX_LENGTH = 100
POWER_WATTS_MIN = 1
POWER_WATTS_MAX = 10000
WEAR_COST_PER_HOUR_MAX = 100000

Name = Annotated[TrimmedStr, Field(min_length=1, max_length=NAME_MAX_LENGTH)]
PowerWatts = Annotated[StrictInt, Field(ge=POWER_WATTS_MIN, le=POWER_WATTS_MAX)]
WearCostPerHour = Annotated[Money, Field(le=WEAR_COST_PER_HOUR_MAX)]


class PrinterCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    power_watts: PowerWatts
    wear_cost_per_hour: WearCostPerHour


class PrinterUpdate(BaseModel):
    """Partial edit: only the fields sent are applied (`model_dump(exclude_unset=True)`)."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[Name | None, NotNull] = None
    power_watts: Annotated[PowerWatts | None, NotNull] = None
    wear_cost_per_hour: Annotated[WearCostPerHour | None, NotNull] = None
