"""Resizable job list column widths on `/` (decision D24, #76).

AC-DSH-48 to AC-DSH-55 (AC-DSH-56 is manual). Each resizable header has a
drag handle (`job-list-resize-{key}`); the browser sends `{column, width}`
once on release (simulated here with `trigger("pointerdown", payload)`, the
event the handle's Python handler listens to), and the width is kept per
user in `app.storage.general` (`ui/column_prefs.py`).
"""

import pytest
from nicegui import app as nicegui_app
from nicegui.testing import User

from printlog.services import print_job as job_service
from printlog.services import user as user_service
from printlog.ui import auth_guard, column_prefs, messages
from tests.helpers import log_in
from tests.ui.test_dashboard import _header_cells, _marked, _one, _open
from tests.ui.test_job_columns import BOB_PASSWORD, RETRIES, _check, _seed_example, _stored

pytestmark = pytest.mark.asyncio

RESIZABLE = ["date", "part", "printer", "filament", "grams", "duration", "status"]
RESIZABLE += ["supplies", "cost", "x2", "x3", "x4", "x5"]


def _template(user: User) -> str:
    return _one(user, "job-list")._style["grid-template-columns"]


def _grid_style(user: User) -> dict[str, str]:
    return dict(_one(user, "job-list")._style)


def _drag(user: User, key: str, width: object) -> None:
    """The release of a drag on `key`'s handle, as the browser emits it."""
    user.find(marker=f"job-list-resize-{key}").trigger(
        "pointerdown", {"column": key, "width": width}
    )


async def test_handles(user: User, db, ana):
    """AC-DSH-48: a `col-resize` handle in each resizable header; none on thumbnail / `Acciones`."""
    _seed_example(db)

    await _open(user)
    header = _header_cells(user)
    assert [cell.text for cell in header[1:]][:-1] == [
        column_prefs.RESIZABLE[k].header for k in RESIZABLE
    ]
    for key in RESIZABLE:
        handle = _one(user, f"job-list-resize-{key}")
        assert handle._style["cursor"] == "col-resize"
        assert handle._style["position"] == "absolute"
        assert handle.parent_slot.parent in header  # inside its header cell, not a grid child
        (listener,) = handle._event_listeners.values()
        assert listener.type == "pointerdown"
        assert f'column: "{key}"' in listener.js_handler
        assert "pointerup" in listener.js_handler
        assert "pointermove" in listener.js_handler
    assert not [d for d in header[0].descendants() if any("resize" in m for m in d._markers)]
    assert not [d for d in header[-1].descendants() if any("resize" in m for m in d._markers)]
    # the default layout (#68) is unchanged
    assert _template(user) == column_prefs.grid_template(column_prefs.visible_columns([]))


async def test_resize_stores_and_applies(user: User, db, ana):
    """AC-DSH-49: a release stores the width for the user and the grid uses it."""
    _seed_example(db)

    await _open(user)
    _drag(user, "part", 333.4)
    _drag(user, "filament", 90)
    assert _stored(ana.id) == {"hidden": [], "widths": {"part": 333, "filament": 90}}
    assert "var(--jl-track-part, minmax(min-content, 333px))" in _template(user)
    assert "var(--jl-track-filament, minmax(min-content, 90px))" in _template(user)
    style = _grid_style(user)
    assert style["--jl-w-part"] == "333px"
    assert style["--jl-w-filament"] == "90px"
    # header min-width and text cell max-width follow the column's variable
    part_header = next(c for c in _header_cells(user) if getattr(c, "text", None) == "Pieza")
    assert part_header._style["min-width"] == "var(--jl-w-part, 0px)"
    part_cell = next(e for e in _one(user, "job-list").descendants() if getattr(e, "text", "") == "Soporte")
    assert part_cell._style["max-width"] == "var(--jl-w-part, 16rem)"
    assert part_cell._style["overflow-wrap"] == "break-word"


async def test_resize_clamps(user: User, db, ana):
    """AC-DSH-50: below the minimum or above 600 px is clamped."""
    _seed_example(db)

    await _open(user)
    _drag(user, "part", 10)
    _drag(user, "x2", 5)
    _drag(user, "printer", 4000)
    assert _stored(ana.id)["widths"] == {"part": 80, "printer": 600, "x2": 40}


async def test_resize_5x(user: User, db, ana):
    """AC-DSH-72: the `5x` width is stored under `x5`, clamped to 40 / 600 px."""
    _seed_example(db)

    await _open(user)
    _drag(user, "x5", 95)
    assert _stored(ana.id)["widths"] == {"x5": 95}
    assert "var(--jl-track-x5, minmax(min-content, 95px))" in _template(user)
    _drag(user, "x5", 3)
    assert _stored(ana.id)["widths"] == {"x5": 40}
    _drag(user, "x5", 5000)
    assert _stored(ana.id)["widths"] == {"x5": 600}


@pytest.mark.parametrize(
    "payload",
    [
        {"column": "bogus", "width": 200},
        {"column": "actions", "width": 200},
        {"column": "image", "width": 200},
        {"column": "part", "width": "200"},
        {"column": "part", "width": None},
        {"column": "part", "width": -200},
        {"column": "part", "width": 0},
        {"column": "part"},
        {},
        "part",
        [200],
    ],
)
async def test_invalid_payload_ignored(user: User, db, ana, payload):
    """AC-DSH-51: an invalid `{column, width}` is ignored: nothing stored, no error."""
    _seed_example(db)

    await _open(user)
    before = _template(user)
    user.find(marker="job-list-resize-part").trigger("pointerdown", payload)
    assert _stored(ana.id) is None
    assert _template(user) == before


async def test_widths_persist(user: User, db, ana):
    """AC-DSH-52: reload, logout + login keep the widths; another user sees the defaults."""
    _seed_example(db)
    bob = user_service.create_user(db, "bob", BOB_PASSWORD)
    default = column_prefs.grid_template(column_prefs.visible_columns([]))

    await _open(user)
    _drag(user, "part", 420)
    await user.open("/")
    await user.should_see(marker="status-filter")
    assert "minmax(min-content, 420px)" in _template(user)

    user.find(messages.NAV_LOGOUT).click()
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    await _open(user)
    assert "minmax(min-content, 420px)" in _template(user)

    user.find(messages.NAV_LOGOUT).click()
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    await log_in(user, "bob", BOB_PASSWORD)
    await user.open("/")
    await user.should_see(marker="status-filter")
    assert _template(user) == default
    assert _stored(bob.id) is None


async def test_reset_clears_widths(user: User, db, ana):
    """AC-DSH-53: **Restablecer columnas** also drops the widths (the #68 defaults)."""
    _seed_example(db)
    nicegui_app.storage.general[column_prefs.STORAGE_KEY] = {
        str(ana.id): {"hidden": [], "widths": {"part": 300, "x2": 90}}
    }

    await _open(user)
    assert "minmax(min-content, 300px)" in _template(user)
    user.find(marker="job-columns-reset").click()
    assert _template(user) == column_prefs.grid_template(column_prefs.visible_columns([]))
    assert "--jl-w-part" not in _grid_style(user)
    assert _stored(ana.id) is None
    _drag(user, "x3", 70)  # a later drag starts from the defaults
    assert _stored(ana.id) == {"hidden": [], "widths": {"x3": 70}}


async def test_hidden_column_keeps_width(user: User, db, ana):
    """AC-DSH-54: hiding and showing a column keeps its width; widths survive a hide."""
    _seed_example(db)

    await _open(user)
    _drag(user, "filament", 150)
    _check(user, "filament").value = False
    assert "jl-track-filament" not in _template(user)
    assert _stored(ana.id) == {"hidden": ["filament"], "widths": {"filament": 150}}
    _drag(user, "part", 200)  # a drag keeps the hidden columns
    assert _stored(ana.id) == {"hidden": ["filament"], "widths": {"filament": 150, "part": 200}}
    _check(user, "filament").value = True
    assert "var(--jl-track-filament, minmax(min-content, 150px))" in _template(user)
    assert _stored(ana.id) == {"hidden": [], "widths": {"filament": 150, "part": 200}}


async def test_resize_is_not_mutating(user: User, db, ana, monkeypatch):
    """AC-DSH-55: a resize reads no database and checks no session."""
    job = _seed_example(db)

    await _open(user)
    calls = []
    monkeypatch.setattr(job_service, "list_jobs", lambda *a, **k: calls.append(a) or [])
    monkeypatch.setattr(
        auth_guard, "check_current_session", lambda: pytest.fail("session checked")
    )
    _drag(user, "part", 250)
    assert calls == []
    assert _marked(user, f"job-{job.id}")
    assert _stored(ana.id)["widths"] == {"part": 250}
