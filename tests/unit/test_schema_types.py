"""`TrimmedStr`, `Money`, `Grams` and `Percent` (spec §1.1 *Validation Boundary*, §3.1)."""

from decimal import Decimal
from typing import Annotated

import pytest
from pydantic import BaseModel, Field, ValidationError

from printlog.schemas.types import Grams, Money, Percent, TrimmedStr, to_decimal


class Sample(BaseModel):
    name: Annotated[TrimmedStr, Field(min_length=1, max_length=10)] = "x"
    price: Annotated[Money, Field(le=100000)] = 0


def error_type(**data) -> str:
    with pytest.raises(ValidationError) as exc:
        Sample(**data)
    (error,) = exc.value.errors()
    return error["type"]


def test_trimmed_str():
    assert Sample(name="  Estudio  ").name == "Estudio"
    assert error_type(name="   ") == "string_too_short"
    assert error_type(name="x" * 11) == "string_too_long"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (0, 0),
        (150, 150),
        ("150.2", 151),
        (Decimal("0.3"), 1),
        (0.3, 1),
        (27.3, 28),
        (100000, 100000),
        (99999.01, 100000),
        (" 12 ", 12),
    ],
)
def test_money_rounds_up(raw, expected):
    value = Sample(price=raw).price
    assert value == expected
    assert type(value) is int


def test_float_goes_through_repr():
    # Decimal(27.3) would be 27.300000000000000710..., which rounds up to 27.4
    # at one decimal place (Grams); repr keeps the value the caller typed.
    assert to_decimal(27.3) == Decimal("27.3")
    assert to_decimal(27.19) == Decimal("27.19")


def test_negative_is_greater_than_equal():
    with pytest.raises(ValidationError) as exc:
        Sample(price=-1)
    (error,) = exc.value.errors()
    assert error["type"] == "greater_than_equal"
    assert error["ctx"] == {"ge": 0}


def test_upper_bound_checked_after_rounding():
    assert error_type(price="100000.2") == "less_than_equal"


@pytest.mark.parametrize(
    ("raw", "expected_type"),
    [
        ("abc", "decimal_parsing"),
        ("27,2", "decimal_parsing"),
        (float("nan"), "finite_number"),
        (float("inf"), "finite_number"),
        (float("-inf"), "finite_number"),
        ("NaN", "finite_number"),
        ("Infinity", "finite_number"),
        (Decimal("NaN"), "finite_number"),
        ("1e999999", "less_than_equal"),
        (True, "decimal_type"),
        (False, "decimal_type"),
        (None, "int_type"),
    ],
)
def test_bad_inputs_raise_only_validation_error(raw, expected_type):
    assert error_type(price=raw) == expected_type


def test_money_upper_bound_after_rounding_float():
    assert error_type(price=100000.2) == "less_than_equal"


class GramsSample(BaseModel):
    grams: Annotated[Grams, Field(le=5000)]


def grams_error(raw) -> dict:
    with pytest.raises(ValidationError) as exc:
        GramsSample(grams=raw)
    (error,) = exc.value.errors()
    return error


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (0.01, Decimal("0.1")),
        (27.3, Decimal("27.3")),
        (27.19, Decimal("27.2")),
        ("27.19", Decimal("27.2")),
        (4999.91, Decimal("5000.0")),
        (5000, Decimal("5000.0")),
        (1, Decimal("1.0")),
    ],
)
def test_grams_rounds_up_to_one_decimal(raw, expected):
    value = GramsSample(grams=raw).grams
    assert value == expected
    assert str(value) == str(expected)
    assert type(value) is Decimal


@pytest.mark.parametrize("raw", [-0.5, 0, "0", Decimal("0"), -1])
def test_grams_lower_bound_on_raw_value(raw):
    error = grams_error(raw)
    assert error["type"] == "greater_than"
    assert error["ctx"] == {"gt": 0}


@pytest.mark.parametrize(
    ("raw", "expected_type"),
    [
        (5000.01, "less_than_equal"),
        ("1e999999", "less_than_equal"),
        (float("nan"), "finite_number"),
        (float("inf"), "finite_number"),
        ("NaN", "finite_number"),
        ("Infinity", "finite_number"),
        (Decimal("NaN"), "finite_number"),
        ("abc", "decimal_parsing"),
        ("27,2", "decimal_parsing"),
        (True, "decimal_type"),
    ],
)
def test_grams_bad_inputs_raise_only_validation_error(raw, expected_type):
    assert grams_error(raw)["type"] == expected_type


class PercentSample(BaseModel):
    percent: Percent


@pytest.mark.parametrize("raw", [0, 100, 15])
def test_percent_valid(raw):
    assert PercentSample(percent=raw).percent == raw


@pytest.mark.parametrize(
    ("raw", "expected_type"),
    [
        (-1, "greater_than_equal"),
        (101, "less_than_equal"),
        (12.5, "int_type"),
        (4.0, "int_type"),
        ("4", "int_type"),
        (True, "int_type"),
    ],
)
def test_percent_rejects_without_rounding(raw, expected_type):
    with pytest.raises(ValidationError) as exc:
        PercentSample(percent=raw)
    (error,) = exc.value.errors()
    assert error["type"] == expected_type
