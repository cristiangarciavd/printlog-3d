"""`compute_piece_costs()`: the calculator's pricing function (§4.1 *Calculator*, D32).

AC-CALC-01 to AC-CALC-10 (task #148).
"""

import ast
import inspect
import math
import random
from decimal import Decimal
from fractions import Fraction

import pytest

from printlog.models.filament import Filament
from printlog.models.printer import Printer
from printlog.models.supply import Supply
from printlog.schemas.cost_variables import KWH_COST_MAX
from printlog.schemas.filament import PRICE_PER_KG_MAX
from printlog.schemas.print_job import (
    FILAMENT_LINES_MAX,
    GRAMS_USED_MAX,
    LABOUR_AMOUNT_MAX,
    LABOUR_MINUTES_MAX,
    LABOUR_RATE_MAX,
    PRINT_TIME_MINUTES_MAX,
    SUPPLY_LINES_MAX,
    SUPPLY_QUANTITY_MAX,
)
from printlog.schemas.printer import POWER_WATTS_MAX, SPARE_PARTS_COST_MAX, USEFUL_LIFE_HOURS_MAX
from printlog.schemas.supply import UNIT_COST_MAX
from printlog.services import pricing
from printlog.services.pricing import (
    CostVariables,
    JobState,
    LabourState,
    PieceCosts,
    PieceInputs,
    TierCosts,
    compute_job_costs,
    compute_piece_costs,
)

E11_DESIGN = LabourState("fixed", amount=3000)
E11_POST = LabourState("hourly", rate=5000, minutes=30)


def e17_inputs(**changes) -> PieceInputs:
    """E13 / E17: one line `50` g at `$ 32.000/kg`, `150` min, `120` W, `R 300.000`,
    `L 5.000`, kWh `460`, margin `15 %`."""
    values = dict(
        filament_lines=((Decimal("50"), 32000),),
        minutes=150,
        watts=120,
        spare_parts_cost=300000,
        useful_life_hours=5000,
        kwh_cost=460,
        error_margin_percent=15,
    )
    return PieceInputs(**(values | changes))


def e18_inputs(**changes) -> PieceInputs:
    """E10 / E18: the official inputs at the default margin `15 %`."""
    values = dict(
        filament_lines=((Decimal("27.2"), 20000),),
        minutes=56,
        watts=150,
        spare_parts_cost=500000,
        useful_life_hours=5000,
        kwh_cost=150,
        error_margin_percent=15,
    )
    return PieceInputs(**(values | changes))


def display(costs: PieceCosts) -> tuple:
    return (costs.material, costs.electricity, costs.wear, costs.error_margin)


def prices(costs: PieceCosts) -> tuple:
    return tuple(t.price for t in costs.tiers)


def profits(costs: PieceCosts) -> tuple:
    return tuple(t.profit for t in costs.tiers)


def with_commission(costs: PieceCosts) -> tuple:
    return tuple(t.price_with_commission for t in costs.tiers)


def job_costs(inputs: PieceInputs, status="OK"):
    """`compute_job_costs()` on a new job built from the same values (catalog rows
    with ids, Otro supply lines)."""
    filaments = {
        i: Filament(id=i, brand="B", material="PLA", color="C", price_per_kg=p, is_active=True)
        for i, (_, p) in enumerate(inputs.filament_lines, start=1)
    }
    printer = Printer(
        id=1,
        name="P",
        power_watts=inputs.watts,
        spare_parts_cost=inputs.spare_parts_cost,
        useful_life_hours=inputs.useful_life_hours,
        is_active=True,
    )
    state = JobState(
        tuple((i, g) for i, (g, _) in enumerate(inputs.filament_lines, start=1)),
        inputs.minutes,
        status,
        1,
        tuple((None, q, "Otro", c) for q, c in inputs.supply_lines),
        inputs.design,
        inputs.postprocess,
    )
    variables = CostVariables(
        kwh_cost=inputs.kwh_cost,
        error_margin_percent=inputs.error_margin_percent,
        labour_rate_per_hour=5000,
    )
    return compute_job_costs(state, None, printer, filaments, {}, variables)


def job_numbers(costs) -> tuple:
    return (
        costs.production_cost,
        costs.supplies_cost,
        costs.labour_cost,
        costs.total_cost,
        costs.price_2x,
        costs.price_3x,
        costs.price_4x,
        costs.price_5x,
    )


def piece_numbers(costs: PieceCosts) -> tuple:
    return (
        costs.production_cost,
        costs.supplies_cost,
        costs.labour_cost,
        costs.total_cost,
        *prices(costs),
    )


# --- Types -------------------------------------------------------------------


def test_types_are_frozen_with_the_spec_fields():
    assert [f for f in PieceInputs.__dataclass_fields__] == [
        "filament_lines", "minutes", "watts", "spare_parts_cost", "useful_life_hours",
        "kwh_cost", "error_margin_percent", "supply_lines", "design", "postprocess",
        "commission_percent",
    ]
    assert [f for f in PieceCosts.__dataclass_fields__] == [
        "material", "electricity", "wear", "error_margin", "production_cost",
        "supplies_cost", "labour_cost", "total_cost", "tiers",
    ]
    assert [f for f in TierCosts.__dataclass_fields__] == [
        "factor", "price", "profit", "price_with_commission",
    ]
    inputs = e18_inputs()
    assert inputs.commission_percent == 0 and inputs.supply_lines == ()
    assert inputs.design is None and inputs.postprocess is None
    with pytest.raises(AttributeError):
        inputs.minutes = 1  # type: ignore[misc]
    with pytest.raises(AttributeError):
        compute_piece_costs(inputs).total_cost = 1  # type: ignore[misc]


def test_no_float_in_the_module():  # AC-CALC-10
    tree = ast.parse(inspect.getsource(pricing))
    for node in ast.walk(tree):
        assert not (isinstance(node, ast.Name) and node.id == "float")
        assert not (isinstance(node, ast.Constant) and isinstance(node.value, float))


# --- Worked examples (E17-E23) -------------------------------------------------


def test_ac_calc_01_e17():
    costs = compute_piece_costs(e17_inputs())
    assert display(costs) == (1600, 138, 150, 284)
    assert (costs.production_cost, costs.supplies_cost, costs.labour_cost, costs.total_cost) == (
        2172, 0, 0, 2172,
    )
    assert [t.factor for t in costs.tiers] == [2, 3, 4, 5]
    assert prices(costs) == (4400, 6600, 8700, 10900)
    assert profits(costs) == (2228, 4428, 6528, 8728)
    assert with_commission(costs) == prices(costs)
    assert job_numbers(job_costs(e17_inputs())) == piece_numbers(costs)


def test_ac_calc_02_e18():
    costs = compute_piece_costs(e18_inputs())
    assert display(costs) == (544, 21, 94, 99)
    assert (costs.production_cost, costs.total_cost) == (758, 758)
    assert prices(costs) == (1600, 2300, 3100, 3800)
    assert profits(costs) == (842, 1542, 2342, 3042)
    assert with_commission(costs) == (1600, 2300, 3100, 3800)
    assert job_numbers(job_costs(e18_inputs())) == piece_numbers(costs)  # E10


def test_ac_calc_03_e19_commission_is_a_gross_up():
    costs = compute_piece_costs(e18_inputs(commission_percent=10))
    assert prices(costs) == (1600, 2300, 3100, 3800)
    assert profits(costs) == (842, 1542, 2342, 3042)
    assert with_commission(costs) == (1800, 2600, 3500, 4300)  # add-on would give 4200 at 5x


def test_ac_calc_04_e20_labour_and_commission():
    inputs = e18_inputs(design=E11_DESIGN, postprocess=E11_POST, commission_percent=13)
    costs = compute_piece_costs(inputs)
    assert (costs.labour_cost, costs.total_cost) == (5500, 6258)
    assert prices(costs) == (7100, 7800, 8600, 9300)
    assert profits(costs) == (842, 1542, 2342, 3042)
    assert with_commission(costs) == (8200, 9000, 9900, 10700)
    assert job_numbers(job_costs(inputs)) == piece_numbers(costs)  # E11


def test_ac_calc_05_e21_display_terms_need_not_add_up():
    inputs = e18_inputs(
        filament_lines=((Decimal("27.2"), 20000), (Decimal("10.5"), 35000)),
        error_margin_percent=0,
    )
    costs = compute_piece_costs(inputs)
    assert display(costs) == (912, 21, 94, 0)
    assert sum(display(costs)) == 1027
    assert costs.production_cost == 1026
    assert prices(costs) == (2100, 3100, 4200, 5200)  # E2
    assert job_numbers(job_costs(inputs)) == piece_numbers(costs)


def test_ac_calc_06_e22_zero_profit_and_commission():
    inputs = PieceInputs(
        filament_lines=((Decimal("0.1"), 0),),
        minutes=1,
        watts=1,
        spare_parts_cost=0,
        useful_life_hours=1,
        kwh_cost=0,
        error_margin_percent=0,
        supply_lines=((1, 100),),
        commission_percent=50,
    )
    costs = compute_piece_costs(inputs)
    assert (costs.production_cost, costs.supplies_cost, costs.total_cost) == (0, 100, 100)
    assert prices(costs) == (100, 100, 100, 100)
    assert profits(costs) == (0, 0, 0, 0)
    assert with_commission(costs) == (200, 200, 200, 200)


def test_ac_calc_07_e23_commission_99():
    costs = compute_piece_costs(e18_inputs(commission_percent=99))
    assert with_commission(costs) == (160000, 230000, 310000, 380000)


@pytest.mark.parametrize("commission", [-1, 100, True])
def test_ac_calc_08_commission_out_of_range_raises(commission):
    with pytest.raises(ValueError):
        compute_piece_costs(e18_inputs(commission_percent=commission))


def test_ac_calc_09_e3_one_ceiling():
    inputs = PieceInputs(
        filament_lines=((Decimal("0.5"), 1000), (Decimal("0.5"), 1000)),
        minutes=1,
        watts=1,
        spare_parts_cost=0,
        useful_life_hours=5000,
        kwh_cost=0,
        error_margin_percent=0,
    )
    costs = compute_piece_costs(inputs)
    assert costs.material == 1
    assert costs.production_cost == 1  # not 2
    assert prices(costs) == (100, 100, 100, 100)
    assert profits(costs) == (99, 99, 99, 99)
    assert job_numbers(job_costs(inputs)) == piece_numbers(costs)


def test_failed_job_still_takes_the_numbers_but_no_tiers():
    costs = job_costs(e18_inputs(), status="FAILED")
    piece = compute_piece_costs(e18_inputs())
    assert job_numbers(costs)[:4] == piece_numbers(piece)[:4]
    assert job_numbers(costs)[4:] == (None, None, None, None)


# --- Property test against the Fraction reference (AC-CALC-10) -----------------


def _ceil(x: Fraction) -> int:
    return math.ceil(x)


def _round_up_100(x: int) -> int:
    return _ceil(Fraction(x, 100)) * 100


def reference(inputs: PieceInputs) -> tuple:
    """Every value of `PieceCosts`, straight from the §4.1 formulas with `Fraction`."""
    h = Fraction(inputs.minutes, 60)
    m = sum((Fraction(g) * p / 1000 for g, p in inputs.filament_lines), Fraction(0))
    e = Fraction(inputs.watts, 1000) * h * inputs.kwh_cost
    wr = Fraction(inputs.spare_parts_cost, inputs.useful_life_hours) * h
    f = (m + e + wr) * Fraction(inputs.error_margin_percent, 100)
    production = _ceil(m + e + wr + f)
    supplies = sum(q * c for q, c in inputs.supply_lines)
    labour_sum = Fraction(0)
    for item in (inputs.design, inputs.postprocess):
        if item is None:
            continue
        labour_sum += item.amount if item.mode == "fixed" else Fraction(item.rate * item.minutes, 60)
    labour = _ceil(labour_sum)
    total = production + supplies + labour
    c = inputs.commission_percent
    tiers = []
    for k in (2, 3, 4, 5):
        price = _round_up_100(production * k + supplies + labour)
        grossed = _round_up_100(_ceil(Fraction(price * 100, 100 - c)))
        tiers.append((k, price, price - total, grossed))
    return (_ceil(m), _ceil(e), _ceil(wr), _ceil(f), production, supplies, labour, total, tuple(tiers))


def actual(costs: PieceCosts) -> tuple:
    return (
        *display(costs),
        costs.production_cost,
        costs.supplies_cost,
        costs.labour_cost,
        costs.total_cost,
        tuple((t.factor, t.price, t.profit, t.price_with_commission) for t in costs.tiers),
    )


def _random_labour(rng: random.Random) -> LabourState | None:
    mode = rng.choice((None, "fixed", "hourly"))
    if mode is None:
        return None
    if mode == "fixed":
        return LabourState("fixed", amount=rng.choice((0, 1, rng.randint(0, LABOUR_AMOUNT_MAX))))
    return LabourState(
        "hourly",
        rate=rng.choice((0, 1, rng.randint(0, LABOUR_RATE_MAX))),
        minutes=rng.choice((1, 59, rng.randint(1, LABOUR_MINUTES_MAX))),
    )


def test_ac_calc_10_random_inputs_match_the_reference_and_compute_job_costs():
    rng = random.Random(20261228)
    mismatches = []
    for _ in range(3000):
        inputs = PieceInputs(
            filament_lines=tuple(
                (
                    Decimal(rng.randint(1, GRAMS_USED_MAX * 10)) / 10,
                    rng.choice((0, 1, 999, rng.randint(0, PRICE_PER_KG_MAX))),
                )
                for _ in range(rng.randint(1, FILAMENT_LINES_MAX))
            ),
            minutes=rng.randint(1, PRINT_TIME_MINUTES_MAX),
            watts=rng.randint(1, POWER_WATTS_MAX),
            spare_parts_cost=rng.choice((0, 1, rng.randint(0, SPARE_PARTS_COST_MAX))),
            useful_life_hours=rng.choice((1, 3, 5000, rng.randint(1, USEFUL_LIFE_HOURS_MAX))),
            kwh_cost=rng.choice((0, rng.randint(0, KWH_COST_MAX))),
            error_margin_percent=rng.choice((0, 15, 100, rng.randint(0, 100))),
            supply_lines=tuple(
                (rng.randint(1, SUPPLY_QUANTITY_MAX), rng.choice((0, 1, rng.randint(0, UNIT_COST_MAX))))
                for _ in range(rng.randint(0, SUPPLY_LINES_MAX))
            ),
            design=_random_labour(rng),
            postprocess=_random_labour(rng),
            commission_percent=rng.choice((0, 1, 13, 50, 99, rng.randint(0, 99))),
        )
        costs = compute_piece_costs(inputs)
        if actual(costs) != reference(inputs):
            mismatches.append(("reference", inputs))
        if job_numbers(job_costs(inputs)) != piece_numbers(costs):
            mismatches.append(("compute_job_costs", inputs))
    assert mismatches == []
