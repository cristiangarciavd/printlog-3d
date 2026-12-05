"""Reusable Annotated input types (spec §1.1 *Validation Boundary*, §3.1).

`TrimmedStr`, `Money`, `Grams` and `Percent` carry the per-type rules; each
field adds its own bounds with `Field(...)`. `NotNull` rejects an explicit
`null` in `*Update` schemas with type `missing` (§3.1).
"""

from decimal import ROUND_CEILING, Decimal, InvalidOperation
from typing import Annotated, Any

from pydantic import BeforeValidator, Field, StrictInt, StringConstraints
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


def _grams_before(value: Any) -> Any:
    value = to_decimal(value)
    if not isinstance(value, Decimal):
        return value
    if value <= 0:
        raise PydanticCustomError(
            "greater_than", "Input should be greater than {gt}", {"gt": 0}
        )
    if value > _ROUNDING_LIMIT:
        return value
    return value.quantize(Decimal("0.1"), rounding=ROUND_CEILING)


def _reject_null(value: Any) -> Any:
    if value is None:
        raise PydanticCustomError("missing", "Field required")
    return value


TrimmedStr = Annotated[str, StringConstraints(strip_whitespace=True)]
"""A string trimmed on input; add `Field(min_length=1, max_length=...)` per field."""

Money = Annotated[int, BeforeValidator(_money_before)]
"""Whole ARS, rounded up; negatives rejected. Add `Field(le=...)` per field."""

Grams = Annotated[Decimal, BeforeValidator(_grams_before)]
"""Grams as `Decimal`, rounded up to 1 decimal; `<= 0` rejected. Add `Field(le=...)` per field."""

Percent = Annotated[StrictInt, Field(ge=0, le=100)]
"""A whole percentage, `0` to `100`; decimals are rejected, never rounded."""

NotNull = BeforeValidator(_reject_null)
"""For optional `*Update` fields: `Annotated[T | None, NotNull] = None`.

Omitting the field is allowed; sending `None` fails with type `missing`.
"""
