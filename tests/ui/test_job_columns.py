"""The job list column picker on `/` (decision D24, #72).

AC-DSH-38 to AC-DSH-46 (AC-DSH-47 is manual). The gear `job-columns` opens a menu with one
checkbox per hideable column (`job-column-{key}`) and **Restablecer
columnas** (`job-columns-reset`); the choice is kept per user in
`app.storage.general` (`ui/column_prefs.py`).
"""

import pytest
from nicegui import app as nicegui_app
from nicegui import ui
from nicegui.testing import User

from printlog.services import print_job as job_service
from printlog.services import user as user_service
from printlog.ui import auth_guard, column_prefs, messages
from tests.helpers import ANA_PASSWORD, log_in
from tests.ui.test_dashboard import (
    _catalogs,
    _cells,
    _header_cells,
    _in_flow,
    _job,
    _marked,
    _one,
    _open,
    _seed,
    _set_filter,
)

pytestmark = pytest.mark.asyncio

RETRIES = 50
BOB_PASSWORD = "secreto-de-bob"
MENU = ["Fecha", "Impresora", "Filamento", "Gramos", "Duración", "Estado", "Insumos", "Costo", "2x", "3x", "4x", "5x"]
ALL_HEADERS = ["Fecha", "Pieza", "Impresora", "Filamento", "Gramos", "Duración", "Estado", "Insumos"]
ALL_HEADERS += ["Costo", "2x", "3x", "4x", "5x", "Acciones"]


def _seed_example(db):
    """AC-DSH-08's job: `2x` shows `$ 1.400`."""
    printer, filament = _catalogs(db)
    (job,) = _seed(db, _job(printer, filament, price_2x=1400, price_3x=2000, price_4x=2700, price_5x=3300))
    return job


def _check(user: User, key: str) -> ui.checkbox:
    return _one(user, f"job-column-{key}")


def _headers(user: User) -> list[str]:
    """The visible header texts (the thumbnail's sr-only header excluded)."""
    return [cell.text for cell in _header_cells(user)[1:]]


def _row_cells(user: User, job_id: int) -> list[ui.element]:
    (row,) = user.find(marker=f"job-{job_id}").elements
    return _cells(row)


def _row_text(user: User, job_id: int, header: str) -> str:
    """The text of `job`'s cell under `header` (same index as in the header line)."""
    index = [getattr(cell, "text", None) for cell in _header_cells(user)].index(header)
    return _row_cells(user, job_id)[index].text


def _stored(user_id: int) -> object:
    return nicegui_app.storage.general.get(column_prefs.STORAGE_KEY, {}).get(str(user_id))


async def test_gear_and_menu(user: User, db, ana):
    """AC-DSH-38: gear after **Nueva impresión**, menu in list order, all checked; AC-DSH-40."""
    _seed_example(db)

    await _open(user)
    gear = _one(user, "job-columns")
    assert isinstance(gear, ui.button)
    assert gear.props["icon"] == "settings"
    assert gear.props["aria-label"] == messages.COLUMNS == "Columnas"
    toolbar = gear.parent_slot.parent
    tooltips = [
        e
        for e in toolbar.descendants()
        if isinstance(e, ui.tooltip) and e.props.get("target") == f"#{gear.html_id}"
    ]
    assert [t.text for t in tooltips] == ["Columnas"]
    # Rightmost: after **Nueva impresión**; only its own tooltip (no box) follows.
    siblings = list(toolbar.default_slot.children)
    assert siblings.index(gear) == siblings.index(_one(user, "new-job")) + 1
    assert siblings[siblings.index(gear) + 1 :] == tooltips

    (menu,) = [e for e in gear.descendants() if isinstance(e, ui.menu)]
    checks = [e for e in menu.descendants() if isinstance(e, ui.checkbox)]
    assert [c.text for c in checks] == MENU
    assert all(c.value is True for c in checks)
    # Thumbnail, `Pieza` and `Acciones` cannot be hidden.
    assert not {"Imagen", "Pieza", "Acciones"} & {c.text for c in checks}
    reset = _one(user, "job-columns-reset")
    assert reset in menu.descendants()
    assert reset.text == messages.RESET_COLUMNS == "Restablecer columnas"
    # The menu does not close on a checkbox click (no `menu_item`, no `auto-close`).
    assert not [e for e in menu.descendants() if isinstance(e, ui.menu_item)]
    assert "auto-close" not in menu.props


async def test_hide_2x_and_back(user: User, db, ana):
    """AC-DSH-39: unchecking `2x` drops header and cells at once; checking restores them."""
    job = _seed_example(db)

    await _open(user)
    await user.should_see("$ 1.400")
    _check(user, "x2").value = False
    await user.should_not_see("$ 1.400")
    assert _headers(user) == [h for h in ALL_HEADERS if h != "2x"]
    header, cells = _header_cells(user), _row_cells(user, job.id)
    assert len(header) == len(cells) == 14
    assert all(_in_flow(cell) for cell in header + cells)
    assert _row_text(user, job.id, "3x") == "$ 2.000"
    assert _row_text(user, job.id, "Costo") == "$ 500"
    template = _one(user, "job-list")._style["grid-template-columns"]
    expected = column_prefs.visible_columns(["x2"])
    assert len(expected) == 14
    assert template == column_prefs.grid_template(expected)

    _check(user, "x2").value = True
    await user.should_see("$ 1.400")
    assert _headers(user) == ALL_HEADERS
    assert _row_text(user, job.id, "2x") == "$ 1.400"
    assert len(_row_cells(user, job.id)) == 15


async def test_hide_5x_and_old_entry(user: User, db, ana):
    """AC-DSH-71: hiding `5x` drops header, cells and track, kept after reload; an entry
    stored before `5x` keeps `2x` hidden and `4x` at 90 px and shows `5x`."""
    job = _seed_example(db)

    await _open(user)
    await user.should_see("$ 3.300")
    _check(user, "x5").value = False
    await user.should_not_see("$ 3.300")
    assert _headers(user) == [h for h in ALL_HEADERS if h != "5x"]
    assert len(_header_cells(user)) == len(_row_cells(user, job.id)) == 14
    template = _one(user, "job-list")._style["grid-template-columns"]
    assert "--jl-track-x5" not in template
    assert _stored(ana.id) == {"hidden": ["x5"]}

    await user.open("/")
    await user.should_see(marker="status-filter")
    await user.should_not_see("$ 3.300")
    assert _check(user, "x5").value is False

    user.find(marker="job-columns-reset").click()
    await user.should_see("$ 3.300")
    assert _headers(user) == ALL_HEADERS

    nicegui_app.storage.general[column_prefs.STORAGE_KEY] = {
        str(ana.id): {"hidden": ["x2"], "widths": {"x4": 90}}
    }
    await user.open("/")
    await user.should_see("$ 3.300")
    assert _headers(user) == [h for h in ALL_HEADERS if h != "2x"]
    assert _row_text(user, job.id, "5x") == "$ 3.300"
    assert _check(user, "x5").value is True
    template = _one(user, "job-list")._style["grid-template-columns"]
    assert "var(--jl-track-x4, minmax(min-content, 90px))" in template
    assert "var(--jl-track-x5, auto)" in template


async def test_hide_every_column(user: User, db, ana):
    """AC-DSH-41: every hideable column hidden leaves thumbnail, `Pieza`, `Acciones` aligned."""
    job = _seed_example(db)

    await _open(user)
    for column in column_prefs.HIDEABLE:
        _check(user, column.key).value = False
    assert _headers(user) == ["Pieza", "Acciones"]
    cells = _row_cells(user, job.id)
    assert len(cells) == len(_header_cells(user)) == 3
    assert cells[0] is _one(user, f"job-{job.id}-thumb")
    assert cells[1].text == "Soporte"
    assert _one(user, f"job-{job.id}-edit") in cells[2].descendants()
    template = _one(user, "job-list")._style["grid-template-columns"]
    assert template == "48px var(--jl-track-part, minmax(min-content, 3fr)) auto"


async def test_choice_persists(user: User, db, ana):
    """AC-DSH-42: reload of `/`, filter change, a reload after an action, logout + login."""
    job = _seed_example(db)

    await _open(user)
    _check(user, "x2").value = False
    _check(user, "date").value = False
    assert _stored(ana.id) == {"hidden": ["date", "x2"]}

    await user.open("/")
    await user.should_see(marker="status-filter")
    await user.should_not_see("$ 1.400")
    assert _check(user, "x2").value is False
    assert _check(user, "x3").value is True
    assert "Fecha" not in _headers(user)

    _set_filter(user, "OK")
    await user.should_see(marker=f"job-{job.id}")
    assert "2x" not in _headers(user)

    user.find(marker=f"job-{job.id}-recalculate").click()
    await user.should_see(messages.JOB_PRICES_UPDATED, retries=RETRIES)
    assert "2x" not in _headers(user)

    user.find(messages.NAV_LOGOUT).click()
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    await _open(user)
    await user.should_not_see("$ 1.400")
    assert _check(user, "x2").value is False


async def test_other_user_starts_with_every_column(user: User, db, ana):
    """AC-DSH-42: another user does not get ana's choice."""
    _seed_example(db)
    bob = user_service.create_user(db, "bob", BOB_PASSWORD)

    await _open(user)
    _check(user, "x2").value = False
    user.find(messages.NAV_LOGOUT).click()
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)

    await log_in(user, "bob", BOB_PASSWORD)
    await user.open("/")
    await user.should_see("$ 1.400")
    assert _headers(user) == ALL_HEADERS
    assert _stored(bob.id) is None
    assert _stored(ana.id) == {"hidden": ["x2"]}


async def test_reset_columns(user: User, db, ana):
    """AC-DSH-43: **Restablecer columnas** shows every column and drops the stored entry."""
    job = _seed_example(db)
    nicegui_app.storage.general[column_prefs.STORAGE_KEY] = {
        str(ana.id): {"hidden": ["x2", "x3"], "widths": {"part": 300}},
        "999": {"hidden": ["x4"]},
    }

    await _open(user)
    await user.should_not_see("$ 1.400")
    user.find(marker="job-columns-reset").click()
    await user.should_see("$ 1.400")
    assert _headers(user) == ALL_HEADERS
    assert len(_row_cells(user, job.id)) == 15
    assert all(_check(user, c.key).value is True for c in column_prefs.HIDEABLE)
    assert _stored(ana.id) is None
    assert _stored(999) == {"hidden": ["x4"]}  # other users keep theirs

    await user.open("/")
    await user.should_see("$ 1.400")


@pytest.mark.parametrize(
    ("stored", "headers"),
    [
        ({"hidden": ["x2", "bogus", 3, "part", "actions", "image"]}, [h for h in ALL_HEADERS if h != "2x"]),
        ({"hidden": "x2"}, ALL_HEADERS),
        ({"hidden": None}, ALL_HEADERS),
        ("broken", ALL_HEADERS),
        (["x2"], ALL_HEADERS),
    ],
)
async def test_invalid_stored_entry(user: User, db, ana, stored, headers):
    """AC-DSH-44: unknown names dropped, a broken entry means the defaults; no error."""
    _seed_example(db)
    nicegui_app.storage.general[column_prefs.STORAGE_KEY] = {str(ana.id): stored}

    await _open(user)
    assert _headers(user) == headers
    _check(user, "x4").value = False  # a broken entry is replaced on the next change
    expected = ["x4"] if "2x" in headers else ["x2", "x4"]
    assert _stored(ana.id) == {"hidden": expected}


async def test_broken_store(user: User, db, ana):
    """AC-DSH-44: the whole store not being a mapping is ignored, then replaced."""
    _seed_example(db)
    nicegui_app.storage.general[column_prefs.STORAGE_KEY] = "broken"

    await _open(user)
    assert _headers(user) == ALL_HEADERS
    _check(user, "x2").value = False
    assert nicegui_app.storage.general[column_prefs.STORAGE_KEY] == {str(ana.id): {"hidden": ["x2"]}}


@pytest.mark.parametrize("state", ["no-jobs", "filtered", "no-catalog"])
async def test_gear_in_every_state(user: User, db, ana, state):
    """AC-DSH-45: the empty states are unchanged and the gear is shown in each."""
    if state == "no-catalog":
        printer, filament = _catalogs(db, printer_active=False)
        _seed(db, _job(printer, filament))
        text = messages.NO_ACTIVE_CATALOG
    elif state == "filtered":
        printer, filament = _catalogs(db)
        _seed(db, _job(printer, filament))
        text = messages.NO_FILTERED_JOBS
    else:
        _catalogs(db)
        text = messages.NO_JOBS

    await _open(user)
    if state == "filtered":
        _set_filter(user, "FAILED")
    await user.should_see(text)
    assert _one(user, "job-columns").visible
    _check(user, "x2").value = False
    await user.should_see(text)
    assert _one(user, "job-columns").visible


async def test_change_is_not_mutating(user: User, db, ana, monkeypatch):
    """AC-DSH-46: no database read or write, no session check: the last load is re-rendered."""
    job = _seed_example(db)

    await _open(user)
    calls = []
    monkeypatch.setattr(job_service, "list_jobs", lambda *a, **k: calls.append(a) or [])
    monkeypatch.setattr(
        auth_guard, "check_current_session", lambda: pytest.fail("session checked")
    )
    _check(user, "x2").value = False
    user.find(marker="job-columns-reset").click()
    _check(user, "cost").value = False
    assert calls == []
    assert _marked(user, f"job-{job.id}")
    assert "Costo" not in _headers(user)
