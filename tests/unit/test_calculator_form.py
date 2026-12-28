"""`ui/calculator_form.validate()` for supplies, labour and commission (#150, D32)."""

from printlog.ui import messages
from printlog.ui.calculator_form import (
    COMMISSION,
    CalcLine,
    CalculatorForm,
    result_texts,
    validate,
)
from printlog.ui.job_form import FIXED, HOURLY, OTRO, LabourForm, SupplyLineForm

E18 = CalculatorForm(
    lines=(CalcLine(None, "27,2", "20.000"),),
    minutes="56",
    power="150",
    spare_parts="500.000",
    useful_life="5.000",
    kwh="150",
    margin="15",
)


def _form(**changes) -> CalculatorForm:
    return CalculatorForm(**{**E18.__dict__, **changes})


def test_e4_supplies_use_catalog_cost():  # AC-CALC-25
    form = _form(
        margin="0",
        supplies=(SupplyLineForm(7, "2"), SupplyLineForm(OTRO, "1", "Caja", "500")),
    )
    result = validate(form, {7: 150})
    assert result.costs is not None
    assert (result.costs.supplies_cost, result.costs.total_cost) == (800, 1459)


def test_same_supply_twice_is_allowed():  # D32 default 8
    form = _form(supplies=(SupplyLineForm(7, "1"), SupplyLineForm(7, "1")))
    result = validate(form, {7: 150})
    assert result.costs is not None and result.costs.supplies_cost == 300


def test_otro_without_name_is_incomplete():
    result = validate(_form(supplies=(SupplyLineForm(OTRO, "1", "", "100"),)), {})
    assert result.costs is None
    assert result.errors["supplies.0.name"] == messages.REQUIRED
    assert result.hint == messages.PREVIEW_SUPPLIES_HINT


def test_e20_labour_and_commission():  # AC-CALC-04 through the form
    form = _form(
        design=LabourForm(FIXED, amount="3.000"),
        postprocess=LabourForm(HOURLY, rate="5.000", minutes="30"),
        commission="13",
    )
    result = validate(form)
    assert result.costs is not None
    assert result.costs.labour_cost == 5500
    assert [t.price_with_commission for t in result.costs.tiers] == [8200, 9000, 9900, 10700]


def test_incomplete_labour_hint_and_group_order():
    result = validate(_form(design=LabourForm(FIXED)))
    assert result.costs is None and result.hint == messages.PREVIEW_LABOUR_HINT
    result = validate(_form(minutes="", design=LabourForm(FIXED)))
    assert result.hint == messages.CALC_PRODUCTION_HINT


def test_invalid_commission_keeps_costs():  # AC-CALC-29
    for text, error in (
        ("100", "El máximo es 99."),
        ("-1", messages.NOT_NEGATIVE),
        ("12,5", messages.INVALID_NUMBER),
        ("abc", messages.INVALID_NUMBER),
    ):
        result = validate(_form(commission=text))
        assert result.errors == {COMMISSION: error}, text
        assert result.costs is not None and not result.commission_valid
        texts = result_texts(result.costs, result.commission_valid)
        assert texts["calc-tier-2-price"] == "$ 1.600"
        assert texts["calc-tier-2-commission"] == messages.NO_VALUE


def test_empty_commission_means_zero():
    result = validate(_form(commission=""))
    assert result.commission_valid and result.costs is not None
    assert [t.price_with_commission for t in result.costs.tiers] == [1600, 2300, 3100, 3800]
