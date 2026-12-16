"""Pricing and snapshot service (spec §4.1-§4.4; AC-PRC-01 to -05, -16 to -18, -24, -29, AC-DSH-60)."""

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
from printlog.models.print_job import PrintJob, PrintJobFilament
from printlog.models.printer import Printer
from printlog.schemas.filament import PRICE_PER_KG_MAX
from printlog.schemas.print_job import FILAMENT_LINES_MAX, GRAMS_USED_MAX
from printlog.schemas.printer import POWER_WATTS_MAX, WEAR_COST_PER_HOUR_MAX
from printlog.services import pricing
from printlog.services.pricing import (
    MULTIFILAMENT,
    FilamentLineCosts,
    JobCosts,
    JobState,
    QuoteTotals,
    compute_job_costs,
    compute_quote,
    filament_summary,
    format_ars,
)

JOB_SNAPSHOT_FIELDS = (
    "printer_name_snapshot",
    "printer_power_watts_snapshot",
    "printer_wear_per_hour_snapshot",
    "kwh_cost_snapshot",
)
LINE_SNAPSHOT_FIELDS = (
    "filament_label_snapshot",
    "filament_material_snapshot",
    "filament_color_snapshot",
    "filament_brand_snapshot",
    "filament_price_kg_snapshot",
)
OFFICIAL_JOB = ("Bambu Lab A1", 150, 100, 150)
OFFICIAL_LINE = ("PLA Negro (Grilon3)", "PLA", "Negro", "Grilon3", 20000)
OFFICIAL_SNAPSHOTS = (OFFICIAL_JOB, (OFFICIAL_LINE,))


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


def by_id(*filaments):
    return {f.id: f for f in filaments}


def official_state(**changes):
    state = JobState(((1, Decimal("27.2")),), 56, "OK", 1)
    return dataclasses.replace(state, **changes)


def snapshots(costs: JobCosts) -> tuple:
    job = tuple(getattr(costs, f) for f in JOB_SNAPSHOT_FIELDS)
    lines = tuple(tuple(getattr(line, f) for f in LINE_SNAPSHOT_FIELDS) for line in costs.filament_lines)
    return job, lines


def tiers(costs: JobCosts) -> tuple:
    return (costs.price_2x, costs.price_3x, costs.price_4x)


def saved_job(costs: JobCosts, printer_id=1) -> PrintJob:
    """An unsaved `PrintJob` with its lines carrying `costs`, as the service stores it."""
    job = PrintJob(printer_id=printer_id, **costs.job_values())
    job.filament_lines = [PrintJobFilament(**line) for line in costs.line_values()]
    return job


def official_costs() -> JobCosts:
    return compute_job_costs(official_state(), None, make_printer(), by_id(make_filament()), 150)


# --- Types and signatures ---------------------------------------------------


def test_job_state_fields_and_no_defaults():
    fields = dataclasses.fields(JobState)
    assert [f.name for f in fields] == [
        "filament_lines",
        "print_time_minutes",
        "status",
        "printer_id",
    ]
    assert all(f.default is dataclasses.MISSING for f in fields)
    assert all(f.default_factory is dataclasses.MISSING for f in fields)
    with pytest.raises(TypeError):
        JobState(filament_lines=((1, Decimal("27.2")),), print_time_minutes=56, status="OK")


def test_job_state_is_frozen():  # AC-PRC-05
    state = official_state()
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.filament_lines = ()  # type: ignore[misc]


def test_ac_prc_05_keyword_state_gives_official_result():  # AC-PRC-05
    state = JobState(
        filament_lines=((1, Decimal("27.2")),), print_time_minutes=56, status="OK", printer_id=1
    )
    costs = compute_job_costs(state, None, make_printer(), {1: make_filament()}, kwh_cost=150)
    assert costs == official_costs()
    assert snapshots(costs) == OFFICIAL_SNAPSHOTS
    assert (costs.production_cost, *tiers(costs)) == (659, 1318, 1977, 2636)


def test_job_costs_fields_match_print_job_columns():
    names = [f.name for f in dataclasses.fields(JobCosts)]
    assert names == [
        *JOB_SNAPSHOT_FIELDS,
        "filament_lines",
        "production_cost",
        "price_2x",
        "price_3x",
        "price_4x",
    ]
    columns = set(PrintJob.__table__.columns.keys())
    assert set(official_costs().job_values()) <= columns
    assert "filament_lines" not in official_costs().job_values()
    line_names = {f.name for f in dataclasses.fields(FilamentLineCosts)}
    line_columns = set(PrintJobFilament.__table__.columns.keys())
    assert line_names | {"position"} <= line_columns
    assert line_columns - line_names == {"id", "print_job_id", "position"}
    assert JobCosts.__dataclass_params__.frozen
    assert FilamentLineCosts.__dataclass_params__.frozen
    assert QuoteTotals.__dataclass_params__.frozen
    with pytest.raises(dataclasses.FrozenInstanceError):
        official_costs().production_cost = 1  # type: ignore[misc]


def test_line_values_carry_position():
    state = official_state(filament_lines=((2, Decimal("1")), (1, Decimal("2"))))
    costs = compute_job_costs(
        state, None, make_printer(), by_id(make_filament(), make_filament(id=2)), 150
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
    assert tiers(costs) == (1318, 1977, 2636)
    assert all(type(v) is int for v in (costs.production_cost, *tiers(costs)))


def test_official_example_formatted():
    costs = official_costs()
    assert format_ars(costs.production_cost) == "$ 659"
    assert [format_ars(v) for v in tiers(costs)] == ["$ 1.318", "$ 1.977", "$ 2.636"]


def test_e2_two_lines():  # AC-PRC-17
    glow = make_filament(id=2, color="Glow", price=35000)
    state = official_state(filament_lines=((1, Decimal("27.2")), (2, Decimal("10.5"))))
    costs = compute_job_costs(state, None, make_printer(), by_id(make_filament(), glow), 150)
    # N = 32.640.000 + 22.050.000 + 1.260.000 + 5.600.000 = 61.550.000 -> 1025,83... -> 1026
    assert costs.production_cost == 1026
    assert tiers(costs) == (2052, 3078, 4104)
    assert snapshots(costs)[1] == (
        OFFICIAL_LINE,
        ("PLA Glow (Grilon3)", "PLA", "Glow", "Grilon3", 35000),
    )


def test_e3_one_ceiling_over_the_sum():  # AC-PRC-18
    state = JobState(((1, Decimal("0.5")), (2, Decimal("0.5"))), 1, "OK", 1)
    filaments = by_id(make_filament(price=1000), make_filament(id=2, price=1000))
    costs = compute_job_costs(state, None, make_printer(power_watts=1, wear=0), filaments, 0)
    # N = 30.000 + 30.000 + 1*1*0 + 0 = 60.000 -> 1, not 2 (a ceiling per line)
    assert costs.production_cost == 1


def test_whole_sum_is_not_rounded_up():
    state = official_state(filament_lines=((1, Decimal("50")),), print_time_minutes=60)
    costs = compute_job_costs(state, None, make_printer(wear=0), by_id(make_filament()), 0)
    assert costs.production_cost == 1000
    assert tiers(costs) == (2000, 3000, 4000)


def test_all_costs_zero():
    costs = compute_job_costs(
        official_state(), None, make_printer(wear=0), by_id(make_filament(price=0)), 0
    )
    assert costs.production_cost == 0
    assert tiers(costs) == (0, 0, 0)


def test_maximum_bounds():  # AC-PRC-03, AC-PRC-24 (E9, filament part)
    lines = tuple((i, Decimal(GRAMS_USED_MAX)) for i in range(1, FILAMENT_LINES_MAX + 1))
    state = JobState(lines, 20160, "OK", 1)
    printer = make_printer(power_watts=POWER_WATTS_MAX, wear=WEAR_COST_PER_HOUR_MAX)
    filaments = by_id(*(make_filament(id=i, price=PRICE_PER_KG_MAX) for i, _ in lines))
    costs = compute_job_costs(state, None, printer, filaments, 10000)
    assert len(costs.filament_lines) == 16
    assert costs.production_cost == 227_200_000
    # No supplies yet (#96 adds 1.000.000.000 of them, for 1.908.800.000).
    assert costs.price_4x == 908_800_000
    assert costs.price_4x <= 2147483647


def test_failed_has_cost_but_no_tiers_and_back_to_ok_recalculates():
    failed = compute_job_costs(
        official_state(status="FAILED"), None, make_printer(), by_id(make_filament()), 150
    )
    assert failed.production_cost == 659
    assert tiers(failed) == (None, None, None)

    back = compute_job_costs(
        official_state(status="OK"), saved_job(failed), make_printer(), by_id(make_filament()), 150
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
        by_id(make_filament(brand="B", material="M", color="C", price=1000)), 99,
    )
    assert snapshots(costs) == (("X1", 200, 50, 99), (("M C (B)", "M", "C", "B", 1000),))


def test_edit_same_items_keeps_snapshots_despite_catalog_changes():
    existing = saved_job(official_costs())
    printer, filament = changed_catalog()
    costs = compute_job_costs(official_state(), existing, printer, by_id(filament), 200)
    assert snapshots(costs) == OFFICIAL_SNAPSHOTS
    assert costs.production_cost == 659
    assert tiers(costs) == (1318, 1977, 2636)


def test_edit_same_items_grams_or_minutes_recomputes_from_preserved_snapshots():
    existing = saved_job(official_costs())
    printer, filament = changed_catalog()

    more_grams = compute_job_costs(
        official_state(filament_lines=((1, Decimal("50")),)), existing, printer, by_id(filament), 200
    )
    # 1000 + 21 + 93.33... = 1114.33... -> 1115
    assert snapshots(more_grams) == OFFICIAL_SNAPSHOTS
    assert more_grams.production_cost == 1115
    assert tiers(more_grams) == (2230, 3345, 4460)

    more_minutes = compute_job_costs(
        official_state(print_time_minutes=120), existing, printer, by_id(filament), 200
    )
    # 544 + 0.15*2*150 (45) + 2*100 (200) = 789
    assert snapshots(more_minutes) == OFFICIAL_SNAPSHOTS
    assert more_minutes.production_cost == 789


def _e2_saved():
    glow = make_filament(id=2, color="Glow", price=35000)
    state = official_state(filament_lines=((1, Decimal("27.2")), (2, Decimal("10.5"))))
    costs = compute_job_costs(state, None, make_printer(), by_id(make_filament(), glow), 150)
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
    costs = compute_job_costs(swapped, existing, printer, filaments, 200)
    assert snapshots(costs)[0] == OFFICIAL_JOB
    assert snapshots(costs)[1] == tuple(reversed(snapshots(stored)[1]))
    assert costs.production_cost == 1026

    grams = official_state(filament_lines=((1, Decimal("27.2")), (2, Decimal("20"))))
    costs = compute_job_costs(grams, existing, printer, filaments, 200)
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
    costs = compute_job_costs(official_state(filament_lines=lines), existing, printer, filaments, 200)
    assert snapshots(costs)[0] == ("A1 mod", 300, 200, 200)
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
    costs = compute_job_costs(state, existing, printer, filaments, 200)
    assert snapshots(costs)[0] == ("Prusa MK4", 300, 500, 200)
    assert [line.filament_price_kg_snapshot for line in costs.filament_lines] == [30000, 40000]


def test_edit_changed_filament_recaptures_the_group():
    existing = saved_job(official_costs())
    printer = make_printer(name="A1 renamed", power_watts=300, wear=500)
    filament = make_filament(id=2, brand="Otra", material="PETG", color="Rojo", price=30000)
    state = official_state(filament_lines=((2, Decimal("27.2")),))
    costs = compute_job_costs(state, existing, printer, by_id(filament), 200)
    assert snapshots(costs) == (
        ("A1 renamed", 300, 500, 200),
        (("PETG Rojo (Otra)", "PETG", "Rojo", "Otra", 30000),),
    )
    # 816 + 0.3*(56/60)*200 (56) + (56/60)*500 (466.66...) = 1338.66... -> 1339
    assert costs.production_cost == 1339


def test_edit_changed_printer_recaptures_the_group():
    existing = saved_job(official_costs())
    printer = make_printer(id=2, name="Prusa MK4", power_watts=300, wear=500)
    filament = make_filament(brand="Otra", material="PETG", color="Rojo", price=30000)
    costs = compute_job_costs(official_state(printer_id=2), existing, printer, by_id(filament), 200)
    assert snapshots(costs) == (
        ("Prusa MK4", 300, 500, 200),
        (("PETG Rojo (Otra)", "PETG", "Rojo", "Otra", 30000),),
    )
    assert costs.production_cost == 1339


def test_inactive_unchanged_printer_is_recaptured():
    existing = saved_job(official_costs())
    printer = make_printer(name="A1 viejo", power_watts=180, is_active=False)
    filament = make_filament(id=2, price=20000)
    state = official_state(filament_lines=((2, Decimal("27.2")),))
    costs = compute_job_costs(state, existing, printer, by_id(filament), 150)
    assert snapshots(costs) == (("A1 viejo", 180, 100, 150), (OFFICIAL_LINE,))


def test_refresh_recaptures_inactive_lines_too():
    existing, _ = _e2_saved()
    printer, filaments = _changed_e2_catalog()
    filaments[2].is_active = False  # `is_active` plays no part in the cost step
    state = official_state(filament_lines=((1, Decimal("27.2")), (2, Decimal("10.5"))))
    costs = compute_job_costs(state, None, printer, filaments, 200)
    assert [line.filament_price_kg_snapshot for line in costs.filament_lines] == [30000, 40000]
    assert existing.filament_lines[1].filament_price_kg_snapshot == 35000


def test_mismatched_printer_id_raises():
    with pytest.raises(ValueError):
        compute_job_costs(official_state(), None, make_printer(id=2), by_id(make_filament()), 150)


@pytest.mark.parametrize(
    "filaments", [{}, {1: make_filament(id=2)}], ids=["missing", "wrong-id"]
)
def test_missing_filament_row_raises(filaments):
    with pytest.raises(ValueError):
        compute_job_costs(official_state(), None, make_printer(), filaments, 150)


def test_repeated_or_no_filament_line_raises():
    lines = ((1, Decimal("1")), (1, Decimal("2")))
    with pytest.raises(ValueError):
        compute_job_costs(official_state(filament_lines=lines), None, make_printer(), by_id(make_filament()), 150)
    with pytest.raises(ValueError):
        compute_job_costs(official_state(filament_lines=()), None, make_printer(), {}, 150)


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


# --- Exactness regression (QA on PR #38; AC-PRC-29) -------------------------


def exact_cost(lines, minutes, watts, wear, kwh) -> int:
    """Reference `production_cost` with exact rational arithmetic; `lines` are `(grams, price_kg)`."""
    hours = Fraction(minutes, 60)
    total = (
        sum((Fraction(grams) / 1000 * price for grams, price in lines), Fraction(0))
        + Fraction(watts, 1000) * hours * kwh
        + hours * wear
    )
    return math.ceil(total)


def cost_of(grams, minutes, price_kg=0, watts=0, wear=0, kwh=0) -> int:
    state = JobState(((1, Decimal(grams)),), minutes, "OK", 1)
    printer = make_printer(power_watts=watts, wear=wear)
    filament = make_filament(price=price_kg)
    return compute_job_costs(state, None, printer, by_id(filament), kwh).production_cost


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
    filaments = by_id(make_filament(price=price_kg))
    grams_d = Decimal(grams)
    mismatches = [
        minutes
        for minutes in range(1, 20161)
        if compute_job_costs(
            JobState(((1, grams_d),), minutes, "OK", 1), None, printer, filaments, kwh
        ).production_cost
        != exact_cost([(grams_d, price_kg)], minutes, watts, wear, kwh)
    ]
    assert mismatches == []


def test_random_multi_line_jobs_match_exact_arithmetic():  # AC-PRC-29 (filament lines)
    rng = random.Random(20261216)
    mismatches = []
    for _ in range(3000):
        n = rng.randint(1, FILAMENT_LINES_MAX)
        lines = tuple(
            (i, Decimal(rng.randint(1, GRAMS_USED_MAX * 10)) / 10) for i in range(1, n + 1)
        )
        prices = {i: rng.choice((0, 1, 999, rng.randint(0, PRICE_PER_KG_MAX))) for i, _ in lines}
        minutes = rng.randint(1, 20160)
        watts = rng.randint(1, POWER_WATTS_MAX)
        wear = rng.choice((0, rng.randint(0, WEAR_COST_PER_HOUR_MAX)))
        kwh = rng.choice((0, rng.randint(0, 10000)))
        status = rng.choice(("OK", "FAILED"))
        filaments = by_id(*(make_filament(id=i, price=prices[i]) for i, _ in lines))
        costs = compute_job_costs(
            JobState(lines, minutes, status, 1),
            None,
            make_printer(power_watts=watts, wear=wear),
            filaments,
            kwh,
        )
        expected = exact_cost([(g, prices[i]) for i, g in lines], minutes, watts, wear, kwh)
        expected_tiers = (
            (expected * 2, expected * 3, expected * 4) if status == "OK" else (None, None, None)
        )
        if (costs.production_cost, *tiers(costs)) != (expected, *expected_tiers):
            mismatches.append((lines, minutes, watts, wear, kwh))
    assert mismatches == []


def test_format_int_lives_in_pricing_and_is_reexported():
    from printlog.ui import formatting

    assert formatting.format_int is pricing.format_int
    assert pricing.format_int(1000) == "1.000"
    assert pricing.format_int(4) == "4"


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
        JobState(((1, Decimal("0.5")), (2, Decimal("0.5"))), 1, "OK", 1),
        None,
        make_printer(power_watts=1, wear=0),
        filaments,
        0,
    )
    assert costs.production_cost == 1
    assert [
        pricing.filament_line_cost(line.grams_used, line.filament_price_kg_snapshot)
        for line in costs.filament_lines
    ] == [1, 1]
