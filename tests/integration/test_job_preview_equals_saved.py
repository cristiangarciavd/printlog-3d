"""*Preview = saved* (spec §7, §4.2 *Single cost function*).

The job modal's preview (`job_form.preview_costs()`) equals what `job_service`
stores for the same form values, in the three snapshot scenarios, with the
catalog price changed after the first save.
"""

from datetime import UTC, datetime

import pytest

from printlog.config import get_settings
from printlog.models import Filament, Printer
from printlog.schemas.filament import FilamentUpdate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.ui.job_form import (
    FilamentOption,
    LineForm,
    LoadedJob,
    PrinterOption,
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
        Printer(name="Bambu Lab A1", power_watts=150, wear_cost_per_hour=100, is_active=True,
                created_at=clock.now()),
        Printer(name="Prusa MK4", power_watts=230, wear_cost_per_hour=75, is_active=True,
                created_at=clock.now()),
    ]
    filaments = [
        Filament(material="PLA", color="Negro", brand="Grilon3", price_per_kg=20000,
                 is_active=True, created_at=clock.now()),
        Filament(material="PETG", color="Rojo", brand="Printalot", price_per_kg=31234,
                 is_active=True, created_at=clock.now()),
    ]
    db.add_all(printers + filaments)
    db.commit()
    return printers, filaments


def _options(db, printers, filaments):
    db.expire_all()
    return (
        [PrinterOption.from_model(p) for p in printers],
        [FilamentOption.from_model(f) for f in filaments],
    )


@pytest.mark.parametrize("scenario", ["create", "edit_same_items", "edit_changed_item"])
def test_preview_equals_saved(db, items, scenario):
    printers, filaments = items
    kwh = get_settings().default_kwh_cost
    now = datetime(2026, 12, 5, 15, 0, tzinfo=UTC)
    p_opts, f_opts = _options(db, printers, filaments)
    form = new_form(p_opts, f_opts, now, TZ).with_values(
        part_name="Soporte", printer_id=printers[0].id,
        lines=(LineForm(filaments[0].id, "27,19"),), minutes="56", date="05/12/2026",
    )
    preview = preview_costs(form, None, p_opts, f_opts, kwh)
    created = job_service.create_job(db, build_job_input(form, TZ).payload)
    if scenario == "create":
        saved = created
    else:
        # The catalog price changes after the first save.
        filament_service.update_filament(db, filaments[0].id, FilamentUpdate(price_per_kg=45000))
        loaded = LoadedJob.from_model(job_service.get_job(db, created.id))
        p_opts, f_opts = _options(db, printers, filaments)
        opened = form_from_job(loaded, TZ)
        edited = opened.with_values(
            lines=(LineForm(filaments[0].id, "31,04"),), minutes="75", status="FAILED",
            failure_reason="x",
        )
        if scenario == "edit_changed_item":
            edited = edited.with_values(printer_id=printers[1].id)
        preview = preview_costs(edited, loaded, p_opts, f_opts, kwh)
        payload = diff_job_form(loaded, edited, opened, TZ).payload
        saved = job_service.update_job(db, created.id, payload)
    assert preview is not None
    assert saved_values(saved) == (preview.job_values(), preview.line_values())
    if scenario == "edit_same_items":
        assert saved.filament_lines[0].filament_price_kg_snapshot == 20000
    if scenario == "edit_changed_item":
        assert saved.filament_lines[0].filament_price_kg_snapshot == 45000


def saved_values(saved) -> tuple[dict, list[dict]]:
    """The saved job's cost columns and its lines, keyed like `JobCosts.job_values()` / `line_values()`."""
    names = (
        "printer_name_snapshot",
        "printer_power_watts_snapshot",
        "printer_wear_per_hour_snapshot",
        "kwh_cost_snapshot",
        "production_cost",
        "price_2x",
        "price_3x",
        "price_4x",
        "supplies_cost",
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
    job = {name: getattr(saved, name) for name in names}
    lines = [{name: getattr(item, name) for name in line_names} for item in saved.filament_lines]
    return job, lines
