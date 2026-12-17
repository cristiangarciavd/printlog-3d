"""*Preview = saved* (spec §7, §4.2 *Single cost function*).

The job modal's preview (`job_form.preview_costs()`) equals what `job_service`
stores for the same form values, in the three snapshot scenarios, with the
catalog prices changed after the first save. The job has a catalog supply line
and an **Otro** one (D27) and both labour items (D30); the edit changes a quantity,
adds a supply and changes the labour time.
"""

from datetime import UTC, datetime

import pytest

from printlog.models import Filament, Printer, Supply
from printlog.schemas.filament import FilamentUpdate
from printlog.schemas.supply import SupplyUpdate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import supply as supply_service
from printlog.services.variables import get_variables
from printlog.ui.job_form import (
    OTRO,
    FilamentOption,
    LabourForm,
    LineForm,
    LoadedJob,
    PrinterOption,
    SupplyLineForm,
    SupplyOption,
    build_job_input,
    diff_job_form,
    form_from_job,
    new_form,
    preview_costs,
)

TZ = "America/Argentina/Mendoza"


@pytest.fixture
def items(db):
    printers = [
        Printer(name="Bambu Lab A1", power_watts=150, spare_parts_cost=500000, useful_life_hours=5000, is_active=True,
                created_at=clock.now()),
        Printer(name="Prusa MK4", power_watts=230, spare_parts_cost=375000, useful_life_hours=5000, is_active=True,
                created_at=clock.now()),
    ]
    filaments = [
        Filament(material="PLA", color="Negro", brand="Grilon3", price_per_kg=20000,
                 is_active=True, created_at=clock.now()),
        Filament(material="PETG", color="Rojo", brand="Printalot", price_per_kg=31234,
                 is_active=True, created_at=clock.now()),
    ]
    supplies = [
        Supply(name="Imán 10 mm", unit_cost=150, is_active=True, created_at=clock.now()),
        Supply(name="Tornillo", unit_cost=30, is_active=True, created_at=clock.now()),
    ]
    db.add_all(printers + filaments + supplies)
    db.commit()
    return printers, filaments, supplies


def _options(db, printers, filaments, supplies):
    db.expire_all()
    return (
        [PrinterOption.from_model(p) for p in printers],
        [FilamentOption.from_model(f) for f in filaments],
        [SupplyOption.from_model(s) for s in supplies],
    )


@pytest.mark.parametrize("scenario", ["create", "edit_same_items", "edit_changed_item"])
def test_preview_equals_saved(db, items, scenario):
    printers, filaments, supplies = items
    variables = get_variables(db)
    now = datetime(2026, 12, 5, 15, 0, tzinfo=UTC)
    p_opts, f_opts, s_opts = _options(db, printers, filaments, supplies)
    form = new_form(p_opts, f_opts, now, TZ).with_values(
        part_name="Soporte", printer_id=printers[0].id,
        lines=(LineForm(filaments[0].id, "27,19"),), minutes="56", date="05/12/2026",
        supplies=(
            SupplyLineForm(supplies[0].id, "2"), SupplyLineForm(OTRO, "1", " Caja ", "499,5")
        ),
        design=LabourForm("fixed", amount="2.999,5"),
        postprocess=LabourForm("hourly", rate="5.000", minutes="30"),
    )
    preview = preview_costs(form, None, p_opts, f_opts, variables, s_opts)
    created = job_service.create_job(db, build_job_input(form, TZ).payload)
    if scenario == "create":
        saved = created
    else:
        # The catalog price changes after the first save.
        filament_service.update_filament(db, filaments[0].id, FilamentUpdate(price_per_kg=45000))
        for supply in supplies:
            supply_service.update_supply(db, supply.id, SupplyUpdate(unit_cost=supply.unit_cost * 2))
        loaded = LoadedJob.from_model(job_service.get_job(db, created.id))
        p_opts, f_opts, s_opts = _options(db, printers, filaments, supplies)
        opened = form_from_job(loaded, TZ)
        edited = opened.with_values(
            lines=(LineForm(filaments[0].id, "31,04"),), minutes="75", status="FAILED",
            failure_reason="x",
            supplies=(
                SupplyLineForm(supplies[0].id, "3"),
                opened.supplies[1],
                SupplyLineForm(supplies[1].id, "4"),
            ),
            postprocess=LabourForm("hourly", rate="5.000", minutes="45"),
        )
        if scenario == "edit_changed_item":
            edited = edited.with_values(printer_id=printers[1].id)
        preview = preview_costs(edited, loaded, p_opts, f_opts, variables, s_opts)
        payload = diff_job_form(loaded, edited, opened, TZ).payload
        saved = job_service.update_job(db, created.id, payload)
    assert preview is not None
    assert saved_values(saved) == (
        preview.job_values(), preview.line_values(), preview.supply_values()
    )
    if scenario == "edit_same_items":
        assert saved.filament_lines[0].filament_price_kg_snapshot == 20000
    if scenario == "edit_changed_item":
        assert saved.filament_lines[0].filament_price_kg_snapshot == 45000
    if scenario == "create":
        assert (saved.supplies_cost, saved.labour_cost) == (800, 5500)  # E4, E11's labour
        assert saved.total_cost == 659 + 800 + 5500
    else:
        # The kept Imán line keeps 150 (any printer change); the new Tornillo takes 60
        assert [line.unit_cost_snapshot for line in saved.supply_lines] == [150, 500, 60]
        assert saved.supplies_cost == 3 * 150 + 500 + 4 * 60


def saved_values(saved) -> tuple[dict, list[dict], list[dict]]:
    """The saved job's cost columns and its lines, keyed like `JobCosts.job_values()` /
    `line_values()` / `supply_values()`."""
    names = (
        "printer_name_snapshot",
        "printer_power_watts_snapshot",
        "printer_spare_parts_cost_snapshot",
        "printer_useful_life_hours_snapshot",
        "kwh_cost_snapshot",
        "error_margin_percent_snapshot",
        "production_cost",
        "price_2x",
        "price_3x",
        "price_4x",
        "price_5x",
        "supplies_cost",
        "labour_cost",
        "total_cost",
    )
    line_names = (
        "position",
        "filament_id",
        "grams_used",
        "filament_label_snapshot",
        "filament_material_snapshot",
        "filament_color_snapshot",
        "filament_brand_snapshot",
        "filament_price_kg_snapshot",
    )
    supply_names = ("position", "supply_id", "quantity", "name_snapshot", "unit_cost_snapshot")
    job = {name: getattr(saved, name) for name in names}
    lines = [{name: getattr(item, name) for name in line_names} for item in saved.filament_lines]
    supply_lines = [
        {name: getattr(item, name) for name in supply_names} for item in saved.supply_lines
    ]
    return job, lines, supply_lines
