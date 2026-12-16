"""Supply input schemas (spec §3.1 `supplies`, decision D27; §1.1 *Validation Boundary*)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from printlog.schemas.types import Money, NotNull, TrimmedStr

NAME_MAX_LENGTH = 100
UNIT_COST_MAX = 1000000

Name = Annotated[TrimmedStr, Field(min_length=1, max_length=NAME_MAX_LENGTH)]
UnitCost = Annotated[Money, Field(le=UNIT_COST_MAX)]


class SupplyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    unit_cost: UnitCost


class SupplyUpdate(BaseModel):
    """Partial edit: only the fields sent are applied (`model_dump(exclude_unset=True)`)."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[Name | None, NotNull] = None
    unit_cost: Annotated[UnitCost | None, NotNull] = None
