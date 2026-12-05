"""Printer and filament schemas (spec §3.1; AC-CAT-02 to 07, 19)."""

import pytest
from pydantic import ValidationError

from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.schemas.printer import PrinterCreate, PrinterUpdate

PRINTER = {"name": "Bambu Lab A1", "power_watts": 150, "wear_cost_per_hour": 100}
FILAMENT = {"brand": "Grilon3", "material": "PLA", "color": "Negro", "price_per_kg": 25000}
SCHEMAS = [
    (PrinterCreate, PrinterUpdate, PRINTER),
    (FilamentCreate, FilamentUpdate, FILAMENT),
]


def single_error(schema, **data) -> dict:
    with pytest.raises(ValidationError) as exc:
        schema(**data)
    (error,) = exc.value.errors()
    return error


def printer_error(field, value) -> dict:
    return single_error(PrinterCreate, **{**PRINTER, field: value})


def filament_error(field, value) -> dict:
    return single_error(FilamentCreate, **{**FILAMENT, field: value})


def test_valid_create():
    assert PrinterCreate(**PRINTER).model_dump() == PRINTER
    assert FilamentCreate(**FILAMENT).model_dump() == FILAMENT


@pytest.mark.parametrize(("create", "_update", "valid"), SCHEMAS)
def test_create_fields_are_required(create, _update, valid):
    for field in valid:
        data = {k: v for k, v in valid.items() if k != field}
        error = single_error(create, **data)
        assert (error["type"], error["loc"]) == ("missing", (field,))


# AC-CAT-02


@pytest.mark.parametrize("schema", [PrinterCreate, PrinterUpdate])
def test_blank_name_is_too_short(schema):
    data = {**PRINTER, "name": "   "} if schema is PrinterCreate else {"name": "   "}
    error = single_error(schema, **data)
    assert (error["type"], error["loc"]) == ("string_too_short", ("name",))


def test_name_is_trimmed():
    assert PrinterCreate(**{**PRINTER, "name": "  Bambu Lab A1  "}).name == "Bambu Lab A1"
    assert PrinterUpdate(name="  Bambu Lab A1  ").name == "Bambu Lab A1"


@pytest.mark.parametrize("field", ["brand", "material", "color"])
def test_blank_filament_text_is_too_short(field):
    assert filament_error(field, "  ")["type"] == "string_too_short"
    assert single_error(FilamentUpdate, **{field: ""})["type"] == "string_too_short"


# AC-CAT-03


@pytest.mark.parametrize(
    ("schema", "update", "valid", "field", "limit"),
    [
        (PrinterCreate, PrinterUpdate, PRINTER, "name", 100),
        (FilamentCreate, FilamentUpdate, FILAMENT, "brand", 100),
        (FilamentCreate, FilamentUpdate, FILAMENT, "material", 50),
        (FilamentCreate, FilamentUpdate, FILAMENT, "color", 50),
    ],
)
def test_text_length_limits(schema, update, valid, field, limit):
    error = single_error(schema, **{**valid, field: "x" * (limit + 1)})
    assert (error["type"], error["loc"]) == ("string_too_long", (field,))
    assert single_error(update, **{field: "x" * (limit + 1)})["type"] == "string_too_long"
    assert getattr(schema(**{**valid, field: "x" * limit}), field) == "x" * limit
    padded = "  " + "x" * limit + "  "
    assert getattr(schema(**{**valid, field: padded}), field) == "x" * limit


# AC-CAT-04


@pytest.mark.parametrize("value", [1, 10000])
def test_power_watts_valid(value):
    assert PrinterCreate(**{**PRINTER, "power_watts": value}).power_watts == value


@pytest.mark.parametrize(
    ("value", "expected_type"),
    [
        (0, "greater_than_equal"),
        (10001, "less_than_equal"),
        (150.0, "int_type"),
        ("150", "int_type"),
        (True, "int_type"),
    ],
)
def test_power_watts_rejected(value, expected_type):
    error = printer_error("power_watts", value)
    assert (error["type"], error["loc"]) == (expected_type, ("power_watts",))
    assert single_error(PrinterUpdate, power_watts=value)["type"] == expected_type


# AC-CAT-05


@pytest.mark.parametrize(("value", "expected"), [(99999.1, 100000), (0, 0), ("150.2", 151)])
def test_wear_cost_valid(value, expected):
    assert PrinterCreate(**{**PRINTER, "wear_cost_per_hour": value}).wear_cost_per_hour == expected


@pytest.mark.parametrize(
    ("value", "expected_type"), [(100000.2, "less_than_equal"), (-1, "greater_than_equal")]
)
def test_wear_cost_rejected(value, expected_type):
    assert printer_error("wear_cost_per_hour", value)["type"] == expected_type
    assert single_error(PrinterUpdate, wear_cost_per_hour=value)["type"] == expected_type


# AC-CAT-06


def test_price_per_kg_upper_bound_valid():
    assert FilamentCreate(**{**FILAMENT, "price_per_kg": 2000000}).price_per_kg == 2000000


@pytest.mark.parametrize(
    ("value", "expected_type"),
    [
        (2000000.5, "less_than_equal"),
        ("abc", "decimal_parsing"),
        ("1e999999", "less_than_equal"),
        (float("nan"), "finite_number"),
        (-1, "greater_than_equal"),
    ],
)
def test_price_per_kg_rejected(value, expected_type):
    error = filament_error("price_per_kg", value)
    assert (error["type"], error["loc"]) == (expected_type, ("price_per_kg",))
    assert single_error(FilamentUpdate, price_per_kg=value)["type"] == expected_type


# AC-CAT-07


@pytest.mark.parametrize(("create", "update", "valid"), SCHEMAS)
@pytest.mark.parametrize("extra", ["is_deleted", "is_active", "id", "created_at"])
def test_extra_fields_forbidden(create, update, valid, extra):
    for schema, data in ((create, valid), (update, {})):
        error = single_error(schema, **{**data, extra: True})
        assert (error["type"], error["loc"]) == ("extra_forbidden", (extra,))


# Updates and AC-CAT-19


def test_update_dumps_only_fields_sent():
    assert PrinterUpdate().model_dump(exclude_unset=True) == {}
    assert PrinterUpdate(power_watts=200).model_dump(exclude_unset=True) == {"power_watts": 200}
    assert FilamentUpdate(color=" Rojo ", price_per_kg=10.2).model_dump(exclude_unset=True) == {
        "color": "Rojo",
        "price_per_kg": 11,
    }


@pytest.mark.parametrize(
    ("update", "field"),
    [(PrinterUpdate, f) for f in PRINTER] + [(FilamentUpdate, f) for f in FILAMENT],
)
def test_update_null_is_missing(update, field):
    error = single_error(update, **{field: None})
    assert (error["type"], error["loc"]) == ("missing", (field,))
