"""Supply schemas (spec §3.1 `supplies`, D27; AC-CAT-31)."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from printlog.schemas.supply import UNIT_COST_MAX, SupplyCreate, SupplyUpdate
from printlog.ui import messages

SUPPLY = {"name": "Imán 10 mm", "unit_cost": 150}


def single_error(schema, **data) -> dict:
    with pytest.raises(ValidationError) as exc:
        schema(**data)
    (error,) = exc.value.errors()
    return error


def test_valid_create_and_trimmed_name():
    assert SupplyCreate(**SUPPLY).model_dump() == SUPPLY
    assert SupplyCreate(name="  Imán 10 mm ", unit_cost=150).name == "Imán 10 mm"
    assert UNIT_COST_MAX == 1_000_000


@pytest.mark.parametrize("field", list(SUPPLY))
def test_create_fields_are_required(field):
    data = {k: v for k, v in SUPPLY.items() if k != field}
    error = single_error(SupplyCreate, **data)
    assert (error["type"], error["loc"]) == ("missing", (field,))


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("1500.4"), 1501),
        (1500.4, 1501),
        (0, 0),
        (1_000_000, 1_000_000),
        ("999999.2", 1_000_000),
    ],
)
def test_unit_cost_valid(value, expected):
    # AC-CAT-31: rounded up (`Money`), `0` valid
    assert SupplyCreate(**{**SUPPLY, "unit_cost": value}).unit_cost == expected
    assert SupplyUpdate(unit_cost=value).unit_cost == expected


@pytest.mark.parametrize(
    ("value", "expected_type"),
    [
        (-1, "greater_than_equal"),
        (1_000_001, "less_than_equal"),
        (1_000_000.5, "less_than_equal"),
        ("abc", "decimal_parsing"),
        (float("nan"), "finite_number"),
    ],
)
def test_unit_cost_rejected(value, expected_type):
    error = single_error(SupplyCreate, **{**SUPPLY, "unit_cost": value})
    assert (error["type"], error["loc"]) == (expected_type, ("unit_cost",))
    assert single_error(SupplyUpdate, unit_cost=value)["type"] == expected_type


@pytest.mark.parametrize(
    ("name", "expected_type"),
    [("", "string_too_short"), ("   ", "string_too_short"), ("x" * 101, "string_too_long")],
)
def test_name_rejected(name, expected_type):
    error = single_error(SupplyCreate, **{**SUPPLY, "name": name})
    assert (error["type"], error["loc"]) == (expected_type, ("name",))
    assert single_error(SupplyUpdate, name=name)["type"] == expected_type


def test_name_at_maximum_length():
    assert SupplyCreate(**{**SUPPLY, "name": "x" * 100}).name == "x" * 100


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("name", "   ", "Completá este campo."),
        ("name", "x" * 101, "Máximo 100 caracteres."),
        ("unit_cost", -1, "No puede ser negativo."),
        ("unit_cost", 1_000_001, "El máximo es $ 1.000.000."),
        ("unit_cost", "Infinity", messages.INVALID_NUMBER),
    ],
)
def test_spanish_messages(field, value, expected):
    error = single_error(SupplyCreate, **{**SUPPLY, field: value})
    assert messages.validation_message(error) == expected


@pytest.mark.parametrize("extra", ["is_active", "id", "created_at"])
def test_extra_fields_forbidden(extra):
    for schema, data in ((SupplyCreate, SUPPLY), (SupplyUpdate, {})):
        error = single_error(schema, **{**data, extra: True})
        assert (error["type"], error["loc"]) == ("extra_forbidden", (extra,))


@pytest.mark.parametrize("field", list(SUPPLY))
def test_update_null_is_missing(field):
    error = single_error(SupplyUpdate, **{field: None})
    assert (error["type"], error["loc"]) == ("missing", (field,))


def test_update_dumps_only_fields_sent():
    assert SupplyUpdate().model_dump(exclude_unset=True) == {}
    assert SupplyUpdate(unit_cost=10.2).model_dump(exclude_unset=True) == {"unit_cost": 11}
