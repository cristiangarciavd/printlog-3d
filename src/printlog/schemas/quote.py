"""Quote request schema (spec §4.4 `QuoteRequest`, §3.1 order of checks).

Built by the quote modal and passed to `services.pdf_generator`. The two
`unit_price` rules (required for `custom`, not allowed otherwise) live in a
`field_validator`, so their errors carry `loc` `unit_price`.
"""

from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    ValidationInfo,
    field_validator,
)
from pydantic_core import PydanticCustomError

from printlog.schemas.types import Money, Percent, TrimmedStr

CLIENT_NAME_MAX_LENGTH = 100
QUANTITY_MIN = 1
QUANTITY_MAX = 1000
UNIT_PRICE_MAX = 300_000_000

Tier = Literal["2x", "3x", "4x", "custom"]


def _empty_to_none(value: str) -> str | None:
    return value or None


ClientName = Annotated[
    TrimmedStr, Field(max_length=CLIENT_NAME_MAX_LENGTH), AfterValidator(_empty_to_none)
]
"""Trimmed; empty or whitespace-only becomes `None`."""


class QuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_name: ClientName | None = None
    quantity: Annotated[StrictInt, Field(ge=QUANTITY_MIN, le=QUANTITY_MAX)]
    # Declared before `unit_price`, so its validator can read it from `info.data`.
    selected_tier: Tier
    unit_price: Annotated[Money, Field(gt=0, le=UNIT_PRICE_MAX)] | None = Field(
        default=None, validate_default=True
    )
    discount_percent: Percent = 0

    @field_validator("unit_price", mode="after")
    @classmethod
    def _unit_price_matches_tier(cls, value: int | None, info: ValidationInfo) -> int | None:
        if "selected_tier" not in info.data:
            # `selected_tier` failed: its own error is the only one reported.
            return value
        if info.data["selected_tier"] == "custom":
            if value is None:
                raise PydanticCustomError("missing", "Field required")
        elif value is not None:
            raise PydanticCustomError(
                "unit_price_not_allowed",
                "unit_price is only allowed when selected_tier is 'custom'",
            )
        return value
