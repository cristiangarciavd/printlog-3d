"""Print job input schemas (spec §3.1 `print_jobs`, §1.1 *Validation Boundary*).

Per-field rules only. The cross-field rules (`failure_reason` required for
`FAILED`, cleared for `OK`) and the "not in the future" check on `printed_at`
live in `services/print_job.py`.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    ValidationInfo,
    field_validator,
)
from pydantic_core import PydanticCustomError

from printlog.schemas.supply import Name as SupplyName
from printlog.schemas.supply import UnitCost
from printlog.schemas.types import Grams, Money, NotNull, TrimmedStr

PART_NAME_MAX_LENGTH = 150
GRAMS_USED_MAX = 5000
FILAMENT_LINES_MIN = 1
FILAMENT_LINES_MAX = 16
PRINT_TIME_MINUTES_MIN = 1
PRINT_TIME_MINUTES_MAX = 20160
TEXT_MAX_LENGTH = 2000
SUPPLY_LINES_MAX = 10
SUPPLY_QUANTITY_MIN = 1
SUPPLY_QUANTITY_MAX = 100
LABOUR_AMOUNT_MAX = 10_000_000
LABOUR_RATE_MAX = 1_000_000
LABOUR_MINUTES_MIN = 1
LABOUR_MINUTES_MAX = 20160


def _empty_to_none(value: str) -> str | None:
    return value or None


def _truncate_to_minute(value: datetime) -> datetime:
    return value.replace(second=0, microsecond=0)


PartName = Annotated[TrimmedStr, Field(min_length=1, max_length=PART_NAME_MAX_LENGTH)]
GramsUsed = Annotated[Grams, Field(le=GRAMS_USED_MAX)]
PrintTimeMinutes = Annotated[
    StrictInt, Field(ge=PRINT_TIME_MINUTES_MIN, le=PRINT_TIME_MINUTES_MAX)
]
Status = Literal["OK", "FAILED"]
OptionalText = Annotated[
    TrimmedStr, Field(max_length=TEXT_MAX_LENGTH), AfterValidator(_empty_to_none)
]
"""Trimmed free text; empty or whitespace-only becomes `None`."""
PrintedAt = Annotated[AwareDatetime, AfterValidator(_truncate_to_minute)]
"""An aware datetime truncated to the minute (offset kept)."""


class FilamentLine(BaseModel):
    """One filament line of a job (spec §3.1 `print_job_filaments`, decision D26)."""

    model_config = ConfigDict(extra="forbid")

    filament_id: StrictInt
    grams_used: GramsUsed


FilamentLines = Annotated[
    list[FilamentLine], Field(min_length=FILAMENT_LINES_MIN, max_length=FILAMENT_LINES_MAX)
]
"""1 to 16 lines; a shorter or longer list fails with `too_short` / `too_long`."""

SupplyQuantity = Annotated[
    StrictInt, Field(ge=SUPPLY_QUANTITY_MIN, le=SUPPLY_QUANTITY_MAX)
]


class SupplyLine(BaseModel):
    """One supply line of a job (spec §3.1 `print_job_supplies`, decision D27).

    A catalog line (`supply_id` set) must omit `name` and `unit_cost` (or send
    `null`), else `otro_field_not_allowed` on that field; an **Otro** line
    (`supply_id` `null`) requires both (`missing`).
    """

    model_config = ConfigDict(extra="forbid")

    supply_id: StrictInt | None
    quantity: SupplyQuantity
    # `validate_default`: an omitted field also runs `_otro_fields` (Otro needs both).
    name: SupplyName | None = Field(default=None, validate_default=True)
    unit_cost: UnitCost | None = Field(default=None, validate_default=True)

    @field_validator("name", "unit_cost", mode="after")
    @classmethod
    def _otro_fields(cls, value: object, info: ValidationInfo) -> object:
        if "supply_id" not in info.data:
            return value  # `supply_id` failed: its own error is enough
        is_otro = info.data["supply_id"] is None
        if not is_otro and value is not None:
            raise PydanticCustomError(
                "otro_field_not_allowed", "Only an Otro supply line takes this field"
            )
        if is_otro and value is None:
            raise PydanticCustomError("missing", "Field required")
        return value


SupplyLines = Annotated[list[SupplyLine], Field(max_length=SUPPLY_LINES_MAX)]
"""0 to 10 lines; a longer list fails with `too_long`."""


LabourAmount = Annotated[Money, Field(le=LABOUR_AMOUNT_MAX)]
LabourRate = Annotated[Money, Field(le=LABOUR_RATE_MAX)]
LabourMinutes = Annotated[StrictInt, Field(ge=LABOUR_MINUTES_MIN, le=LABOUR_MINUTES_MAX)]
LabourMode = Literal["fixed", "hourly"]

# The value fields each labour mode takes (spec §3.1 *Labour input*, D30).
LABOUR_FIELDS: dict[str, tuple[str, ...]] = {
    "fixed": ("amount",),
    "hourly": ("rate", "minutes"),
}


class LabourItem(BaseModel):
    """One labour item, **Diseño** or **Posprocesado** (spec §3.1 *Labour input*, decision D30).

    `"fixed"` requires `amount` and rejects `rate` and `minutes`; `"hourly"`
    requires `rate` and `minutes` and rejects `amount`. A rejected field gets
    `labour_field_not_allowed` (the UI never sends one); an explicit `null` on
    it counts as omitted. A required field left out gets `missing`.
    """

    model_config = ConfigDict(extra="forbid")

    mode: LabourMode
    # `validate_default`: an omitted field also runs `_mode_fields` (`missing`).
    amount: LabourAmount | None = Field(default=None, validate_default=True)
    rate: LabourRate | None = Field(default=None, validate_default=True)
    minutes: LabourMinutes | None = Field(default=None, validate_default=True)

    @field_validator("amount", "rate", "minutes", mode="after")
    @classmethod
    def _mode_fields(cls, value: object, info: ValidationInfo) -> object:
        if "mode" not in info.data:
            return value  # `mode` failed: its own error is enough
        allowed = info.field_name in LABOUR_FIELDS[info.data["mode"]]
        if not allowed and value is not None:
            raise PydanticCustomError(
                "labour_field_not_allowed", "This labour mode does not take this field"
            )
        if allowed and value is None:
            raise PydanticCustomError("missing", "Field required")
        return value


class PrintJobCreate(BaseModel):
    """`printed_at` omitted means "now" (set by the service); `null` is rejected."""

    model_config = ConfigDict(extra="forbid")

    part_name: PartName
    printer_id: StrictInt
    filaments: FilamentLines
    supplies: SupplyLines = []
    print_time_minutes: PrintTimeMinutes
    status: Status
    failure_reason: OptionalText | None = None
    notes: OptionalText | None = None
    printed_at: Annotated[PrintedAt | None, NotNull] = None
    design: LabourItem | None = None
    postprocess: LabourItem | None = None


class PrintJobUpdate(BaseModel):
    """Partial edit: only the fields sent are applied (`model_dump(exclude_unset=True)`).

    `null` is rejected (`missing`) except on `failure_reason` and `notes`,
    where it clears the value, and on `design` and `postprocess`, where it
    sets the item to **No** (D30). `filaments` and `supplies`, when sent,
    replace every line of their list; a labour item, when sent, replaces the
    whole item; omitted, the stored values are kept.
    """

    model_config = ConfigDict(extra="forbid")

    part_name: Annotated[PartName | None, NotNull] = None
    printer_id: Annotated[StrictInt | None, NotNull] = None
    filaments: Annotated[FilamentLines | None, NotNull] = None
    supplies: Annotated[SupplyLines | None, NotNull] = None
    print_time_minutes: Annotated[PrintTimeMinutes | None, NotNull] = None
    status: Annotated[Status | None, NotNull] = None
    failure_reason: OptionalText | None = None
    notes: OptionalText | None = None
    printed_at: Annotated[PrintedAt | None, NotNull] = None
    design: LabourItem | None = None
    postprocess: LabourItem | None = None
