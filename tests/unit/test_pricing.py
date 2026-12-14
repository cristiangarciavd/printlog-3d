"""Pricing and snapshot service (spec §4.1-§4.4; AC-PRC-01 to AC-PRC-05)."""

import ast
import dataclasses
import inspect
import math
from decimal import Decimal
from fractions import Fraction

import pytest

from printlog.models.filament import Filament
from printlog.models.print_job import PrintJob
from printlog.models.printer import Printer
from printlog.schemas.filament import PRICE_PER_KG_MAX
from printlog.schemas.printer import POWER_WATTS_MAX, WEAR_COST_PER_HOUR_MAX
from printlog.services import pricing
from printlog.services.pricing import (
    JobCosts,
    JobState,
    QuoteTotals,
    compute_job_costs,
    compute_quote,
    format_ars,
)

SNAPSHOT_FIELDS = (
    "printer_name_snapshot",
    "filament_label_snapshot",
    "filament_price_kg_snapshot",
    "printer_power_watts_snapshot",
    "printer_wear_per_hour_snapshot",
    "kwh_cost_snapshot",
)
OFFICIAL_SNAPSHOTS = ("Bambu Lab A1", "PLA Negro (Grilon3)", 20000, 150, 100, 150)


def make_printer(id=1, name="Bambu Lab A1", power_watts=150, wear=100, is_active=True):
    return Printer(
        id=id,
        name=name,
        power_watts=power_watts,
        wear_cost_per_hour=wear,
        is_active=is_active,
    )


def make_filament(
    id=1, brand="Grilon3", material="PLA", color="Negro", price=20000, is_active=True
):
    return Filament(
        id=id,
        brand=brand,
        material=material,
        color=color,
        price_per_kg=price,
        is_active=is_active,
    )


def official_state(**changes):
    state = JobState(Decimal("27.2"), 56, "OK", 1, 1)
    return dataclasses.replace(state, **changes)


def snapshots(costs: JobCosts) -> tuple:
    return tuple(getattr(costs, f) for f in SNAPSHOT_FIELDS)


def tiers(costs: JobCosts) -> tuple:
    return (costs.price_2x, costs.price_3x, costs.price_4x)


def saved_job(costs: JobCosts, printer_id=1, filament_id=1) -> PrintJob:
    """An unsaved `PrintJob` carrying `costs`, as M3.3a would store it."""
    return PrintJob(
        printer_id=printer_id,
        filament_id=filament_id,
        **dataclasses.asdict(costs),
    )


def official_costs() -> JobCosts:
    return compute_job_costs(official_state(), None, make_printer(), make_filament(), 150)


# --- Types and signatures ---------------------------------------------------


def test_job_state_fields_and_no_defaults():
    fields = dataclasses.fields(JobState)
    assert [f.name for f in fields] == [
        "grams_used",
        "print_time_minutes",
        "status",
        "printer_id",
        "filament_id",
    ]
    assert all(f.default is dataclasses.MISSING for f in fields)
    assert all(f.default_factory is dataclasses.MISSING for f in fields)
    with pytest.raises(TypeError):
        JobState(grams_used=Decimal("27.2"), print_time_minutes=56, status="OK", printer_id=1)


def test_job_state_is_frozen():
    state = official_state()
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.grams_used = Decimal("1")  # type: ignore[misc]


def test_job_costs_fields_match_print_job_columns():
    names = [f.name for f in dataclasses.fields(JobCosts)]
    assert names == [*SNAPSHOT_FIELDS, "production_cost", "price_2x", "price_3x", "price_4x"]
    columns = set(PrintJob.__table__.columns.keys())
    assert set(names) <= columns
    assert JobCosts.__dataclass_params__.frozen
    assert QuoteTotals.__dataclass_params__.frozen
    with pytest.raises(dataclasses.FrozenInstanceError):
        official_costs().production_cost = 1  # type: ignore[misc]


def _imported_modules() -> set[str]:
    tree = ast.parse(inspect.getsource(pricing))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    return names


def test_module_imports_are_restricted():
    for name in _imported_modules():
        root = name.split(".")[0]
        assert root != "pydantic"
        assert root != "locale"
        assert not name.startswith("printlog.schemas")
        assert not name.startswith("printlog.ui")


def test_module_has_no_float():
    tree = ast.parse(inspect.getsource(pricing))
    for node in ast.walk(tree):
        assert not (isinstance(node, ast.Name) and node.id == "float")
        assert not (isinstance(node, ast.Constant) and isinstance(node.value, float))


# --- Cost rules (§4.1) ------------------------------------------------------


def test_official_example():
    costs = official_costs()
    assert snapshots(costs) == OFFICIAL_SNAPSHOTS
    assert costs.production_cost == 659
    assert tiers(costs) == (1318, 1977, 2636)
    assert all(type(v) is int for v in (costs.production_cost, *tiers(costs)))


def test_official_example_formatted():
    costs = official_costs()
    assert format_ars(costs.production_cost) == "$ 659"
    assert [format_ars(v) for v in tiers(costs)] == ["$ 1.318", "$ 1.977", "$ 2.636"]


def test_whole_sum_is_not_rounded_up():
    state = JobState(Decimal("50"), 60, "OK", 1, 1)
    costs = compute_job_costs(state, None, make_printer(wear=0), make_filament(), 0)
    assert costs.production_cost == 1000
    assert tiers(costs) == (2000, 3000, 4000)


def test_all_costs_zero():
    costs = compute_job_costs(
        official_state(), None, make_printer(wear=0), make_filament(price=0), 0
    )
    assert costs.production_cost == 0
    assert tiers(costs) == (0, 0, 0)


def test_maximum_bounds():
    state = JobState(Decimal("5000"), 20160, "OK", 1, 1)
    printer = make_printer(power_watts=POWER_WATTS_MAX, wear=WEAR_COST_PER_HOUR_MAX)
    filament = make_filament(price=PRICE_PER_KG_MAX)
    costs = compute_job_costs(state, None, printer, filament, 10000)
    assert costs.production_cost == 77200000
    assert costs.price_4x == 308800000
    assert costs.price_4x <= 2147483647


def test_failed_has_cost_but_no_tiers_and_back_to_ok_recalculates():
    failed = compute_job_costs(
        official_state(status="FAILED"), None, make_printer(), make_filament(), 150
    )
    assert failed.production_cost == 659
    assert tiers(failed) == (None, None, None)

    back = compute_job_costs(
        official_state(status="OK"), saved_job(failed), make_printer(), make_filament(), 150
    )
    assert back.production_cost == 659
    assert tiers(back) == (1318, 1977, 2636)


# --- Snapshot rules (§4.2) --------------------------------------------------


def changed_catalog():
    printer = make_printer(name="A1 renamed", power_watts=300, wear=500)
    filament = make_filament(brand="Otra", material="PETG", color="Rojo", price=30000)
    return printer, filament


def test_create_captures_from_items():
    costs = compute_job_costs(
        official_state(), None, make_printer(name="X1", power_watts=200, wear=50),
        make_filament(brand="B", material="M", color="C", price=1000), 99,
    )
    assert snapshots(costs) == ("X1", "M C (B)", 1000, 200, 50, 99)


def test_edit_same_items_keeps_snapshots_despite_catalog_changes():
    existing = saved_job(official_costs())
    printer, filament = changed_catalog()
    costs = compute_job_costs(official_state(), existing, printer, filament, 200)
    assert snapshots(costs) == OFFICIAL_SNAPSHOTS
    assert costs.production_cost == 659
    assert tiers(costs) == (1318, 1977, 2636)


def test_edit_same_items_grams_or_minutes_recomputes_from_preserved_snapshots():
    existing = saved_job(official_costs())
    printer, filament = changed_catalog()

    more_grams = compute_job_costs(
        official_state(grams_used=Decimal("50")), existing, printer, filament, 200
    )
    # 1000 + 21 + 93.33... = 1114.33... -> 1115
    assert snapshots(more_grams) == OFFICIAL_SNAPSHOTS
    assert more_grams.production_cost == 1115
    assert tiers(more_grams) == (2230, 3345, 4460)

    more_minutes = compute_job_costs(
        official_state(print_time_minutes=120), existing, printer, filament, 200
    )
    # 544 + 0.15*2*150 (45) + 2*100 (200) = 789
    assert snapshots(more_minutes) == OFFICIAL_SNAPSHOTS
    assert more_minutes.production_cost == 789


def test_edit_changed_filament_recaptures_all_six():
    existing = saved_job(official_costs())
    printer = make_printer(name="A1 renamed", power_watts=300, wear=500)
    filament = make_filament(id=2, brand="Otra", material="PETG", color="Rojo", price=30000)
    costs = compute_job_costs(official_state(filament_id=2), existing, printer, filament, 200)
    assert snapshots(costs) == ("A1 renamed", "PETG Rojo (Otra)", 30000, 300, 500, 200)
    # 816 + 0.3*(56/60)*200 (56) + (56/60)*500 (466.66...) = 1338.66... -> 1339
    assert costs.production_cost == 1339


def test_edit_changed_printer_recaptures_all_six():
    existing = saved_job(official_costs())
    printer = make_printer(id=2, name="Prusa MK4", power_watts=300, wear=500)
    filament = make_filament(brand="Otra", material="PETG", color="Rojo", price=30000)
    costs = compute_job_costs(official_state(printer_id=2), existing, printer, filament, 200)
    assert snapshots(costs) == ("Prusa MK4", "PETG Rojo (Otra)", 30000, 300, 500, 200)
    assert costs.production_cost == 1339


def test_inactive_unchanged_printer_is_recaptured():
    existing = saved_job(official_costs())
    printer = make_printer(name="A1 viejo", power_watts=180, is_active=False)
    filament = make_filament(id=2, price=20000)
    costs = compute_job_costs(official_state(filament_id=2), existing, printer, filament, 150)
    assert snapshots(costs) == ("A1 viejo", "PLA Negro (Grilon3)", 20000, 180, 100, 150)


@pytest.mark.parametrize(
    ("printer_id", "filament_id"), [(2, 1), (1, 2)], ids=["printer", "filament"]
)
def test_mismatched_item_ids_raise(printer_id, filament_id):
    with pytest.raises(ValueError):
        compute_job_costs(
            official_state(),
            None,
            make_printer(id=printer_id),
            make_filament(id=filament_id),
            150,
        )


# --- Quote math (§4.1 Quote, §4.3) ------------------------------------------


def test_official_quote():
    assert compute_quote(1977, 4, 10) == QuoteTotals(subtotal=7908, discount_amount=790, total=7118)
    assert format_ars(7118) == "$ 7.118"


def test_full_discount():
    quote = compute_quote(1977, 4, 100)
    assert (quote.total, quote.discount_amount) == (0, 7908)
    assert format_ars(quote.total) == "$ 0"


def test_no_discount():
    quote = compute_quote(1977, 4, 0)
    assert (quote.subtotal, quote.total, quote.discount_amount) == (7908, 7908, 0)


def test_rounding_favors_business():
    quote = compute_quote(1, 1, 50)
    assert (quote.total, quote.discount_amount) == (1, 0)


def test_largest_quote():
    quote = compute_quote(300000000, 1000, 0)
    assert quote.total == 300000000000
    assert type(quote.total) is int


# --- Currency formatter (§4.4) ----------------------------------------------


@pytest.mark.parametrize(
    ("amount", "text"),
    [
        (0, "$ 0"),
        (999, "$ 999"),
        (1000, "$ 1.000"),
        (7908, "$ 7.908"),
        (308800000, "$ 308.800.000"),
        (300000000000, "$ 300.000.000.000"),
    ],
)
def test_format_ars(amount, text):
    assert format_ars(amount) == text


@pytest.mark.parametrize("bad", [-1, True, False, 1.0, Decimal("1")])
def test_format_ars_rejects(bad):
    with pytest.raises((ValueError, TypeError)):
        format_ars(bad)


# --- Exactness regression (QA on PR #38) ------------------------------------


def exact_cost(grams, minutes, price_kg, watts, wear, kwh) -> int:
    """Reference `production_cost` with exact rational arithmetic."""
    hours = Fraction(minutes, 60)
    total = (
        Fraction(grams) / 1000 * price_kg
        + Fraction(watts, 1000) * hours * kwh
        + hours * wear
    )
    return math.ceil(total)


def cost_of(grams, minutes, price_kg=0, watts=0, wear=0, kwh=0) -> int:
    state = JobState(Decimal(grams), minutes, "OK", 1, 1)
    printer = make_printer(power_watts=watts, wear=wear)
    filament = make_filament(price=price_kg)
    return compute_job_costs(state, None, printer, filament, kwh).production_cost


@pytest.mark.parametrize(
    ("minutes", "wear", "expected"),
    [(7, 60, 7), (1, 3000, 50), (1, 60, 1), (59, 60, 59), (20160, 60, 20160)],
)
def test_whole_wear_cost_is_not_rounded_up(minutes, wear, expected):
    assert cost_of("0", minutes, wear=wear) == expected


def test_whole_energy_cost_is_not_rounded_up():
    # 1000 W for 7 min at 60/kWh = 7 exactly
    assert cost_of("0", 7, watts=1000, kwh=60) == 7


@pytest.mark.parametrize(
    ("watts", "wear", "kwh", "price_kg", "grams"),
    [
        (0, 60, 0, 0, "0"),
        (0, 3000, 0, 0, "0"),
        (1000, 0, 60, 0, "0"),
        (150, 100, 150, 20000, "27.2"),
        (300, 500, 200, 30000, "12.3"),
        (POWER_WATTS_MAX, WEAR_COST_PER_HOUR_MAX, 10000, PRICE_PER_KG_MAX, "5000"),
    ],
)
def test_minute_sweep_matches_exact_arithmetic(watts, wear, kwh, price_kg, grams):
    printer = make_printer(power_watts=watts, wear=wear)
    filament = make_filament(price=price_kg)
    grams_d = Decimal(grams)
    mismatches = [
        minutes
        for minutes in range(1, 20161)
        if compute_job_costs(
            JobState(grams_d, minutes, "OK", 1, 1), None, printer, filament, kwh
        ).production_cost
        != exact_cost(grams_d, minutes, price_kg, watts, wear, kwh)
    ]
    assert mismatches == []


def test_format_int_lives_in_pricing_and_is_reexported():
    from printlog.ui import formatting

    assert formatting.format_int is pricing.format_int
    assert pricing.format_int(1000) == "1.000"
    assert pricing.format_int(4) == "4"
