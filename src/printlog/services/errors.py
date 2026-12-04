"""Domain errors raised by services (spec §1.1 *Error Model*).

Exception messages are English; the UI maps `ErrorCode` members and
`not_found` to Spanish texts in `printlog.ui.messages`.
"""

from enum import StrEnum


class ErrorCode(StrEnum):
    INACTIVE_PRINTER = "inactive_printer"
    INACTIVE_FILAMENT = "inactive_filament"
    FAILURE_REASON_REQUIRED = "failure_reason_required"
    FAILED_JOB_QUOTE = "failed_job_quote"
    ZERO_UNIT_PRICE = "zero_unit_price"
    PRINTED_AT_IN_FUTURE = "printed_at_in_future"
    INVALID_IMAGE = "invalid_image"


# The one field each code may name (`None`: the error is not about one field).
ERROR_FIELDS: dict[ErrorCode, str | None] = {
    ErrorCode.INACTIVE_PRINTER: "printer_id",
    ErrorCode.INACTIVE_FILAMENT: "filament_id",
    ErrorCode.FAILURE_REASON_REQUIRED: "failure_reason",
    ErrorCode.FAILED_JOB_QUOTE: None,
    ErrorCode.ZERO_UNIT_PRICE: None,
    ErrorCode.PRINTED_AT_IN_FUTURE: "printed_at",
    ErrorCode.INVALID_IMAGE: "image",
}


class DomainError(Exception):
    """A business-rule violation with a stable `code` and its fixed `field`."""

    def __init__(self, code: ErrorCode, field: str | None) -> None:
        # `isinstance`, not value membership: a `StrEnum` equals its string.
        if not isinstance(code, ErrorCode):
            raise TypeError(f"code must be an ErrorCode member, got {type(code).__name__}")
        expected = ERROR_FIELDS[code]
        if field != expected:
            raise ValueError(f"{code.value} takes field {expected!r}, got {field!r}")
        super().__init__(f"{code.value} (field: {field})")
        self.code = code
        self.field = field


class NotFoundError(Exception):
    """`resource` (e.g. `"print_job"`) does not exist; `loc` is the field that named it."""

    def __init__(self, resource: str, loc: str) -> None:
        super().__init__(f"{resource} not found ({loc})")
        self.resource = resource
        self.loc = loc
