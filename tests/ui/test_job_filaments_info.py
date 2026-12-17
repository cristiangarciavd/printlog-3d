"""The job list filament info icon and dialog on `/` (decision D26, #94).

AC-DSH-57 to AC-DSH-62 (AC-DSH-61: the filament dialog only; the supplies
dialog is #98). A job with two or more filament lines ends its `Filamento`
cell with the icon `job-filaments-info-{id}`; it opens the one non-persistent
dialog `filaments-dialog` (part `filaments-part`, one `filaments-row` per line,
**Cerrar** `filaments-close`).
"""

from decimal import Decimal

import pytest
from nicegui import ui
from nicegui.testing import User
from sqlalchemy import event, select

from printlog.models import Filament, PrintJob
from printlog.services import clock
from printlog.ui import column_prefs, dashboard, messages
from tests.ui.test_dashboard import (
    COLUMN,
    _catalogs,
    _cells,
    _in_flow,
    _job,
    _line,
    _marked,
    _one,
    _open,
    _row,
    _seed,
    _texts,
    _wraps_anywhere,
)

pytestmark = pytest.mark.asyncio

HEADERS = ["Material", "Color", "Marca", "Gramos", "Costo"]


def _glow(db, material: str = "PLA", price: int = 35000) -> Filament:
    filament = Filament(
        material=material, color="Glow", brand="Grilon3", price_per_kg=price,
        is_active=True, created_at=clock.now(),
    )
    db.add(filament)
    db.commit()
    return filament


def _e2(db) -> PrintJob:
    """§4.3 E2: `PLA Negro` 27,2 g at $ 20.000/kg + `PLA Glow` 10,5 g at $ 35.000/kg."""
    printer, filament = _catalogs(db)
    glow = _glow(db)
    # Lines listed out of order: the dialog follows `position`, as the list does.
    (job,) = _seed(
        db,
        _job(
            printer,
            filament,
            part_name="Llavero E2",
            production_cost=1026,
            lines=[
                _line(
                    glow, 1, grams_used=Decimal("10.5"), filament_label_snapshot="PLA Glow (Grilon3)",
                    filament_color_snapshot="Glow", filament_price_kg_snapshot=35000,
                ),
                _line(
                    filament, 0, grams_used=Decimal("27.2"),
                    filament_label_snapshot="PLA Negro (Grilon3)",
                ),
            ],
        ),
    )
    return job


def _dialog_rows(user: User) -> list[list[str]]:
    return [_texts(row) for row in _marked(user, "filaments-row")]


def _dialog_headers(user: User) -> list[str]:
    table = _one(user, "filaments-table")
    return [c.text for c in _cells(table) if "filaments-row" not in c._markers]


def _filament_cell(user: User, job_id: int) -> ui.element:
    (row,) = user.find(marker=f"job-{job_id}").elements
    return _cells(row)[COLUMN["Filamento"]]


async def test_e2_icon_and_dialog(user: User, db, ana):
    """AC-DSH-57, AC-DSH-58: `PLA` with the icon; the dialog lists both lines in order."""
    job = _e2(db)

    await _open(user)
    row = _row(user, job.id)
    for text in ("PLA", "37,7 g", "$ 1.026"):
        assert text in row
    icon = _one(user, f"job-filaments-info-{job.id}")
    assert isinstance(icon, ui.button)
    assert icon.props["icon"] == "info"
    assert icon.props["aria-label"] == messages.VIEW_FILAMENTS == "Ver filamentos"
    assert "flat" in icon.props and "dense" in icon.props
    # The icon is inside the `Filamento` cell, after the summary.
    cell = _filament_cell(user, job.id)
    tooltips = [
        e for e in cell.descendants()
        if isinstance(e, ui.tooltip) and e.props.get("target") == f"#{icon.html_id}"
    ]
    assert [t.text for t in tooltips] == ["Ver filamentos"]
    assert icon in cell.descendants()
    assert [e.text for e in cell.default_slot.children if isinstance(e, ui.label)] == ["PLA"]

    dialog = _one(user, "filaments-dialog")
    assert not dialog.value
    user.find(marker=f"job-filaments-info-{job.id}").click()
    assert dialog.value
    assert "persistent" not in dialog.props
    texts = _texts(dialog)
    assert texts[:2] == [messages.FILAMENTS_TITLE, "Llavero E2"] == ["Filamentos", "Llavero E2"]
    assert _dialog_headers(user) == HEADERS
    assert _dialog_rows(user) == [
        ["PLA", "Negro", "Grilon3", "27,2 g", "$ 544"],
        ["PLA", "Glow", "Grilon3", "10,5 g", "$ 368"],
    ]
    # Every row has one cell per header (a `display: contents` row in the grid).
    for row in _marked(user, "filaments-row"):
        assert len(_cells(row)) == len(HEADERS)
    await user.should_see("Cerrar")


async def test_e3_line_costs(user: User, db, ana):
    """AC-DSH-59: E3 (printer 1 W, kWh 0): each line `$ 1`, the row's `Costo` `$ 1`."""
    printer, filament = _catalogs(db)
    cheap = _glow(db, price=1000)
    line = {"grams_used": Decimal("0.5"), "filament_price_kg_snapshot": 1000}
    (job,) = _seed(
        db,
        _job(
            printer,
            filament,
            part_name="E3",
            print_time_minutes=1,
            printer_power_watts_snapshot=1,
            printer_spare_parts_cost_snapshot=0,
            kwh_cost_snapshot=0,
            production_cost=1,
            price_2x=2,
            price_3x=3,
            price_4x=4,
            lines=[
                _line(filament, 0, **line),
                _line(cheap, 1, filament_color_snapshot="Glow", **line),
            ],
        ),
    )

    await _open(user)
    assert _cells(user.find(marker=f"job-{job.id}").elements.pop())[COLUMN["Costo"]].text == "$ 1"
    user.find(marker=f"job-filaments-info-{job.id}").click()
    assert [r[-1] for r in _dialog_rows(user)] == ["$ 1", "$ 1"]
    assert [r[-2] for r in _dialog_rows(user)] == ["0,5 g", "0,5 g"]


async def test_summary_and_icon_by_job(user: User, db, ana):
    """AC-DSH-60: `Multifilamento` and `PLA` (`PLA` + `pla`) with the icon; one line without."""
    printer, filament = _catalogs(db)
    petg = _glow(db, material="PETG")
    lower = _glow(db, material="pla")
    mixed, cased, single = _seed(
        db,
        _job(
            printer, filament, part_name="Mixto",
            lines=[_line(filament, 0), _line(petg, 1, filament_material_snapshot="PETG")],
        ),
        _job(
            printer, filament, part_name="Mayusculas",
            lines=[_line(filament, 0), _line(lower, 1, filament_material_snapshot="pla")],
        ),
        _job(printer, filament, part_name="Una", filament_label_snapshot="PLA Negro (Grilon3)"),
    )

    await _open(user)
    assert "Multifilamento" in _row(user, mixed.id)
    assert _marked(user, f"job-filaments-info-{mixed.id}")
    cased_row = _row(user, cased.id)
    assert "PLA" in cased_row and "pla" not in cased_row
    assert _marked(user, f"job-filaments-info-{cased.id}")
    assert "PLA Negro (Grilon3)" in _row(user, single.id)
    assert not _marked(user, f"job-filaments-info-{single.id}")
    # A one-line job's cell is the plain label, as before D26.
    assert isinstance(_filament_cell(user, single.id), ui.label)

    # The dialog of the mixed job shows the line's own material, not the summary.
    user.find(marker=f"job-filaments-info-{cased.id}").click()
    assert [r[0] for r in _dialog_rows(user)] == ["PLA", "pla"]
    assert _one(user, "filaments-part").text == "Mayusculas"


@pytest.mark.parametrize("close", ["close", "outside"])
async def test_dialog_closes_without_writing(user: User, db, engine, ana, close):
    """AC-DSH-61 (filament dialog): Esc, an outside click and **Cerrar** close it;
    nothing is written and no database call is made."""
    job = _e2(db)
    updated_at = db.scalar(select(PrintJob.updated_at).where(PrintJob.id == job.id))

    await _open(user)
    statements: list[str] = []

    def _record(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", _record)
    try:
        dialog = _one(user, "filaments-dialog")
        for _ in range(2):  # opening twice rebuilds the rows, never adds to them
            user.find(marker=f"job-filaments-info-{job.id}").click()
            assert dialog.value
            assert len(_dialog_rows(user)) == 2
            if close == "close":
                user.find(marker="filaments-close").click()
            else:  # what Quasar sends for Esc / an outside click on a non-persistent dialog
                dialog.value = False
            assert not dialog.value
    finally:
        event.remove(engine, "before_cursor_execute", _record)
    assert statements == []
    db.expire_all()
    assert db.scalar(select(PrintJob.updated_at).where(PrintJob.id == job.id)) == updated_at
    assert "persistent" not in dialog.props


async def test_dialog_is_not_guarded(user: User, db, ana):
    """Not guarded by D17: no `persistent`, no `shake` handler (nothing to lose)."""
    _e2(db)

    await _open(user)
    dialog = _one(user, "filaments-dialog")
    assert "persistent" not in dialog.props
    assert "shake" not in {listener.type for listener in dialog._event_listeners.values()}


async def test_hidden_filament_column_hides_icon(user: User, db, ana):
    """AC-DSH-62 (picker part): hiding `Filamento` takes the icon with the cell."""
    job = _e2(db)

    await _open(user)
    assert _marked(user, f"job-filaments-info-{job.id}")
    _one(user, "job-column-filament").value = False
    assert not _marked(user, f"job-filaments-info-{job.id}")
    assert "PLA" not in _row(user, job.id)
    _one(user, "job-column-filament").value = True
    assert _marked(user, f"job-filaments-info-{job.id}")


async def test_icon_never_overlaps_next_column(user: User, db, ana):
    """AC-DSH-62 (layout part): with a 204-character label the icon stays in the cell.

    The cell is one in-flow no-wrap flex row (summary, then the icon, which
    does not shrink), so its min-content includes the icon and the
    `minmax(min-content, …)` track is never narrower; the summary keeps the
    #68 / #76 width and wrapping rules.
    """
    printer, filament = _catalogs(db)
    long = _glow(db, material="M" * 50)
    label = f"{'M' * 50} {'C' * 50} ({'B' * 100})"
    assert len(label) == 204
    (job,) = _seed(
        db,
        _job(
            printer, filament, part_name="P" * 150,
            lines=[
                _line(long, 0, filament_material_snapshot="M" * 50, filament_label_snapshot=label,
                      filament_color_snapshot="C" * 50, filament_brand_snapshot="B" * 100),
                _line(filament, 1),
            ],
        ),
    )

    await _open(user)
    cell = _filament_cell(user, job.id)
    assert _in_flow(cell)
    assert {"row", "no-wrap", "text-left"} <= set(cell.classes)
    # The summary, the icon, then the icon's tooltip (not rendered in the flow).
    summary, icon, tooltip = cell.default_slot.children
    assert isinstance(tooltip, ui.tooltip)
    assert summary.text == "Multifilamento"
    assert icon is _one(user, f"job-filaments-info-{job.id}")
    assert _in_flow(icon) and "shrink-0" in icon.classes
    assert not _wraps_anywhere(summary)
    assert summary._style["max-width"] == (
        f"var({column_prefs.RESIZABLE['filament'].width_var}, {column_prefs.TEXT_CELL_MAX})"
    )
    assert summary._style["min-width"] == "0"
    # The dialog wraps long snapshots inside its own cells.
    user.find(marker=f"job-filaments-info-{job.id}").click()
    first = _marked(user, "filaments-row")[0]
    assert all(_wraps_anywhere(c) for c in _cells(first)[:3])
    assert _texts(first)[:3] == ["M" * 50, "C" * 50, "B" * 100]


async def test_dialog_rows_helper_uses_position_and_snapshots():
    """`filament_dialog_rows()` sorts by `position` and formats grams and line cost."""
    line = _line
    fake = Filament(id=1, material="PLA", color="Negro", brand="Grilon3", price_per_kg=1)
    rows = dashboard.filament_dialog_rows(
        [
            line(fake, 1, grams_used=Decimal("10.5"), filament_color_snapshot="Glow",
                 filament_price_kg_snapshot=35000),
            line(fake, 0, grams_used=Decimal("27.2")),
        ]
    )
    assert rows == [
        ("PLA", "Negro", "Grilon3", "27,2 g", "$ 544"),
        ("PLA", "Glow", "Grilon3", "10,5 g", "$ 368"),
    ]
