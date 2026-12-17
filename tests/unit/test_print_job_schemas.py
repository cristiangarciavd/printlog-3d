"""Print job schemas (spec §3.1 `print_jobs`, `print_job_filaments`, *Labour input*;
AC-JOB-02 to 04, 12, 13, 22, 31, 32, 39, 51, 62, 72)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from printlog.schemas.print_job import (
    FILAMENT_LINES_MAX,
    GRAMS_USED_MAX,
    PART_NAME_MAX_LENGTH,
    PRINT_TIME_MINUTES_MAX,
    SUPPLY_LINES_MAX,
    SUPPLY_QUANTITY_MAX,
    TEXT_MAX_LENGTH,
    FilamentLine,
    LabourItem,
    PrintJobCreate,
    PrintJobUpdate,
    SupplyLine,
)

ART = timezone(timedelta(hours=-3))
VALID = {
    "part_name": "Engranaje",
    "printer_id": 1,
    "filaments": [{"filament_id": 2, "grams_used": 27.19}],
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


def line_error(field, value) -> dict:
    """The error of line 0's `field` set to `value` (its loc names the line)."""
    line = {"filament_id": 2, "grams_used": 27.19, field: value}
    error = single_error(PrintJobCreate, **{**VALID, "filaments": [line]})
    assert error["loc"] == ("filaments", 0, field)
    return error


def test_bound_constants():
    assert (PART_NAME_MAX_LENGTH, GRAMS_USED_MAX, PRINT_TIME_MINUTES_MAX, TEXT_MAX_LENGTH) == (
        150,
        5000,
        20160,
        2000,
    )
    assert FILAMENT_LINES_MAX == 16


def test_valid_create_defaults():
    job = PrintJobCreate(**VALID)
    assert job.filaments == [FilamentLine(filament_id=2, grams_used=Decimal("27.2"))]
    assert job.supplies == []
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
    line = {"filament_id": 2, "grams_used": value}
    grams = PrintJobCreate(**{**VALID, "filaments": [line]}).filaments[0].grams_used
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
    assert line_error("grams_used", value)["type"] == error_type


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


@pytest.mark.parametrize("value", ["1", 1.0, True])
def test_ids_strict_int(value):  # AC-JOB-22
    assert create_error("printer_id", value)["type"] in ("int_type", "bool_type")
    error = single_error(PrintJobUpdate, printer_id=value)
    assert error["loc"][0] == "printer_id"
    assert line_error("filament_id", value)["type"] in ("int_type", "bool_type")
    error = single_error(PrintJobUpdate, filaments=[{"filament_id": value, "grams_used": 1}])
    assert error["loc"] == ("filaments", 0, "filament_id")


def _lines(n: int) -> list[dict]:
    return [{"filament_id": i + 1, "grams_used": 1} for i in range(n)]


@pytest.mark.parametrize(("count", "error_type"), [(0, "too_short"), (17, "too_long")])
@pytest.mark.parametrize("schema", [PrintJobCreate, PrintJobUpdate])
def test_filament_line_count(schema, count, error_type):  # AC-JOB-51
    base = VALID if schema is PrintJobCreate else {}
    error = single_error(schema, **{**base, "filaments": _lines(count)})
    assert (error["type"], error["loc"]) == (error_type, ("filaments",))


@pytest.mark.parametrize("count", [1, FILAMENT_LINES_MAX])
def test_filament_line_count_bounds_valid(count):  # AC-JOB-51
    assert len(PrintJobCreate(**{**VALID, "filaments": _lines(count)}).filaments) == count
    assert len(PrintJobUpdate(filaments=_lines(count)).filaments) == count


def test_filaments_missing_on_create_and_null_on_update():  # AC-JOB-51
    data = {k: v for k, v in VALID.items() if k != "filaments"}
    error = single_error(PrintJobCreate, **data)
    assert (error["type"], error["loc"]) == ("missing", ("filaments",))
    error = single_error(PrintJobUpdate, filaments=None)
    assert (error["type"], error["loc"]) == ("missing", ("filaments",))


def test_filament_line_fields_required_and_closed():
    error = single_error(PrintJobCreate, **{**VALID, "filaments": [{"filament_id": 2}]})
    assert (error["type"], error["loc"]) == ("missing", ("filaments", 0, "grams_used"))
    line = {"filament_id": 2, "grams_used": 1, "position": 0}
    error = single_error(PrintJobCreate, **{**VALID, "filaments": [line]})
    assert (error["type"], error["loc"]) == ("extra_forbidden", ("filaments", 0, "position"))


def test_old_single_filament_fields_removed():
    for field in ("filament_id", "grams_used"):
        assert field not in PrintJobCreate.model_fields
        assert field not in PrintJobUpdate.model_fields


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
    "field",
    [f for f in UPDATE_FIELDS if f not in ("notes", "failure_reason", "design", "postprocess")],
)
def test_update_null_is_missing(field):  # AC-JOB-32
    error = single_error(PrintJobUpdate, **{field: None})
    assert (error["type"], error["loc"]) == ("missing", (field,))


@pytest.mark.parametrize("field", ["notes", "failure_reason"])
def test_update_null_clears_text(field):  # AC-JOB-32, AC-JOB-23
    assert PrintJobUpdate(**{field: None}).model_dump(exclude_unset=True) == {field: None}


def test_update_values_validated_like_create():
    update = PrintJobUpdate(
        part_name="  Tapa ", filaments=[{"filament_id": 3, "grams_used": 0.01}], status="FAILED"
    )
    assert update.model_dump(exclude_unset=True) == {
        "part_name": "Tapa",
        "filaments": [{"filament_id": 3, "grams_used": Decimal("0.1")}],
        "status": "FAILED",
    }
    assert single_error(PrintJobUpdate, print_time_minutes=0)["loc"] == ("print_time_minutes",)


# --- Supply lines (D27; AC-JOB-62) ---------------------------------------------

CATALOG = {"supply_id": 1, "quantity": 2}
OTRO = {"supply_id": None, "quantity": 1, "name": "Caja", "unit_cost": 500}


def supply_error(line: dict) -> dict:
    error = single_error(PrintJobCreate, **{**VALID, "supplies": [line]})
    assert error["loc"][:2] == ("supplies", 0)
    return error


def test_supply_bound_constants():
    assert (SUPPLY_LINES_MAX, SUPPLY_QUANTITY_MAX) == (10, 100)


def test_supply_lines_valid():
    job = PrintJobCreate(**VALID, supplies=[CATALOG, {**OTRO, "name": "  Caja ", "unit_cost": 499.2}])
    assert job.supplies == [
        SupplyLine(supply_id=1, quantity=2),
        SupplyLine(supply_id=None, quantity=1, name="Caja", unit_cost=500),
    ]
    # A catalog line may send `null` for the Otro fields.
    assert PrintJobCreate(**VALID, supplies=[{**CATALOG, "name": None, "unit_cost": None}])
    # Two Otro lines with the same name are fine (the schema has no duplicate rule).
    assert len(PrintJobCreate(**VALID, supplies=[OTRO, OTRO]).supplies) == 2


@pytest.mark.parametrize("schema", [PrintJobCreate, PrintJobUpdate])
def test_supply_line_count(schema):  # AC-JOB-62
    data = {**VALID} if schema is PrintJobCreate else {}
    assert len(schema(**data, supplies=[OTRO] * 10).supplies) == 10
    assert schema(**data, supplies=[]).supplies == []
    error = single_error(schema, **data, supplies=[OTRO] * 11)
    assert (error["type"], error["loc"]) == ("too_long", ("supplies",))


@pytest.mark.parametrize(
    ("quantity", "error_type"),
    [(0, "greater_than_equal"), (101, "less_than_equal"), (1.5, "int_type"), ("2", "int_type")],
)
def test_supply_quantity_rejected(quantity, error_type):  # AC-JOB-62
    error = supply_error({**CATALOG, "quantity": quantity})
    assert (error["type"], error["loc"]) == (error_type, ("supplies", 0, "quantity"))


@pytest.mark.parametrize("field", ["name", "unit_cost"])
def test_otro_requires_name_and_unit_cost(field):  # AC-JOB-62
    line = {k: v for k, v in OTRO.items() if k != field}
    error = supply_error(line)
    assert (error["type"], error["loc"]) == ("missing", ("supplies", 0, field))
    error = supply_error({**OTRO, field: None})
    assert (error["type"], error["loc"]) == ("missing", ("supplies", 0, field))


@pytest.mark.parametrize(("field", "value"), [("name", "Caja"), ("unit_cost", 500)])
def test_catalog_line_rejects_otro_fields(field, value):  # AC-JOB-62
    error = supply_error({**CATALOG, field: value})
    assert (error["type"], error["loc"]) == ("otro_field_not_allowed", ("supplies", 0, field))


def test_supply_line_fields():
    assert supply_error({"quantity": 1})["type"] == "missing"  # `supply_id` is required
    assert supply_error({**CATALOG, "supply_id": "1"})["type"] == "int_type"
    assert supply_error({**CATALOG, "extra": 1})["type"] == "extra_forbidden"
    assert supply_error({**OTRO, "name": "x" * 101})["type"] == "string_too_long"
    assert supply_error({**OTRO, "name": "   "})["type"] == "string_too_short"
    assert supply_error({**OTRO, "unit_cost": 1_000_001})["type"] == "less_than_equal"
    assert supply_error({**OTRO, "unit_cost": -1})["type"] == "greater_than_equal"


def test_update_supplies_optional_and_null_rejected():  # AC-JOB-62
    assert "supplies" not in PrintJobUpdate().model_dump(exclude_unset=True)
    error = single_error(PrintJobUpdate, supplies=None)
    assert (error["type"], error["loc"]) == ("missing", ("supplies",))


# --- Labour items (D30, §3.1 *Labour input*, AC-JOB-72) ---------------------------


@pytest.mark.parametrize(
    ("item", "error_type", "loc"),
    [
        ({"mode": "fixed"}, "missing", ("design", "amount")),
        ({"mode": "fixed", "amount": 3000, "rate": 5000}, "labour_field_not_allowed", ("design", "rate")),
        ({"mode": "fixed", "amount": 3000, "minutes": 30}, "labour_field_not_allowed", ("design", "minutes")),
        ({"mode": "hourly", "rate": 5000}, "missing", ("design", "minutes")),
        ({"mode": "hourly", "minutes": 30}, "missing", ("design", "rate")),
        (
            {"mode": "hourly", "amount": 1, "rate": 1, "minutes": 1},
            "labour_field_not_allowed",
            ("design", "amount"),
        ),
        ({"mode": "x"}, "literal_error", ("design", "mode")),
        ({"amount": 1}, "missing", ("design", "mode")),
        ({"mode": "fixed", "amount": 10000001}, "less_than_equal", ("design", "amount")),
        ({"mode": "fixed", "amount": -1}, "greater_than_equal", ("design", "amount")),
        ({"mode": "fixed", "amount": "abc"}, "decimal_parsing", ("design", "amount")),
        ({"mode": "hourly", "rate": 1000001, "minutes": 1}, "less_than_equal", ("design", "rate")),
        ({"mode": "hourly", "rate": 1, "minutes": 0}, "greater_than_equal", ("design", "minutes")),
        ({"mode": "hourly", "rate": 1, "minutes": 20161}, "less_than_equal", ("design", "minutes")),
        ({"mode": "hourly", "rate": 1, "minutes": 1.5}, "int_type", ("design", "minutes")),
        ({"mode": "hourly", "rate": 1, "minutes": 30.0}, "int_type", ("design", "minutes")),
        ({"mode": "fixed", "amount": 1, "extra": 1}, "extra_forbidden", ("design", "extra")),
    ],
)
def test_labour_item_rejected(item, error_type, loc):  # AC-JOB-72
    for schema, data in ((PrintJobCreate, VALID), (PrintJobUpdate, {})):
        error = single_error(schema, **data, design=item)
        assert (error["type"], error["loc"]) == (error_type, loc)
    postprocess = single_error(PrintJobUpdate, postprocess=item)
    assert (postprocess["type"], postprocess["loc"]) == (error_type, ("postprocess", *loc[1:]))


@pytest.mark.parametrize(
    ("item", "dumped"),
    [
        ({"mode": "fixed", "amount": 3000}, {"mode": "fixed", "amount": 3000, "rate": None, "minutes": None}),
        # An explicit `null` on a field the mode rejects counts as omitted.
        (
            {"mode": "fixed", "amount": 1, "rate": None},
            {"mode": "fixed", "amount": 1, "rate": None, "minutes": None},
        ),
        (
            {"mode": "hourly", "rate": 5000, "minutes": 30, "amount": None},
            {"mode": "hourly", "amount": None, "rate": 5000, "minutes": 30},
        ),
        # Money is rounded up; the bounds are inclusive.
        ({"mode": "fixed", "amount": 2999.1}, {"mode": "fixed", "amount": 3000, "rate": None, "minutes": None}),
        ({"mode": "fixed", "amount": 10000000}, {"mode": "fixed", "amount": 10000000, "rate": None, "minutes": None}),
        ({"mode": "fixed", "amount": 0}, {"mode": "fixed", "amount": 0, "rate": None, "minutes": None}),
        (
            {"mode": "hourly", "rate": 1000000, "minutes": 20160},
            {"mode": "hourly", "amount": None, "rate": 1000000, "minutes": 20160},
        ),
        (
            {"mode": "hourly", "rate": "0", "minutes": 1},
            {"mode": "hourly", "amount": None, "rate": 0, "minutes": 1},
        ),
    ],
)
def test_labour_item_valid(item, dumped):  # AC-JOB-72
    assert LabourItem(**item).model_dump() == dumped
    job = PrintJobCreate(**VALID, design=item, postprocess=item)
    assert job.design.model_dump() == dumped and job.postprocess.model_dump() == dumped


def test_labour_defaults_to_no():  # D30: both items default to `None` (No)
    job = PrintJobCreate(**VALID)
    assert (job.design, job.postprocess) == (None, None)
    assert PrintJobCreate(**VALID, design=None).design is None


def test_update_labour_null_means_no_and_omitted_keeps():  # §3.1 *Labour input*
    assert PrintJobUpdate(design=None).model_dump(exclude_unset=True) == {"design": None}
    assert PrintJobUpdate(postprocess=None).model_dump(exclude_unset=True) == {"postprocess": None}
    assert "design" not in PrintJobUpdate(part_name="x").model_dump(exclude_unset=True)
