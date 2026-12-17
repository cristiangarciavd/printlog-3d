"""Cost variables input schema (spec §3.1 `cost_variables`, decision D30)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from printlog.schemas.types import Money, NotNull, Percent

KWH_COST_MAX = 10000
LABOUR_RATE_MAX = 1000000

KwhCost = Annotated[Money, Field(le=KWH_COST_MAX)]
LabourRate = Annotated[Money, Field(le=LABOUR_RATE_MAX)]


class CostVariablesUpdate(BaseModel):
    """Partial edit: every field optional, an explicit `null` rejected with `missing`."""

    model_config = ConfigDict(extra="forbid")

    kwh_cost: Annotated[KwhCost | None, NotNull] = None
    error_margin_percent: Annotated[Percent | None, NotNull] = None
    labour_rate_per_hour: Annotated[LabourRate | None, NotNull] = None
