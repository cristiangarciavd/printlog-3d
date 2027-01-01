"""The job list's D31 filters, sort, pager and remembered prefs under the `User` fixture (#137).

AC-DSH-81 to AC-DSH-94. Controls are changed by setting the element's value
(what the browser sends after its debounce); a date is applied by triggering
`blur`; the bulk button's click carries the `Buscar pieza` text the browser
holds (`trigger("click", text)`).
"""

import asyncio
from datetime import timedelta

import pytest
from nicegui import app as nicegui_app
from nicegui import ui
from nicegui.testing import User

from printlog.models import Printer
from printlog.services import clock
from printlog.services import user as user_service
from printlog.ui import column_prefs, dashboard, messages
from tests.helpers import ANA_PASSWORD, log_in
from tests.ui.test_dashboard import BASE, _catalogs, _job, _line, _seed

pytestmark = pytest.mark.asyncio

RETRIES = 50
BOB_PASSWORD = "secreto-de-bob"


def _printer(db, name: str, active: bool = True) -> Printer:
    printer = Printer(
        name=name,
        power_watts=150,
        spare_parts_cost=500000,
        useful_life_hours=5000,
        is_active=active,
        created_at=clock.now(),
    )
    db.add(printer)
    db.commit()
    return printer


def _jobs(db, printer, filament, n: int, **values):
    """`n` jobs, one day apart (the first is the newest)."""
    return _seed(
        db, *(_job(printer, filament, printed_at=BASE - timedelta(days=i), **values) for i in range(n))
    )


async def _open(user: User, username: str = "ana", password: str = ANA_PASSWORD) -> None:
    await log_in(user, username, password)
    await user.open("/")
    await user.should_see(marker="status-filter")


def _all(user: User, marker: str) -> list[ui.element]:
    return [e for e in user.current_layout.descendants() if marker in e._markers]


def _el(user: User, marker: str) -> ui.element:
    """The element with `marker`, visible or not."""
    (element,) = _all(user, marker)
    return element


def _shown(element: ui.element) -> bool:
    """Visible itself and in every ancestor."""
    while element is not None:
        if not element.visible:
            return False
        element = element.parent_slot.parent if element.parent_slot else None
    return True


def _row_ids(user: User) -> list[int]:
    found = _all(user, "job-list")
    if not found:
        return []
    return [
        int(next(m for m in e._markers if m.startswith("job-") and m != "job-row")[4:])
        for e in found[0].descendants()
        if "job-row" in e._markers
    ]


def _range(user: User) -> str:
    return _el(user, "job-list-range").text


def _pager(user: User) -> ui.pagination:
    return _el(user, "job-list-pager")


async def _page(user: User, page: int) -> None:
    _pager(user).value = page
    await asyncio.sleep(0)


def _stored(user_id: int) -> dict:
    return nicegui_app.storage.general.get(column_prefs.STORAGE_KEY, {}).get(str(user_id), {})


async def _log_out(user: User) -> None:
    user.find(messages.NAV_LOGOUT).click()
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)


async def _notified(user: User, text: str) -> None:
    await user.should_see(text, retries=RETRIES)


# --- AC-DSH-81, 82, 83 (pager and which page) ---


async def test_pager_filter_and_bulk_scope(user: User, db, ana):
    """AC-DSH-81."""
    other, filament = _catalogs(db)
    p1 = _printer(db, "P1")
    for i in range(23):
        _seed(db, _job(p1 if i < 12 else other, filament, printed_at=BASE - timedelta(days=i)))

    await _open(user)
    assert _range(user) == "1–10 de 23"
    assert _shown(_pager(user)) and _pager(user).max == 3
    assert _el(user, "job-list-page-size").value == 10
    await _page(user, 2)
    _el(user, "job-list-printer").value = p1.id
    assert _pager(user).value == 1 and _range(user) == "1–10 de 12"
    await _page(user, 2)
    assert _range(user) == "11–12 de 12"
    user.find(marker="recalculate-all").click()
    await user.should_see(marker="recalculate-confirm")
    assert _el(user, "recalculate-title").text == "¿Recalcular 12 trabajos con los precios actuales?"
    assert _el(user, "recalculate-filters").text == "Filtros: Impresora P1"
    user.find(marker="recalculate-confirm").click()
    await _notified(user, "Se recalcularon 12 trabajos.")
    assert _pager(user).value == 2 and _range(user) == "11–12 de 12"
    assert _el(user, "job-list-printer").value == p1.id


async def test_delete_on_last_page_one_query(user: User, db, ana, monkeypatch):
    """AC-DSH-82: never an empty page; one `list_jobs` call (setting the pager does not re-run it)."""
    printer, filament = _catalogs(db)
    jobs = _jobs(db, printer, filament, 11)
    await _open(user)
    await _page(user, 2)
    assert _row_ids(user) == [jobs[-1].id]
    calls = []
    real = dashboard.job_service.list_jobs

    def spy(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(dashboard.job_service, "list_jobs", spy)
    user.find(marker=f"job-{jobs[-1].id}-delete").click()
    user.find(marker="delete-confirm").click()
    await _notified(user, messages.JOB_DELETED)
    assert len(_row_ids(user)) == 10
    assert _range(user) == "1–10 de 10"
    assert not _pager(user).visible
    assert len(calls) == 1


async def test_which_page_after_changes(user: User, db, ana):
    """AC-DSH-83: sort, size and search go to page 1."""
    printer, filament = _catalogs(db)
    _jobs(db, printer, filament, 23)
    await _open(user)
    await _page(user, 3)
    _el(user, "job-list-sort").value = "total_cost"
    assert _pager(user).value == 1
    await _page(user, 3)
    _el(user, "job-list-page-size").value = 25
    assert _range(user) == "1–23 de 23" and not _pager(user).visible
    _el(user, "job-list-page-size").value = 10
    await _page(user, 3)
    _el(user, "job-list-search").value = "sop"
    assert _pager(user).value == 1 and _range(user) == "1–10 de 23"


async def _create(user: User, part: str, date_text: str) -> None:
    user.find(marker="new-job").click()
    await user.should_see(messages.JOB_GRAMS)
    for field, text in (("part_name", part), ("grams-0", "10"), ("time-hours", "1"), ("date", date_text)):
        user.find(marker=f"job-{field}").clear().type(text)
    user.find(marker="job-save").click()


async def test_created_job_opens_its_page(user: User, db, ana):
    """AC-DSH-83: the 15th newest opens page 2; one the filters hide: page 1 and its notify."""
    printer, filament = _catalogs(db)
    _jobs(db, printer, filament, 23)  # BASE is 01/03/2026 12:00 UTC
    await _open(user)
    await _create(user, "Nueva", "16/02/2026")  # after the 14th (16/02 09:00 local), before the 15th
    await _notified(user, messages.JOB_CREATED)
    assert _pager(user).value == 2
    rows = _row_ids(user)
    new_id = max(rows + [0])
    assert rows.index(new_id) == 4  # the 15th row overall

    _el(user, "job-list-search").value = "soporte"
    await _create(user, "Oculta", "01/03/2026")
    await _notified(user, messages.JOB_CREATED_HIDDEN)
    assert _pager(user).value == 1


# --- AC-DSH-84, 85 ---


async def test_no_results_state(user: User, db, ana):
    """AC-DSH-84."""
    printer, filament = _catalogs(db)
    jobs = _jobs(db, printer, filament, 3)
    await _open(user)
    _el(user, "job-list-search").value = "xyz"
    await user.should_see(messages.NO_FILTERED_JOBS)
    assert _shown(_el(user, "job-list-no-results"))
    assert _shown(_el(user, "job-list-search"))
    assert not _shown(_el(user, "job-list-range"))
    visible_new = [e for m in ("new-job", "new-job-empty") for e in _all(user, m) if e.visible]
    assert len(visible_new) == 1
    user.find(marker="job-list-no-results").click()
    await user.should_not_see(messages.NO_FILTERED_JOBS)
    assert sorted(_row_ids(user)) == sorted(j.id for j in jobs)
    assert _el(user, "status-filter").value == dashboard.ALL
    assert _el(user, "job-list-search").value == ""


async def test_sort_headers_and_select(user: User, db, ana):
    """AC-DSH-85."""
    printer, filament = _catalogs(db)
    cheap, dear, mid = _seed(
        db,
        _job(printer, filament, part_name="Beta", production_cost=100, printed_at=BASE),
        _job(printer, filament, part_name="Alfa", production_cost=900, printed_at=BASE - timedelta(days=1)),
        _job(printer, filament, part_name="Gamma", production_cost=500, printed_at=BASE - timedelta(days=2)),
    )
    await _open(user)
    assert _row_ids(user) == [cheap.id, dear.id, mid.id]
    user.find(marker="job-list-sort-header-total_cost").click()
    assert _row_ids(user) == [dear.id, mid.id, cheap.id]
    assert _el(user, "job-list-sort-direction").props["icon"] == "arrow_downward"
    (arrow,) = _all(user, "job-list-sort-arrow")
    assert arrow in _el(user, "job-list-sort-header-total_cost").descendants()
    user.find(marker="job-list-sort-header-total_cost").click()
    assert _row_ids(user) == [cheap.id, mid.id, dear.id]
    assert _el(user, "job-list-sort-direction").props["aria-label"] == messages.SORT_ASCENDING
    user.find(marker="job-list-sort-header-part_name").click()
    assert _row_ids(user) == [dear.id, cheap.id, mid.id]
    assert _el(user, "job-list-sort").value == "part_name"
    # A drag of the `Pieza` handle does not change the sort.
    user.find(marker="job-list-resize-part").trigger("pointerdown", {"column": "part", "width": 300})
    assert _row_ids(user) == [dear.id, cheap.id, mid.id]
    assert _el(user, "job-list-resize-part").props["onclick"] == "event.stopPropagation()"
    # A hidden column can still be the sort.
    _el(user, "job-column-cost").value = False
    _el(user, "job-list-sort").value = "total_cost"
    assert _row_ids(user) == [dear.id, mid.id, cheap.id]
    assert not _all(user, "job-list-sort-header-total_cost")
    user.find(marker="job-list-sort-direction").click()
    assert _row_ids(user) == [cheap.id, mid.id, dear.id]


# --- AC-DSH-86, 87, 91 (remembered prefs, badge) ---


async def test_prefs_remembered_per_user(user: User, db, ana):
    """AC-DSH-86."""
    printer, filament = _catalogs(db)
    _seed(
        db,
        *(
            _job(printer, filament, status="FAILED", part_name=f"Soporte {i}", production_cost=100 + i,
                 printed_at=BASE.replace(month=12, day=10) - timedelta(hours=i))
            for i in range(30)
        ),
    )
    bob = user_service.create_user(db, "bob", BOB_PASSWORD)
    await _open(user)
    _el(user, "status-filter").value = "FAILED"
    _el(user, "job-list-search").value = "soporte"
    _el(user, "job-list-date-from").value = "01/12/2026"
    user.find(marker="job-list-date-from").trigger("blur")
    _el(user, "job-list-sort").value = "total_cost"
    user.find(marker="job-list-sort-direction").click()
    _el(user, "job-list-page-size").value = 25
    await _page(user, 2)
    assert _range(user) == "26–30 de 30"

    await user.open("/")
    await user.should_see(marker="status-filter")
    assert _el(user, "status-filter").value == "FAILED"
    assert _el(user, "job-list-search").value == "soporte"
    assert _el(user, "job-list-date-from").value == "01/12/2026"
    assert _el(user, "job-list-sort").value == "total_cost"
    assert _el(user, "job-list-sort-direction").props["icon"] == "arrow_upward"
    assert _el(user, "job-list-page-size").value == 25
    assert _pager(user).value == 1
    assert _shown(_el(user, "job-list-filters-active"))

    _el(user, "job-column-grams").value = False
    user.find(marker="job-list-resize-part").trigger("pointerdown", {"column": "part", "width": 300})
    entry = _stored(ana.id)
    assert entry["hidden"] == ["grams"] and entry["widths"] == {"part": 300}
    assert entry["filters"]["status"] == "FAILED" and entry["filters"]["date_from"] == "2026-12-01"
    assert entry["sort"] == {"key": "total_cost", "descending": False}
    assert entry["page_size"] == 25

    await _log_out(user)
    await log_in(user, "bob", BOB_PASSWORD)
    await user.open("/")
    await user.should_see(marker="status-filter")
    assert _el(user, "status-filter").value == dashboard.ALL
    assert _el(user, "job-list-page-size").value == 10
    assert not _el(user, "job-list-filters-active").visible
    assert _stored(bob.id) == {}

    await _log_out(user)
    await _open(user)
    assert _el(user, "status-filter").value == "FAILED"
    user.find(marker="job-columns-reset").click()
    entry = _stored(ana.id)
    assert "hidden" not in entry and "widths" not in entry
    assert entry["filters"]["part_name"] == "soporte" and entry["page_size"] == 25


async def test_stored_entries_checked_on_load(user: User, db, ana):
    """AC-DSH-87."""
    printer, filament = _catalogs(db)
    _seed(db, _job(printer, filament), _job(printer, filament, status="FAILED"))
    prefs = {str(ana.id): {"hidden": ["x2"], "widths": {"x4": 90}}}
    nicegui_app.storage.general[column_prefs.STORAGE_KEY] = prefs
    await _open(user)
    assert not _all(user, "job-column-x2") or _el(user, "job-column-x2").value is False
    assert _el(user, "status-filter").value == dashboard.ALL
    assert _el(user, "job-list-sort").value == "printed_at"
    assert _el(user, "job-list-page-size").value == 10
    assert not _el(user, "job-list-filters-active").visible

    nicegui_app.storage.general[column_prefs.STORAGE_KEY] = {
        str(ana.id): {
            "page_size": 7,
            "sort": {"key": "notes"},
            "filters": {"status": "OK", "printer_id": 999, "date_from": "31/12"},
        }
    }
    await user.open("/")
    await user.should_see(marker="status-filter")
    assert _el(user, "status-filter").value == "OK"
    assert _el(user, "job-list-printer").value == dashboard.ALL
    assert _el(user, "job-list-date-from").value == ""
    assert _el(user, "job-list-sort").value == "printed_at"
    assert _el(user, "job-list-page-size").value == 10
    assert len(_row_ids(user)) == 1


async def test_clear_filters_and_badge(user: User, db, ana):
    """AC-DSH-91."""
    printer, filament = _catalogs(db)
    _seed(db, _job(printer, filament), _job(printer, filament, status="FAILED"))
    await _open(user)
    assert not _el(user, "job-list-clear-filters").enabled
    assert not _el(user, "job-list-filters-active").visible

    nicegui_app.storage.general[column_prefs.STORAGE_KEY] = {
        str(ana.id): {"filters": {"status": "FAILED"}}
    }
    await user.open("/")
    await user.should_see(marker="status-filter")
    assert _el(user, "job-list-clear-filters").enabled
    assert _el(user, "job-list-filters-active").visible
    assert _el(user, "job-list-filters-active").text == messages.FILTERS_ACTIVE
    user.find(marker="job-list-clear-filters").click()
    assert len(_row_ids(user)) == 2
    assert not _el(user, "job-list-filters-active").visible
    assert _stored(ana.id)["filters"]["status"] is None


# --- AC-DSH-88, 89, 90 (dates and bulk scope) ---


async def test_date_input_validation(user: User, db, ana):
    """AC-DSH-88."""
    printer, filament = _catalogs(db)
    jobs = _jobs(db, printer, filament, 3)
    await _open(user)
    date_from = _el(user, "job-list-date-from")
    date_from.value = "01/1"
    assert date_from.error is None
    date_from.value = "31/02/2026"
    user.find(marker="job-list-date-from").trigger("blur")
    assert date_from.error == messages.INVALID_DATE
    assert len(_row_ids(user)) == 3
    assert _stored(ana.id).get("filters", {}).get("date_from") is None
    date_from.value = "28/02/2026"
    user.find(marker="job-list-date-from").trigger("keydown.enter")
    assert date_from.error is None
    assert _row_ids(user) == [jobs[0].id, jobs[1].id]  # 01/03 and 28/02
    date_from.value = ""
    assert date_from.error is None
    assert len(_row_ids(user)) == 3
    assert _stored(ana.id)["filters"]["date_from"] is None


async def test_invalid_date_disables_bulk(user: User, db, ana):
    """AC-DSH-89."""
    printer, filament = _catalogs(db)
    _jobs(db, printer, filament, 2)
    await _open(user)
    date_to = _el(user, "job-list-date-to")
    date_to.value = "31/02/2026"
    user.find(marker="job-list-date-to").trigger("blur")
    assert not _el(user, "recalculate-all").enabled
    assert _el(user, "recalculate-all-tooltip").text == messages.RECALCULATE_FIX_DATE
    date_to.value = "31/03/2026"
    user.find(marker="job-list-date-to").trigger("blur")
    assert _el(user, "recalculate-all").enabled
    assert not _all(user, "recalculate-all-tooltip")


async def test_bulk_applies_pending_search(user: User, db, ana):
    """AC-DSH-90."""
    printer, filament = _catalogs(db)
    _seed(
        db,
        *(_job(printer, filament, part_name=name) for name in ("Soporte", "soporte b", "Eje", "Tapa", "Caja")),
    )
    await _open(user)
    user.find(marker="recalculate-all").click()
    await user.should_see(marker="recalculate-confirm")
    assert _el(user, "recalculate-filters").text == "Todos los trabajos."
    user.find(marker="recalculate-cancel").click()
    # The browser still waits for the debounce: the click carries the text.
    user.find(marker="recalculate-all").trigger("click", "soporte")
    await user.should_see("¿Recalcular 2 trabajos con los precios actuales?")
    assert _el(user, "recalculate-filters").text == "Filtros: pieza «soporte»"
    assert _el(user, "job-list-search").value == "soporte"
    assert len(_row_ids(user)) == 2


# --- AC-DSH-92, 93, 94 ---


async def test_filter_options_refresh(user: User, db, ana):
    """AC-DSH-92."""
    a1, filament = _catalogs(db)
    a1.name = "A1"
    db.commit()
    a1_off = _printer(db, "A1", active=False)
    x1 = _printer(db, "X1")
    pla, extra = _seed(db, _job(a1, filament), _job(a1, filament, part_name="Extra"))
    await _open(user)
    options = _el(user, "job-list-printer").options
    assert options == {
        dashboard.ALL: "Todas",
        a1.id: f"A1 (#{a1.id})",
        x1.id: "X1",
        a1_off.id: f"A1 (#{a1_off.id})",
    }
    petg = _job(a1, filament, lines=[_line(filament, filament_material_snapshot="PETG")])
    _seed(db, petg)
    user.find(marker=f"job-{extra.id}-delete").click()
    user.find(marker="delete-confirm").click()
    await _notified(user, messages.JOB_DELETED)
    assert "petg" in _el(user, "job-list-material").options

    _el(user, "job-list-material").value = "pla"
    assert _row_ids(user) == [pla.id]
    user.find(marker=f"job-{pla.id}-delete").click()
    user.find(marker="delete-confirm").click()
    await user.should_see(messages.NO_FILTERED_JOBS, retries=RETRIES)
    assert _el(user, "job-list-material").value == "pla"
    assert "pla" in _el(user, "job-list-material").options

    await user.open("/")
    await user.should_see(marker="status-filter")
    assert _el(user, "job-list-material").value == dashboard.ALL
    assert _row_ids(user) == [petg.id]


async def test_row_recalculation_and_not_found_keep_page(user: User, db, ana):
    """AC-DSH-93."""
    printer, filament = _catalogs(db)
    jobs = _jobs(db, printer, filament, 23)
    await _open(user)
    await _page(user, 2)
    shown = _row_ids(user)
    user.find(marker=f"job-{shown[0]}-recalculate").click()
    for _ in range(RETRIES):
        if {messages.JOB_PRICES_UPDATED, messages.JOB_ALREADY_CURRENT} & set(user.notify.messages):
            break
        await asyncio.sleep(0.05)
    else:
        raise AssertionError("no row recalculation notify")
    assert _pager(user).value == 2
    gone = next(j for j in jobs if j.id == shown[1])
    db.delete(gone)
    db.commit()
    user.find(marker=f"job-{gone.id}-edit").click()
    await _notified(user, messages.NOT_FOUND)
    assert _pager(user).value == 2
    assert gone.id not in _row_ids(user)


async def test_pager_with_2000_jobs(user: User, db, ana):
    """AC-DSH-94."""
    printer, filament = _catalogs(db)
    _seed(db, *(_job(printer, filament, printed_at=BASE - timedelta(minutes=i)) for i in range(2000)))
    await _open(user)
    _el(user, "job-list-page-size").value = 50
    assert _pager(user).max == 40
    await _page(user, 20)
    assert _range(user) == "951–1.000 de 2.000"
    assert len(_row_ids(user)) == 50
    pager = _pager(user)
    assert str(pager.props["max-pages"]) == "7"
    assert pager.props["direction-links"] is True
    assert pager.props["boundary-links"] is True
