"""Pure job modal logic (spec §5 *New / Edit Job Modal*, §4.2; `ui/job_form.py`).

AC-JOB-28, 30, 34 (diff part), 35, 37, 38 (defaults), 40, 43, 56 (preview),
58 (preview), 60 (diff), 61 (dirty), 65 to 69, 70 (error mapping), 71;
AC-CAT-08, 09, 18, 33 (selector part); D22 (date only); D26 (filament
lines); D27 (supply lines); D30 (labour: AC-JOB-74 to 78, pure parts).
"""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.ui import job_form as job_form_module
from printlog.ui import messages
from printlog.services.pricing import CostVariables
from printlog.ui.job_form import (
    NO_VALUE,
    OTRO,
    SUPPLIES,
    FilamentOption,
    FILAMENTS,
    JobForm,
    LabourForm,
    LineForm,
    LoadedJob,
    LoadedLine,
    LoadedSupplyLine,
    PrinterOption,
    SupplyLineForm,
    SupplyOption,
    build_job_input,
    diff_job_form,
    error_key,
    form_from_job,
    labour_total_text,
    preview_margin,
    new_form,
    line_key,
    option_labels,
    preview_costs,
    preview_hint,
    preview_texts,
    selector_options,
    supply_key,
    supply_total_text,
)

TZ = "America/Argentina/Mendoza"
VARIABLES = CostVariables(kwh_cost=150, error_margin_percent=0, labour_rate_per_hour=5000)
BAMBU = PrinterOption(1, "Bambu Lab A1", 150, 500000, 5000, True)
PRUSA = PrinterOption(2, "Prusa MK4", 200, 250000, 5000, True)
PLA = FilamentOption(1, "PLA", "Negro", "Grilon3", 20000, True)
PETG = FilamentOption(2, "PETG", "Rojo", "Printalot", 30000, True)
GLOW = FilamentOption(3, "PLA", "Glow", "Grilon3", 35000, True)
NOW = datetime(2026, 12, 5, 13, 30, tzinfo=UTC)  # 10:30 in Mendoza
IMAN = SupplyOption(1, "Imán 10 mm", 150, True)
TORNILLO = SupplyOption(2, "Tornillo", 30, True)


def _form(**values) -> JobForm:
    base = JobForm(
        part_name="Soporte",
        printer_id=BAMBU.id,
        lines=(LineForm(PLA.id, "27,19"),),
        minutes="56",
        date="05/12/2026",
    )
    return base.with_values(**values)


def _one(filament_id=PLA.id, grams="27,19") -> tuple[LineForm, ...]:
    return (LineForm(filament_id, grams),)


def _line(filament=PLA, grams="27.2", price=None) -> LoadedLine:
    return LoadedLine(
        filament_id=filament.id,
        grams_used=Decimal(grams),
        filament_label_snapshot=filament.label,
        filament_material_snapshot=filament.material,
        filament_color_snapshot=filament.color,
        filament_brand_snapshot=filament.brand,
        filament_price_kg_snapshot=filament.price_per_kg if price is None else price,
    )


def _loaded(grams_used=Decimal("27.2"), lines=None, **values) -> LoadedJob:
    defaults = dict(
        id=7,
        part_name="Soporte",
        printer_id=BAMBU.id,
        print_time_minutes=56,
        status="OK",
        failure_reason=None,
        notes=None,
        printed_at=datetime(2026, 12, 5, 13, 0, tzinfo=UTC),
        printer_name_snapshot="Bambu Lab A1",
        printer_power_watts_snapshot=150,
        printer_spare_parts_cost_snapshot=500000,
        printer_useful_life_hours_snapshot=5000,
        kwh_cost_snapshot=150,
        error_margin_percent_snapshot=0,
        filament_lines=lines or (_line(grams=str(grams_used)),),
    )
    return LoadedJob(**(defaults | values))


def _preview(
    form: JobForm, loaded=None, printers=(BAMBU, PRUSA), filaments=(PLA, PETG, GLOW),
    supplies=(IMAN, TORNILLO),
):
    return preview_texts(preview_costs(form, loaded, printers, filaments, VARIABLES, supplies))


# --- Selector options ---


def test_inactive_current_printer_is_added_and_marked():
    # AC-JOB-30 / AC-CAT-18: job on inactive "Bambu" #1, active "Bambu" #2.
    old = PrinterOption(1, "Bambu", 150, 500000, 5000, False)
    new = PrinterOption(2, "Bambu", 150, 500000, 5000, True)
    options = selector_options([new], old)
    assert option_labels(options) == {2: "Bambu (#2)", 1: "Bambu (#1) (inactivo)"}


def test_active_current_item_is_not_duplicated():
    assert selector_options([BAMBU, PRUSA], BAMBU) == [BAMBU, PRUSA]


def test_duplicate_active_items_get_ids():
    # AC-CAT-08 (printers), AC-CAT-09 (filaments), compared with `sort_key()`
    printers = [PrinterOption(3, "Ender", 1, 5000, 5000, True), PrinterOption(4, "ender", 1, 5000, 5000, True)]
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
    assert (form.printer_id, form.lines, form.status) == (BAMBU.id, (LineForm(),), "OK")
    assert form.date == "05/12/2026"
    assert form.part_name == form.minutes == form.notes == ""
    # One active filament: the first (only) line starts on it
    assert new_form([BAMBU, PRUSA], [PLA], NOW, TZ).lines == (LineForm(PLA.id),)
    assert new_form([BAMBU, PRUSA], [PLA], NOW, TZ).printer_id is None


def test_form_from_job_shows_stored_values():
    loaded = _loaded(status="FAILED", failure_reason="Se despegó", notes="n", grams_used=Decimal("1500"))
    form = form_from_job(loaded, TZ)
    assert form == JobForm(
        part_name="Soporte",
        printer_id=1,
        lines=(LineForm(1, "1.500,0"),),
        minutes="56",
        date="05/12/2026",
        status="FAILED",
        failure_reason="Se despegó",
        notes="n",
    )
    assert form_from_job(_loaded(), TZ).lines == (LineForm(1, "27,2"),)


def test_form_from_job_loads_every_line_in_order():
    # AC-JOB-60
    loaded = _loaded(lines=(_line(PETG, "10.5"), _line(), _line(GLOW, "3")))
    assert form_from_job(loaded, TZ).lines == (
        LineForm(PETG.id, "10,5"), LineForm(PLA.id, "27,2"), LineForm(GLOW.id, "3,0")
    )


# --- Preview ---


def test_preview_official_example():
    # AC-JOB-66: no supply line -> `Insumos $ 0`, `Costo total` = production cost
    assert _preview(_form()) == {
        messages.PREVIEW_COST: "$ 659",
        messages.PREVIEW_SUPPLIES: "$ 0",
        messages.PREVIEW_LABOUR: "$ 0",
        messages.PREVIEW_TOTAL: "$ 659",
        "2x": "$ 1.400",
        "3x": "$ 2.000",
        "4x": "$ 2.700",
        "5x": "$ 3.300",
    }


@pytest.mark.parametrize(
    "values",
    [
        {"lines": _one(grams="")},
        {"lines": _one(grams="27.32")},
        {"lines": _one(grams="0")},
        {"lines": _one(grams="-1")},
        {"lines": _one(grams="5000,01")},
        {"minutes": ""},
        {"minutes": "0"},
        {"minutes": "20161"},
        {"minutes": "1,5"},
        {"printer_id": None},
        {"lines": _one(filament_id=None)},
        {"lines": _one(filament_id=99)},
        {"lines": ()},
        {"printer_id": 99},
    ],
)
def test_preview_dashes_while_an_input_is_missing(values):
    # AC-JOB-28 (out-of-range values too)
    assert preview_costs(_form(**values), None, [BAMBU], [PLA], VARIABLES) is None
    assert set(_preview(_form(**values)).values()) == {NO_VALUE}


def test_preview_at_the_limits():
    form = _form(lines=_one(grams="5000"), minutes="20160")
    assert preview_costs(form, None, [BAMBU], [PLA], VARIABLES) is not None


def test_preview_failed_shows_only_the_cost():
    # AC-JOB-37
    assert _preview(_form(status="FAILED")) == {
        messages.PREVIEW_COST: "$ 659",
        messages.PREVIEW_SUPPLIES: "$ 0",
        messages.PREVIEW_LABOUR: "$ 0",
        messages.PREVIEW_TOTAL: "$ 659",
        "2x": NO_VALUE,
        "3x": NO_VALUE,
        "4x": NO_VALUE,
        "5x": NO_VALUE,
    }


def test_preview_edit_keeps_snapshots_until_an_item_changes():
    pricier = FilamentOption(1, "PLA", "Negro", "Grilon3", 40000, True)
    loaded = _loaded()
    # Same printer and filament: the job's snapshots, not the new catalog price.
    assert _preview(_form(), loaded, filaments=[pricier, PETG])[messages.PREVIEW_COST] == "$ 659"
    # A changed selector: current catalog values for both items.
    changed = _preview(_form(lines=_one(PETG.id)), loaded, filaments=[pricier, PETG])
    fresh = _preview(_form(lines=_one(PETG.id)), None, filaments=[pricier, PETG])
    assert changed == fresh


def test_preview_refresh_uses_current_values():
    # AC-JOB-46 / D15: the modal passes `existing_job=None` while the box is checked
    pricier = FilamentOption(1, "PLA", "Negro", "Grilon3", 30000, True)
    loaded = _loaded()
    kept = _preview(_form(), loaded, filaments=[pricier, PETG])
    assert [kept[k] for k in (messages.PREVIEW_COST, "2x", "3x", "4x")] == [
        "$ 659", "$ 1.400", "$ 2.000", "$ 2.700"
    ]
    current = _preview(_form(), None, filaments=[pricier, PETG])
    assert [current[k] for k in (messages.PREVIEW_COST, "2x", "3x", "4x")] == [
        "$ 931", "$ 1.900", "$ 2.800", "$ 3.800"
    ]
    # New grams with the current price: 30 g x 30 + 93,33 wear + 21 energy = 1.014,33
    regrams = _preview(_form(lines=_one(grams="30")), None, filaments=[pricier, PETG])
    assert regrams[messages.PREVIEW_COST] == "$ 1.015"


# --- Create input ---


def test_build_job_input_create():
    result = build_job_input(_form(notes="  "), TZ)
    assert result.errors == {}
    assert isinstance(result.payload, PrintJobCreate)
    sent = result.payload.model_dump(exclude_unset=True)
    assert sent == {
        "part_name": "Soporte",
        "printer_id": 1,
        "filaments": [{"filament_id": 1, "grams_used": Decimal("27.2")}],
        "supplies": [],  # AC-JOB-66: no supply line
        "print_time_minutes": 56,
        "status": "OK",
        "printed_at": datetime(2026, 12, 5, 3, 0, tzinfo=UTC),  # D22: 05/12/2026 00:00 Mendoza
    }


def test_empty_selector_is_omitted_and_missing():
    # AC-JOB-43
    result = build_job_input(_form(lines=_one(filament_id=None)), TZ)
    assert result.payload is None
    assert result.errors == {line_key(0, "filament_id"): messages.REQUIRED_CHOICE}


def test_failure_reason_sent_only_while_failed():
    ok = build_job_input(_form(failure_reason="typed then back to OK"), TZ)
    assert "failure_reason" not in ok.payload.model_fields_set
    failed = build_job_input(_form(status="FAILED", failure_reason=" Se despegó "), TZ)
    assert failed.payload.failure_reason == "Se despegó"


def test_all_errors_at_once_parse_errors_first():
    result = build_job_input(
        _form(
            part_name=" ", lines=_one(grams="27.32"), minutes="0", date="31/02/2026",
            printer_id=None,
        ),
        TZ,
    )
    assert result.payload is None
    assert result.errors == {
        "part_name": messages.REQUIRED,
        "printer_id": messages.REQUIRED_CHOICE,
        "filaments.0.grams_used": messages.DECIMAL_COMMA,
        "print_time_minutes": "Tiene que ser al menos 1.",
        "printed_at": messages.INVALID_DATE,
    }


def test_out_of_range_values_use_the_schema_messages():
    result = build_job_input(_form(lines=_one(grams="5000,01"), minutes="20161"), TZ)
    assert result.errors == {
        "filaments.0.grams_used": "El máximo es 5.000,0 g.",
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
    form = form_from_job(_loaded(), TZ).with_values(lines=_one(PLA.id, "30"))
    result = _diff(form)
    assert isinstance(result.payload, PrintJobUpdate)
    assert result.payload.model_dump(exclude_unset=True) == {
        "filaments": [{"filament_id": PLA.id, "grams_used": Decimal("30.0")}]
    }


def test_change_only_the_filament():
    form = form_from_job(_loaded(), TZ).with_values(lines=_one(PETG.id, "27,2"))
    assert _diff(form).payload.model_dump(exclude_unset=True) == {
        "filaments": [{"filament_id": PETG.id, "grams_used": Decimal("27.2")}]
    }


def _two_lines() -> LoadedJob:
    return _loaded(lines=(_line(), _line(PETG, "10.5")))


def _sent_lines(result) -> list[tuple[int, Decimal]]:
    return [(line.filament_id, line.grams_used) for line in result.payload.filaments]


def test_multi_line_job_sends_every_line_when_one_changes():
    # AC-JOB-35 / AC-JOB-60: only `filaments`, every line, line 2's new grams
    loaded = _two_lines()
    form = form_from_job(loaded, TZ)
    assert _diff(form, loaded).payload is None
    second = form.with_values(lines=(form.lines[0], LineForm(PETG.id, "12")))
    result = _diff(second, loaded)
    assert result.payload.model_fields_set == {"filaments"}
    assert _sent_lines(result) == [(PLA.id, Decimal("27.2")), (PETG.id, Decimal("12.0"))]
    assert "filaments" not in _diff(form.with_values(notes="n"), loaded).payload.model_fields_set


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        # Same values in other texts (rounding, thousands): no change
        ((LineForm(PLA.id, "27,19"), LineForm(PETG.id, "10,50")), None),
        # Swapped order
        (
            (LineForm(PETG.id, "10,5"), LineForm(PLA.id, "27,2")),
            [(PETG.id, Decimal("10.5")), (PLA.id, Decimal("27.2"))],
        ),
        # A line removed
        ((LineForm(PLA.id, "27,2"),), [(PLA.id, Decimal("27.2"))]),
        # A line added
        (
            (LineForm(PLA.id, "27,2"), LineForm(PETG.id, "10,5"), LineForm(GLOW.id, "3")),
            [(PLA.id, Decimal("27.2")), (PETG.id, Decimal("10.5")), (GLOW.id, Decimal("3.0"))],
        ),
    ],
)
def test_filaments_sent_only_when_the_parsed_list_differs(lines, expected):
    # AC-JOB-35: ids, order and rounded grams
    loaded = _two_lines()
    result = _diff(form_from_job(loaded, TZ).with_values(lines=lines), loaded)
    assert result.errors == {}
    if expected is None:
        assert result.payload is None
    else:
        assert result.payload.model_fields_set == {"filaments"}
        assert _sent_lines(result) == expected


def test_edit_line_errors_use_the_line_index():
    # AC-JOB-58: the message under line 2 only
    loaded = _two_lines()
    form = form_from_job(loaded, TZ)
    empty = _diff(form.with_values(lines=(form.lines[0], LineForm(PETG.id, ""))), loaded)
    assert empty.payload is None
    assert empty.errors == {line_key(1, "grams_used"): messages.INVALID_NUMBER}
    added = _diff(form.with_values(lines=(*form.lines, LineForm())), loaded)
    assert added.errors == {
        line_key(2, "grams_used"): messages.INVALID_NUMBER,
        line_key(2, "filament_id"): messages.REQUIRED_CHOICE,
    }


def test_create_with_two_lines():
    # AC-JOB-56 (E2 input)
    form = _form(lines=(LineForm(PLA.id, "27,19"), LineForm(GLOW.id, "10,5")))
    result = build_job_input(form, TZ)
    assert [(line.filament_id, line.grams_used) for line in result.payload.filaments] == [
        (PLA.id, Decimal("27.2")), (GLOW.id, Decimal("10.5"))
    ]


def test_create_line_errors_under_their_line():
    # AC-JOB-58: an empty grams on line 2 only
    form = _form(lines=(LineForm(PLA.id, "27,19"), LineForm(GLOW.id, "")))
    result = build_job_input(form, TZ)
    assert result.payload is None
    assert result.errors == {line_key(1, "grams_used"): messages.INVALID_NUMBER}


@pytest.mark.parametrize(
    ("count", "message"),
    [(0, "Agregá al menos un filamento."), (17, "Máximo 16 filamentos.")],
)
def test_list_errors_go_under_the_section(count, message):
    # AC-JOB-70 (modal part): the 17th line cannot be added in the UI; the mapping
    lines = tuple(LineForm(i + 1, "1") for i in range(count))
    result = build_job_input(_form(lines=lines), TZ)
    assert result.payload is None
    assert result.errors == {FILAMENTS: message}


def test_sixteen_lines_are_valid():
    lines = tuple(LineForm(i + 1, "1") for i in range(16))
    assert len(build_job_input(_form(lines=lines), TZ).payload.filaments) == 16


def test_preview_of_e2():
    # AC-JOB-56: E2 = E1 + 10,5 g PLA Glow at $ 35.000/kg
    form = _form(lines=(LineForm(PLA.id, "27,19"), LineForm(GLOW.id, "10,5")))
    assert _preview(form) == {
        messages.PREVIEW_COST: "$ 1.026",
        messages.PREVIEW_SUPPLIES: "$ 0",
        messages.PREVIEW_LABOUR: "$ 0",
        messages.PREVIEW_TOTAL: "$ 1.026",
        "2x": "$ 2.100",
        "3x": "$ 3.100",
        "4x": "$ 4.200",
        "5x": "$ 5.200",
    }


@pytest.mark.parametrize(
    "second",
    [
        LineForm(GLOW.id, ""),
        LineForm(GLOW.id, "1.5"),
        LineForm(GLOW.id, "0"),
        LineForm(None, "10,5"),
        LineForm(PLA.id, "10,5"),  # the same filament twice
    ],
)
def test_preview_dashes_while_any_line_is_incomplete(second):
    # AC-JOB-58
    form = _form(lines=(LineForm(PLA.id, "27,19"), second))
    assert set(_preview(form).values()) == {NO_VALUE}


def test_preview_of_a_multi_line_job():
    loaded = _two_lines()
    # Kept snapshots; 32.640.000 + 10,5 x 30000 x 60 + 1.260.000 + 5.600.000 = 58.400.000
    kept = _preview(form_from_job(loaded, TZ), loaded)
    assert kept[messages.PREVIEW_COST] == "$ 974"
    # A changed printer recaptures every line from the catalog rows.
    changed = form_from_job(loaded, TZ).with_values(printer_id=PRUSA.id)
    assert _preview(changed, loaded, filaments=(PLA,))[messages.PREVIEW_COST] == NO_VALUE
    assert _preview(changed, loaded)[messages.PREVIEW_COST] != NO_VALUE


def test_dirty_compares_the_line_texts():
    # AC-JOB-61 (D17): adding a line is a change; adding an empty one and removing it is not
    opened = form_from_job(_two_lines(), TZ)
    added = opened.with_values(lines=(*opened.lines, LineForm()))
    assert added != opened
    assert added.with_values(lines=added.lines[:2]) == opened
    assert opened.with_values(lines=opened.lines[:1]) != opened  # a stored line removed
    assert opened.with_values(lines=(opened.lines[0], LineForm(PETG.id, "10,50"))) != opened


@pytest.mark.parametrize(
    ("loc", "key"),
    [
        (("filaments", 0, "grams_used"), "filaments.0.grams_used"),
        (("filaments", 3, "filament_id"), "filaments.3.filament_id"),
        (("filaments",), FILAMENTS),
        (("filaments", 2), FILAMENTS),
        (("part_name",), "part_name"),
        ((), None),
    ],
)
def test_error_key(loc, key):
    assert error_key(loc) == key


def test_grams_compare_after_rounding_and_texts_trimmed():
    form = form_from_job(_loaded(), TZ).with_values(
        lines=_one(PLA.id, "27,19"), part_name=" Soporte ", notes="  "
    )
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
    form = form_from_job(_loaded(), TZ).with_values(lines=_one(PLA.id, "27.32"), part_name="")
    result = _diff(form)
    assert result.payload is None
    assert result.errors == {
        "filaments.0.grams_used": messages.DECIMAL_COMMA,
        "part_name": messages.REQUIRED,
    }


def test_job_form_does_not_import_nicegui():
    with open(job_form_module.__file__, encoding="utf-8") as source:
        assert "nicegui" not in source.read()


# --- Supply lines (D27) ---

E4_SUPPLIES = (SupplyLineForm(IMAN.id, "2"), SupplyLineForm(OTRO, "1", "Caja", "500"))
E4_STORED = (
    LoadedSupplyLine(IMAN.id, 2, "Imán 10 mm", 150),
    LoadedSupplyLine(None, 1, "Caja", 500),
)


def _e4_loaded(**values) -> LoadedJob:
    return _loaded(supply_lines=E4_STORED, **values)


def _rows(texts: dict[str, str]) -> list[str]:
    labels = (messages.PREVIEW_COST, messages.PREVIEW_SUPPLIES, messages.PREVIEW_TOTAL, "2x", "3x", "4x")
    return [texts[label] for label in labels]


def test_preview_of_e4():
    # AC-JOB-65: E1 + Imán 10 mm x 2 + Otro Caja x 1 at 500
    assert _rows(_preview(_form(supplies=E4_SUPPLIES))) == [
        "$ 659", "$ 800", "$ 1.459", "$ 2.200", "$ 2.800", "$ 3.500"
    ]


def test_preview_of_e4_failed():
    # E6: the three cost rows, `—` in the tiers
    texts = _preview(_form(supplies=E4_SUPPLIES, status="FAILED"))
    assert _rows(texts) == ["$ 659", "$ 800", "$ 1.459", NO_VALUE, NO_VALUE, NO_VALUE]


@pytest.mark.parametrize(
    "line",
    [
        SupplyLineForm(IMAN.id, ""),
        SupplyLineForm(IMAN.id, "0"),
        SupplyLineForm(IMAN.id, "101"),
        SupplyLineForm(IMAN.id, "1,5"),
        SupplyLineForm(None, "1"),
        SupplyLineForm(99, "1"),  # not a known supply
        SupplyLineForm(OTRO, "1", "", "500"),
        SupplyLineForm(OTRO, "1", "   ", "500"),
        SupplyLineForm(OTRO, "1", "Caja", ""),
        SupplyLineForm(OTRO, "1", "Caja", "abc"),
        SupplyLineForm(OTRO, "1", "Caja", "1000001"),
        SupplyLineForm(OTRO, "1", "x" * 101, "500"),
        SupplyLineForm(TORNILLO.id, "2"),  # Tornillo on two lines
    ],
)
def test_preview_dashes_while_a_supply_input_is_missing(line):
    # AC-JOB-71 (first part): `—` everywhere and the supplies hint
    form = _form(supplies=(SupplyLineForm(TORNILLO.id, "1"), line))
    assert set(_preview(form).values()) == {NO_VALUE}
    assert preview_hint(form, [BAMBU], [PLA]) == messages.PREVIEW_SUPPLIES_HINT


def test_production_hint_wins_over_the_supplies_hint():
    # AC-JOB-71 (second part)
    form = _form(supplies=(SupplyLineForm(IMAN.id, ""),), lines=_one(grams=""))
    assert preview_hint(form, [BAMBU], [PLA]) == messages.PREVIEW_HINT
    assert preview_hint(_form(lines=_one(grams="")), [BAMBU], [PLA]) == messages.PREVIEW_HINT
    assert messages.PREVIEW_SUPPLIES_HINT == "Completá los datos de los insumos para ver el costo."


def test_two_otro_lines_with_the_same_name_are_fine():
    # AC-JOB-68
    lines = (SupplyLineForm(OTRO, "1", "Caja", "500"), SupplyLineForm(OTRO, "2", "Caja", "100"))
    assert _preview(_form(supplies=lines))[messages.PREVIEW_SUPPLIES] == "$ 700"
    result = build_job_input(_form(supplies=lines), TZ)
    assert result.errors == {}
    assert [line.name for line in result.payload.supplies] == ["Caja", "Caja"]


def test_otro_unit_cost_rounds_up_like_the_schema():
    lines = (SupplyLineForm(OTRO, "3", " Caja ", "100,01"),)
    assert _preview(_form(supplies=lines))[messages.PREVIEW_SUPPLIES] == "$ 303"
    (sent,) = build_job_input(_form(supplies=lines), TZ).payload.supplies
    assert (sent.name, sent.quantity, sent.unit_cost) == ("Caja", 3, 101)


def test_preview_edit_keeps_the_supply_snapshot():
    # AC-JOB-69: the catalog price changed to 200; the stored line keeps 150
    pricier = SupplyOption(IMAN.id, "Imán 10 mm", 200, False)
    loaded = _e4_loaded()
    form = form_from_job(loaded, TZ)
    assert _preview(form, loaded, supplies=(pricier,))[messages.PREVIEW_SUPPLIES] == "$ 800"
    # Without the catalog row too (the stored line is enough)
    assert _preview(form, loaded, supplies=())[messages.PREVIEW_SUPPLIES] == "$ 800"
    # A supply added later takes the current catalog cost: 800 + 2 x 30
    added = form.with_values(supplies=(*form.supplies, SupplyLineForm(TORNILLO.id, "2")))
    assert _preview(added, loaded)[messages.PREVIEW_SUPPLIES] == "$ 860"


def test_supply_line_total_helper():
    assert supply_total_text(SupplyLineForm(IMAN.id, "2"), None, [IMAN]) == "= $ 300"
    assert supply_total_text(SupplyLineForm(OTRO, "1", "Caja", "500"), None, []) == "= $ 500"
    assert supply_total_text(SupplyLineForm(OTRO, "2", "", "1.500"), None, []) == "= $ 3.000"
    for line in (
        SupplyLineForm(IMAN.id, ""),
        SupplyLineForm(IMAN.id, "0"),
        SupplyLineForm(IMAN.id, "101"),
        SupplyLineForm(None, "2"),
        SupplyLineForm(OTRO, "2", "Caja", ""),
        SupplyLineForm(99, "2"),
    ):
        assert supply_total_text(line, None, [IMAN]) == ""
    # On edit, the stored snapshot while the job has the supply; else the catalog cost
    pricier = SupplyOption(IMAN.id, "Imán 10 mm", 200, True)
    loaded = _e4_loaded()
    assert supply_total_text(SupplyLineForm(IMAN.id, "3"), loaded, [pricier]) == "= $ 450"
    assert supply_total_text(SupplyLineForm(IMAN.id, "3"), None, [pricier]) == "= $ 600"
    assert supply_total_text(SupplyLineForm(TORNILLO.id, "3"), loaded, [TORNILLO]) == "= $ 90"


def test_form_from_job_loads_the_supply_lines():
    loaded = _loaded(supply_lines=(*E4_STORED, LoadedSupplyLine(None, 12, "Bolsa", 1500)))
    assert form_from_job(loaded, TZ).supplies == (
        *E4_SUPPLIES,
        SupplyLineForm(OTRO, "12", "Bolsa", "1.500"),
    )
    assert new_form([BAMBU], [PLA], NOW, TZ).supplies == ()  # no supply line on create


def test_build_job_input_with_supplies():
    # AC-JOB-65 (input)
    result = build_job_input(_form(supplies=E4_SUPPLIES), TZ)
    assert result.errors == {}
    assert result.payload.model_dump(exclude_unset=True)["supplies"] == [
        {"supply_id": IMAN.id, "quantity": 2},
        {"supply_id": None, "quantity": 1, "name": "Caja", "unit_cost": 500},
    ]


def test_a_catalog_line_never_sends_otro_text():
    # AC-JOB-67: text kept from `Otro` is not sent, so no `otro_field_not_allowed`
    line = SupplyLineForm(IMAN.id, "2", "Caja", "500")
    result = build_job_input(_form(supplies=(line,)), TZ)
    assert result.errors == {}
    assert result.payload.model_dump(exclude_unset=True)["supplies"] == [
        {"supply_id": IMAN.id, "quantity": 2}
    ]


@pytest.mark.parametrize(
    ("line", "errors"),
    [
        # AC-JOB-67: Otro with an empty unit cost
        (SupplyLineForm(OTRO, "1", "Caja", ""), {"unit_cost": messages.REQUIRED}),
        (SupplyLineForm(OTRO, "1", " ", "500"), {"name": messages.REQUIRED}),
        (SupplyLineForm(OTRO, "1", "x" * 101, "500"), {"name": "Máximo 100 caracteres."}),
        (SupplyLineForm(OTRO, "1", "Caja", "27.32"), {"unit_cost": messages.DECIMAL_COMMA}),
        (SupplyLineForm(OTRO, "1", "Caja", "1000001"), {"unit_cost": "El máximo es $ 1.000.000."}),
        (SupplyLineForm(OTRO, "1", "Caja", "-1"), {"unit_cost": messages.NOT_NEGATIVE}),
        (SupplyLineForm(OTRO, "", "", ""), {
            "quantity": messages.REQUIRED, "name": messages.REQUIRED, "unit_cost": messages.REQUIRED,
        }),
        # AC-JOB-68: quantity messages (the supply line's `{le}`, not the quote's 1.000)
        (SupplyLineForm(IMAN.id, "1,5"), {"quantity": messages.INVALID_NUMBER}),
        (SupplyLineForm(IMAN.id, "0"), {"quantity": "Tiene que ser al menos 1."}),
        (SupplyLineForm(IMAN.id, "101"), {"quantity": "El máximo es 100."}),
        (SupplyLineForm(IMAN.id, ""), {"quantity": messages.REQUIRED}),
        (SupplyLineForm(None, "2"), {"supply_id": messages.REQUIRED_CHOICE}),
    ],
)
def test_supply_line_errors_under_their_line(line, errors):
    first = SupplyLineForm(TORNILLO.id, "1")
    result = build_job_input(_form(supplies=(first, line)), TZ)
    assert result.payload is None
    assert result.errors == {supply_key(1, field): message for field, message in errors.items()}


def test_quantity_comma_is_the_parse_int_message():
    # AC-JOB-68: `1,5` shows what `parse_int()` says about it
    from printlog.ui.parsing import NumberParseError, parse_int

    with pytest.raises(NumberParseError) as exc:
        parse_int("1,5")
    result = build_job_input(_form(supplies=(SupplyLineForm(IMAN.id, "1,5"),)), TZ)
    assert result.errors == {supply_key(0, "quantity"): exc.value.message}


def test_supply_list_limits():
    # AC-JOB-66 / AC-JOB-70 (modal part): 10 lines save; 11 -> `too_long` under the title
    ten = tuple(SupplyLineForm(OTRO, "1", "Caja", "1") for _ in range(10))
    assert len(build_job_input(_form(supplies=ten), TZ).payload.supplies) == 10
    eleven = (*ten, SupplyLineForm(OTRO, "1", "Caja", "1"))
    result = build_job_input(_form(supplies=eleven), TZ)
    assert result.errors == {SUPPLIES: "Máximo 10 insumos."}


def test_unchanged_supplies_are_not_sent():
    loaded = _e4_loaded()
    opened = form_from_job(loaded, TZ)
    assert _diff(opened, loaded).payload is None
    # Same values in other texts: a trimmed name, a rounded cost, no change
    same = opened.with_values(
        supplies=(opened.supplies[0], SupplyLineForm(OTRO, "1", " Caja ", "499,5"))
    )
    assert _diff(same, loaded).payload is None
    assert "supplies" not in _diff(opened.with_values(notes="n"), loaded).payload.model_fields_set


@pytest.mark.parametrize(
    ("supplies", "expected"),
    [
        # A quantity change sends every line
        (
            (SupplyLineForm(IMAN.id, "3"), SupplyLineForm(OTRO, "1", "Caja", "500")),
            [(IMAN.id, 3, None, None), (None, 1, "Caja", 500)],
        ),
        # Otro name / unit cost
        (
            (SupplyLineForm(IMAN.id, "2"), SupplyLineForm(OTRO, "1", "Caja grande", "500")),
            [(IMAN.id, 2, None, None), (None, 1, "Caja grande", 500)],
        ),
        (
            (SupplyLineForm(IMAN.id, "2"), SupplyLineForm(OTRO, "1", "Caja", "600")),
            [(IMAN.id, 2, None, None), (None, 1, "Caja", 600)],
        ),
        # Swapped order, a line removed, every line removed, a line added
        (
            (SupplyLineForm(OTRO, "1", "Caja", "500"), SupplyLineForm(IMAN.id, "2")),
            [(None, 1, "Caja", 500), (IMAN.id, 2, None, None)],
        ),
        ((SupplyLineForm(IMAN.id, "2"),), [(IMAN.id, 2, None, None)]),
        ((), []),
        (
            (*E4_SUPPLIES, SupplyLineForm(TORNILLO.id, "4")),
            [(IMAN.id, 2, None, None), (None, 1, "Caja", 500), (TORNILLO.id, 4, None, None)],
        ),
        # Otro switched to a catalog supply
        (
            (SupplyLineForm(IMAN.id, "2"), SupplyLineForm(TORNILLO.id, "1")),
            [(IMAN.id, 2, None, None), (TORNILLO.id, 1, None, None)],
        ),
    ],
)
def test_supplies_sent_only_when_the_parsed_list_differs(supplies, expected):
    # AC-JOB-69 (diff part)
    loaded = _e4_loaded()
    result = _diff(form_from_job(loaded, TZ).with_values(supplies=supplies), loaded)
    assert result.errors == {}
    assert result.payload.model_fields_set == {"supplies"}
    assert [
        (line.supply_id, line.quantity, line.name, line.unit_cost) for line in result.payload.supplies
    ] == expected


def test_edit_supply_errors_use_the_line_index():
    loaded = _e4_loaded()
    opened = form_from_job(loaded, TZ)
    added = _diff(opened.with_values(supplies=(*opened.supplies, SupplyLineForm())), loaded)
    assert added.payload is None
    assert added.errors == {
        supply_key(2, "supply_id"): messages.REQUIRED_CHOICE,
        supply_key(2, "quantity"): messages.REQUIRED,
    }
    otro = _diff(opened.with_values(supplies=(opened.supplies[0], SupplyLineForm(OTRO, "1", "Caja", ""))), loaded)
    assert otro.errors == {supply_key(1, "unit_cost"): messages.REQUIRED}


def test_dirty_compares_the_supply_line_texts():
    # AC-JOB-69 (D17): adding a line is a change; adding an empty one and removing it is not
    opened = form_from_job(_e4_loaded(), TZ)
    added = opened.with_values(supplies=(*opened.supplies, SupplyLineForm()))
    assert added != opened
    assert added.with_values(supplies=added.supplies[:2]) == opened
    assert opened.with_values(supplies=opened.supplies[:1]) != opened
    assert opened.with_values(supplies=(opened.supplies[0], SupplyLineForm(OTRO, "1", "Caja", "500,0"))) != opened


@pytest.mark.parametrize(
    ("loc", "key"),
    [
        (("supplies", 0, "quantity"), "supplies.0.quantity"),
        (("supplies", 2, "unit_cost"), "supplies.2.unit_cost"),
        (("supplies", 1, "supply_id"), "supplies.1.supply_id"),
        (("supplies",), SUPPLIES),
    ],
)
def test_supply_error_key(loc, key):
    assert error_key(loc) == key


def test_supply_selector_labels():
    # AC-CAT-33 (select half): `Caja`, `Iman (#1)`, `imán (#2)` in catalog order
    supplies = [
        SupplyOption(3, "Caja", 500, True),
        SupplyOption(1, "Iman", 150, True),
        SupplyOption(2, "imán", 150, True),
    ]
    assert list(option_labels(supplies).values()) == ["Caja", "Iman (#1)", "imán (#2)"]
    # The edited line's inactive supply stays, marked
    old = SupplyOption(4, "Caja", 100, False)
    assert option_labels(selector_options(supplies[:1], old)) == {
        3: "Caja (#3)", 4: "Caja (#4) (inactivo)"
    }


@pytest.mark.parametrize(
    ("loc", "text"),
    [
        (("supplies", 0, "quantity"), "El máximo es 100."),
        (("quantity",), "El máximo es 1.000."),
        (("supplies", 0, "unit_cost"), "El máximo es $ 1.000.000."),
    ],
)
def test_le_map_is_looked_up_by_the_loc_tail(loc, text):
    error = {"type": "less_than_equal", "loc": loc, "ctx": {"le": 1}}
    assert messages.validation_message(error) == text


def test_supply_list_and_otro_messages():
    assert messages.validation_message({"type": "too_long", "loc": ("supplies",)}) == "Máximo 10 insumos."
    assert messages.validation_message(
        {"type": "otro_field_not_allowed", "loc": ("supplies", 0, "name")}
    ) == "Este dato solo se usa con Otro."
    assert messages.validation_message(
        {"type": "missing", "loc": ("supplies", 0, "supply_id")}
    ) == messages.REQUIRED_CHOICE


# --- Labour (D30, #122) ---

FIXED_3000 = LabourForm("fixed", amount="3.000")
HOURLY_30 = LabourForm("hourly", rate="5.000", minutes="30")
E10 = CostVariables(kwh_cost=150, error_margin_percent=15, labour_rate_per_hour=5000)


def _e11_preview(form: JobForm, loaded=None) -> dict[str, str]:
    costs = preview_costs(form, loaded, (BAMBU, PRUSA), (PLA, PETG), E10, ())
    return preview_texts(costs)


def test_preview_of_e11():
    # AC-JOB-75: E10 + Diseño fixed 3.000 + Posprocesado 5.000/h x 30 min
    assert _e11_preview(_form(design=FIXED_3000, postprocess=HOURLY_30)) == {
        messages.PREVIEW_COST: "$ 758",
        messages.PREVIEW_SUPPLIES: "$ 0",
        messages.PREVIEW_LABOUR: "$ 5.500",
        messages.PREVIEW_TOTAL: "$ 6.258",
        "2x": "$ 7.100",
        "3x": "$ 7.800",
        "4x": "$ 8.600",
        "5x": "$ 9.300",
    }


def test_labour_one_ceiling_over_both_items():
    # E14: 1.000/h x 1 min + 1.000/h x 2 min -> 50, not 51
    form = _form(
        design=LabourForm("hourly", rate="1000", minutes="1"),
        postprocess=LabourForm("hourly", rate="1000", minutes="2"),
    )
    assert _preview(form)[messages.PREVIEW_LABOUR] == "$ 50"
    assert labour_total_text(form.design) == "= $ 17"  # display only, its own ceiling


@pytest.mark.parametrize(
    "item",
    [
        LabourForm("fixed"),
        LabourForm("fixed", amount="abc"),
        LabourForm("fixed", amount="10.000.001"),
        LabourForm("hourly", rate="5.000"),
        LabourForm("hourly", minutes="30"),
        LabourForm("hourly", rate="5.000", minutes="0"),
        LabourForm("hourly", rate="5.000", minutes="20161"),
        LabourForm("hourly", rate="5.000", minutes="1,5"),
        LabourForm("hourly", rate="1.000.001", minutes="30"),
    ],
)
def test_preview_dashes_while_a_labour_input_is_missing(item):
    # AC-JOB-74: `—` everywhere and the labour hint
    form = _form(postprocess=item)
    assert set(_preview(form).values()) == {NO_VALUE}
    assert preview_hint(form, [BAMBU], [PLA]) == messages.PREVIEW_LABOUR_HINT
    assert messages.PREVIEW_LABOUR_HINT == "Completá los datos de mano de obra para ver el costo."


def test_supplies_hint_wins_over_the_labour_hint():
    form = _form(supplies=(SupplyLineForm(IMAN.id, ""),), design=LabourForm("fixed"))
    assert preview_hint(form, [BAMBU], [PLA], None, [IMAN]) == messages.PREVIEW_SUPPLIES_HINT
    form = _form(supplies=(SupplyLineForm(IMAN.id, "1"),), design=LabourForm("fixed"))
    assert preview_hint(form, [BAMBU], [PLA], None, [IMAN]) == messages.PREVIEW_LABOUR_HINT
    # A stored catalog supply needs no catalog row
    loaded = _loaded(supply_lines=(LoadedSupplyLine(IMAN.id, 1, "Imán 10 mm", 150),))
    assert preview_hint(form, [BAMBU], [PLA], loaded) == messages.PREVIEW_LABOUR_HINT


def test_labour_total_helper():
    # AC-JOB-74: `= $ 2.500`; nothing while incomplete or not hourly
    assert labour_total_text(HOURLY_30) == "= $ 2.500"
    assert labour_total_text(LabourForm("hourly", rate="5.000")) == ""
    assert labour_total_text(FIXED_3000) == ""
    assert labour_total_text(LabourForm()) == ""


def test_margin_follows_the_production_group():
    # AC-JOB-77: snapshot while the group is kept, the variable when it is recaptured
    loaded = _loaded(error_margin_percent_snapshot=0)
    assert preview_margin(_form(), None, E10) == 15
    assert preview_margin(_form(), loaded, E10) == 0
    assert preview_margin(_form(lines=_one(grams="")), loaded, E10) == 0
    assert preview_margin(_form(printer_id=PRUSA.id), loaded, E10) == 15
    assert preview_margin(_form(lines=_one(PETG.id)), loaded, E10) == 15
    assert _e11_preview(_form(), loaded)[messages.PREVIEW_COST] == "$ 659"
    same_values = PrinterOption(3, "Bambu 2", 150, 500000, 5000, True)
    costs = preview_costs(_form(printer_id=3), loaded, (BAMBU, same_values), (PLA,), E10, ())
    assert (costs.production_cost, costs.error_margin_percent_snapshot) == (758, 15)
    assert messages.PREVIEW_MARGIN.format(f=15) == "Incluye 15 % de margen de error."


def test_build_input_sends_labour_items():
    form = _form(design=FIXED_3000, postprocess=HOURLY_30)
    payload = build_job_input(form, TZ).payload
    assert payload.design.model_dump() == {"mode": "fixed", "amount": 3000, "rate": None, "minutes": None}
    assert payload.postprocess.model_dump() == {
        "mode": "hourly", "amount": None, "rate": 5000, "minutes": 30
    }
    assert build_job_input(_form(), TZ).payload.design is None


@pytest.mark.parametrize(
    ("item", "key", "text"),
    [
        (LabourForm("fixed"), "design.amount", "Completá este campo."),
        (LabourForm("fixed", amount="10.000.001"), "design.amount", "El máximo es $ 10.000.000."),
        (LabourForm("fixed", amount="1,2,3"), "design.amount", None),
        (LabourForm("hourly", rate="5000"), "design.minutes", "Completá este campo."),
        (LabourForm("hourly", rate="1.000.001", minutes="1"), "design.rate", "El máximo es $ 1.000.000."),
        (LabourForm("hourly", rate="1", minutes="20161"), "design.minutes", "El máximo es 20.160 min."),
        (LabourForm("hourly", rate="1", minutes="0"), "design.minutes", "Tiene que ser al menos 1."),
    ],
)
def test_labour_errors_under_their_input(item, key, text):
    # AC-JOB-78
    result = build_job_input(_form(design=item), TZ)
    assert result.payload is None
    assert key in result.errors
    if text is not None:
        assert result.errors[key] == text


def test_error_key_of_a_labour_field():
    assert error_key(("design", "amount")) == "design.amount"
    assert error_key(("postprocess", "minutes")) == "postprocess.minutes"


def _hourly_job(**values) -> LoadedJob:
    return _loaded(design_mode="hourly", design_rate=7000, design_minutes=60, **values)


def test_edit_opens_with_the_stored_labour():
    # AC-JOB-76: stored values, never the variable
    opened = form_from_job(_hourly_job(), TZ)
    assert opened.design == LabourForm("hourly", rate="7.000", minutes="60")
    assert opened.postprocess == LabourForm()
    fixed = form_from_job(_loaded(postprocess_mode="fixed", postprocess_amount=3000), TZ)
    assert fixed.postprocess == LabourForm("fixed", amount="3.000")


def test_labour_diff():
    # AC-JOB-76: unchanged -> no change; No -> `design: null`; a change -> the whole item
    loaded = _hourly_job()
    opened = form_from_job(loaded, TZ)
    assert diff_job_form(loaded, opened, opened, TZ).payload is None
    same = opened.with_values(design=LabourForm("hourly", rate="6999,5", minutes="60"))
    assert diff_job_form(loaded, same, opened, TZ) == job_form_module.FormResult({})
    no = diff_job_form(loaded, opened.with_values(design=LabourForm()), opened, TZ)
    assert no.payload.model_dump(exclude_unset=True) == {"design": None}
    changed = opened.with_values(design=LabourForm("hourly", rate="7.000", minutes="90"))
    payload = diff_job_form(loaded, changed, opened, TZ).payload
    assert payload.model_dump(exclude_unset=True) == {
        "design": {"mode": "hourly", "rate": 7000, "minutes": 90}
    }
    fixed = opened.with_values(postprocess=FIXED_3000)
    payload = diff_job_form(loaded, fixed, opened, TZ).payload
    assert payload.model_dump(exclude_unset=True) == {
        "postprocess": {"mode": "fixed", "amount": 3000}
    }
    missing = diff_job_form(loaded, opened.with_values(design=LabourForm("fixed")), opened, TZ)
    assert missing.errors == {"design.amount": "Completá este campo."}


def test_labour_mode_switch_and_back_is_no_change():
    # D17 / D20: only the chosen mode's texts are compared
    opened = form_from_job(_hourly_job(), TZ)
    assert opened.with_values(design=LabourForm("fixed")) != opened
    assert opened.with_values(design=LabourForm("hourly", rate="7.000", minutes="60")) == opened
