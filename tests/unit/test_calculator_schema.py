"""`CalculatorInput` bounds and error texts (spec §5 `/calculator` *Bounds*, D32, #149)."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from printlog.schemas.calculator import CalculatorInput
from printlog.services.pricing import LabourState, PieceInputs
from printlog.ui import messages
from printlog.ui.calculator_form import CalcLine, CalculatorForm, result_texts, validate

E13 = {
    "filaments": [{"grams_used": 50, "price_per_kg": 32000}],
    "print_time_minutes": 150,
    "power_watts": 120,
    "spare_parts_cost": 300000,
    "useful_life_hours": 5000,
    "kwh_cost": 460,
    "error_margin_percent": 15,
}


def _error(data: dict) -> tuple[tuple, str]:
    with pytest.raises(ValidationError) as info:
        CalculatorInput.model_validate(data)
    (error,) = info.value.errors()
    return error["loc"], messages.validation_message(error)


def test_valid_input_builds_piece_inputs():
    payload = CalculatorInput.model_validate(E13)
    assert payload.to_piece_inputs() == PieceInputs(
        filament_lines=((Decimal("50.0"), 32000),),
        minutes=150,
        watts=120,
        spare_parts_cost=300000,
        useful_life_hours=5000,
        kwh_cost=460,
        error_margin_percent=15,
    )


def test_supplies_labour_and_commission_reach_piece_inputs():
    data = E13 | {
        "supplies": [
            {"supply_id": 7, "quantity": 2},
            {"supply_id": None, "quantity": 3, "name": "Caja", "unit_cost": 99.5},
        ],
        "design": {"mode": "fixed", "amount": 3000},
        "postprocess": {"mode": "hourly", "rate": 5000, "minutes": 30},
        "commission_percent": 13,
    }
    piece = CalculatorInput.model_validate(data).to_piece_inputs({7: 150})
    assert piece.supply_lines == ((2, 150), (3, 100))
    assert piece.design == LabourState("fixed", amount=3000)
    assert piece.postprocess == LabourState("hourly", rate=5000, minutes=30)
    assert piece.commission_percent == 13


def test_grams_and_money_round_up():
    data = E13 | {"filaments": [{"grams_used": Decimal("27.32"), "price_per_kg": Decimal("100.1")}]}
    line = CalculatorInput.model_validate(data).filaments[0]
    assert (line.grams_used, line.price_per_kg) == (Decimal("27.4"), 101)


@pytest.mark.parametrize(
    ("field", "value", "text"),
    [
        ("print_time_minutes", 0, "Tiene que ser al menos 1."),
        ("print_time_minutes", 20161, "El máximo es 20.160 min."),
        ("power_watts", 0, "Tiene que ser al menos 1."),
        ("power_watts", 10001, "El máximo es 10.000 W."),
        ("spare_parts_cost", -1, "No puede ser negativo."),
        ("spare_parts_cost", 500_000_001, "El máximo es $ 500.000.000."),
        ("useful_life_hours", 0, "Tiene que ser al menos 1."),
        ("useful_life_hours", 100_001, "El máximo es 100.000 h."),
        ("kwh_cost", -1, "No puede ser negativo."),
        ("kwh_cost", 10001, "El máximo es $ 10.000."),
        ("error_margin_percent", -1, "No puede ser negativo."),
        ("error_margin_percent", 101, "El máximo es 100."),
        ("commission_percent", -1, "No puede ser negativo."),
        ("commission_percent", 100, "El máximo es 99."),
        ("commission_percent", Decimal("12.5"), "Ingresá un número válido."),
    ],
)
def test_scalar_bounds(field, value, text):
    assert _error(E13 | {field: value}) == ((field,), text)


@pytest.mark.parametrize(
    ("field", "value", "text"),
    [
        ("grams_used", 0, "Tiene que ser mayor que 0."),
        ("grams_used", Decimal("5000.1"), "El máximo es 5.000,0 g."),
        ("price_per_kg", -1, "No puede ser negativo."),
        ("price_per_kg", 2_000_001, "El máximo es $ 2.000.000."),
    ],
)
def test_line_bounds(field, value, text):
    line = {"grams_used": 50, "price_per_kg": 32000} | {field: value}
    assert _error(E13 | {"filaments": [line]}) == (("filaments", 0, field), text)


def test_bounds_edges_are_valid():
    data = E13 | {
        "filaments": [{"grams_used": 5000, "price_per_kg": 2_000_000}] * 16,
        "print_time_minutes": 20160,
        "power_watts": 10000,
        "spare_parts_cost": 500_000_000,
        "useful_life_hours": 100_000,
        "kwh_cost": 10000,
        "error_margin_percent": 100,
        "commission_percent": 99,
    }
    CalculatorInput.model_validate(data)
    CalculatorInput.model_validate(E13 | {"spare_parts_cost": 0, "kwh_cost": 0, "error_margin_percent": 0})


def test_line_count_and_missing_fields():
    assert _error(E13 | {"filaments": []})[0] == ("filaments",)
    loc, _ = _error(E13 | {"filaments": [{"grams_used": 1, "price_per_kg": 1}] * 17})
    assert loc == ("filaments",)
    data = dict(E13)
    del data["power_watts"]
    assert _error(data) == (("power_watts",), "Completá este campo.")
    assert _error(E13 | {"extra": 1})[0] == ("extra",)


# --- The page's form validation (ui/calculator_form.py) ---

E13_FORM = CalculatorForm(
    lines=(CalcLine(None, "50", "32.000"),),
    minutes="150",
    power="120",
    spare_parts="300.000",
    useful_life="5.000",
    kwh="460",
    margin="15",
)


def test_form_e13_result_texts():
    result = validate(E13_FORM)
    assert result.errors == {}
    texts = result_texts(result.costs)
    assert texts["calc-production"] == "$ 2.172"
    assert [texts[f"calc-tier-{k}-price"] for k in (2, 3, 4, 5)] == [
        "$ 4.400", "$ 6.600", "$ 8.700", "$ 10.900",
    ]


def test_form_errors_and_dash_state():
    form = CalculatorForm(
        lines=(CalcLine(None, "27.32", "2.000.001"), CalcLine(None, "", "")),
        minutes="abc",
        power="0",
        spare_parts="",
        useful_life="5.000",
        kwh="150",
        margin="15",
    )
    result = validate(form)
    assert result.costs is None
    assert result.errors == {
        "filaments.0.grams_used": messages.DECIMAL_COMMA,
        "filaments.0.price_per_kg": "El máximo es $ 2.000.000.",
        "filaments.1.grams_used": messages.REQUIRED,
        "filaments.1.price_per_kg": messages.REQUIRED,
        "print_time_minutes": messages.INVALID_NUMBER,
        "power_watts": "Tiene que ser al menos 1.",
        "spare_parts_cost": messages.REQUIRED,
    }
    assert set(result_texts(None).values()) == {messages.NO_VALUE}
