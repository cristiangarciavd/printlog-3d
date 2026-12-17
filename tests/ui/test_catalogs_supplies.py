"""The `Insumos` section of `/catalogs` under the `User` fixture (D27).

AC-CAT-30 to AC-CAT-36 (AC-CAT-33: the list half; the select half is #97's).
Markers follow `tests/ui/test_catalogs.py`: rows `supply-row supply-{id}`,
buttons `supply-{id}-edit` / `-toggle`, inputs `supply-name` / `supply-unit_cost`.
"""

import asyncio
from datetime import timedelta

import pytest
from nicegui import ui
from nicegui.testing import User

from printlog.models import Filament, Printer, Supply
from printlog.services import clock
from printlog.services import supply as supply_service
from printlog.ui import catalogs, messages
from tests.helpers import ANA_PASSWORD, log_in
from tests.ui.test_catalogs import (
    RETRIES,
    _confirm_open,
    _dialog_open,
    _error,
    _open_catalogs,
    _row,
    _rows,
    _save_enabled,
    _shake,
    _should_notify,
    _type,
    _value,
    _wait_closed,
)

pytestmark = pytest.mark.asyncio

KEY = "supply"


def _supply(db, name="Imán 10 mm", unit_cost=150, active=True) -> Supply:
    supply = Supply(name=name, unit_cost=unit_cost, is_active=active, created_at=clock.now())
    db.add(supply)
    db.commit()
    return supply


def _supplies(db, **kwargs) -> list[Supply]:
    db.expire_all()
    return supply_service.list_supplies(db, **kwargs)


def _cell_classes(user: User, item_id: int) -> list[list[str]]:
    (row,) = user.find(marker=f"{KEY}-{item_id}").elements
    return [list(child.classes) for child in row.default_slot.children]


async def test_section_order_and_empty_catalog(user: User, ana):
    # AC-CAT-34: empty message in the table area; the section is below Filamentos
    await _open_catalogs(user)
    await user.should_see(messages.SUPPLIES_TITLE)
    await user.should_see(messages.NO_SUPPLIES)
    await user.should_see(messages.NEW_SUPPLY)
    (table,) = user.find(marker=f"{KEY}-table").elements
    assert [e.text for e in table.descendants() if isinstance(e, ui.label)] == [messages.NO_SUPPLIES]
    titles = [
        e.text
        for e in user.current_layout.descendants()
        if isinstance(e, ui.label) and "text-h6" in e.classes and e.text
    ]
    assert titles[:4] == [
        messages.VARIABLES_TITLE,  # D30, #121: Variables is the first section
        messages.PRINTERS_TITLE,
        messages.FILAMENTS_TITLE,
        messages.SUPPLIES_TITLE,
    ]
    # **Nuevo insumo** still works on the empty catalog
    user.find(marker=f"{KEY}-new").click()
    assert _dialog_open(user, KEY)
    await user.should_see(kind=ui.label, content=messages.NEW_SUPPLY)


async def test_create_supply_ac_cat_30(user: User, db, ana):
    # AC-CAT-30
    await _open_catalogs(user)
    user.find(marker=f"{KEY}-new").click()
    await user.should_see(messages.SUPPLY_UNIT_COST)
    _type(user, KEY, "name", "Imán 10 mm")
    _type(user, KEY, "unit_cost", "150")
    await user.should_see("= $ 150")
    user.find(marker=f"{KEY}-save").click()
    await _should_notify(user, messages.SUPPLY_SAVED)
    await _wait_closed(user, KEY)
    assert _rows(user, KEY) == [["Imán 10 mm", "$ 150", "activo", "Editar", "Desactivar"]]
    (supply,) = _supplies(db)
    assert (supply.name, supply.unit_cost, supply.is_active) == ("Imán 10 mm", 150, True)
    await user.should_not_see(messages.NO_SUPPLIES)


async def test_headers_and_right_aligned_cost(user: User, db, ana):
    supply = _supply(db, "Caja", 1500)
    await _open_catalogs(user)
    await user.should_see(kind=ui.label, content=messages.HEADER_UNIT_COST)
    (table,) = user.find(marker=f"{KEY}-table").elements
    headers = [e for e in table.descendants() if isinstance(e, ui.label) and "text-weight-bold" in e.classes]
    assert [h.text for h in headers] == ["Nombre", "Costo unitario", "Estado", "Acciones"]
    assert "text-right" in headers[1].classes
    assert "text-right" not in headers[0].classes
    assert _row(user, KEY, supply.id)[:2] == ["Caja", "$ 1.500"]
    name_cell, cost_cell = _cell_classes(user, supply.id)[:2]
    assert "text-right" in cost_cell and "text-right" not in name_cell


async def test_cost_with_thousands_and_decimal_rounds_up(user: User, db, ana):
    # AC-CAT-31 (UI): `1.500,4` saves 1501
    await _open_catalogs(user)
    user.find(marker=f"{KEY}-new").click()
    _type(user, KEY, "name", "Caja")
    _type(user, KEY, "unit_cost", "1.500,4")
    await user.should_see("= $ 1.501")
    user.find(marker=f"{KEY}-save").click()
    await _should_notify(user, messages.SUPPLY_SAVED)
    assert [s.unit_cost for s in _supplies(db)] == [1501]


async def test_zero_cost_is_valid(user: User, db, ana):
    await _open_catalogs(user)
    user.find(marker=f"{KEY}-new").click()
    _type(user, KEY, "name", "Tornillo")
    _type(user, KEY, "unit_cost", "0")
    user.find(marker=f"{KEY}-save").click()
    await _should_notify(user, messages.SUPPLY_SAVED)
    assert _rows(user, KEY) == [["Tornillo", "$ 0", "activo", "Editar", "Desactivar"]]


@pytest.mark.parametrize(
    ("name", "cost", "errors"),
    [
        ("   ", "150", {"name": "Completá este campo."}),
        ("x" * 101, "150", {"name": "Máximo 100 caracteres."}),
        ("Caja", "-1", {"unit_cost": "No puede ser negativo."}),
        ("Caja", "1.000.001", {"unit_cost": "El máximo es $ 1.000.000."}),
        ("Caja", "27.32", {"unit_cost": messages.DECIMAL_COMMA}),
        ("", "", {"name": "Completá este campo.", "unit_cost": messages.INVALID_NUMBER}),
    ],
)
async def test_inline_errors(user: User, db, ana, name, cost, errors):
    # AC-CAT-31 (UI)
    await _open_catalogs(user)
    user.find(marker=f"{KEY}-new").click()
    _type(user, KEY, "name", name)
    _type(user, KEY, "unit_cost", cost)
    user.find(marker=f"{KEY}-save").click()
    await user.should_see(next(iter(errors.values())))
    for field in ("name", "unit_cost"):
        assert _error(user, KEY, field) == errors.get(field)
    assert _dialog_open(user, KEY)
    assert _supplies(db) == []


async def test_deactivate_edit_inactive_and_reactivate(user: User, db, ana):
    # AC-CAT-32
    iman = _supply(db, "Imán 10 mm", 150)
    caja = _supply(db, "Caja", 300)
    await _open_catalogs(user)
    assert [r[0] for r in _rows(user, KEY)] == ["Caja", "Imán 10 mm"]

    user.find(marker=f"{KEY}-{caja.id}-toggle").click()
    await _should_notify(user, messages.SUPPLY_DEACTIVATED)
    assert _rows(user, KEY) == [
        ["Imán 10 mm", "$ 150", "activo", "Editar", "Desactivar"],
        ["Caja", "$ 300", "inactivo", "Editar", "Reactivar"],
    ]
    assert all("text-grey-6" in classes for classes in _cell_classes(user, caja.id)[:2])
    assert [s.id for s in _supplies(db, active_only=True)] == [iman.id]

    # Deactivating again (another tab already did it) is a no-op with no error
    supply_service.deactivate_supply(db, caja.id)
    assert [s.id for s in _supplies(db, active_only=True)] == [iman.id]

    # Editing an inactive supply keeps it inactive
    user.find(marker=f"{KEY}-{caja.id}-edit").click()
    await user.should_see(kind=ui.label, content=messages.EDIT_SUPPLY)
    assert (_value(user, KEY, "name"), _value(user, KEY, "unit_cost")) == ("Caja", "300")
    _type(user, KEY, "unit_cost", "350")
    user.find(marker=f"{KEY}-save").click()
    await _should_notify(user, messages.SUPPLY_SAVED)
    assert _rows(user, KEY)[-1] == ["Caja", "$ 350", "inactivo", "Editar", "Reactivar"]
    stored = [s for s in _supplies(db) if s.id == caja.id][0]
    assert (stored.is_active, stored.unit_cost) == (False, 350)

    user.find(marker=f"{KEY}-{caja.id}-toggle").click()
    await _should_notify(user, messages.SUPPLY_REACTIVATED)
    assert _row(user, KEY, caja.id)[-3:] == ["activo", "Editar", "Desactivar"]
    assert [s.id for s in _supplies(db, active_only=True)] == [caja.id, iman.id]


async def test_list_order_ac_cat_33(user: User, db, ana):
    # AC-CAT-33 (list half)
    _supply(db, "Iman")
    _supply(db, "imán")
    _supply(db, "Caja")
    await _open_catalogs(user)
    assert [r[0] for r in _rows(user, KEY)] == ["Caja", "Iman", "imán"]


async def test_esc_on_dirty_new_supply_asks(user: User, db, ana):
    # AC-CAT-35 (D17)
    await _open_catalogs(user)
    user.find(marker=f"{KEY}-new").click()
    _type(user, KEY, "name", "Caja")
    _shake(user, KEY)
    assert _dialog_open(user, KEY) and _confirm_open(user, KEY)
    await user.should_see(messages.DISCARD_TITLE)
    user.find(marker=f"{KEY}-discard-keep").click()
    assert _dialog_open(user, KEY) and _value(user, KEY, "name") == "Caja"
    user.find(marker=f"{KEY}-cancel").click()
    user.find(marker=f"{KEY}-discard-discard").click()
    assert not _dialog_open(user, KEY)
    assert _supplies(db) == []


async def test_untouched_modal_closes_at_once(user: User, ana):
    await _open_catalogs(user)
    user.find(marker=f"{KEY}-new").click()
    _shake(user, KEY)
    assert not _dialog_open(user, KEY) and not _confirm_open(user, KEY)
    (dialog,) = user.find(marker=f"{KEY}-dialog").elements
    assert dialog.props.get("persistent") is True


async def test_edit_save_disabled_until_a_change(user: User, db, ana):
    # AC-CAT-35 (D20)
    supply = _supply(db, "Caja", 1500)
    await _open_catalogs(user)
    user.find(marker=f"{KEY}-{supply.id}-edit").click()
    assert _value(user, KEY, "unit_cost") == "1.500"
    assert not _save_enabled(user, KEY)
    user.find(marker=f"{KEY}-save").click()  # ignored: disabled
    await asyncio.sleep(0.1)
    assert _dialog_open(user, KEY)
    for field in ("name", "unit_cost"):
        opened = _value(user, KEY, field)
        _type(user, KEY, field, opened + "1")
        assert _save_enabled(user, KEY), field
        _type(user, KEY, field, opened)
        assert not _save_enabled(user, KEY), field
    _type(user, KEY, "unit_cost", "1500")  # another text, the same value: a no-op save
    assert _save_enabled(user, KEY)
    user.find(marker=f"{KEY}-save").click()
    await _wait_closed(user, KEY)
    assert user.notify.messages == []
    # The create modal keeps **Guardar** enabled
    user.find(marker=f"{KEY}-new").click()
    assert _save_enabled(user, KEY)


async def test_expired_session_on_save_redirects_to_login(user: User, db, ana, monkeypatch):
    # AC-CAT-35: expired session
    await _open_catalogs(user)
    user.find(marker=f"{KEY}-new").click()
    _type(user, KEY, "name", "Caja")
    _type(user, KEY, "unit_cost", "300")
    later = clock.now() + timedelta(days=2)
    monkeypatch.setattr(clock, "now", lambda: later)
    user.find(marker=f"{KEY}-save").click()
    await _should_notify(user, messages.SESSION_EXPIRED)
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    assert _supplies(db) == []


async def test_not_found_on_edit(user: User, db, ana):
    supply = _supply(db, "Caja")
    await _open_catalogs(user)
    user.find(marker=f"{KEY}-{supply.id}-edit").click()
    db.delete(db.get(Supply, supply.id))
    db.commit()
    _type(user, KEY, "name", "Caja grande")
    user.find(marker=f"{KEY}-save").click()
    await _should_notify(user, messages.NOT_FOUND)
    assert not _dialog_open(user, KEY)
    await user.should_see(messages.NO_SUPPLIES)


async def test_supplies_section_uses_the_generic_catalog():
    assert catalogs.CATALOGS[-1] is catalogs.SUPPLIES
    assert [f.name for f in catalogs.SUPPLIES.fields] == ["name", "unit_cost"]


async def test_no_supplies_does_not_block_the_dashboard(user: User, db, ana):
    # AC-CAT-36: supplies are optional
    db.add(Printer(name="Bambu Lab A1", power_watts=150, spare_parts_cost=500000, useful_life_hours=5000, created_at=clock.now()))
    db.add(
        Filament(
            material="PLA", color="Negro", brand="Grilon3", price_per_kg=20000, created_at=clock.now()
        )
    )
    db.commit()
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open("/")
    await user.should_see(messages.NO_JOBS)
    await user.should_not_see(messages.NO_ACTIVE_CATALOG)
    new_job = [e for e in user.current_layout.descendants() if "new-job" in e._markers]
    assert new_job and all(b.enabled for b in new_job)
