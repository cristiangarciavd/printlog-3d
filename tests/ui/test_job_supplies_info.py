"""The job list `Insumos` column and supplies info dialog on `/` (decision D27, #98).

AC-DSH-61 (the supplies dialog), AC-DSH-63 to AC-DSH-67 (AC-DSH-68 is
manual). The `Insumos` cell shows `supplies_cost` (`—` with no supply line);
a job with supply lines ends it with the icon `job-supplies-info-{id}`, which
opens the one non-persistent dialog `supplies-dialog` (part `supplies-part`,
one `supplies-row` per line, the bold `supplies-total` row, **Cerrar**
`supplies-close`).
"""

import pytest
from nicegui import app as nicegui_app
from nicegui import ui
from nicegui.testing import User
from sqlalchemy import event, select

from printlog.models import PrintJob, PrintJobSupply
from printlog.ui import column_prefs, dashboard, messages
from tests.ui.test_dashboard import (
    NUMERIC,
    _cells,
    _header_cells,
    _in_flow,
    _marked,
    _one,
    _open,
    _texts,
)
from tests.ui.test_job_columns import RETRIES, _check, _headers, _stored
from tests.ui.test_job_supply_costs import _e4, e4_catalog  # noqa: F401 - fixture

pytestmark = pytest.mark.asyncio

HEADERS = ["Insumo", "Cantidad", "Costo unitario", "Total"]


def _cell(user: User, job_id: int, header: str) -> ui.element:
    """`job`'s cell under `header` (same index as in the header line)."""
    index = [getattr(cell, "text", None) for cell in _header_cells(user)].index(header)
    (row,) = user.find(marker=f"job-{job_id}").elements
    return _cells(row)[index]


def _cell_text(user: User, job_id: int, header: str) -> str:
    """The cell's visible text (labels only: the icon's tooltip is not shown)."""
    cell = _cell(user, job_id, header)
    labels = [cell] if isinstance(cell, ui.label) else []
    labels += [e for e in cell.descendants() if type(e) is ui.label]
    return " ".join(dict.fromkeys(e.text for e in labels))


def _dialog_rows(user: User) -> list[list[str]]:
    return [_texts(row) for row in _marked(user, "supplies-row")]


def _dialog_headers(user: User) -> list[str]:
    table = _one(user, "supplies-table")
    return [
        c.text for c in _cells(table) if not {"supplies-row", "supplies-total"} & set(c._markers)
    ]


def _no_supplies(db, printer, filament, iman) -> PrintJob:
    return _e4(db, printer, filament, iman, part_name="Sin insumos", supplies=[])


async def test_e4_cell_icon_and_dialog(user: User, db, ana, e4_catalog):
    """AC-DSH-63 (E4), AC-DSH-64: `$ 800` with the icon; the dialog lists both lines."""
    printer, filament, iman = e4_catalog
    job = _e4(db, printer, filament, iman)

    await _open(user)
    assert _cell_text(user, job.id, "Insumos") == "$ 800"
    assert _cell_text(user, job.id, "Costo") == "$ 1.459"
    icon = _one(user, f"job-supplies-info-{job.id}")
    assert isinstance(icon, ui.button)
    assert icon.props["icon"] == "info"
    assert icon.props["aria-label"] == messages.VIEW_SUPPLIES == "Ver insumos"
    assert "flat" in icon.props and "dense" in icon.props
    cell = _cell(user, job.id, "Insumos")
    assert icon in cell.descendants()
    tooltips = [
        e for e in cell.descendants()
        if isinstance(e, ui.tooltip) and e.props.get("target") == f"#{icon.html_id}"
    ]
    assert [t.text for t in tooltips] == ["Ver insumos"]
    # Right-aligned like the other numeric cells; the icon stays in the cell.
    assert _in_flow(cell) and {"row", "no-wrap", "justify-end"} <= set(cell.classes)
    amount, button, _tooltip = cell.default_slot.children
    assert amount.text == "$ 800" and "text-right" in amount.classes
    assert button is icon and _in_flow(icon) and "shrink-0" in icon.classes

    dialog = _one(user, "supplies-dialog")
    assert not dialog.value
    user.find(marker=f"job-supplies-info-{job.id}").click()
    assert dialog.value
    assert "persistent" not in dialog.props
    assert _texts(dialog)[:2] == [messages.HEADER_SUPPLIES, "Engranaje"] == ["Insumos", "Engranaje"]
    assert _dialog_headers(user) == HEADERS
    assert _dialog_rows(user) == [
        ["Imán 10 mm", "2", "$ 150", "$ 300"],
        ["Caja", "1", "$ 500", "$ 500"],
    ]
    for row in _marked(user, "supplies-row"):
        assert len(_cells(row)) == len(HEADERS)
    (total,) = _marked(user, "supplies-total")
    assert _texts(total) == ["Total", "$ 800"]
    assert all("text-weight-bold" in c.classes for c in _cells(total))
    assert "text-right" in _cells(total)[-1].classes
    await user.should_see("Cerrar")


async def test_header_is_numeric_and_between_estado_and_costo(user: User, db, ana, e4_catalog):
    """`Insumos` sits between `Estado` and `Costo`; header right-aligned (spec §5)."""
    printer, filament, iman = e4_catalog
    _e4(db, printer, filament, iman)

    await _open(user)
    headers = _headers(user)
    assert headers[headers.index("Estado") + 1] == "Insumos"
    assert headers[headers.index("Insumos") + 1] == "Costo"
    header = next(c for c in _header_cells(user) if getattr(c, "text", None) == "Insumos")
    assert "text-right" in header.classes
    assert "Insumos" in NUMERIC


async def test_cells_by_job(user: User, db, ana, e4_catalog):
    """AC-DSH-63: no supplies `—` and no icon; E6 `FAILED` `$ 800` with the icon and
    `—` tiers; lines costing 0 show `$ 0` with the icon."""
    printer, filament, iman = e4_catalog
    none = _no_supplies(db, printer, filament, iman)
    failed = _e4(db, printer, filament, iman, part_name="E6", status="FAILED", failure_reason="x")
    zero = _e4(
        db, printer, filament, iman, part_name="Gratis",
        supplies=[{"supply_id": None, "quantity": 3, "name": "Regalo", "unit_cost": 0}],
    )

    await _open(user)
    assert _cell_text(user, none.id, "Insumos") == "—"
    assert isinstance(_cell(user, none.id, "Insumos"), ui.label)
    assert "text-right" in _cell(user, none.id, "Insumos").classes
    assert not _marked(user, f"job-supplies-info-{none.id}")

    assert _cell_text(user, failed.id, "Insumos") == "$ 800"
    assert _marked(user, f"job-supplies-info-{failed.id}")
    assert [_cell_text(user, failed.id, h) for h in ("2x", "3x", "4x")] == ["—"] * 3

    assert _cell_text(user, zero.id, "Insumos") == "$ 0"
    user.find(marker=f"job-supplies-info-{zero.id}").click()
    assert _dialog_rows(user) == [["Regalo", "3", "$ 0", "$ 0"]]
    assert _texts(_one(user, "supplies-total")) == ["Total", "$ 0"]
    assert _one(user, "supplies-part").text == "Gratis"


@pytest.mark.parametrize("close", ["close", "outside"])
async def test_dialog_closes_without_writing(user: User, db, engine, ana, e4_catalog, close):
    """AC-DSH-61 (supplies dialog): Esc, an outside click and **Cerrar** close it;
    nothing is written and no database call is made."""
    printer, filament, iman = e4_catalog
    job = _e4(db, printer, filament, iman)
    updated_at = db.scalar(select(PrintJob.updated_at).where(PrintJob.id == job.id))

    await _open(user)
    statements: list[str] = []

    def _record(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", _record)
    try:
        dialog = _one(user, "supplies-dialog")
        for _ in range(2):  # opening twice rebuilds the rows, never adds to them
            user.find(marker=f"job-supplies-info-{job.id}").click()
            assert dialog.value
            assert len(_dialog_rows(user)) == 2
            assert len(_marked(user, "supplies-total")) == 1
            if close == "close":
                user.find(marker="supplies-close").click()
            else:  # what Quasar sends for Esc / an outside click on a non-persistent dialog
                dialog.value = False
            assert not dialog.value
    finally:
        event.remove(engine, "before_cursor_execute", _record)
    assert statements == []
    db.expire_all()
    assert db.scalar(select(PrintJob.updated_at).where(PrintJob.id == job.id)) == updated_at
    assert "persistent" not in dialog.props
    assert "shake" not in {listener.type for listener in dialog._event_listeners.values()}


async def test_hide_supplies_persists(user: User, db, ana, e4_catalog):
    """AC-DSH-65: the `Insumos` checkbox sits between `Estado` and `Costo`; hiding it
    removes header, cells, icon and track; kept after reload and logout + login."""
    printer, filament, iman = e4_catalog
    job = _e4(db, printer, filament, iman)

    await _open(user)
    keys = [c.key for c in column_prefs.HIDEABLE]
    assert keys[keys.index("status") + 1 : keys.index("status") + 3] == ["supplies", "cost"]
    assert _check(user, "supplies").text == "Insumos"
    full = _one(user, "job-list")._style["grid-template-columns"]
    assert "--jl-track-supplies" in full

    _check(user, "supplies").value = False
    assert "Insumos" not in _headers(user)
    assert not _marked(user, f"job-supplies-info-{job.id}")
    (row,) = user.find(marker=f"job-{job.id}").elements
    assert len(_cells(row)) == len(_header_cells(user)) == 14
    assert "$ 800" not in _texts(row)
    assert "--jl-track-supplies" not in _one(user, "job-list")._style["grid-template-columns"]
    assert _stored(ana.id) == {"hidden": ["supplies"]}

    await user.open("/")
    await user.should_see(marker="status-filter")
    assert "Insumos" not in _headers(user)
    assert _check(user, "supplies").value is False

    user.find(messages.NAV_LOGOUT).click()
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    await _open(user)
    assert "Insumos" not in _headers(user)
    assert not _marked(user, f"job-supplies-info-{job.id}")

    _check(user, "supplies").value = True
    assert "Insumos" in _headers(user)
    assert _marked(user, f"job-supplies-info-{job.id}")


async def test_entry_from_before_d27(user: User, db, ana, e4_catalog):
    """AC-DSH-66: `{"hidden": ["x2"], "widths": {"part": 300}}` still applies and shows `Insumos`."""
    printer, filament, iman = e4_catalog
    job = _e4(db, printer, filament, iman)
    nicegui_app.storage.general[column_prefs.STORAGE_KEY] = {
        str(ana.id): {"hidden": ["x2"], "widths": {"part": 300}}
    }

    await _open(user)
    headers = _headers(user)
    assert "2x" not in headers
    assert "Insumos" in headers
    assert _check(user, "supplies").value is True
    assert _check(user, "x2").value is False
    template = _one(user, "job-list")._style["grid-template-columns"]
    assert "var(--jl-track-part, minmax(min-content, 300px))" in template
    assert "var(--jl-track-supplies, auto)" in template
    assert _cell_text(user, job.id, "Insumos") == "$ 800"


async def test_resize_supplies(user: User, db, ana, e4_catalog):
    """AC-DSH-67: the `Insumos` handle stores its width under `supplies`; kept after a
    reload; **Restablecer columnas** clears it."""
    printer, filament, iman = e4_catalog
    _e4(db, printer, filament, iman)

    await _open(user)
    handle = _one(user, "job-list-resize-supplies")
    header = next(c for c in _header_cells(user) if getattr(c, "text", None) == "Insumos")
    assert handle in header.descendants()
    assert column_prefs.RESIZABLE["supplies"].min_width == 40
    user.find(marker="job-list-resize-supplies").trigger(
        "pointerdown", {"column": "supplies", "width": 95.4}
    )
    assert _stored(ana.id) == {"hidden": [], "widths": {"supplies": 95}}

    await user.open("/")
    await user.should_see(marker="status-filter")
    template = _one(user, "job-list")._style["grid-template-columns"]
    assert "var(--jl-track-supplies, minmax(min-content, 95px))" in template
    assert _one(user, "job-list")._style["--jl-w-supplies"] == "95px"

    user.find(marker="job-list-resize-supplies").trigger(
        "pointerdown", {"column": "supplies", "width": 5000}
    )
    assert _stored(ana.id)["widths"] == {"supplies": 600}

    user.find(marker="job-columns-reset").click()
    assert _stored(ana.id) is None
    template = _one(user, "job-list")._style["grid-template-columns"]
    assert "var(--jl-track-supplies, auto)" in template
    assert "--jl-w-supplies" not in _one(user, "job-list")._style


async def test_dialog_rows_helper_uses_position_and_snapshots():
    """`supply_dialog_rows()` sorts by `position` and formats quantity and costs."""
    rows = dashboard.supply_dialog_rows(
        [
            PrintJobSupply(position=1, name_snapshot="Caja", quantity=1, unit_cost_snapshot=500),
            PrintJobSupply(
                position=0, name_snapshot="Imán 10 mm", quantity=2, unit_cost_snapshot=150
            ),
            PrintJobSupply(
                position=2, name_snapshot="Tornillo", quantity=100, unit_cost_snapshot=12000
            ),
        ]
    )
    assert rows == [
        ("Imán 10 mm", "2", "$ 150", "$ 300"),
        ("Caja", "1", "$ 500", "$ 500"),
        ("Tornillo", "100", "$ 12.000", "$ 1.200.000"),
    ]
