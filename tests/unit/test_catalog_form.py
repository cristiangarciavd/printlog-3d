"""`/catalogs` form logic without a page (spec §5 `/catalogs`, *Numeric input*)."""

from decimal import Decimal

import pytest

from printlog.ui import catalogs, messages

PRINTER_TEXTS = {
    "name": "Bambu Lab A1",
    "power_watts": "150",
    "spare_parts_cost": "500.000",
    "useful_life_hours": "5.000",
}
LOADED = {
    "id": 1,
    "is_active": True,
    "name": "Prusa",
    "power_watts": 1500,
    "spare_parts_cost": 100000000,
    "useful_life_hours": 5000,
}


def _field(name):
    return next(f for c in catalogs.CATALOGS for f in c.fields if f.name == name)


@pytest.mark.parametrize(
    "name, value, text",
    [
        ("name", "Prusa", "Prusa"),
        ("power_watts", 1500, "1.500"),
        ("price_per_kg", 20000, "20.000"),
        ("spare_parts_cost", 500000, "500.000"),
        ("useful_life_hours", 5000, "5.000"),
    ],
)
def test_initial_text_parses_back(name, value, text):
    field = _field(name)
    assert catalogs.initial_text(field, value) == text
    assert catalogs.same_value(field, catalogs.parse_field(field, text), value)


def test_same_value():
    assert catalogs.same_value(_field("price_per_kg"), Decimal("20000"), 20000)
    assert not catalogs.same_value(_field("price_per_kg"), Decimal("20000.4"), 20000)
    assert catalogs.same_value(_field("name"), "  Prusa ", "Prusa")
    assert not catalogs.same_value(_field("name"), "", "Prusa")


def test_create_payload():
    result = catalogs.build_payload(catalogs.PRINTERS, PRINTER_TEXTS, None)
    assert result.errors == {}
    assert result.payload.model_dump() == {
        "name": "Bambu Lab A1",
        "power_watts": 150,
        "spare_parts_cost": 500000,
        "useful_life_hours": 5000,
    }


def test_create_every_error_at_once():
    texts = {"name": "   ", "power_watts": "-5", "spare_parts_cost": "27.3", "useful_life_hours": "0"}
    result = catalogs.build_payload(catalogs.PRINTERS, texts, None)
    assert result.payload is None
    assert result.errors == {
        "name": messages.REQUIRED,
        "power_watts": "Tiene que ser al menos 1.",
        "spare_parts_cost": messages.DECIMAL_COMMA,
        "useful_life_hours": "Tiene que ser al menos 1.",
    }


@pytest.mark.parametrize(
    ("texts", "errors"),
    [
        ({"spare_parts_cost": "500.000.001"}, {"spare_parts_cost": "El máximo es $ 500.000.000."}),
        ({"useful_life_hours": "100.001"}, {"useful_life_hours": "El máximo es 100.000 h."}),
        ({"useful_life_hours": "5,5"}, {"useful_life_hours": messages.INVALID_NUMBER}),
        ({"useful_life_hours": ""}, {"useful_life_hours": messages.INVALID_NUMBER}),
    ],
)
def test_printer_r_and_l_errors(texts, errors):  # D30, ui-texts `{le}` map
    result = catalogs.build_payload(catalogs.PRINTERS, PRINTER_TEXTS | texts, None)
    assert result.errors == errors


@pytest.mark.parametrize(
    ("spare", "life", "hint"),
    [
        ("300.000", "5.000", "Desgaste: $ 60 por hora."),  # AC-CAT-39, E13
        ("500.000", "5.000", "Desgaste: $ 100 por hora."),
        ("100.000", "3.000", "Desgaste: $ 34 por hora."),  # ceil(33,33...)
        ("150.000.000", "1", "Desgaste: $ 150.000.000 por hora."),
        ("", "5.000", ""),
        ("300.000", "", ""),
        ("300.000", "0", ""),
        ("-1", "5.000", ""),
        ("500.000.001", "5.000", ""),
        ("300.000", "5,5", ""),
    ],
)
def test_wear_hint(spare, life, hint):  # D30: shown only while both are valid
    assert catalogs.wear_hint(spare, life) == hint


@pytest.mark.parametrize(("text", "helper"), [("5.000", "= 5.000 h"), ("1", "= 1 h"), ("x", ""), ("-1", "")])
def test_hours_helper(text, helper):
    assert catalogs.hours_helper(text) == helper


def test_edit_without_changes_is_a_no_op():
    texts = {"name": " Prusa ", "power_watts": "1.500", "spare_parts_cost": "100000000", "useful_life_hours": "5.000"}
    result = catalogs.build_payload(catalogs.PRINTERS, texts, LOADED)
    assert result.errors == {} and result.payload is None


def test_edit_sends_only_changed_fields():
    texts = {"name": "Prusa", "power_watts": "1.500", "spare_parts_cost": "250,5", "useful_life_hours": "5.000"}
    result = catalogs.build_payload(catalogs.PRINTERS, texts, LOADED)
    assert result.payload.model_dump(exclude_unset=True) == {"spare_parts_cost": 251}


def test_edit_emptied_name_is_sent_and_rejected():
    texts = {"name": "", "power_watts": "1.500", "spare_parts_cost": "100.000.000", "useful_life_hours": "5.000"}
    result = catalogs.build_payload(catalogs.PRINTERS, texts, LOADED)
    assert result.errors == {"name": messages.REQUIRED}


def test_edit_parse_error_without_other_changes():
    texts = {"name": "Prusa", "power_watts": "1,5", "spare_parts_cost": "100.000.000", "useful_life_hours": "5.000"}
    result = catalogs.build_payload(catalogs.PRINTERS, texts, LOADED)
    assert result.errors == {"power_watts": messages.INVALID_NUMBER}


def test_filament_limits():
    texts = {"material": "m" * 51, "color": "Negro", "brand": "Grilon3", "price_per_kg": "2.000.001"}
    result = catalogs.build_payload(catalogs.FILAMENTS, texts, None)
    assert result.errors == {
        "material": "Máximo 50 caracteres.",
        "price_per_kg": "El máximo es $ 2.000.000.",
    }
