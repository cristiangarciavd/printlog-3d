"""Print job schemas (spec §3.1 `print_jobs`; AC-JOB-02 to 04, 12, 13, 22, 31, 32, 39)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from printlog.schemas.print_job import (
    GRAMS_USED_MAX,
    PART_NAME_MAX_LENGTH,
    PRINT_TIME_MINUTES_MAX,
    TEXT_MAX_LENGTH,
    PrintJobCreate,
    PrintJobUpdate,
)

ART = timezone(timedelta(hours=-3))
VALID = {
    "part_name": "Engranaje",
    "printer_id": 1,
    "filament_id": 2,
    "grams_used": 27.19,
    "print_time_minutes": 56,
    "status": "OK",
}
OPTIONAL_ON_CREATE = ("failure_reason", "notes", "printed_at")
UPDATE_FIELDS = tuple(PrintJobUpdate.model_fields)


def single_error(schema, **data) -> dict:
    with pytest.raises(ValidationError) as exc:
        schema(**data)
    (error,) = exc.value.errors()
    return error


def create_error(field, value) -> dict:
    error = single_error(PrintJobCreate, **{**VALID, field: value})
    assert error["loc"][0] == field
    return error


def test_bound_constants():
    assert (PART_NAME_MAX_LENGTH, GRAMS_USED_MAX, PRINT_TIME_MINUTES_MAX, TEXT_MAX_LENGTH) == (
        150,
        5000,
        20160,
        2000,
    )


def test_valid_create_defaults():
    job = PrintJobCreate(**VALID)
    assert job.grams_used == Decimal("27.2")
    assert (job.failure_reason, job.notes, job.printed_at) == (None, None, None)
    assert job.model_dump(exclude_unset=True).keys() == VALID.keys()


@pytest.mark.parametrize("field", list(VALID))
def test_create_required_fields(field):
    data = {k: v for k, v in VALID.items() if k != field}
    assert single_error(PrintJobCreate, **data)["type"] == "missing"


@pytest.mark.parametrize(
    ("value", "expected"),
    [(27.3, "27.3"), (27.19, "27.2"), (0.01, "0.1"), (4999.91, "5000.0")],
)
def test_grams_rounded_up(value, expected):  # AC-JOB-02
    grams = PrintJobCreate(**{**VALID, "grams_used": value}).grams_used
    assert isinstance(grams, Decimal)
    assert str(grams) == expected


@pytest.mark.parametrize(
    ("value", "error_type"),
    [
        (5000.01, "less_than_equal"),
        (0, "greater_than"),
        (-0.5, "greater_than"),
        (float("nan"), "finite_number"),
    ],
)
def test_grams_rejected(value, error_type):  # AC-JOB-02
    assert create_error("grams_used", value)["type"] == error_type


@pytest.mark.parametrize("value", [0, 20161, "56", 56.0])
def test_minutes_rejected(value):  # AC-JOB-03
    create_error("print_time_minutes", value)


def test_minutes_bounds_valid():  # AC-JOB-03
    assert PrintJobCreate(**{**VALID, "print_time_minutes": 20160}).print_time_minutes == 20160
    assert PrintJobCreate(**{**VALID, "print_time_minutes": 1}).print_time_minutes == 1


def test_part_name_trimmed():  # AC-JOB-04
    assert PrintJobCreate(**{**VALID, "part_name": "  Engranaje  "}).part_name == "Engranaje"
    name = "x" * PART_NAME_MAX_LENGTH
    assert PrintJobCreate(**{**VALID, "part_name": f"  {name}  "}).part_name == name


@pytest.mark.parametrize(
    ("value", "error_type"),
    [("x" * 151, "string_too_long"), ("   ", "string_too_short"), ("", "string_too_short")],
)
def test_part_name_rejected(value, error_type):  # AC-JOB-04, AC-JOB-39
    assert create_error("part_name", value)["type"] == error_type


@pytest.mark.parametrize("field", ["notes", "failure_reason"])
@pytest.mark.parametrize("schema", [PrintJobCreate, PrintJobUpdate])
def test_text_fields(schema, field):  # AC-JOB-31, AC-JOB-23
    base = VALID if schema is PrintJobCreate else {}
    text = "a" * TEXT_MAX_LENGTH
    assert getattr(schema(**base, **{field: text}), field) == text
    assert getattr(schema(**base, **{field: f"   {text}  "}), field) == text
    assert getattr(schema(**base, **{field: "  warping  "}), field) == "warping"
    assert getattr(schema(**base, **{field: "   "}), field) is None
    assert getattr(schema(**base, **{field: ""}), field) is None
    error = single_error(schema, **base, **{field: f" {text}a "})
    assert (error["type"], error["loc"]) == ("string_too_long", (field,))


@pytest.mark.parametrize("field", ["production_cost", "image_path"])
@pytest.mark.parametrize("schema", [PrintJobCreate, PrintJobUpdate])
def test_unknown_fields_forbidden(schema, field):  # AC-JOB-22
    base = VALID if schema is PrintJobCreate else {}
    error = single_error(schema, **base, **{field: 1})
    assert (error["type"], error["loc"]) == ("extra_forbidden", (field,))


@pytest.mark.parametrize("field", ["printer_id", "filament_id"])
@pytest.mark.parametrize("value", ["1", 1.0, True])
def test_ids_strict_int(field, value):  # AC-JOB-22
    assert create_error(field, value)["type"] in ("int_type", "bool_type")
    error = single_error(PrintJobUpdate, **{field: value})
    assert error["loc"][0] == field


@pytest.mark.parametrize("status", ["ok", "PENDING", None])
def test_status_rejected(status):
    create_error("status", status)


def test_printed_at_naive_rejected():  # AC-JOB-12
    assert create_error("printed_at", datetime(2026, 3, 1, 10, 30))["type"] == "timezone_aware"
    error = single_error(PrintJobUpdate, printed_at="2026-03-01T10:30:00")
    assert error["type"] == "timezone_aware"


def test_printed_at_null_is_missing():  # AC-JOB-13
    assert create_error("printed_at", None)["type"] == "missing"
    error = single_error(PrintJobUpdate, printed_at=None)
    assert (error["type"], error["loc"]) == ("missing", ("printed_at",))


@pytest.mark.parametrize("schema", [PrintJobCreate, PrintJobUpdate])
def test_printed_at_truncated_to_minute(schema):
    base = VALID if schema is PrintJobCreate else {}
    value = schema(**base, printed_at="2026-03-01T10:30:59.999999-03:00").printed_at
    assert value == datetime(2026, 3, 1, 10, 30, tzinfo=ART)
    assert value.utcoffset() == timedelta(hours=-3)


def test_printed_at_has_no_future_check():
    future = datetime(2999, 1, 1, tzinfo=ART)
    assert PrintJobCreate(**VALID, printed_at=future).printed_at == future


def test_update_all_optional():
    assert PrintJobUpdate().model_dump(exclude_unset=True) == {}
    assert set(UPDATE_FIELDS) == set(PrintJobCreate.model_fields)


@pytest.mark.parametrize(
    "field", [f for f in UPDATE_FIELDS if f not in ("notes", "failure_reason")]
)
def test_update_null_is_missing(field):  # AC-JOB-32
    error = single_error(PrintJobUpdate, **{field: None})
    assert (error["type"], error["loc"]) == ("missing", (field,))


@pytest.mark.parametrize("field", ["notes", "failure_reason"])
def test_update_null_clears_text(field):  # AC-JOB-32, AC-JOB-23
    assert PrintJobUpdate(**{field: None}).model_dump(exclude_unset=True) == {field: None}


def test_update_values_validated_like_create():
    update = PrintJobUpdate(part_name="  Tapa ", grams_used=0.01, status="FAILED")
    assert update.model_dump(exclude_unset=True) == {
        "part_name": "Tapa",
        "grams_used": Decimal("0.1"),
        "status": "FAILED",
    }
    assert single_error(PrintJobUpdate, print_time_minutes=0)["loc"] == ("print_time_minutes",)
