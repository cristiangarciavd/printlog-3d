"""Print job input schemas (spec §3.1 `print_jobs`, §1.1 *Validation Boundary*).

Per-field rules only. The cross-field rules (`failure_reason` required for
`FAILED`, cleared for `OK`) and the "not in the future" check on `printed_at`
live in `services/print_job.py`.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StrictInt

from printlog.schemas.types import Grams, NotNull, TrimmedStr

PART_NAME_MAX_LENGTH = 150
GRAMS_USED_MAX = 5000
FILAMENT_LINES_MIN = 1
FILAMENT_LINES_MAX = 16
PRINT_TIME_MINUTES_MIN = 1
PRINT_TIME_MINUTES_MAX = 20160
TEXT_MAX_LENGTH = 2000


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


class PrintJobCreate(BaseModel):
    """`printed_at` omitted means "now" (set by the service); `null` is rejected."""

    model_config = ConfigDict(extra="forbid")

    part_name: PartName
    printer_id: StrictInt
    filaments: FilamentLines
    print_time_minutes: PrintTimeMinutes
    status: Status
    failure_reason: OptionalText | None = None
    notes: OptionalText | None = None
    printed_at: Annotated[PrintedAt | None, NotNull] = None


class PrintJobUpdate(BaseModel):
    """Partial edit: only the fields sent are applied (`model_dump(exclude_unset=True)`).

    `null` is rejected (`missing`) except on `failure_reason` and `notes`,
    where it clears the value. `filaments`, when sent, replaces every line.
    """

    model_config = ConfigDict(extra="forbid")

    part_name: Annotated[PartName | None, NotNull] = None
    printer_id: Annotated[StrictInt | None, NotNull] = None
    filaments: Annotated[FilamentLines | None, NotNull] = None
    print_time_minutes: Annotated[PrintTimeMinutes | None, NotNull] = None
    status: Annotated[Status | None, NotNull] = None
    failure_reason: OptionalText | None = None
    notes: OptionalText | None = None
    printed_at: Annotated[PrintedAt | None, NotNull] = None
