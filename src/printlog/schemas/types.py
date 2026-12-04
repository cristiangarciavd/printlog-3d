"""Reusable Annotated input types (spec §1.1 *Validation Boundary*, §3.1).

Only `TrimmedStr` and `Money` exist so far; `Grams` and `Percent` come in M2.1.
"""

from decimal import ROUND_CEILING, Decimal, InvalidOperation
from typing import Annotated, Any

from pydantic import BeforeValidator, StringConstraints
from pydantic_core import PydanticCustomError

# Values above this are returned unrounded so `Field(le=...)` rejects them
# with `less_than_equal` (quantizing them would raise `InvalidOperation`).
_ROUNDING_LIMIT = Decimal(10) ** 12


def to_decimal(value: Any) -> Any:
    """Convert a raw numeric input to a finite `Decimal`.

    Rejects `bool`, converts `float` through `repr` (so `27.3` stays `27.3`),
    and raises only `PydanticCustomError` for unparsable or non-finite values.
    Values of other types are returned as is for Pydantic to reject.
    """
    if isinstance(value, bool):
        raise PydanticCustomError("decimal_type", "Decimal input should be a number")
    if isinstance(value, float):
        value = Decimal(repr(value))
    elif isinstance(value, (int, str)):
        try:
            value = Decimal(value.strip() if isinstance(value, str) else value)
        except InvalidOperation:
            raise PydanticCustomError(
                "decimal_parsing", "Input should be a valid decimal"
            ) from None
    if isinstance(value, Decimal) and not value.is_finite():
        raise PydanticCustomError("finite_number", "Input should be a finite number")
    return value


def _money_before(value: Any) -> Any:
    value = to_decimal(value)
    if not isinstance(value, Decimal):
        return value
    if value < 0:
        raise PydanticCustomError(
            "greater_than_equal",
            "Input should be greater than or equal to {ge}",
            {"ge": 0},
        )
    if value > _ROUNDING_LIMIT:
        return value
    return int(value.to_integral_value(rounding=ROUND_CEILING))


TrimmedStr = Annotated[str, StringConstraints(strip_whitespace=True)]
"""A string trimmed on input; add `Field(min_length=1, max_length=...)` per field."""

Money = Annotated[int, BeforeValidator(_money_before)]
"""Whole ARS, rounded up; negatives rejected. Add `Field(le=...)` per field."""
