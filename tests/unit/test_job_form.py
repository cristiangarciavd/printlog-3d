"""Pure job modal logic (spec §5 *New / Edit Job Modal*, §4.2; `ui/job_form.py`).

AC-JOB-28, 30, 34 (diff part), 35, 37, 38 (defaults), 40, 43; AC-CAT-08, 09,
18 (selector part); D22 (date only).
"""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.ui import job_form as job_form_module
from printlog.ui import messages
from printlog.ui.job_form import (
    NO_VALUE,
    FilamentOption,
    JobForm,
    LoadedJob,
    PrinterOption,
    build_job_input,
    diff_job_form,
    form_from_job,
    new_form,
    option_labels,
    preview_costs,
    preview_texts,
    selector_options,
)

TZ = "America/Argentina/Mendoza"
BAMBU = PrinterOption(1, "Bambu Lab A1", 150, 100, True)
PRUSA = PrinterOption(2, "Prusa MK4", 200, 50, True)
PLA = FilamentOption(1, "PLA", "Negro", "Grilon3", 20000, True)
PETG = FilamentOption(2, "PETG", "Rojo", "Printalot", 30000, True)
NOW = datetime(2026, 12, 5, 13, 30, tzinfo=UTC)  # 10:30 in Mendoza


def _form(**values) -> JobForm:
    base = JobForm(
        part_name="Soporte",
        printer_id=BAMBU.id,
        filament_id=PLA.id,
        grams="27,19",
        minutes="56",
        date="05/12/2026",
    )
    return base.with_values(**values)


def _loaded(**values) -> LoadedJob:
    defaults = dict(
        id=7,
        part_name="Soporte",
        printer_id=BAMBU.id,
        filament_id=PLA.id,
        grams_used=Decimal("27.2"),
        print_time_minutes=56,
        status="OK",
        failure_reason=None,
        notes=None,
        printed_at=datetime(2026, 12, 5, 13, 0, tzinfo=UTC),
        printer_name_snapshot="Bambu Lab A1",
        filament_label_snapshot="PLA Negro (Grilon3)",
        filament_price_kg_snapshot=20000,
        printer_power_watts_snapshot=150,
        printer_wear_per_hour_snapshot=100,
        kwh_cost_snapshot=150,
    )
    return LoadedJob(**(defaults | values))


def _preview(form: JobForm, loaded=None, printers=(BAMBU, PRUSA), filaments=(PLA, PETG)):
    return preview_texts(preview_costs(form, loaded, printers, filaments, 150))


# --- Selector options ---


def test_inactive_current_printer_is_added_and_marked():
    # AC-JOB-30 / AC-CAT-18: job on inactive "Bambu" #1, active "Bambu" #2.
    old = PrinterOption(1, "Bambu", 150, 100, False)
    new = PrinterOption(2, "Bambu", 150, 100, True)
    options = selector_options([new], old)
    assert option_labels(options) == {2: "Bambu (#2)", 1: "Bambu (#1) (inactivo)"}


def test_active_current_item_is_not_duplicated():
    assert selector_options([BAMBU, PRUSA], BAMBU) == [BAMBU, PRUSA]


def test_duplicate_active_items_get_ids():
    # AC-CAT-08 (printers), AC-CAT-09 (filaments), compared with `sort_key()`
    printers = [PrinterOption(3, "Ender", 1, 1, True), PrinterOption(4, "ender", 1, 1, True)]
    assert option_labels(printers) == {3: "Ender (#3)", 4: "ender (#4)"}
    filaments = [PLA, FilamentOption(5, "PLA", "Negro", "Grilon3", 1, True), PETG]
    assert option_labels(filaments) == {
        1: "PLA Negro (Grilon3) (#1)",
        5: "PLA Negro (Grilon3) (#5)",
        2: "PETG Rojo (Printalot)",
    }


# --- Defaults ---


def test_new_form_preselects_a_single_active_item():
    # AC-JOB-38: one printer, two filaments
    form = new_form([BAMBU], [PLA, PETG], NOW, TZ)
    assert (form.printer_id, form.filament_id, form.status) == (BAMBU.id, None, "OK")
    assert form.date == "05/12/2026"
    assert form.part_name == form.grams == form.minutes == form.notes == ""


def test_form_from_job_shows_stored_values():
    loaded = _loaded(status="FAILED", failure_reason="Se despegó", notes="n", grams_used=Decimal("1500"))
    form = form_from_job(loaded, TZ)
    assert form == JobForm(
        part_name="Soporte",
        printer_id=1,
        filament_id=1,
        grams="1.500,0",
        minutes="56",
        date="05/12/2026",
        status="FAILED",
        failure_reason="Se despegó",
        notes="n",
    )
    assert form_from_job(_loaded(), TZ).grams == "27,2"


# --- Preview ---


def test_preview_official_example():
    assert _preview(_form()) == {
        messages.PREVIEW_COST: "$ 659",
        "2x": "$ 1.318",
        "3x": "$ 1.977",
        "4x": "$ 2.636",
    }


@pytest.mark.parametrize(
    "values",
    [
        {"grams": ""},
        {"grams": "27.32"},
        {"grams": "0"},
        {"grams": "-1"},
        {"grams": "5000,01"},
        {"minutes": ""},
        {"minutes": "0"},
        {"minutes": "20161"},
        {"minutes": "1,5"},
        {"printer_id": None},
        {"filament_id": None},
        {"printer_id": 99},
    ],
)
def test_preview_dashes_while_an_input_is_missing(values):
    # AC-JOB-28 (out-of-range values too)
    assert preview_costs(_form(**values), None, [BAMBU], [PLA], 150) is None
    assert set(_preview(_form(**values)).values()) == {NO_VALUE}


def test_preview_at_the_limits():
    assert preview_costs(_form(grams="5000", minutes="20160"), None, [BAMBU], [PLA], 150) is not None


def test_preview_failed_shows_only_the_cost():
    # AC-JOB-37
    assert _preview(_form(status="FAILED")) == {
        messages.PREVIEW_COST: "$ 659",
        "2x": NO_VALUE,
        "3x": NO_VALUE,
        "4x": NO_VALUE,
    }


def test_preview_edit_keeps_snapshots_until_an_item_changes():
    pricier = FilamentOption(1, "PLA", "Negro", "Grilon3", 40000, True)
    loaded = _loaded()
    # Same printer and filament: the job's snapshots, not the new catalog price.
    assert _preview(_form(), loaded, filaments=[pricier, PETG])[messages.PREVIEW_COST] == "$ 659"
    # A changed selector: current catalog values for both items.
    changed = _preview(_form(filament_id=PETG.id), loaded, filaments=[pricier, PETG])
    fresh = _preview(_form(filament_id=PETG.id), None, filaments=[pricier, PETG])
    assert changed == fresh


def test_preview_refresh_uses_current_values():
    # AC-JOB-46 / D15: the modal passes `existing_job=None` while the box is checked
    pricier = FilamentOption(1, "PLA", "Negro", "Grilon3", 30000, True)
    loaded = _loaded()
    kept = _preview(_form(), loaded, filaments=[pricier, PETG])
    assert [kept[k] for k in (messages.PREVIEW_COST, "2x", "3x", "4x")] == [
        "$ 659", "$ 1.318", "$ 1.977", "$ 2.636"
    ]
    current = _preview(_form(), None, filaments=[pricier, PETG])
    assert [current[k] for k in (messages.PREVIEW_COST, "2x", "3x", "4x")] == [
        "$ 931", "$ 1.862", "$ 2.793", "$ 3.724"
    ]
    # New grams with the current price: 30 g x 30 + 93,33 wear + 21 energy = 1.014,33
    regrams = _preview(_form(grams="30"), None, filaments=[pricier, PETG])
    assert regrams[messages.PREVIEW_COST] == "$ 1.015"


def test_loaded_job_copies_updated_at():
    stamp = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
    assert _loaded(updated_at=stamp).updated_at == stamp
    assert _loaded().updated_at is None


# --- Create input ---


def test_build_job_input_create():
    result = build_job_input(_form(notes="  "), TZ)
    assert result.errors == {}
    assert isinstance(result.payload, PrintJobCreate)
    sent = result.payload.model_dump(exclude_unset=True)
    assert sent == {
        "part_name": "Soporte",
        "printer_id": 1,
        "filament_id": 1,
        "grams_used": Decimal("27.2"),
        "print_time_minutes": 56,
        "status": "OK",
        "printed_at": datetime(2026, 12, 5, 3, 0, tzinfo=UTC),  # D22: 05/12/2026 00:00 Mendoza
    }


def test_empty_selector_is_omitted_and_missing():
    # AC-JOB-43
    result = build_job_input(_form(filament_id=None), TZ)
    assert result.payload is None
    assert result.errors == {"filament_id": messages.REQUIRED_CHOICE}


def test_failure_reason_sent_only_while_failed():
    ok = build_job_input(_form(failure_reason="typed then back to OK"), TZ)
    assert "failure_reason" not in ok.payload.model_fields_set
    failed = build_job_input(_form(status="FAILED", failure_reason=" Se despegó "), TZ)
    assert failed.payload.failure_reason == "Se despegó"


def test_all_errors_at_once_parse_errors_first():
    result = build_job_input(
        _form(part_name=" ", grams="27.32", minutes="0", date="31/02/2026", printer_id=None),
        TZ,
    )
    assert result.payload is None
    assert result.errors == {
        "part_name": messages.REQUIRED,
        "printer_id": messages.REQUIRED_CHOICE,
        "grams_used": messages.DECIMAL_COMMA,
        "print_time_minutes": "Tiene que ser al menos 1.",
        "printed_at": messages.INVALID_DATE,
    }


def test_out_of_range_values_use_the_schema_messages():
    result = build_job_input(_form(grams="5000,01", minutes="20161"), TZ)
    assert result.errors == {
        "grams_used": "El máximo es 5.000,0 g.",
        "print_time_minutes": "El máximo es 20.160 min.",
    }


def test_date_parse_error_blocks_create():
    result = build_job_input(_form(date=""), TZ)
    assert result.payload is None
    assert result.errors == {"printed_at": messages.INVALID_DATE}


# --- Edit diff ---


def _diff(form: JobForm, loaded=None):
    loaded = loaded or _loaded()
    return diff_job_form(loaded, form, form_from_job(loaded, TZ), TZ)


def test_no_change_is_a_no_op():
    # AC-JOB-34 (diff part)
    loaded = _loaded()
    result = _diff(form_from_job(loaded, TZ), loaded)
    assert result.errors == {} and result.payload is None


def test_change_only_grams():
    # AC-JOB-35
    form = form_from_job(_loaded(), TZ).with_values(grams="30")
    result = _diff(form)
    assert isinstance(result.payload, PrintJobUpdate)
    assert result.payload.model_dump(exclude_unset=True) == {"grams_used": Decimal("30.0")}


def test_grams_compare_after_rounding_and_texts_trimmed():
    form = form_from_job(_loaded(), TZ).with_values(grams="27,19", part_name=" Soporte ", notes="  ")
    assert _diff(form).payload is None


def test_back_to_ok_without_saving_a_reason_is_no_change():
    # AC-JOB-40: OK -> FAILED, type a reason, back to OK
    form = form_from_job(_loaded(), TZ).with_values(failure_reason="Se despegó", status="OK")
    assert _diff(form).payload is None


def test_failed_to_ok_sends_status_only():
    loaded = _loaded(status="FAILED", failure_reason="Se despegó")
    form = form_from_job(loaded, TZ).with_values(status="OK")
    assert _diff(form, loaded).payload.model_dump(exclude_unset=True) == {"status": "OK"}


def test_ok_to_failed_sends_status_and_reason():
    form = form_from_job(_loaded(), TZ).with_values(status="FAILED", failure_reason="Se despegó")
    assert _diff(form).payload.model_dump(exclude_unset=True) == {
        "status": "FAILED",
        "failure_reason": "Se despegó",
    }


def test_clearing_notes_sends_empty_text():
    loaded = _loaded(notes="Para Juan")
    form = form_from_job(loaded, TZ).with_values(notes="")
    payload = _diff(form, loaded).payload
    assert payload.model_fields_set == {"notes"}
    assert payload.notes is None  # the schema stores `None` for ""


def test_printed_at_only_when_the_date_text_changes():
    # D22: stored 2026-03-01T02:30Z = 28/02/2026 23:30 in Mendoza; the date input shows 28/02/2026.
    loaded = _loaded(printed_at=datetime(2026, 3, 1, 2, 30, tzinfo=UTC))
    opened = form_from_job(loaded, TZ)
    assert opened.date == "28/02/2026"
    assert _diff(opened, loaded).payload is None
    other = opened.with_values(notes="otra")
    assert "printed_at" not in _diff(other, loaded).payload.model_fields_set
    changed = opened.with_values(date="27/02/2026")
    assert _diff(changed, loaded).payload.model_dump(exclude_unset=True) == {
        "printed_at": datetime(2026, 2, 27, 3, 0, tzinfo=UTC)
    }


def test_edit_errors_block_the_payload():
    form = form_from_job(_loaded(), TZ).with_values(grams="27.32", part_name="")
    result = _diff(form)
    assert result.payload is None
    assert result.errors == {"grams_used": messages.DECIMAL_COMMA, "part_name": messages.REQUIRED}


def test_job_form_does_not_import_nicegui():
    with open(job_form_module.__file__, encoding="utf-8") as source:
        assert "nicegui" not in source.read()
