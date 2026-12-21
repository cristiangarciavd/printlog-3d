"""`/` (job list) under the `User` fixture (spec §5 `/` -> *Job list*, §7 *UI tests* 3).

AC-DSH-01 to 08, 10 (attributes), 12, 14 to 17, 24 to 26; AC-UIT-04; AC-QTE-10 (UI part).

Rows are plain elements: each row is a `display: contents` wrapper marked
`job-row job-{id}`; its thumbnail is `job-{id}-thumb`, its buttons
`job-{id}-edit` / `-delete` / `-quote`.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from nicegui import ui
from nicegui.testing import User

from printlog.models import Filament, Printer, PrintJob, PrintJobFilament
from printlog.services import clock
from printlog.services import printer as printer_service
from printlog.schemas.printer import PrinterUpdate
from printlog.ui import dashboard, messages
from printlog.ui.formatting import failure_reason_preview
from tests.helpers import ANA_PASSWORD, log_in

pytestmark = pytest.mark.asyncio

RETRIES = 50
BASE = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


def _catalogs(db, printer_active=True, filament_active=True) -> tuple[Printer, Filament]:
    printer = Printer(
        name="Bambu Lab A1",
        power_watts=150,
        spare_parts_cost=500000, useful_life_hours=5000,
        is_active=printer_active,
        created_at=clock.now(),
    )
    filament = Filament(
        material="PLA",
        color="Negro",
        brand="Grilon3",
        price_per_kg=20000,
        is_active=filament_active,
        created_at=clock.now(),
    )
    db.add_all([printer, filament])
    db.commit()
    return printer, filament


_LINE_KEYS = (
    "filament_id",
    "grams_used",
    "filament_label_snapshot",
    "filament_material_snapshot",
    "filament_color_snapshot",
    "filament_brand_snapshot",
    "filament_price_kg_snapshot",
)


def _line(filament: Filament, position: int = 0, **values) -> PrintJobFilament:
    """A filament line with its snapshots; `values` override the defaults."""
    defaults = {
        "position": position,
        "filament_id": filament.id,
        "grams_used": Decimal("10.0"),
        "filament_label_snapshot": "PLA Negro Grilon3",
        "filament_material_snapshot": "PLA",
        "filament_color_snapshot": "Negro",
        "filament_brand_snapshot": "Grilon3",
        "filament_price_kg_snapshot": 20000,
    }
    return PrintJobFilament(**(defaults | values))


def _job(printer: Printer, filament: Filament, lines=None, **values) -> PrintJob:
    """A job row with the snapshot columns filled; `values` override the defaults.

    Line columns in `values` (e.g. `grams_used`) go to the one line; `lines`
    replaces it with the given `PrintJobFilament` rows.
    """
    status = values.get("status", "OK")
    failed = status == "FAILED"
    line_values = {k: values.pop(k) for k in _LINE_KEYS if k in values}
    defaults = {
        "part_name": "Soporte",
        "printer_id": printer.id,
        "print_time_minutes": 60,
        "status": status,
        "failure_reason": "Se despegó" if failed else None,
        "image_path": None,
        "notes": None,
        "printed_at": BASE,
        "printer_name_snapshot": printer.name,
        "printer_power_watts_snapshot": 150,
        "printer_spare_parts_cost_snapshot": 500000,
        "printer_useful_life_hours_snapshot": 5000,
        "kwh_cost_snapshot": 150,
        "error_margin_percent_snapshot": 0,
        "production_cost": 500,
        "price_2x": None if failed else 1000,
        "price_3x": None if failed else 1500,
        "price_4x": None if failed else 2000,
        "price_5x": None if failed else 2500,
        "supplies_cost": 0,
        "labour_cost": 0,
        "created_at": clock.now(),
        "updated_at": clock.now(),
    }
    job_values = defaults | values
    job_values.setdefault(
        "total_cost",
        job_values["production_cost"] + job_values["supplies_cost"] + job_values["labour_cost"],
    )
    job = PrintJob(**job_values)
    job.filament_lines = lines if lines is not None else [_line(filament, **line_values)]
    return job


def _seed(db, *jobs: PrintJob) -> list[PrintJob]:
    db.add_all(jobs)
    db.commit()
    return list(jobs)


async def _open(user: User) -> None:
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open("/")
    await user.should_see(marker="status-filter")


def _texts(element: ui.element) -> list[str]:
    return [t for e in element.descendants() if (t := getattr(e, "text", None))]


def _marked(user: User, marker: str) -> list[ui.element]:
    """Elements with `marker` (empty if none; `user.find` raises instead)."""
    return [e for e in user.current_layout.descendants() if marker in e._markers]


def _row_ids(user: User) -> list[int]:
    found = _marked(user, "job-list")
    if not found:
        return []
    (table,) = found
    return [
        int(next(m for m in e._markers if m.startswith("job-") and m != "job-row")[4:])
        for e in table.descendants()
        if "job-row" in e._markers
    ]


def _row(user: User, job_id: int) -> list[str]:
    (row,) = user.find(marker=f"job-{job_id}").elements
    return _texts(row)


def _one(user: User, marker: str) -> ui.element:
    (element,) = user.find(marker=marker).elements
    return element


def _new_job_buttons(user: User) -> list[ui.button]:
    return [e for marker in ("new-job", "new-job-empty") for e in _marked(user, marker)]


def _set_filter(user: User, value: str) -> None:
    _one(user, "status-filter").value = value


async def test_no_active_printer_disables_new_job(user: User, db, ana):
    """AC-UIT-04 (UI test 3), AC-DSH-04: state 1, list still shown, every button disabled."""
    printer, filament = _catalogs(db, printer_active=False)
    (job,) = _seed(db, _job(printer, filament))

    await _open(user)
    await user.should_see(messages.NO_ACTIVE_CATALOG)
    await user.should_see(messages.GO_TO_CATALOGS)
    assert _row_ids(user) == [job.id]
    buttons = _new_job_buttons(user)
    assert buttons and not any(b.enabled for b in buttons)

    user.find(marker="go-to-catalogs").click()
    await user.should_see(messages.CATALOGS_HINT, retries=RETRIES)


async def test_no_active_filament_is_state_one(user: User, db, ana):
    """AC-DSH-04 (filament part)."""
    _catalogs(db, filament_active=False)

    await _open(user)
    await user.should_see(messages.NO_ACTIVE_CATALOG)


async def test_state_one_hides_empty_messages(user: User, db, ana):
    """AC-DSH-12: no active printer and no jobs; also with a filter that empties the list."""
    printer, filament = _catalogs(db, printer_active=False)

    await _open(user)
    await user.should_see(messages.NO_ACTIVE_CATALOG)
    await user.should_not_see(messages.NO_JOBS)
    await user.should_not_see(messages.NO_FILTERED_JOBS)

    _seed(db, _job(printer, filament))
    _set_filter(user, "FAILED")
    await user.should_see(messages.NO_ACTIVE_CATALOG)
    await user.should_not_see(messages.NO_FILTERED_JOBS)
    await user.should_see(marker="status-filter")
    assert _row_ids(user) == []


async def test_empty_state(user: User, db, ana):
    """AC-DSH-05: active catalogs, no jobs."""
    _catalogs(db)

    await _open(user)
    await user.should_see(messages.NO_JOBS)
    await user.should_not_see(messages.NO_ACTIVE_CATALOG)
    empty = _one(user, "new-job-empty")
    assert empty.text == messages.NEW_JOB
    # Wired by #35: enabled exactly when an active printer and filament exist.
    assert all(b.enabled for b in _new_job_buttons(user))


async def test_filter_leaves_list_empty(user: User, db, ana):
    """AC-DSH-06: only OK jobs, filter FAILED; the filter stays visible."""
    printer, filament = _catalogs(db)
    _seed(db, _job(printer, filament))

    await _open(user)
    _set_filter(user, "FAILED")
    await user.should_see(messages.NO_FILTERED_JOBS)
    await user.should_not_see(messages.NO_JOBS)
    assert _one(user, "new-job-empty").text == messages.NEW_JOB
    await user.should_see(marker="status-filter")


async def test_order_follows_service(user: User, db, ana):
    """AC-DSH-01: `printed_at DESC`, ties by higher id first."""
    printer, filament = _catalogs(db)
    old, tie_a, tie_b, new = _seed(
        db,
        _job(printer, filament, printed_at=BASE - timedelta(days=1)),
        _job(printer, filament, printed_at=BASE),
        _job(printer, filament, printed_at=BASE),
        _job(printer, filament, printed_at=BASE + timedelta(days=1)),
    )

    await _open(user)
    assert _row_ids(user) == [new.id, tie_b.id, tie_a.id, old.id]


@pytest.mark.parametrize(("count", "note"), [(201, True), (200, False)])
async def test_list_limit(user: User, db, ana, count, note):
    """AC-DSH-02: 201 jobs -> 200 rows + note; 200 jobs -> 200 rows, no note."""
    printer, filament = _catalogs(db)
    _seed(db, *(_job(printer, filament) for _ in range(count)))

    await _open(user)
    assert len(_row_ids(user)) == 200
    if note:
        await user.should_see(messages.LIST_LIMIT_NOTE)
    else:
        await user.should_not_see(messages.LIST_LIMIT_NOTE)


async def test_list_limit_per_filter(user: User, db, ana):
    """AC-DSH-03: 250 FAILED and 10 OK."""
    printer, filament = _catalogs(db)
    _seed(
        db,
        *(_job(printer, filament, status="FAILED") for _ in range(250)),
        *(_job(printer, filament) for _ in range(10)),
    )

    await _open(user)
    _set_filter(user, "FAILED")
    await user.should_see(messages.LIST_LIMIT_NOTE)
    assert len(_row_ids(user)) == 200
    _set_filter(user, "OK")
    await user.should_not_see(messages.LIST_LIMIT_NOTE)
    assert len(_row_ids(user)) == 10


async def test_filter_reads_service_with_status(user: User, db, ana, monkeypatch):
    """The filter passes `None` for **Todos** and the status otherwise, to list and count."""
    _catalogs(db)
    calls: list[tuple[str, object]] = []
    real_list, real_count = dashboard.job_service.list_jobs, dashboard.job_service.count_jobs

    def list_jobs(db, filters=None, **kwargs):
        calls.append(("list", filters.status))
        return real_list(db, filters, **kwargs)

    def count_jobs(db, filters=None):
        calls.append(("count", filters.status if filters else None))
        return real_count(db, filters)

    monkeypatch.setattr(dashboard.job_service, "list_jobs", list_jobs)
    monkeypatch.setattr(dashboard.job_service, "count_jobs", count_jobs)

    await _open(user)
    assert ("list", None) in calls and ("count", None) in calls
    calls.clear()
    _set_filter(user, "FAILED")
    await user.should_see(messages.NO_JOBS)
    assert ("list", "FAILED") in calls and ("count", "FAILED") in calls


async def test_failed_row_prices(user: User, db, ana):
    """AC-DSH-07; AC-QTE-10 (UI part): FAILED has cost, `—` tiers and a disabled quote."""
    printer, filament = _catalogs(db)
    failed, ok = _seed(
        db,
        _job(printer, filament, status="FAILED", production_cost=750),
        _job(printer, filament, production_cost=500, price_2x=1000, price_3x=1500, price_4x=2000),
    )

    await _open(user)
    failed_row = _row(user, failed.id)
    assert "$ 750" in failed_row
    assert failed_row.count("—") == 5  # the four tiers and `Insumos` (no supply line, D27)
    ok_row = _row(user, ok.id)
    assert ["$ 500", "$ 1.000", "$ 1.500", "$ 2.000", "$ 2.500"] == [t for t in ok_row if t.startswith("$")]
    assert not _one(user, f"job-{failed.id}-quote").enabled
    assert _one(user, f"job-{ok.id}-quote").enabled
    assert dashboard.quote_enabled(ok) and not dashboard.quote_enabled(failed)
    for job in (failed, ok):
        for name, label in (
            ("edit", messages.EDIT),
            ("delete", messages.DELETE),
            ("quote", messages.QUOTE_PDF),
        ):
            button = _one(user, f"job-{job.id}-{name}")
            # **Presupuesto PDF** only for `OK` jobs (AC-QTE-10)
            assert button.enabled is (name != "quote" or job is ok)
            assert button.props["aria-label"] == label


async def test_row_formats(user: User, db, ana, settings):
    """AC-DSH-08: es-AR formats in `TIMEZONE`; filament from the snapshot; no notes."""
    printer, filament = _catalogs(db)
    (job,) = _seed(
        db,
        _job(
            printer,
            filament,
            printed_at=datetime(2026, 3, 1, 2, 30, tzinfo=UTC),
            grams_used=Decimal("1500.0"),
            print_time_minutes=135,
            price_2x=1400,
            filament_label_snapshot="PETG Rojo Printalot",
            notes="nota privada",
        ),
    )

    await _open(user)
    row = _row(user, job.id)
    for text in ("28/02/2026", "1.500,0 g", "2 h 15 min", "$ 1.400", "PETG Rojo Printalot"):
        assert text in row
    await user.should_not_see("nota privada")


def _second_filament(db, material: str) -> Filament:
    filament = Filament(
        material=material, color="Glow", brand="Grilon3", price_per_kg=35000,
        is_active=True, created_at=clock.now(),
    )
    db.add(filament)
    db.commit()
    return filament


async def test_multi_line_rows(user: User, db, ana):
    """AC-DSH-57, AC-DSH-60 (filament part, #92): the `Filamento` summary and the grams sum."""
    printer, filament = _catalogs(db)
    glow = _second_filament(db, "PLA")
    petg = _second_filament(db, "PETG")
    e2 = _job(
        printer,
        filament,
        part_name="E2",
        production_cost=1026,
        lines=[
            _line(filament, 0, grams_used=Decimal("27.2"), filament_label_snapshot="PLA Negro (Grilon3)"),
            _line(glow, 1, grams_used=Decimal("10.5"), filament_label_snapshot="PLA Glow (Grilon3)"),
        ],
    )
    mixed = _job(
        printer,
        filament,
        part_name="Mixto",
        lines=[
            _line(filament, 0),
            _line(petg, 1, filament_material_snapshot="PETG", filament_label_snapshot="PETG Glow"),
        ],
    )
    cased = _job(
        printer,
        filament,
        part_name="Mayusculas",
        lines=[_line(filament, 0), _line(glow, 1, filament_material_snapshot="pla")],
    )
    single = _job(printer, filament, part_name="Una", filament_label_snapshot="PLA Negro (Grilon3)")
    _seed(db, e2, mixed, cased, single)

    await _open(user)
    row = _row(user, e2.id)
    for text in ("PLA", "37,7 g", "$ 1.026"):
        assert text in row
    assert "PLA Negro (Grilon3)" not in row
    assert "Multifilamento" in _row(user, mixed.id)
    cased_row = _row(user, cased.id)
    assert "PLA" in cased_row and "pla" not in cased_row
    assert "PLA Negro (Grilon3)" in _row(user, single.id)


HEADERS = [
    "Fecha",
    "Pieza",
    "Impresora",
    "Filamento",
    "Gramos",
    "Duración",
    "Estado",
    "Insumos",
    "Costo",
    "2x",
    "3x",
    "4x",
    "5x",
    "Acciones",
]
NUMERIC = {"Gramos", "Duración", "Insumos", "Costo", "2x", "3x", "4x", "5x"}
# Cell index (0 = thumbnail) of each column, as in `HEADERS` + 1.
COLUMN = {name: i + 1 for i, name in enumerate(HEADERS)}
OUT_OF_FLOW = ("sr-only", "absolute", "fixed")


def _cells(element: ui.element) -> list[ui.element]:
    return list(element.default_slot.children)


def _header_cells(user: User) -> list[ui.element]:
    """The header line: the grid's children before the first row wrapper."""
    cells = []
    for child in _cells(_one(user, "job-list")):
        if "job-row" in child._markers:
            break
        cells.append(child)
    return cells


def _in_flow(element: ui.element) -> bool:
    return not any(c in element.classes for c in OUT_OF_FLOW) and element._style.get(
        "position"
    ) not in ("absolute", "fixed")


def _wraps_anywhere(element: ui.element) -> bool:
    return (
        element._style.get("overflow-wrap") == "anywhere"
        or element._style.get("word-break") == "break-all"
        or "break-all" in element.classes
    )


async def test_headers(user: User, db, ana):
    """AC-DSH-24: 15 in-flow header cells; the thumbnail's is empty with sr-only `Imagen`."""
    printer, filament = _catalogs(db)
    _seed(db, _job(printer, filament))

    await _open(user)
    header = _header_cells(user)
    assert len(header) == 15
    assert all(_in_flow(cell) for cell in header)
    assert [cell.text for cell in header[1:]] == HEADERS
    image = header[0]
    assert not isinstance(image, ui.label)  # no visible text of its own
    (hidden,) = image.default_slot.children
    assert hidden.text == messages.HEADER_IMAGE == "Imagen"
    assert "sr-only" in hidden.classes


async def test_rows_line_up_with_headers(user: User, db, ana):
    """AC-DSH-25: 15 cells per row wrapper, the thumbnail first, one wrapper per job."""
    printer, filament = _catalogs(db)
    first, second = _seed(
        db,
        _job(printer, filament, printed_at=BASE),
        _job(printer, filament, printed_at=BASE - timedelta(days=1)),
    )

    await _open(user)
    rows = [c for c in _cells(_one(user, "job-list")) if "job-row" in c._markers]
    assert [set(r._markers) for r in rows] == [
        {"job-row", f"job-{first.id}"},
        {"job-row", f"job-{second.id}"},
    ]
    for row, job in zip(rows, (first, second), strict=True):
        cells = _cells(row)
        assert len(cells) == len(_header_cells(user)) == 15
        assert cells[0] is _one(user, f"job-{job.id}-thumb")
        assert all(_in_flow(cell) for cell in cells)
        assert _one(user, f"job-{job.id}-status") in cells[COLUMN["Estado"]].descendants()
        assert _one(user, f"job-{job.id}-edit") in cells[COLUMN["Acciones"]].descendants()
    # The list scrolls inside its own container when the window is too narrow (D11).
    scroll = _one(user, "job-list-scroll")
    assert scroll._style.get("overflow-x") == "auto"
    assert _one(user, "job-list") in scroll.default_slot.children


async def test_column_alignment_and_wrapping(user: User, db, ana):
    """AC-DSH-26: numeric columns right, text columns left; no mid-word wrapping rule."""
    printer, filament = _catalogs(db)
    failed, _ok = _seed(
        db,
        _job(printer, filament, status="FAILED", failure_reason="Se despegó de la cama " * 4),
        _job(printer, filament, printed_at=BASE - timedelta(days=1)),
    )

    await _open(user)
    header = _header_cells(user)
    rows = [c for c in _cells(_one(user, "job-list")) if "job-row" in c._markers]
    for name, index in COLUMN.items():
        if name == "Acciones":
            continue
        for cell in [header[index]] + [_cells(row)[index] for row in rows]:
            right, left = "text-right" in cell.classes, "text-left" in cell.classes
            assert (right, left) == ((True, False) if name in NUMERIC else (False, True)), name
    # `—` of the FAILED row is right-aligned like the prices
    failed_cells = _cells(rows[0])
    assert [failed_cells[COLUMN[n]].text for n in ("2x", "3x", "4x", "5x")] == ["—"] * 4
    reason = _one(user, f"job-{failed.id}-reason")
    text_cells = [reason] + [
        _cells(row)[COLUMN[n]] for row in rows for n in ("Pieza", "Impresora", "Filamento")
    ]
    for cell in text_cells:
        assert not _wraps_anywhere(cell)
        assert cell._style.get("overflow-wrap") == "break-word"
    assert all(not _wraps_anywhere(cell) for cell in header)


async def test_5x_column_and_labour_cost(user: User, db, ana):
    """AC-DSH-70: `5x` after `4x`, right-aligned; `—` when FAILED; `Costo` includes labour."""
    printer, filament = _catalogs(db)
    e1, e11, failed = _seed(
        db,
        _job(printer, filament, production_cost=659, price_2x=1400, price_3x=2000,
             price_4x=2700, price_5x=3300),
        _job(printer, filament, production_cost=758, labour_cost=5500, price_2x=7100,
             price_3x=7800, price_4x=8600, price_5x=9300, printed_at=BASE - timedelta(days=1)),
        _job(printer, filament, status="FAILED", printed_at=BASE - timedelta(days=2)),
    )

    await _open(user)
    assert HEADERS.index("5x") == HEADERS.index("4x") + 1
    header = _header_cells(user)
    assert "text-right" in header[COLUMN["5x"]].classes
    rows = {job.id: _cells(_one(user, f"job-{job.id}")) for job in (e1, e11, failed)}
    assert rows[e1.id][COLUMN["5x"]].text == "$ 3.300"
    assert "text-right" in rows[e1.id][COLUMN["5x"]].classes
    assert rows[failed.id][COLUMN["5x"]].text == dashboard.NO_PRICE
    assert rows[e11.id][COLUMN["Costo"]].text == "$ 6.258"
    assert rows[e11.id][COLUMN["5x"]].text == "$ 9.300"


async def test_printer_snapshot_after_rename(user: User, db, ana):
    """AC-DSH-15 / D13: `Impresora` shows the snapshot, not the renamed catalog row."""
    printer, filament = _catalogs(db)
    (job,) = _seed(db, _job(printer, filament))
    printer_service.update_printer(db, printer.id, PrinterUpdate(name="Prusa Core One"))

    await _open(user)
    row = _row(user, job.id)
    assert row[2] == "Bambu Lab A1"
    await user.should_not_see("Prusa Core One")


async def test_failure_reason_line(user: User, db, ana):
    """AC-DSH-16 (D12): 60 chars + `…` for 75; the full 20; none for OK."""
    printer, filament = _catalogs(db)
    long_reason, short_reason = "a" * 75, "b" * 20
    long_job, short_job, ok_job = _seed(
        db,
        _job(printer, filament, status="FAILED", failure_reason=long_reason),
        _job(printer, filament, status="FAILED", failure_reason=short_reason),
        _job(printer, filament),
    )

    await _open(user)
    assert _one(user, f"job-{long_job.id}-reason").text == "a" * 60 + "…"
    assert _one(user, f"job-{long_job.id}-reason").text == failure_reason_preview(long_reason)
    assert _one(user, f"job-{short_job.id}-reason").text == short_reason
    assert _marked(user, f"job-{ok_job.id}-reason") == []
    assert _one(user, f"job-{long_job.id}-status").text == "FAILED"
    assert _one(user, f"job-{ok_job.id}-status").text == "OK"


async def test_thumbnails(user: User, db, ana):
    """AC-DSH-10 (attributes), AC-DSH-17: signed lazy URL or the placeholder; same `onerror`."""
    printer, filament = _catalogs(db)
    stem = str(uuid.uuid4())
    with_image, without_image = _seed(
        db,
        _job(printer, filament, image_path=f"{stem}.jpg"),
        _job(printer, filament),
    )

    await _open(user)
    img = _one(user, f"job-{with_image.id}-thumb")
    assert img.tag == "img"
    assert img.props["src"].startswith(f"/api/v1/jobs/{with_image.id}/image?v={stem}&exp=")
    assert img.props["loading"] == "lazy"
    placeholder = _one(user, f"job-{without_image.id}-thumb")
    assert placeholder.props["src"] == dashboard.PLACEHOLDER_SRC
    assert placeholder.props["loading"] == "lazy"
    assert img.props["onerror"] == placeholder.props["onerror"] == dashboard.THUMBNAIL_ONERROR
    assert dashboard.PLACEHOLDER_SRC in dashboard.THUMBNAIL_ONERROR


async def test_filter_resets_on_page_load(user: User, db, ana):
    """AC-DSH-14: every page load starts on **Todos**."""
    printer, filament = _catalogs(db)
    ok, failed = _seed(
        db, _job(printer, filament), _job(printer, filament, status="FAILED")
    )

    await _open(user)
    _set_filter(user, "FAILED")
    await user.should_not_see(marker=f"job-{ok.id}")
    assert _row_ids(user) == [failed.id]

    await user.open("/")
    await user.should_see(marker="status-filter")
    assert _one(user, "status-filter").value == dashboard.ALL
    assert sorted(_row_ids(user)) == sorted([ok.id, failed.id])


async def test_reload_reads_catalog_activity(user: User, db, ana):
    """Activity is read on every `reload()`: deactivating the printer -> state 1."""
    printer, _ = _catalogs(db)

    await _open(user)
    await user.should_see(messages.NO_JOBS)
    printer_service.deactivate_printer(db, printer.id)
    await user.open("/")
    await user.should_see(messages.NO_ACTIVE_CATALOG)


def _visible_new_job_markers(user: User) -> list[str]:
    return [
        marker
        for marker in ("new-job", "new-job-empty")
        for e in _marked(user, marker)
        if e.visible
    ]


async def test_exactly_one_new_job_button_per_state(user: User, db, ana):
    """Owner feedback (2026-12-05), AC-DSH-05: the empty state's button replaces the toolbar's."""
    printer, filament = _catalogs(db, printer_active=False)
    await _open(user)
    # State 1: only the toolbar button (disabled).
    assert _visible_new_job_markers(user) == ["new-job"]

    printer.is_active = True
    db.commit()
    _set_filter(user, "OK")  # reloads: state 2, no jobs at all
    await user.should_see(messages.NO_JOBS)
    assert _visible_new_job_markers(user) == ["new-job-empty"]

    _seed(db, _job(printer, filament))
    _set_filter(user, "FAILED")  # state 2, filter empties the list
    await user.should_see(messages.NO_FILTERED_JOBS)
    assert _visible_new_job_markers(user) == ["new-job-empty"]

    _set_filter(user, "OK")  # a list: only the toolbar button
    await user.should_not_see(messages.NO_FILTERED_JOBS)
    assert _visible_new_job_markers(user) == ["new-job"]
