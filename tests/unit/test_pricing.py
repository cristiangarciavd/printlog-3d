"""Pricing and snapshot service (spec §4.1-§4.4; AC-PRC-01 to -05, -16 to -24, -27, -29,
-31 to -36, -39, AC-DSH-60; D29, D30)."""

import ast
import dataclasses
import inspect
import math
import random
from decimal import Decimal
from fractions import Fraction
from types import SimpleNamespace

import pytest

from printlog.models.filament import Filament
from printlog.models.print_job import PrintJob, PrintJobFilament, PrintJobSupply
from printlog.models.printer import Printer
from printlog.models.supply import Supply
from printlog.schemas.filament import PRICE_PER_KG_MAX
from printlog.schemas.cost_variables import KWH_COST_MAX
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
from printlog.schemas.supply import UNIT_COST_MAX
from printlog.schemas.printer import (
    POWER_WATTS_MAX,
    SPARE_PARTS_COST_MAX,
    USEFUL_LIFE_HOURS_MAX,
)
from printlog.services import pricing
from printlog.services.pricing import (
    MULTIFILAMENT,
    CostVariables,
    FilamentLineCosts,
    JobCosts,
    JobState,
    LabourState,
    QuoteTotals,
    SupplyLineCosts,
    compute_job_costs,
    compute_quote,
    filament_summary,
    format_ars,
    labour_cost,
    material_types,
    round_up_100,
    wear_per_hour_display,
)

JOB_SNAPSHOT_FIELDS = (
    "printer_name_snapshot",
    "printer_power_watts_snapshot",
    "printer_spare_parts_cost_snapshot",
    "printer_useful_life_hours_snapshot",
    "kwh_cost_snapshot",
    "error_margin_percent_snapshot",
)
LINE_SNAPSHOT_FIELDS = (
    "filament_label_snapshot",
    "filament_material_snapshot",
    "filament_color_snapshot",
    "filament_brand_snapshot",
    "filament_price_kg_snapshot",
)
OFFICIAL_JOB = ("Bambu Lab A1", 150, 500000, 5000, 150, 0)
OFFICIAL_LINE = ("PLA Negro (Grilon3)", "PLA", "Negro", "Grilon3", 20000)
OFFICIAL_SNAPSHOTS = (OFFICIAL_JOB, (OFFICIAL_LINE,))



def at_kwh(kwh_cost: int, margin: int = 0) -> CostVariables:
    """The variables a case before D29 / D30 means by "kWh `x`": margin `0` unless given."""
    return CostVariables(kwh_cost=kwh_cost, error_margin_percent=margin, labour_rate_per_hour=5000)


def make_printer(
    id=1, name="Bambu Lab A1", power_watts=150, wear=100, is_active=True, spare=None, life=5000
):
    """A printer; "wear `w`" means spare parts `w × 5000` and useful life `5000` h."""
    return Printer(
        id=id,
        name=name,
        power_watts=power_watts,
        spare_parts_cost=wear * 5000 if spare is None else spare,
        useful_life_hours=life,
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


def by_id(*filaments):
    return {f.id: f for f in filaments}


def official_state(**changes):
    state = JobState(((1, Decimal("27.2")),), 56, "OK", 1, ())
    return dataclasses.replace(state, **changes)


def snapshots(costs: JobCosts) -> tuple:
    job = tuple(getattr(costs, f) for f in JOB_SNAPSHOT_FIELDS)
    lines = tuple(tuple(getattr(line, f) for f in LINE_SNAPSHOT_FIELDS) for line in costs.filament_lines)
    return job, lines


def tiers(costs: JobCosts) -> tuple:
    return (costs.price_2x, costs.price_3x, costs.price_4x, costs.price_5x)


def saved_job(costs: JobCosts, printer_id=1) -> PrintJob:
    """An unsaved `PrintJob` with its lines carrying `costs`, as the service stores it."""
    job = PrintJob(printer_id=printer_id, **costs.job_values())
    job.filament_lines = [PrintJobFilament(**line) for line in costs.line_values()]
    job.supply_lines = [PrintJobSupply(**line) for line in costs.supply_values()]
    return job


def make_supply(id=1, name="Imán 10 mm", unit_cost=150, is_active=True):
    return Supply(id=id, name=name, unit_cost=unit_cost, is_active=is_active)


def official_costs() -> JobCosts:
    return compute_job_costs(official_state(), None, make_printer(), by_id(make_filament()), {}, at_kwh(150))


# --- Types and signatures ---------------------------------------------------


def test_job_state_fields_and_defaults():
    fields = dataclasses.fields(JobState)
    assert [f.name for f in fields] == [
        "filament_lines",
        "print_time_minutes",
        "status",
        "printer_id",
        "supply_lines",
        "design",
        "postprocess",
    ]
    # Only the labour items have a default (`None`, **No**; §4.2, D30).
    assert all(f.default is dataclasses.MISSING for f in fields[:5])
    assert [f.default for f in fields[5:]] == [None, None]
    assert all(f.default_factory is dataclasses.MISSING for f in fields)
    with pytest.raises(TypeError):
        JobState(filament_lines=((1, Decimal("27.2")),), print_time_minutes=56, status="OK")


def test_job_state_is_frozen():  # AC-PRC-05
    state = official_state()
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.filament_lines = ()  # type: ignore[misc]


def test_ac_prc_05_keyword_state_gives_official_result():  # AC-PRC-05
    state = JobState(
        filament_lines=((1, Decimal("27.2")),),
        supply_lines=(),
        print_time_minutes=56,
        status="OK",
        printer_id=1,
    )
    costs = compute_job_costs(state, None, make_printer(), {1: make_filament()}, {}, at_kwh(150))
    assert costs == official_costs()
    assert snapshots(costs) == OFFICIAL_SNAPSHOTS
    assert (costs.production_cost, *tiers(costs)) == (659, 1400, 2000, 2700, 3300)
    assert (costs.supplies_cost, costs.labour_cost, costs.total_cost) == (0, 0, 659)


def test_job_costs_fields_match_print_job_columns():
    names = [f.name for f in dataclasses.fields(JobCosts)]
    assert names == [
        *JOB_SNAPSHOT_FIELDS,
        "filament_lines",
        "production_cost",
        "price_2x",
        "price_3x",
        "price_4x",
        "price_5x",
        "supply_lines",
        "supplies_cost",
        "labour_cost",
        "total_cost",
    ]
    columns = set(PrintJob.__table__.columns.keys())
    assert set(official_costs().job_values()) <= columns
    assert "filament_lines" not in official_costs().job_values()
    assert "supply_lines" not in official_costs().job_values()
    line_names = {f.name for f in dataclasses.fields(FilamentLineCosts)}
    line_columns = set(PrintJobFilament.__table__.columns.keys())
    assert line_names | {"position"} <= line_columns
    assert line_columns - line_names == {"id", "print_job_id", "position"}
    supply_names = {f.name for f in dataclasses.fields(SupplyLineCosts)}
    supply_columns = set(PrintJobSupply.__table__.columns.keys())
    assert supply_columns - supply_names == {"id", "print_job_id", "position"}
    assert JobCosts.__dataclass_params__.frozen
    assert FilamentLineCosts.__dataclass_params__.frozen
    assert SupplyLineCosts.__dataclass_params__.frozen
    assert QuoteTotals.__dataclass_params__.frozen
    with pytest.raises(dataclasses.FrozenInstanceError):
        official_costs().production_cost = 1  # type: ignore[misc]


def test_line_values_carry_position():
    state = official_state(filament_lines=((2, Decimal("1")), (1, Decimal("2"))))
    costs = compute_job_costs(
        state, None, make_printer(), by_id(make_filament(), make_filament(id=2)), {}, at_kwh(150)
    )
    assert [(v["position"], v["filament_id"]) for v in costs.line_values()] == [(0, 2), (1, 1)]


def _imported_modules() -> set[str]:
    tree = ast.parse(inspect.getsource(pricing))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    return names


def test_module_imports_are_restricted():  # AC-PRC-05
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


def test_official_example():  # AC-PRC-01, AC-PRC-16 (E1)
    costs = official_costs()
    assert snapshots(costs) == OFFICIAL_SNAPSHOTS
    assert costs.filament_lines[0].grams_used == Decimal("27.2")
    assert costs.production_cost == 659
    assert tiers(costs) == (1400, 2000, 2700, 3300)
    assert all(type(v) is int for v in (costs.production_cost, *tiers(costs)))


def test_official_example_formatted():
    costs = official_costs()
    assert format_ars(costs.production_cost) == "$ 659"
    assert [format_ars(v) for v in tiers(costs)] == ["$ 1.400", "$ 2.000", "$ 2.700", "$ 3.300"]


def test_e2_two_lines():  # AC-PRC-17
    glow = make_filament(id=2, color="Glow", price=35000)
    state = official_state(filament_lines=((1, Decimal("27.2")), (2, Decimal("10.5"))))
    costs = compute_job_costs(state, None, make_printer(), by_id(make_filament(), glow), {}, at_kwh(150))
    # N = 32.640.000 + 22.050.000 + 1.260.000 + 5.600.000 = 61.550.000 -> 1025,83... -> 1026
    assert costs.production_cost == 1026
    assert tiers(costs) == (2100, 3100, 4200, 5200)
    assert snapshots(costs)[1] == (
        OFFICIAL_LINE,
        ("PLA Glow (Grilon3)", "PLA", "Glow", "Grilon3", 35000),
    )


def test_e3_one_ceiling_over_the_sum():  # AC-PRC-18
    state = JobState(((1, Decimal("0.5")), (2, Decimal("0.5"))), 1, "OK", 1, ())
    filaments = by_id(make_filament(price=1000), make_filament(id=2, price=1000))
    costs = compute_job_costs(state, None, make_printer(power_watts=1, wear=0), filaments, {}, at_kwh(0))
    # N = 30.000 + 30.000 + 1*1*0 + 0 = 60.000 -> 1, not 2 (a ceiling per line)
    assert costs.production_cost == 1


def test_whole_sum_is_not_rounded_up():
    state = official_state(filament_lines=((1, Decimal("50")),), print_time_minutes=60)
    costs = compute_job_costs(state, None, make_printer(wear=0), by_id(make_filament()), {}, at_kwh(0))
    assert costs.production_cost == 1000
    assert tiers(costs) == (2000, 3000, 4000, 5000)


def test_all_costs_zero():
    costs = compute_job_costs(
        official_state(), None, make_printer(wear=0), by_id(make_filament(price=0)), {}, at_kwh(0)
    )
    assert costs.production_cost == 0
    assert tiers(costs) == (0, 0, 0, 0)


def test_maximum_bounds():  # AC-PRC-03, AC-PRC-24 (E9)
    lines = tuple((i, Decimal(GRAMS_USED_MAX)) for i in range(1, FILAMENT_LINES_MAX + 1))
    supply_lines = tuple(
        (i, SUPPLY_QUANTITY_MAX, None, None) for i in range(1, SUPPLY_LINES_MAX + 1)
    )
    labour = LabourState("hourly", rate=LABOUR_RATE_MAX, minutes=LABOUR_MINUTES_MAX)
    state = JobState(lines, PRINT_TIME_MINUTES_MAX, "OK", 1, supply_lines, labour, labour)
    printer = make_printer(power_watts=POWER_WATTS_MAX, spare=SPARE_PARTS_COST_MAX, life=1)
    filaments = by_id(*(make_filament(id=i, price=PRICE_PER_KG_MAX) for i, _ in lines))
    supplies = by_id(*(make_supply(id=i, unit_cost=UNIT_COST_MAX) for i, *_ in supply_lines))
    costs = compute_job_costs(state, None, printer, filaments, supplies, at_kwh(KWH_COST_MAX, 100))
    assert len(costs.filament_lines) == 16
    assert len(costs.supply_lines) == 10
    # M 160.000.000 + E 33.600.000 + Wr 168.000.000.000, F the same again.
    assert costs.production_cost == 336_387_200_000
    assert costs.supplies_cost == 1_000_000_000
    assert costs.labour_cost == 672_000_000
    assert costs.total_cost == 338_059_200_000
    assert costs.price_5x == 1_683_608_000_000
    assert 2**31 - 1 < costs.price_5x < 2**63 - 1  # `BigInteger` (§1.3)
    assert format_ars(costs.price_5x) == "$ 1.683.608.000.000"


def test_failed_has_cost_but_no_tiers_and_back_to_ok_recalculates():
    failed = compute_job_costs(
        official_state(status="FAILED"), None, make_printer(), by_id(make_filament()), {}, at_kwh(150)
    )
    assert failed.production_cost == 659
    assert tiers(failed) == (None, None, None, None)

    back = compute_job_costs(
        official_state(status="OK"), saved_job(failed), make_printer(), by_id(make_filament()), {}, at_kwh(150)
    )
    assert back.production_cost == 659
    assert tiers(back) == (1400, 2000, 2700, 3300)


# --- Snapshot rules (§4.2) --------------------------------------------------


def changed_catalog():
    printer = make_printer(name="A1 renamed", power_watts=300, wear=500)
    filament = make_filament(brand="Otra", material="PETG", color="Rojo", price=30000)
    return printer, filament


def test_create_captures_from_items():
    costs = compute_job_costs(
        official_state(), None, make_printer(name="X1", power_watts=200, wear=50),
        by_id(make_filament(brand="B", material="M", color="C", price=1000)), {}, at_kwh(99),
    )
    assert snapshots(costs) == (
        ("X1", 200, 250000, 5000, 99, 0), (("M C (B)", "M", "C", "B", 1000),)
    )


def test_edit_same_items_keeps_snapshots_despite_catalog_changes():
    existing = saved_job(official_costs())
    printer, filament = changed_catalog()
    costs = compute_job_costs(official_state(), existing, printer, by_id(filament), {}, at_kwh(200))
    assert snapshots(costs) == OFFICIAL_SNAPSHOTS
    assert costs.production_cost == 659
    assert tiers(costs) == (1400, 2000, 2700, 3300)


def test_edit_same_items_grams_or_minutes_recomputes_from_preserved_snapshots():
    existing = saved_job(official_costs())
    printer, filament = changed_catalog()

    more_grams = compute_job_costs(
        official_state(filament_lines=((1, Decimal("50")),)), existing, printer, by_id(filament), {}, at_kwh(200)
    )
    # 1000 + 21 + 93.33... = 1114.33... -> 1115
    assert snapshots(more_grams) == OFFICIAL_SNAPSHOTS
    assert more_grams.production_cost == 1115
    assert tiers(more_grams) == (2300, 3400, 4500, 5600)  # raw 2230 / 3345 / 4460 / 5575

    more_minutes = compute_job_costs(
        official_state(print_time_minutes=120), existing, printer, by_id(filament), {}, at_kwh(200)
    )
    # 544 + 0.15*2*150 (45) + 2*100 (200) = 789
    assert snapshots(more_minutes) == OFFICIAL_SNAPSHOTS
    assert more_minutes.production_cost == 789


def _e2_saved():
    glow = make_filament(id=2, color="Glow", price=35000)
    state = official_state(filament_lines=((1, Decimal("27.2")), (2, Decimal("10.5"))))
    costs = compute_job_costs(state, None, make_printer(), by_id(make_filament(), glow), {}, at_kwh(150))
    return saved_job(costs), costs


def _changed_e2_catalog():
    printer = make_printer(name="A1 mod", power_watts=300, wear=200)
    one = make_filament(color="Gris", price=30000)
    two = make_filament(id=2, color="Brillo", price=40000)
    three = make_filament(id=3, material="PETG", color="Azul", price=25000)
    return printer, by_id(one, two, three)


def test_reorder_and_grams_keep_the_production_group():  # AC-PRC-25
    existing, stored = _e2_saved()
    printer, filaments = _changed_e2_catalog()
    swapped = official_state(filament_lines=((2, Decimal("10.5")), (1, Decimal("27.2"))))
    costs = compute_job_costs(swapped, existing, printer, filaments, {}, at_kwh(200))
    assert snapshots(costs)[0] == OFFICIAL_JOB
    assert snapshots(costs)[1] == tuple(reversed(snapshots(stored)[1]))
    assert costs.production_cost == 1026

    grams = official_state(filament_lines=((1, Decimal("27.2")), (2, Decimal("20"))))
    costs = compute_job_costs(grams, existing, printer, filaments, {}, at_kwh(200))
    assert snapshots(costs) == snapshots(stored)
    # 32.640.000 + 20*35000*60 (42.000.000) + 1.260.000 + 5.600.000 = 81.500.000 -> 1358,33 -> 1359
    assert costs.production_cost == 1359


@pytest.mark.parametrize(
    "lines",
    [
        ((1, Decimal("27.2")), (2, Decimal("10.5")), (3, Decimal("5"))),  # add
        ((1, Decimal("27.2")),),  # remove
        ((1, Decimal("27.2")), (3, Decimal("10.5"))),  # change line 2's filament
    ],
    ids=["add", "remove", "change"],
)
def test_changed_filament_set_recaptures_the_whole_group(lines):  # AC-PRC-26
    existing, _ = _e2_saved()
    printer, filaments = _changed_e2_catalog()
    costs = compute_job_costs(official_state(filament_lines=lines), existing, printer, filaments, {}, at_kwh(200))
    assert snapshots(costs)[0] == ("A1 mod", 300, 1000000, 5000, 200, 0)
    expected = tuple(
        (pricing.filament_label(filaments[fid]), filaments[fid].material, filaments[fid].color,
         filaments[fid].brand, filaments[fid].price_per_kg)
        for fid, _ in lines
    )
    assert snapshots(costs)[1] == expected


def test_changed_printer_recaptures_every_line():  # AC-PRC-26
    existing, _ = _e2_saved()
    _, filaments = _changed_e2_catalog()
    printer = make_printer(id=2, name="Prusa MK4", power_watts=300, wear=500)
    state = official_state(
        printer_id=2, filament_lines=((1, Decimal("27.2")), (2, Decimal("10.5")))
    )
    costs = compute_job_costs(state, existing, printer, filaments, {}, at_kwh(200))
    assert snapshots(costs)[0] == ("Prusa MK4", 300, 2500000, 5000, 200, 0)
    assert [line.filament_price_kg_snapshot for line in costs.filament_lines] == [30000, 40000]


def test_edit_changed_filament_recaptures_the_group():
    existing = saved_job(official_costs())
    printer = make_printer(name="A1 renamed", power_watts=300, wear=500)
    filament = make_filament(id=2, brand="Otra", material="PETG", color="Rojo", price=30000)
    state = official_state(filament_lines=((2, Decimal("27.2")),))
    costs = compute_job_costs(state, existing, printer, by_id(filament), {}, at_kwh(200))
    assert snapshots(costs) == (
        ("A1 renamed", 300, 2500000, 5000, 200, 0),
        (("PETG Rojo (Otra)", "PETG", "Rojo", "Otra", 30000),),
    )
    # 816 + 0.3*(56/60)*200 (56) + (56/60)*500 (466.66...) = 1338.66... -> 1339
    assert costs.production_cost == 1339


def test_edit_changed_printer_recaptures_the_group():
    existing = saved_job(official_costs())
    printer = make_printer(id=2, name="Prusa MK4", power_watts=300, wear=500)
    filament = make_filament(brand="Otra", material="PETG", color="Rojo", price=30000)
    costs = compute_job_costs(official_state(printer_id=2), existing, printer, by_id(filament), {}, at_kwh(200))
    assert snapshots(costs) == (
        ("Prusa MK4", 300, 2500000, 5000, 200, 0),
        (("PETG Rojo (Otra)", "PETG", "Rojo", "Otra", 30000),),
    )
    assert costs.production_cost == 1339


def test_inactive_unchanged_printer_is_recaptured():
    existing = saved_job(official_costs())
    printer = make_printer(name="A1 viejo", power_watts=180, is_active=False)
    filament = make_filament(id=2, price=20000)
    state = official_state(filament_lines=((2, Decimal("27.2")),))
    costs = compute_job_costs(state, existing, printer, by_id(filament), {}, at_kwh(150))
    assert snapshots(costs) == (("A1 viejo", 180, 500000, 5000, 150, 0), (OFFICIAL_LINE,))


def test_refresh_recaptures_inactive_lines_too():
    existing, _ = _e2_saved()
    printer, filaments = _changed_e2_catalog()
    filaments[2].is_active = False  # `is_active` plays no part in the cost step
    state = official_state(filament_lines=((1, Decimal("27.2")), (2, Decimal("10.5"))))
    costs = compute_job_costs(state, None, printer, filaments, {}, at_kwh(200))
    assert [line.filament_price_kg_snapshot for line in costs.filament_lines] == [30000, 40000]
    assert existing.filament_lines[1].filament_price_kg_snapshot == 35000


def test_mismatched_printer_id_raises():
    with pytest.raises(ValueError):
        compute_job_costs(official_state(), None, make_printer(id=2), by_id(make_filament()), {}, at_kwh(150))


@pytest.mark.parametrize(
    "filaments", [{}, {1: make_filament(id=2)}], ids=["missing", "wrong-id"]
)
def test_missing_filament_row_raises(filaments):
    with pytest.raises(ValueError):
        compute_job_costs(official_state(), None, make_printer(), filaments, {}, at_kwh(150))


def test_repeated_or_no_filament_line_raises():
    lines = ((1, Decimal("1")), (1, Decimal("2")))
    with pytest.raises(ValueError):
        compute_job_costs(official_state(filament_lines=lines), None, make_printer(), by_id(make_filament()), {}, at_kwh(150))
    with pytest.raises(ValueError):
        compute_job_costs(official_state(filament_lines=()), None, make_printer(), {}, {}, at_kwh(150))


# --- Filamento summary (ui.md §5, AC-DSH-60) --------------------------------


def _line(material, label="x"):
    return SimpleNamespace(filament_material_snapshot=material, filament_label_snapshot=label)


def test_filament_summary_one_line_is_the_label():
    assert filament_summary([_line("PLA", "PLA Negro (Grilon3)")]) == "PLA Negro (Grilon3)"


@pytest.mark.parametrize(
    ("materials", "expected"),
    [
        (("PLA", "PETG"), MULTIFILAMENT),
        (("PLA", "pla"), "PLA"),
        (("pla", "PLA"), "pla"),
        (("PLA", "PLA", "PLA"), "PLA"),
        (("Pétg", "PETG"), "Pétg"),
        (("PLA", "PLA", "ABS"), MULTIFILAMENT),
    ],
)
def test_filament_summary_several_lines(materials, expected):
    assert filament_summary([_line(m) for m in materials]) == expected


def test_filament_summary_text_and_empty():
    assert MULTIFILAMENT == "Multifilamento"
    with pytest.raises(ValueError):
        filament_summary([])


# --- Filamentos row (§4.4, D28, AC-QTE-33) ----------------------------------


@pytest.mark.parametrize(
    ("materials", "expected"),
    [
        (("PLA",), "PLA"),
        (("PLA", "PLA"), "PLA"),  # PLA Blanco + PLA Negro
        (("PLA", "PETG"), "PLA, PETG"),
        (("PLA", "PLA Silk", "PLA Glow", "PETG"), "PLA, PLA Silk, PLA Glow, PETG"),
        (("PLA", "pla"), "PLA"),
        (("pla", "PLA", "PETG", "Pétg"), "pla, PETG"),
        (("PETG", "PLA", "PETG"), "PETG, PLA"),
    ],
)
def test_material_types(materials, expected):
    assert material_types([_line(m, label=f"{m} Blanco (Grilon3)") for m in materials]) == expected


def test_material_types_empty():
    with pytest.raises(ValueError):
        material_types([])


# --- Quote math (§4.1 Quote, §4.3) ------------------------------------------


def test_official_quote():  # AC-QTE-01 (E10's 3x)
    assert compute_quote(2300, 4, 10) == QuoteTotals(subtotal=9200, discount_amount=920, total=8280)
    assert format_ars(8280) == "$ 8.280"


def test_e1_quote():  # E1 at margin 0: the pre-D30 official example
    assert compute_quote(2000, 4, 10).total == 7200


def test_full_discount():  # AC-QTE-02
    quote = compute_quote(2300, 4, 100)
    assert (quote.total, quote.discount_amount) == (0, 9200)
    assert format_ars(quote.total) == "$ 0"


def test_no_discount():
    quote = compute_quote(2300, 4, 0)
    assert (quote.subtotal, quote.total, quote.discount_amount) == (9200, 9200, 0)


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


# --- Exactness regression (QA on PR #38; AC-PRC-29) -------------------------


def exact_cost(lines, minutes, watts, spare, life, kwh, margin=0) -> int:
    """Reference `production_cost` with exact rational arithmetic, straight from the
    §4.1 formulas; `lines` are `(grams, price_kg)`."""
    hours = Fraction(minutes, 60)
    base = (
        sum((Fraction(grams) / 1000 * price for grams, price in lines), Fraction(0))
        + Fraction(watts, 1000) * hours * kwh
        + Fraction(spare, life) * hours
    )
    return math.ceil(base + base * Fraction(margin, 100))


def exact_labour(*items) -> int:
    """Reference `labour_cost`: one ceiling over both items (§4.1 *Labour*)."""
    total = Fraction(0)
    for item in items:
        if item is None:
            continue
        if item.mode == "fixed":
            total += item.amount
        else:
            total += Fraction(item.rate) * Fraction(item.minutes, 60)
    return math.ceil(total)


def exact_tier(production, k, supplies, labour) -> int:
    return math.ceil(Fraction(production * k + supplies + labour, 100)) * 100


def cost_of(grams, minutes, price_kg=0, watts=0, wear=0, kwh=0) -> int:
    state = JobState(((1, Decimal(grams)),), minutes, "OK", 1, ())
    printer = make_printer(power_watts=watts, wear=wear)
    filament = make_filament(price=price_kg)
    return compute_job_costs(state, None, printer, by_id(filament), {}, at_kwh(kwh)).production_cost


@pytest.mark.parametrize(
    ("minutes", "wear", "expected"),
    [(7, 60, 7), (1, 3000, 50), (1, 60, 1), (59, 60, 59), (20160, 60, 20160)],
)
def test_whole_wear_cost_is_not_rounded_up(minutes, wear, expected):
    assert cost_of("0", minutes, wear=wear) == expected


def test_whole_energy_cost_is_not_rounded_up():
    # 1000 W for 7 min at 60/kWh = 7 exactly
    assert cost_of("0", 7, watts=1000, kwh=60) == 7


def test_whole_margin_cost_is_not_rounded_up():
    # 7 min at 60/h of wear = 7, with a 100 % margin = 14 exactly; R / L = 7 / 3 per hour
    printer = make_printer(power_watts=0, spare=7, life=3)
    state = JobState(((1, Decimal("0")),), 180, "OK", 1, ())
    costs = compute_job_costs(state, None, printer, by_id(make_filament(price=0)), {}, at_kwh(0, 100))
    assert costs.production_cost == 14


@pytest.mark.parametrize(
    ("watts", "spare", "life", "kwh", "price_kg", "grams", "margin"),
    [
        (0, 300000, 5000, 0, 0, "0", 0),
        (0, 15000000, 5000, 0, 0, "0", 0),
        (1000, 0, 5000, 60, 0, "0", 0),
        (150, 500000, 5000, 150, 20000, "27.2", 0),
        (150, 500000, 5000, 150, 20000, "27.2", 15),
        (300, 100000, 3000, 200, 30000, "12.3", 7),
        (120, 300000, 5000, 460, 32000, "50", 15),
        (POWER_WATTS_MAX, SPARE_PARTS_COST_MAX, 1, KWH_COST_MAX, PRICE_PER_KG_MAX, "5000", 100),
        (POWER_WATTS_MAX, SPARE_PARTS_COST_MAX, USEFUL_LIFE_HOURS_MAX, KWH_COST_MAX,
         PRICE_PER_KG_MAX, "5000", 33),
    ],
)
def test_minute_sweep_matches_exact_arithmetic(watts, spare, life, kwh, price_kg, grams, margin):
    printer = make_printer(power_watts=watts, spare=spare, life=life)
    filaments = by_id(make_filament(price=price_kg))
    grams_d = Decimal(grams)
    variables = at_kwh(kwh, margin)
    mismatches = [
        minutes
        for minutes in range(1, 20161)
        if compute_job_costs(
            JobState(((1, grams_d),), minutes, "OK", 1, ()), None, printer, filaments, {}, variables
        ).production_cost
        != exact_cost([(grams_d, price_kg)], minutes, watts, spare, life, kwh, margin)
    ]
    assert mismatches == []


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


def test_random_jobs_match_exact_arithmetic():  # AC-PRC-29 (D26, D27, D29, D30)
    rng = random.Random(20261217)
    mismatches = []
    for _ in range(4000):
        n = rng.randint(1, FILAMENT_LINES_MAX)
        lines = tuple(
            (i, Decimal(rng.randint(1, GRAMS_USED_MAX * 10)) / 10) for i in range(1, n + 1)
        )
        prices = {i: rng.choice((0, 1, 999, rng.randint(0, PRICE_PER_KG_MAX))) for i, _ in lines}
        minutes = rng.randint(1, PRINT_TIME_MINUTES_MAX)
        watts = rng.randint(1, POWER_WATTS_MAX)
        spare = rng.choice((0, 1, rng.randint(0, SPARE_PARTS_COST_MAX)))
        life = rng.choice((1, 3, 5000, rng.randint(1, USEFUL_LIFE_HOURS_MAX)))
        kwh = rng.choice((0, rng.randint(0, KWH_COST_MAX)))
        margin = rng.choice((0, 15, 100, rng.randint(0, 100)))
        status = rng.choice(("OK", "FAILED"))
        design, postprocess = _random_labour(rng), _random_labour(rng)
        filaments = by_id(*(make_filament(id=i, price=prices[i]) for i, _ in lines))
        # 0-10 supply lines: catalog (distinct ids) or Otro, any cost in range.
        supply_lines = []
        supplies = {}
        for j in range(rng.randint(0, SUPPLY_LINES_MAX)):
            quantity = rng.randint(1, SUPPLY_QUANTITY_MAX)
            unit_cost = rng.choice((0, 1, rng.randint(0, UNIT_COST_MAX)))
            if rng.random() < 0.5:
                supplies[j + 1] = make_supply(id=j + 1, unit_cost=unit_cost)
                supply_lines.append((j + 1, quantity, None, None))
            else:
                supply_lines.append((None, quantity, "Otro", unit_cost))
        costs = compute_job_costs(
            JobState(lines, minutes, status, 1, tuple(supply_lines), design, postprocess),
            None,
            make_printer(power_watts=watts, spare=spare, life=life),
            filaments,
            supplies,
            at_kwh(kwh, margin),
        )
        production = exact_cost(
            [(g, prices[i]) for i, g in lines], minutes, watts, spare, life, kwh, margin
        )
        supplies_cost = sum(
            Fraction(quantity) * (supplies[sid].unit_cost if sid is not None else cost)
            for sid, quantity, _, cost in supply_lines
        )
        labour = exact_labour(design, postprocess)
        expected_tiers = (
            tuple(exact_tier(production, k, supplies_cost, labour) for k in (2, 3, 4, 5))
            if status == "OK"
            else (None, None, None, None)
        )
        actual = (
            costs.production_cost,
            costs.supplies_cost,
            costs.labour_cost,
            costs.total_cost,
            *tiers(costs),
        )
        expected = (
            production,
            supplies_cost,
            labour,
            production + supplies_cost + labour,
            *expected_tiers,
        )
        if actual != expected or costs.error_margin_percent_snapshot != margin:
            mismatches.append((lines, supply_lines, minutes, watts, spare, life, kwh, margin))
    assert mismatches == []


def test_format_int_lives_in_pricing_and_is_reexported():
    from printlog.ui import formatting

    assert formatting.format_int is pricing.format_int
    assert pricing.format_int(1000) == "1.000"
    assert pricing.format_int(4) == "4"


# --- Supplies (§4.1, §4.2 *Snapshot groups*, D27) -----------------------------

IMAN = make_supply()
E4_SUPPLIES = ((1, 2, None, None), (None, 1, "Caja", 500))


def e4_costs(status="OK", filament_lines=None) -> JobCosts:
    state = official_state(status=status, supply_lines=E4_SUPPLIES)
    filaments = by_id(make_filament())
    if filament_lines is not None:
        state = dataclasses.replace(state, filament_lines=filament_lines)
        filaments = by_id(make_filament(), make_filament(id=2, color="Glow", price=35000))
    return compute_job_costs(state, None, make_printer(), filaments, by_id(IMAN), at_kwh(150))


def supply_rows(costs: JobCosts) -> list[tuple]:
    return [
        (line.name_snapshot, line.quantity, line.unit_cost_snapshot, line.supply_id)
        for line in costs.supply_lines
    ]


def test_no_supplies_gives_zero():  # AC-PRC-01, E1
    costs = official_costs()
    assert (costs.supplies_cost, costs.total_cost) == (0, 659)
    assert costs.supply_lines == ()
    assert costs.supply_values() == []


def test_e4_supplies_after_the_multiplication():  # AC-PRC-19 (E4)
    costs = e4_costs()
    assert costs.production_cost == 659
    assert (costs.supplies_cost, costs.total_cost) == (800, 1459)
    assert tiers(costs) == (2200, 2800, 3500, 4100)  # raw 2118 / 2777 / 3436 / 4095
    assert supply_rows(costs) == [("Imán 10 mm", 2, 150, 1), ("Caja", 1, 500, None)]
    assert [v["position"] for v in costs.supply_values()] == [0, 1]
    assert {"supplies_cost", "total_cost"} <= set(costs.job_values())


def test_e5_two_filaments_and_supplies():  # AC-PRC-20 (E5)
    costs = e4_costs(filament_lines=((1, Decimal("27.2")), (2, Decimal("10.5"))))
    assert (costs.production_cost, costs.supplies_cost, costs.total_cost) == (1026, 800, 1826)
    assert tiers(costs) == (2900, 3900, 5000, 6000)


def test_e6_failed_counts_supplies_without_tiers():  # AC-PRC-21 (E6)
    costs = e4_costs(status="FAILED")
    assert (costs.production_cost, costs.supplies_cost, costs.total_cost) == (659, 800, 1459)
    assert tiers(costs) == (None, None, None, None)


def test_e7_refresh_recaptures_catalog_lines_only():  # AC-PRC-22 (E7)
    # AC-PRC-06's catalog changes.
    printer = make_printer(name="A1 mod", power_watts=300, wear=200)
    filament = make_filament(color="Gris", price=30000)
    saved = saved_job(e4_costs())
    state = official_state(supply_lines=E4_SUPPLIES)
    iman = make_supply(unit_cost=200)
    costs = compute_job_costs(state, None, printer, by_id(filament), by_id(iman), at_kwh(200))
    assert (costs.production_cost, costs.supplies_cost, costs.total_cost) == (1059, 900, 1959)
    assert tiers(costs) == (3100, 4100, 5200, 6200)
    assert supply_rows(costs) == [("Imán 10 mm", 2, 200, 1), ("Caja", 1, 500, None)]
    # The same edit with the stored job keeps every snapshot (no refresh).
    kept = compute_job_costs(state, saved, printer, by_id(filament), by_id(iman), at_kwh(200))
    assert (kept.production_cost, kept.supplies_cost) == (659, 800)


def test_e8_supplies_on_a_zero_production_cost():  # AC-PRC-23 (E8)
    state = official_state(supply_lines=((None, 1, "Caja", 100),))
    costs = compute_job_costs(
        state, None, make_printer(power_watts=0, wear=0), by_id(make_filament(price=0)), {}, at_kwh(0)
    )
    assert (costs.production_cost, costs.supplies_cost, costs.total_cost) == (0, 100, 100)
    assert tiers(costs) == (100, 100, 100, 100)


def test_quantity_edit_keeps_the_unit_cost_snapshot():  # AC-PRC-27
    saved = saved_job(e4_costs())
    printer, filament = changed_catalog()
    iman = make_supply(unit_cost=200)
    state = official_state(supply_lines=((1, 3, None, None), (None, 1, "Caja", 500)))
    costs = compute_job_costs(state, saved, printer, by_id(filament), by_id(iman), at_kwh(200))
    assert supply_rows(costs) == [("Imán 10 mm", 3, 150, 1), ("Caja", 1, 500, None)]
    assert costs.supplies_cost == 950
    # The production group is not recaptured by a supply change.
    assert snapshots(costs) == OFFICIAL_SNAPSHOTS
    assert costs.production_cost == 659


def test_new_catalog_line_captures_the_current_cost():  # AC-PRC-27
    saved = saved_job(e4_costs())
    printer, filament = changed_catalog()
    tornillo = make_supply(id=2, name="Tornillo", unit_cost=30)
    state = official_state(supply_lines=(*E4_SUPPLIES, (2, 4, None, None)))
    costs = compute_job_costs(state, saved, printer, by_id(filament), by_id(tornillo), at_kwh(200))
    assert supply_rows(costs)[2] == ("Tornillo", 4, 30, 2)
    assert supply_rows(costs)[0] == ("Imán 10 mm", 2, 150, 1)
    assert costs.supplies_cost == 920
    assert snapshots(costs) == OFFICIAL_SNAPSHOTS


def test_production_recapture_keeps_the_supply_snapshots():  # §4.2 independent groups
    saved = saved_job(e4_costs())
    printer, filament = changed_catalog()
    state = official_state(printer_id=2, supply_lines=E4_SUPPLIES)
    other_printer = make_printer(id=2, name="Otra", power_watts=300, wear=200)
    iman = make_supply(unit_cost=999)
    costs = compute_job_costs(state, saved, other_printer, by_id(filament), by_id(iman), at_kwh(200))
    assert costs.printer_name_snapshot == "Otra"
    assert supply_rows(costs)[0] == ("Imán 10 mm", 2, 150, 1)


def test_otro_lines_may_repeat_and_are_never_recaptured():
    state = official_state(supply_lines=((None, 1, "Caja", 500), (None, 2, "Caja", 10)))
    costs = compute_job_costs(state, None, make_printer(), by_id(make_filament()), {}, at_kwh(150))
    assert supply_rows(costs) == [("Caja", 1, 500, None), ("Caja", 2, 10, None)]
    assert costs.supplies_cost == 520


def test_bad_supply_inputs_raise():
    filaments = by_id(make_filament())
    repeated = official_state(supply_lines=((1, 1, None, None), (1, 2, None, None)))
    with pytest.raises(ValueError, match="repeats a supply"):
        compute_job_costs(repeated, None, make_printer(), filaments, by_id(IMAN), at_kwh(150))
    unknown = official_state(supply_lines=((7, 1, None, None),))
    with pytest.raises(ValueError, match="supplies do not include"):
        compute_job_costs(unknown, None, make_printer(), filaments, by_id(IMAN), at_kwh(150))
    incomplete = official_state(supply_lines=((None, 1, "Caja", None),))
    with pytest.raises(ValueError, match="Otro"):
        compute_job_costs(incomplete, None, make_printer(), filaments, {}, at_kwh(150))


@pytest.mark.parametrize(
    ("grams", "price_kg", "cost"),
    [
        ("27.2", 20000, 544),  # E2 line 1: exact
        ("10.5", 35000, 368),  # E2 line 2: 367,5 rounds up
        ("0.5", 1000, 1),  # E3: 0,5 rounds up on each line
        ("0", 20000, 0),
        ("0.1", 1, 1),
    ],
)
def test_filament_line_cost(grams, price_kg, cost):
    """§4.1 *Per-line filament cost* (D26): `ceil(grams × price_kg / 1000)`, display only."""
    assert pricing.filament_line_cost(Decimal(grams), price_kg) == cost


def test_line_costs_may_add_up_to_more_than_production_cost():
    """§4.3 E3: two `0,5` g lines at `$ 1.000/kg` show `1` each; the job costs `1`."""
    filaments = by_id(make_filament(id=1, price=1000), make_filament(id=2, price=1000))
    costs = compute_job_costs(
        JobState(((1, Decimal("0.5")), (2, Decimal("0.5"))), 1, "OK", 1, ()),
        None,
        make_printer(power_watts=1, wear=0),
        filaments,
        {},
        at_kwh(0),
    )
    assert costs.production_cost == 1
    assert [
        pricing.filament_line_cost(line.grams_used, line.filament_price_kg_snapshot)
        for line in costs.filament_lines
    ] == [1, 1]


# --- D29: rounding up to the hundred (§4.1) -----------------------------------


@pytest.mark.parametrize(
    ("x", "expected"), [(1977, 2000), (2000, 2000), (1, 100), (0, 0), (4095, 4100), (99, 100)]
)
def test_round_up_100(x, expected):  # AC-PRC-39
    assert round_up_100(x) == expected
    assert type(round_up_100(x)) is int


@pytest.mark.parametrize("bad", [-1, 1.0, Decimal("1"), True])
def test_round_up_100_rejects(bad):
    with pytest.raises((ValueError, TypeError)):
        round_up_100(bad)


# --- D30: wear from R / L, error margin, labour (§4.1-§4.3) -------------------


@pytest.mark.parametrize(
    ("spare", "life", "per_hour"),
    [(500000, 5000, 100), (100000, 3000, 34), (300000, 5000, 60), (0, 1, 0), (1, 100000, 1)],
)
def test_wear_per_hour_display(spare, life, per_hour):  # AC-CAT-40, E13
    assert wear_per_hour_display(spare, life) == per_hour


def test_e10_official_example_with_the_default_margin():  # AC-PRC-31 (E10)
    costs = compute_job_costs(
        official_state(), None, make_printer(), by_id(make_filament()), {}, at_kwh(150, 15)
    )
    # 658,33... x 1,15 = 757,08... -> 758
    assert costs.error_margin_percent_snapshot == 15
    assert costs.production_cost == 758
    assert tiers(costs) == (1600, 2300, 3100, 3800)  # raw 1516 / 2274 / 3032 / 3790
    assert (costs.labour_cost, costs.total_cost) == (0, 758)


E11_DESIGN = LabourState("fixed", amount=3000)
E11_POST = LabourState("hourly", rate=5000, minutes=30)


def e11_costs(status="OK", supply_lines=()) -> JobCosts:
    state = official_state(
        status=status, supply_lines=supply_lines, design=E11_DESIGN, postprocess=E11_POST
    )
    return compute_job_costs(
        state, None, make_printer(), by_id(make_filament()), by_id(IMAN), at_kwh(150, 15)
    )


def test_e11_labour_is_added_after_the_multiplier():  # AC-PRC-32 (E11)
    costs = e11_costs()
    assert (costs.production_cost, costs.labour_cost, costs.total_cost) == (758, 5500, 6258)
    assert tiers(costs) == (7100, 7800, 8600, 9300)  # raw 7016 / 7774 / 8532 / 9290
    assert "labour_cost" in costs.job_values()


def test_e12_failed_counts_labour_without_tiers():  # AC-PRC-33 (E12)
    costs = e11_costs(status="FAILED", supply_lines=E4_SUPPLIES)
    assert (
        costs.production_cost, costs.supplies_cost, costs.labour_cost, costs.total_cost
    ) == (758, 800, 5500, 7058)
    assert tiers(costs) == (None, None, None, None)


def test_e13_reference_calculator_defaults():  # AC-PRC-34 (E13)
    state = official_state(filament_lines=((1, Decimal("50")),), print_time_minutes=150)
    printer = make_printer(power_watts=120, spare=300000, life=5000)
    costs = compute_job_costs(
        state, None, printer, by_id(make_filament(price=32000)), {}, at_kwh(460, 15)
    )
    # M 1600 + E 138 + Wr 150 = 1888, F 283,2 -> 2171,2 -> 2172
    assert costs.production_cost == 2172
    assert tiers(costs) == (4400, 6600, 8700, 10900)


def test_e14_one_ceiling_over_both_labour_items():  # AC-PRC-35 (E14)
    state = official_state(
        design=LabourState("hourly", rate=1000, minutes=1),
        postprocess=LabourState("hourly", rate=1000, minutes=2),
    )
    costs = compute_job_costs(
        state, None, make_printer(), by_id(make_filament()), {}, at_kwh(150)
    )
    assert costs.labour_cost == 50  # 16,67 + 33,33, not 17 + 34
    assert costs.total_cost == 709
    assert tiers(costs) == (1400, 2100, 2700, 3400)  # raw 1368 / 2027 / 2686 / 3345


@pytest.mark.parametrize(
    ("design", "postprocess", "expected"),
    [
        (None, None, 0),
        (LabourState("fixed", amount=3000), None, 3000),
        (None, LabourState("hourly", rate=5000, minutes=30), 2500),
        (LabourState("hourly", rate=1, minutes=1), None, 1),  # 1/60 rounds up
        (LabourState("fixed", amount=0), LabourState("hourly", rate=0, minutes=5), 0),
    ],
)
def test_labour_cost(design, postprocess, expected):
    assert labour_cost(design, postprocess) == expected


@pytest.mark.parametrize(
    "item",
    [
        LabourState("fixed"),
        LabourState("hourly", rate=1),
        LabourState("hourly", minutes=1),
        LabourState("x", amount=1),  # type: ignore[arg-type]
    ],
)
def test_incomplete_labour_raises(item):
    with pytest.raises(ValueError):
        labour_cost(item, None)


def _e15_job() -> PrintJob:
    """E15: a job migrated with margin `0` (E4's costs at the official inputs)."""
    return saved_job(e4_costs())


def test_e16_margin_follows_the_production_group():  # AC-PRC-36 (E16), compute level
    stored = _e15_job()
    assert stored.error_margin_percent_snapshot == 0
    variables = at_kwh(150, 15)
    state = official_state(supply_lines=E4_SUPPLIES)

    kept = compute_job_costs(state, stored, make_printer(), by_id(make_filament()), by_id(IMAN), variables)
    assert (kept.error_margin_percent_snapshot, kept.production_cost) == (0, 659)

    other = make_printer(id=2, name="Bambu Lab A1")  # another printer, the same values
    moved = compute_job_costs(
        dataclasses.replace(state, printer_id=2), stored, other, by_id(make_filament()),
        by_id(IMAN), variables,
    )
    refreshed = compute_job_costs(state, None, make_printer(), by_id(make_filament()), by_id(IMAN), variables)
    for costs in (moved, refreshed):
        assert (costs.error_margin_percent_snapshot, costs.production_cost) == (15, 758)
        assert costs.total_cost == 1558
        assert tiers(costs) == (2400, 3100, 3900, 4600)  # raw 2316 / 3074 / 3832 / 4590


def test_labour_is_kept_when_the_group_is_recaptured():  # §4.2 independent groups
    stored = saved_job(e11_costs())
    printer, filament = changed_catalog()
    state = official_state(design=E11_DESIGN, postprocess=E11_POST)
    costs = compute_job_costs(state, None, printer, by_id(filament), {}, at_kwh(200, 15))
    assert costs.labour_cost == 5500
    assert stored.labour_cost == 5500
