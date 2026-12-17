"""Pydantic error -> Spanish text (spec §5 *UI texts* *Validation*, §1.1 *Error Model*)."""

import pytest
from pydantic import ValidationError

from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.schemas.printer import PrinterCreate, PrinterUpdate
from printlog.ui import messages

PRINTER = {"name": "Bambu Lab A1", "power_watts": 150, "spare_parts_cost": 500000, "useful_life_hours": 5000}
FILAMENT = {"brand": "Grilon3", "material": "PLA", "color": "Negro", "price_per_kg": 20000}


def _message(schema, data, field):
    with pytest.raises(ValidationError) as info:
        schema.model_validate(data)
    errors = [e for e in info.value.errors() if e["loc"][0] == field]
    assert len(errors) == 1, info.value.errors()
    return messages.validation_message(errors[0])


@pytest.mark.parametrize(
    "field, value, expected",
    [
        ("name", "   ", messages.REQUIRED),
        ("name", "", messages.REQUIRED),
        ("name", "x" * 101, "Máximo 100 caracteres."),
        ("power_watts", 0, "Tiene que ser al menos 1."),
        ("power_watts", -5, "Tiene que ser al menos 1."),
        ("power_watts", 10001, "El máximo es 10.000 W."),
        ("power_watts", 1.5, messages.INVALID_NUMBER),
        ("spare_parts_cost", -1, "No puede ser negativo."),
        ("spare_parts_cost", 500000001, "El máximo es $ 500.000.000."),
        ("spare_parts_cost", "abc", messages.INVALID_NUMBER),
        ("spare_parts_cost", "NaN", messages.INVALID_NUMBER),
        ("useful_life_hours", 0, "Tiene que ser al menos 1."),
        ("useful_life_hours", 100001, "El máximo es 100.000 h."),
        ("useful_life_hours", 5000.0, messages.INVALID_NUMBER),
    ],
)
def test_printer_fields(field, value, expected):
    assert _message(PrinterCreate, PRINTER | {field: value}, field) == expected
    assert _message(PrinterUpdate, {field: value}, field) == expected


@pytest.mark.parametrize(
    "field, value, expected",
    [
        ("material", "", messages.REQUIRED),
        ("material", "x" * 51, "Máximo 50 caracteres."),
        ("color", " ", messages.REQUIRED),
        ("color", "x" * 51, "Máximo 50 caracteres."),
        ("brand", "", messages.REQUIRED),
        ("brand", "x" * 101, "Máximo 100 caracteres."),
        ("price_per_kg", -1, "No puede ser negativo."),
        ("price_per_kg", 2000001, "El máximo es $ 2.000.000."),
        ("price_per_kg", "Infinity", messages.INVALID_NUMBER),
    ],
)
def test_filament_fields(field, value, expected):
    assert _message(FilamentCreate, FILAMENT | {field: value}, field) == expected
    assert _message(FilamentUpdate, {field: value}, field) == expected


@pytest.mark.parametrize("field", ["name", "power_watts", "spare_parts_cost", "useful_life_hours"])
def test_missing_field(field):
    data = {k: v for k, v in PRINTER.items() if k != field}
    assert _message(PrinterCreate, data, field) == messages.REQUIRED


def test_null_in_update_is_missing():
    assert _message(PrinterUpdate, {"name": None}, "name") == messages.REQUIRED


@pytest.mark.parametrize(
    "error, expected",
    [
        ({"type": "missing", "loc": ("printer_id",)}, messages.REQUIRED_CHOICE),
        ({"type": "string_too_short", "loc": ("filament_id",)}, messages.REQUIRED_CHOICE),
        ({"type": "greater_than", "loc": ("grams_used",), "ctx": {"gt": 0}}, messages.GREATER_THAN_ZERO),
        ({"type": "greater_than_equal", "loc": ("quantity",), "ctx": {"ge": 1}}, "Tiene que ser al menos 1."),
        ({"type": "less_than_equal", "loc": ("quantity",), "ctx": {"le": 1000}}, "El máximo es 1.000."),
        ({"type": "less_than_equal", "loc": ("other",), "ctx": {"le": 7}}, "El máximo es 7."),
        ({"type": "int_type", "loc": ("power_watts",)}, messages.INVALID_NUMBER),
        ({"type": "decimal_parsing", "loc": ("price_per_kg",)}, messages.INVALID_NUMBER),
        ({"type": "finite_number", "loc": ("price_per_kg",)}, messages.INVALID_NUMBER),
        ({"type": "timezone_aware", "loc": ("printed_at",)}, messages.INVALID_DATE),
        ({"type": "no_such_type", "loc": ("name",)}, messages.UNEXPECTED_ERROR),
        ({"type": "string_too_long", "loc": ("name",)}, messages.UNEXPECTED_ERROR),
        ({}, messages.UNEXPECTED_ERROR),
    ],
)
def test_validation_message_by_type(error, expected):
    assert messages.validation_message(error) == expected


def test_docstring_no_longer_defers_to_m22():
    assert "M2.2" not in (messages.__doc__ or "")


# --- Labour items (D30) -------------------------------------------------------


@pytest.mark.parametrize(
    "item, field, expected",
    [
        ({"mode": "fixed"}, "amount", messages.REQUIRED),
        ({"mode": "fixed", "amount": 10000001}, "amount", "El máximo es $ 10.000.000."),
        ({"mode": "fixed", "amount": -1}, "amount", "No puede ser negativo."),
        ({"mode": "hourly", "rate": 1000001, "minutes": 1}, "rate", "El máximo es $ 1.000.000."),
        ({"mode": "hourly", "rate": 1, "minutes": 0}, "minutes", "Tiene que ser al menos 1."),
        ({"mode": "hourly", "rate": 1, "minutes": 20161}, "minutes", "El máximo es 20.160 min."),
        ({"mode": "hourly", "rate": 1, "minutes": 1.5}, "minutes", messages.INVALID_NUMBER),
        (
            {"mode": "fixed", "amount": 1, "rate": 1},
            "rate",
            "Este dato no se usa con esta forma de cobro.",
        ),
    ],
)
@pytest.mark.parametrize("item_name", ["design", "postprocess"])
def test_labour_fields(item_name, item, field, expected):
    from printlog.schemas.print_job import PrintJobUpdate

    with pytest.raises(ValidationError) as info:
        PrintJobUpdate.model_validate({item_name: item})
    (error,) = info.value.errors()
    assert error["loc"] == (item_name, field)
    assert messages.validation_message(error) == expected
