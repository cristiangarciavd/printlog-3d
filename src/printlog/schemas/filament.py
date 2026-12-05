"""Filament input schemas (spec §3.1 `filaments`, §1.1 *Validation Boundary*)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from printlog.schemas.types import Money, NotNull, TrimmedStr

BRAND_MAX_LENGTH = 100
MATERIAL_MAX_LENGTH = 50
COLOR_MAX_LENGTH = 50
PRICE_PER_KG_MAX = 2000000

Brand = Annotated[TrimmedStr, Field(min_length=1, max_length=BRAND_MAX_LENGTH)]
Material = Annotated[TrimmedStr, Field(min_length=1, max_length=MATERIAL_MAX_LENGTH)]
Color = Annotated[TrimmedStr, Field(min_length=1, max_length=COLOR_MAX_LENGTH)]
PricePerKg = Annotated[Money, Field(le=PRICE_PER_KG_MAX)]


class FilamentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand: Brand
    material: Material
    color: Color
    price_per_kg: PricePerKg


class FilamentUpdate(BaseModel):
    """Partial edit: only the fields sent are applied (`model_dump(exclude_unset=True)`)."""

    model_config = ConfigDict(extra="forbid")

    brand: Annotated[Brand | None, NotNull] = None
    material: Annotated[Material | None, NotNull] = None
    color: Annotated[Color | None, NotNull] = None
    price_per_kg: Annotated[PricePerKg | None, NotNull] = None
