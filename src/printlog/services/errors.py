"""Domain errors raised by services (spec §1.1 *Error Model*).

Exception messages are English; the UI maps `ErrorCode` members and
`not_found` to Spanish texts in `printlog.ui.messages`.
"""

from enum import StrEnum


class ErrorCode(StrEnum):
    INACTIVE_PRINTER = "inactive_printer"
    INACTIVE_FILAMENT = "inactive_filament"
    DUPLICATE_FILAMENT = "duplicate_filament"
    INACTIVE_SUPPLY = "inactive_supply"
    DUPLICATE_SUPPLY = "duplicate_supply"
    FAILURE_REASON_REQUIRED = "failure_reason_required"
    FAILED_JOB_QUOTE = "failed_job_quote"
    ZERO_UNIT_PRICE = "zero_unit_price"
    PRINTED_AT_IN_FUTURE = "printed_at_in_future"
    INVALID_IMAGE = "invalid_image"


# The one field each code may name (`None`: the error is not about one field).
ERROR_FIELDS: dict[ErrorCode, str | None] = {
    ErrorCode.INACTIVE_PRINTER: "printer_id",
    ErrorCode.INACTIVE_FILAMENT: "filament_id",
    ErrorCode.DUPLICATE_FILAMENT: "filament_id",
    ErrorCode.INACTIVE_SUPPLY: "supply_id",
    ErrorCode.DUPLICATE_SUPPLY: "supply_id",
    ErrorCode.FAILURE_REASON_REQUIRED: "failure_reason",
    ErrorCode.FAILED_JOB_QUOTE: None,
    ErrorCode.ZERO_UNIT_PRICE: None,
    ErrorCode.PRINTED_AT_IN_FUTURE: "printed_at",
    ErrorCode.INVALID_IMAGE: "image",
}


class DomainError(Exception):
    """A business-rule violation with a stable `code` and its fixed `field`.

    `index` is the 0-based line of a filament or supply line error (spec §1.1
    *Line-indexed errors*); `None` for an error that is not about a line.
    """

    def __init__(self, code: ErrorCode, field: str | None, *, index: int | None = None) -> None:
        # `isinstance`, not value membership: a `StrEnum` equals its string.
        if not isinstance(code, ErrorCode):
            raise TypeError(f"code must be an ErrorCode member, got {type(code).__name__}")
        expected = ERROR_FIELDS[code]
        if field != expected:
            raise ValueError(f"{code.value} takes field {expected!r}, got {field!r}")
        line = "" if index is None else f", line: {index}"
        super().__init__(f"{code.value} (field: {field}{line})")
        self.code = code
        self.field = field
        self.index = index


class NotFoundError(Exception):
    """`resource` (e.g. `"print_job"`) does not exist; `loc` is the field that named it.

    `index` is the 0-based line when a filament or supply line names the missing item.
    """

    def __init__(self, resource: str, loc: str, *, index: int | None = None) -> None:
        line = "" if index is None else f", line {index}"
        super().__init__(f"{resource} not found ({loc}{line})")
        self.resource = resource
        self.loc = loc
        self.index = index
