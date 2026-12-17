"""`QuoteRequest` (spec §4.4; AC-QTE-04 to 08, 12, 37)."""

import pytest
from pydantic import ValidationError

from printlog.schemas.quote import QuoteRequest

VALID = {"quantity": 4, "selected_tier": "3x"}


def errors(**data) -> list[dict]:
    with pytest.raises(ValidationError) as exc:
        QuoteRequest(**{**VALID, **data})
    return exc.value.errors()


def single_error(**data) -> dict:
    (error,) = errors(**data)
    return error


def test_field_order_and_defaults():
    assert list(QuoteRequest.model_fields) == [
        "client_name",
        "quantity",
        "selected_tier",
        "unit_price",
        "discount_percent",
        "notes",
        "supply_line_ids",
    ]
    quote = QuoteRequest(**VALID)
    assert quote.client_name is None
    assert quote.unit_price is None
    assert quote.discount_percent == 0
    assert quote.notes is None
    assert quote.supply_line_ids == []


def test_unknown_field_is_forbidden():
    error = single_error(note="x")
    assert (error["type"], error["loc"]) == ("extra_forbidden", ("note",))


# --- client_name (AC-QTE-12) ------------------------------------------------------


@pytest.mark.parametrize("value", ["", "   ", None])
def test_client_name_empty_is_none(value):
    assert QuoteRequest(**VALID, client_name=value).client_name is None


def test_client_name_trimmed_and_max_length():
    assert QuoteRequest(**VALID, client_name="  Ana  ").client_name == "Ana"
    assert QuoteRequest(**VALID, client_name="a" * 100).client_name == "a" * 100
    error = single_error(client_name="a" * 101)
    assert (error["type"], error["loc"]) == ("string_too_long", ("client_name",))


# --- quantity (AC-QTE-04) ---------------------------------------------------------


@pytest.mark.parametrize("value", [1, 1000])
def test_quantity_valid(value):
    assert QuoteRequest(**{**VALID, "quantity": value}).quantity == value


@pytest.mark.parametrize(
    ("value", "error_type"),
    [
        (0, "greater_than_equal"),
        (1001, "less_than_equal"),
        (4.0, "int_type"),
        ("4", "int_type"),
        (4.5, "int_type"),
    ],
)
def test_quantity_rejected(value, error_type):
    error = single_error(quantity=value)
    assert (error["type"], error["loc"]) == (error_type, ("quantity",))


# --- discount_percent (AC-QTE-05) -------------------------------------------------


@pytest.mark.parametrize("value", [0, 10, 100])
def test_discount_valid(value):
    assert QuoteRequest(**VALID, discount_percent=value).discount_percent == value


@pytest.mark.parametrize("value", [12.5, 10.0, "10", 101, -1])
def test_discount_rejected(value):
    error = single_error(discount_percent=value)
    assert error["loc"] == ("discount_percent",)


# --- selected_tier and unit_price (AC-QTE-06 to 08) -------------------------------


@pytest.mark.parametrize("tier", ["2x", "3x", "4x", "5x"])
def test_stored_tiers_take_no_unit_price(tier):
    assert QuoteRequest(**{**VALID, "selected_tier": tier}).unit_price is None
    assert QuoteRequest(**{**VALID, "selected_tier": tier, "unit_price": None}).unit_price is None


def test_invalid_tier_reports_only_the_tier():
    error = single_error(selected_tier="6x", unit_price=5000)
    assert (error["type"], error["loc"]) == ("literal_error", ("selected_tier",))


@pytest.mark.parametrize("data", [{}, {"unit_price": None}])
def test_custom_without_unit_price_is_missing(data):  # AC-QTE-06
    error = single_error(selected_tier="custom", **data)
    assert (error["type"], error["loc"]) == ("missing", ("unit_price",))


def test_stored_tier_with_unit_price_is_not_allowed():  # AC-QTE-07
    error = single_error(selected_tier="3x", unit_price=5000)
    assert (error["type"], error["loc"]) == ("unit_price_not_allowed", ("unit_price",))


def test_custom_unit_price_rounds_up():  # AC-QTE-08
    assert QuoteRequest(**VALID | {"selected_tier": "custom", "unit_price": 0.3}).unit_price == 1
    assert QuoteRequest(**VALID | {"selected_tier": "custom", "unit_price": 300000000}).unit_price == (
        300000000
    )


@pytest.mark.parametrize(
    ("value", "error_type"),
    [(300000001, "less_than_equal"), (0, "greater_than")],
)
def test_custom_unit_price_bounds(value, error_type):  # AC-QTE-08
    error = single_error(selected_tier="custom", unit_price=value)
    assert (error["type"], error["loc"]) == (error_type, ("unit_price",))


# --- notes and supply_line_ids (D28, AC-QTE-37) -----------------------------------


@pytest.mark.parametrize("value", ["", "   ", " \n\t ", None])
def test_notes_empty_is_none(value):
    assert QuoteRequest(**VALID, notes=value).notes is None


def test_notes_trimmed_and_max_length():
    assert QuoteRequest(**VALID, notes="  Entrega en 5 días\n ").notes == "Entrega en 5 días"
    assert QuoteRequest(**VALID, notes="a\nb").notes == "a\nb"  # inner line breaks kept
    assert QuoteRequest(**VALID, notes="n" * 2000).notes == "n" * 2000
    assert QuoteRequest(**VALID, notes=f"  {'n' * 2000}  ").notes == "n" * 2000
    error = single_error(notes="n" * 2001)
    assert (error["type"], error["loc"]) == ("string_too_long", ("notes",))
    assert error["ctx"]["max_length"] == 2000


def test_supply_line_ids_bounds_and_repeats():
    assert QuoteRequest(**VALID, supply_line_ids=list(range(1, 11))).supply_line_ids == list(
        range(1, 11)
    )
    error = single_error(supply_line_ids=list(range(1, 12)))
    assert (error["type"], error["loc"]) == ("too_long", ("supply_line_ids",))
    assert QuoteRequest(**VALID, supply_line_ids=[5, 5, 7]).supply_line_ids == [5, 7]
    assert QuoteRequest(**VALID, supply_line_ids=[7, 5, 7, 5]).supply_line_ids == [7, 5]


@pytest.mark.parametrize("value", ["3", 3.0, True, None])
def test_supply_line_ids_are_strict_ints(value):  # AC-QTE-37: "3" -> int_type
    error = single_error(supply_line_ids=[value])
    assert (error["type"], error["loc"]) == ("int_type", ("supply_line_ids", 0))
