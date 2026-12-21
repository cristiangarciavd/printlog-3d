"""`/catalogs` tabs, paging and filters under the `User` fixture (D31, #138).

AC-CAT-43, 46-52. The filters and the pager are changed by setting the
element's value (what the browser sends); the tabs by clicking them.
"""

import pytest
from nicegui import app as nicegui_app
from nicegui import ui
from nicegui.testing import User

from printlog.models import Filament, Printer, Supply
from printlog.services import clock
from printlog.services import user as user_service
from printlog.ui import catalogs, catalogs_prefs, messages
from tests.helpers import ANA_PASSWORD, log_in

pytestmark = pytest.mark.asyncio

RETRIES = 50
BOB_PASSWORD = "secreto-de-bob"


def _add(db, item):
    db.add(item)
    db.commit()
    return item


def _printer(db, name, active=True) -> Printer:
    return _add(
        db,
        Printer(
            name=name,
            power_watts=150,
            spare_parts_cost=300000,
            useful_life_hours=5000,
            is_active=active,
            created_at=clock.now(),
        ),
    )


def _filament(db, material="PLA", color="Rojo", brand="Printalot", active=True) -> Filament:
    return _add(
        db,
        Filament(
            material=material, color=color, brand=brand, price_per_kg=20000, is_active=active, created_at=clock.now()
        ),
    )


def _supply(db, name, active=True) -> Supply:
    return _add(db, Supply(name=name, unit_cost=150, is_active=active, created_at=clock.now()))


@pytest.fixture
def replaced(monkeypatch) -> list[str]:
    """The URLs `ui.navigate.history.replace()` was called with."""
    calls: list[str] = []
    monkeypatch.setattr(ui.navigate.history, "replace", calls.append)
    return calls


async def _open(user: User, path: str = catalogs.CATALOGS_PATH) -> None:
    await user.open(path)
    await user.should_see(messages.CATALOGS_HINT)


async def _log_in_and_open(user: User, path: str = catalogs.CATALOGS_PATH) -> None:
    await log_in(user, "ana", ANA_PASSWORD)
    await _open(user, path)


def _one(user: User, marker: str):
    """The element with `marker`, shown or hidden (`user.find` skips hidden ones)."""
    (element,) = [e for e in user.client.elements.values() if marker in e._markers]
    return element


def _rows(user: User, key: str) -> list[str]:
    """The first cell text of each shown row."""
    table = _one(user, f"{key}-table")
    return [
        e.default_slot.children[0].text for e in table.descendants() if f"{key}-row" in e._markers
    ]


def _tab(user: User) -> str:
    return _one(user, "catalogs-tabs").value


def _stored(user_id: int) -> dict | None:
    return nicegui_app.storage.general.get(catalogs_prefs.STORAGE_KEY, {}).get(str(user_id))


async def test_page_sizes_and_ranges(user: User, db, ana):
    """AC-CAT-43."""
    for n in range(1, 7):
        _printer(db, f"Impresora {n}")
    _printer(db, "Apagada", active=False)
    for n in range(18):
        _filament(db, color=f"Color {n:02}")
    for n in range(16):
        _supply(db, f"Insumo {n:02}")

    await _log_in_and_open(user)
    assert _rows(user, "printer") == [f"Impresora {n}" for n in range(1, 6)]
    assert _one(user, "printers-range").text == "1–5 de 7"
    assert _one(user, "printers-pager").visible
    _one(user, "printers-pager").value = 2
    assert _rows(user, "printer") == ["Impresora 6", "Apagada"]
    assert _one(user, "printers-range").text == "6–7 de 7"

    user.find(marker="catalogs-tab-filaments").click()
    assert len(_rows(user, "filament")) == 15
    assert _one(user, "filaments-range").text == "1–15 de 18"
    user.find(marker="catalogs-tab-supplies").click()
    assert len(_rows(user, "supply")) == 15
    assert _one(user, "supplies-range").text == "1–15 de 16"
    _one(user, "supplies-pager").value = 2
    assert _rows(user, "supply") == ["Insumo 15"]


async def _create_printer(user: User, name: str) -> None:
    user.find(marker="printer-new").click()
    user.find(marker="printer-name").clear().type(name)
    user.find(marker="printer-power_watts").clear().type("150")
    user.find(marker="printer-spare_parts_cost").clear().type("300000")
    user.find(marker="printer-save").click()
    await user.should_see(messages.PRINTER_SAVED, retries=RETRIES)


async def test_which_page_after_deactivate_and_create(user: User, db, ana):
    """AC-CAT-46."""
    printers = [_printer(db, f"Impresora {n}") for n in range(1, 7)]
    await _log_in_and_open(user)
    _one(user, "printers-status").value = "active"
    _one(user, "printers-pager").value = 2
    assert _rows(user, "printer") == ["Impresora 6"]

    user.find(marker=f"printer-{printers[-1].id}-toggle").click()
    await user.should_see(messages.PRINTER_DEACTIVATED, retries=RETRIES)
    assert _one(user, "printers-pager").value == 1
    assert "Impresora 6" not in _rows(user, "printer")
    assert not _one(user, "printers-pager").visible

    await _create_printer(user, "Zeta")
    assert _one(user, "printers-pager").value == 2
    assert _rows(user, "printer") == ["Zeta"]

    _one(user, "printers-search").value = "zeta"
    await _create_printer(user, "Alfa")
    assert _rows(user, "printer") == ["Zeta"]
    assert _one(user, "printers-pager").value == 1


async def test_no_results_and_empty_catalog(user: User, db, ana):
    """AC-CAT-47."""
    _supply(db, "Imán")
    _supply(db, "Lija")
    await _log_in_and_open(user, f"{catalogs.CATALOGS_PATH}?tab=supplies")
    assert not _one(user, "supplies-clear-filters").enabled
    _one(user, "supplies-search").value = "zzz"
    assert _one(user, "supplies-clear-filters").enabled
    await user.should_see(messages.NO_MATCHING_SUPPLIES)
    await user.should_see(marker="supplies-search")
    await user.should_not_see(marker="supplies-range")

    user.find(marker="supplies-clear-filters").click()
    assert _rows(user, "supply") == ["Imán", "Lija"]
    assert _one(user, "supplies-search").value == ""

    user.find(marker="catalogs-tab-variables").click()
    await user.should_see(messages.NO_PRINTERS)
    await user.should_not_see(marker="printers-search")
    await user.should_not_see(marker="printers-range")


async def test_tabs_open_and_are_remembered(user: User, db, ana, replaced):
    """AC-CAT-48."""
    user_service.create_user(db, "bob", BOB_PASSWORD)
    await _log_in_and_open(user)
    assert _tab(user) == "variables"
    panel = _one(user, "catalogs-panel-variables")
    order = [m for e in panel.descendants() for m in e._markers if m in ("variables-kwh_cost", "printer-table")]
    assert order == ["variables-kwh_cost", "printer-table"]
    assert replaced == []

    user.find(marker="catalogs-tab-filaments").click()
    assert _stored(ana.id) == {"tab": "filaments"}
    await _open(user)
    assert _tab(user) == "filaments"

    await _open(user, f"{catalogs.CATALOGS_PATH}?tab=supplies")
    assert _tab(user) == "supplies"
    assert replaced == [catalogs.CATALOGS_PATH]
    user.find(marker="catalogs-tab-filaments").click()
    await _open(user)
    assert _tab(user) == "filaments"

    await _open(user, f"{catalogs.CATALOGS_PATH}?tab=foo")
    assert _tab(user) == "filaments"
    assert _stored(ana.id)["tab"] == "filaments"

    user.find(messages.NAV_LOGOUT).click()
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    await log_in(user, "bob", BOB_PASSWORD)
    await _open(user)
    assert _tab(user) == "variables"


async def test_tab_change_keeps_state(user: User, db, ana, monkeypatch):
    """AC-CAT-49."""
    for n in range(17):
        _filament(db, color=f"Color {n:02}")
    _filament(db, material="PETG", color="Negro")
    await _log_in_and_open(user)
    user.find(marker="variables-error_margin_percent").clear().type("20")
    user.find(marker="catalogs-tab-filaments").click()
    _one(user, "filaments-material").value = "pla"
    _one(user, "filaments-pager").value = 2
    assert _one(user, "filaments-range").text == "16–17 de 17"

    loads = []
    real_load = catalogs.Catalog.load_rows
    monkeypatch.setattr(catalogs.Catalog, "load_rows", lambda self: loads.append(self.key) or real_load(self))
    for key in ("supplies", "filaments", "variables", "filaments"):
        user.find(marker=f"catalogs-tab-{key}").click()
    assert _one(user, "filaments-material").value == "pla"
    assert _one(user, "filaments-pager").value == 2
    assert _one(user, "variables-error_margin_percent").value == "20"
    assert _one(user, "variables-save").enabled
    assert loads == []
    assert user.notify.messages == []


async def test_tabs_behind_a_guarded_modal(user: User, db, ana):
    """AC-CAT-50: the D17 guard applies; the tab does not change."""
    printer = _printer(db, "Prusa")
    await _log_in_and_open(user)
    user.find(marker=f"printer-{printer.id}-edit").click()
    user.find(marker="printer-name").clear().type("Prusa MK4")
    user.find(marker="printer-dialog").trigger("shake")
    assert _one(user, "printer-discard").value
    assert _one(user, "printer-dialog").value
    assert _tab(user) == "variables"


async def test_go_to_catalogs_opens_the_missing_tab(user: User, db, ana, replaced):
    """AC-CAT-51."""
    nicegui_app.storage.general[catalogs_prefs.STORAGE_KEY] = {str(ana.id): {"tab": "supplies"}}
    _filament(db)
    await log_in(user, "ana", ANA_PASSWORD)
    user.find(marker="go-to-catalogs").click()
    await user.should_see(messages.CATALOGS_HINT, retries=RETRIES)
    assert _tab(user) == "variables"
    assert _stored(ana.id)["tab"] == "variables"
    assert replaced == [catalogs.CATALOGS_PATH]

    _printer(db, "Prusa")
    filament = db.query(Filament).one()
    filament.is_active = False
    db.commit()
    await user.open("/")
    await user.should_see(messages.NO_ACTIVE_CATALOG)
    user.find(marker="go-to-catalogs").click()
    await user.should_see(messages.CATALOGS_HINT, retries=RETRIES)
    assert _tab(user) == "filaments"
    assert replaced == [catalogs.CATALOGS_PATH] * 2


async def test_filters_remembered_per_user(user: User, db, ana):
    """AC-CAT-52."""
    carla = user_service.create_user(db, "carla", BOB_PASSWORD)
    _printer(db, "Prusa")
    _printer(db, "Ender", active=False)
    _filament(db, material="PLA Silk", color="Dorado")
    _filament(db, material="PLA", color="Rojo")
    nicegui_app.storage.general[catalogs_prefs.STORAGE_KEY] = {
        str(carla.id): {
            "printers": {"status": "x"},
            "tab": 5,
            "filaments": {"material_key": "nylon", "text": 5},
        }
    }

    await _log_in_and_open(user)
    _one(user, "printers-status").value = "inactive"
    _one(user, "filaments-search").value = "silk"
    assert _rows(user, "printer") == ["Ender"]
    await _open(user)
    assert _one(user, "printers-status").value == "inactive"
    assert _one(user, "filaments-search").value == "silk"
    assert _rows(user, "printer") == ["Ender"]
    assert _rows(user, "filament") == ["PLA Silk"]
    assert _one(user, "printers-pager").value == 1
    assert _stored(ana.id) == {
        "printers": {"text": "", "status": "inactive"},
        "filaments": {"text": "silk", "status": "all", "material_key": None},
    }

    user.find(messages.NAV_LOGOUT).click()
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    await log_in(user, "carla", BOB_PASSWORD)
    await _open(user)
    assert _tab(user) == "variables"
    assert _one(user, "printers-status").value == "all"
    assert _one(user, "filaments-material").value == catalogs.ALL_MATERIALS
    assert _one(user, "filaments-search").value == ""
    assert len(_rows(user, "printer")) == 2
