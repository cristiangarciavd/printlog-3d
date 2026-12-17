"""`/catalogs` under the `User` fixture (spec §5 `/catalogs`, §7 *UI tests*).

AC-CAT-01 (table part), 02, 10, 11, 15, 17, 20-29, 39, 40; AC-PRS-02 (catalog part),
04, 07; AC-ERR-02; AC-AUTH-16.

Rows are plain elements: each row is a `display: contents` wrapper marked
`{catalog}-row {catalog}-{id}`; its buttons are `{catalog}-{id}-edit` /
`-toggle`; modal inputs are `{catalog}-{field}`.
"""

import asyncio
import logging
import threading
from datetime import timedelta

import pytest
from nicegui import ui
from nicegui.testing import User

from printlog.models import Filament, Printer
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import printer as printer_service
from printlog.ui import catalogs, messages
from tests.helpers import ANA_PASSWORD, log_in

pytestmark = pytest.mark.asyncio

RETRIES = 50


def _printer(
    db, name="Prusa MK4", watts=150, wear=100, active=True, spare=None, life=5000
) -> Printer:
    """A printer; "wear `w`" means spare parts `w × 5000` and useful life `5000` h (D30)."""
    printer = Printer(
        name=name,
        power_watts=watts,
        spare_parts_cost=wear * 5000 if spare is None else spare,
        useful_life_hours=life,
        is_active=active,
        created_at=clock.now(),
    )
    db.add(printer)
    db.commit()
    return printer


def _filament(db, material="PLA", color="Negro", brand="Grilon3", price=20000, active=True) -> Filament:
    filament = Filament(
        material=material, color=color, brand=brand, price_per_kg=price, is_active=active, created_at=clock.now()
    )
    db.add(filament)
    db.commit()
    return filament


async def _open_catalogs(user: User) -> None:
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open(catalogs.CATALOGS_PATH)
    await user.should_see(messages.CATALOGS_HINT)


def _texts(element: ui.element) -> list[str]:
    return [t for e in element.descendants() if (t := getattr(e, "text", None))]


def _rows(user: User, key: str) -> list[list[str]]:
    """Cell texts of every row of a table, in display order."""
    (table,) = user.find(marker=f"{key}-table").elements
    return [_texts(e) for e in table.descendants() if f"{key}-row" in e._markers]


def _row(user: User, key: str, item_id: int) -> list[str]:
    (row,) = user.find(marker=f"{key}-{item_id}").elements
    return _texts(row)


def _dialog_open(user: User, key: str) -> bool:
    (dialog,) = user.find(marker=f"{key}-dialog").elements
    return dialog.value


def _confirm_open(user: User, key: str) -> bool:
    (dialog,) = user.find(marker=f"{key}-discard").elements
    return dialog.value


def _shake(user: User, key: str) -> None:
    """An outside click or Esc on a persistent dialog (Quasar emits `shake`)."""
    user.find(marker=f"{key}-dialog").trigger("shake")


def _type(user: User, key: str, field: str, text: str) -> None:
    user.find(marker=f"{key}-{field}").clear().type(text)


def _value(user: User, key: str, field: str) -> str:
    (element,) = user.find(marker=f"{key}-{field}").elements
    return element.value


def _error(user: User, key: str, field: str) -> str | None:
    (element,) = user.find(marker=f"{key}-{field}").elements
    return element.error


def _save_enabled(user: User, key: str) -> bool:
    """**Guardar**'s state (D20); `User.click()` ignores a disabled element."""
    (button,) = user.find(marker=f"{key}-save").elements
    return button.enabled


async def _should_notify(user: User, text: str) -> None:
    await user.should_see(text, retries=RETRIES)


def _printers(db, **kwargs) -> list[Printer]:
    db.expire_all()
    return printer_service.list_printers(db, **kwargs)


def _filaments(db, **kwargs) -> list[Filament]:
    db.expire_all()
    return filament_service.list_filaments(db, **kwargs)


async def test_page_layout_and_empty_catalogs(user: User, ana):
    # AC-CAT-21, header and titles
    await _open_catalogs(user)
    for text in (
        messages.NAV_JOBS,
        messages.NAV_LOGOUT,
        messages.PRINTERS_TITLE,
        messages.FILAMENTS_TITLE,
        messages.NO_PRINTERS,
        messages.NO_FILAMENTS,
        messages.NEW_PRINTER,
        messages.NEW_FILAMENT,
    ):
        await user.should_see(text)
    await user.should_see(kind=ui.label, content=messages.CATALOGS_AND_VARIABLES)
    await user.should_not_see(kind=ui.button, content=messages.EDIT)


async def test_catalogs_requires_a_session(user: User):
    await user.open(catalogs.CATALOGS_PATH)
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    await user.should_not_see(messages.CATALOGS_HINT)


async def test_one_empty_catalog_does_not_hide_the_other(user: User, db, ana):
    _filament(db)
    await _open_catalogs(user)
    await user.should_see(messages.NO_PRINTERS)
    await user.should_not_see(messages.NO_FILAMENTS)
    assert _rows(user, "filament") == [["PLA", "Negro", "Grilon3", "$ 20.000/kg", "activo", "Editar", "Desactivar"]]


async def test_tables_headers_cells_and_order(user: User, db, ana):
    # AC-CAT-20, AC-CAT-22 (view), AC-CAT-10 (view), AC-CAT-15
    _printer(db, "zeta", 1500, 100)
    _printer(db, "Alfa", 150, 2500, active=False)
    _printer(db, "Ánade", 200, 0)
    _filament(db, "PLA", "Negro", "Grilon3", 20000)
    _filament(db, "ABS", "Rojo", "Printalot", 1500, active=False)
    await _open_catalogs(user)
    for header in (
        "Nombre", "Potencia", "Repuestos", "Vida útil", "Desgaste", "Estado", "Acciones",
        "Material", "Color", "Marca", "Precio",
    ):
        await user.should_see(kind=ui.label, content=header)
    assert _rows(user, "printer") == [
        ["Ánade", "200 W", "$ 0", "5.000 h", "$ 0/h", "activo", "Editar", "Desactivar"],
        ["zeta", "1.500 W", "$ 500.000", "5.000 h", "$ 100/h", "activo", "Editar", "Desactivar"],
        ["Alfa", "150 W", "$ 12.500.000", "5.000 h", "$ 2.500/h", "inactivo", "Editar", "Reactivar"],
    ]
    assert _rows(user, "filament") == [
        ["PLA", "Negro", "Grilon3", "$ 20.000/kg", "activo", "Editar", "Desactivar"],
        ["ABS", "Rojo", "Printalot", "$ 1.500/kg", "inactivo", "Editar", "Reactivar"],
    ]
    await user.should_not_see("Eliminar")


async def test_create_printer_with_es_ar_values(user: User, db, ana):
    # AC-CAT-01 (table part), AC-PRS-04, AC-CAT-23
    await _open_catalogs(user)
    user.find(marker="printer-new").click()
    await user.should_see(kind=ui.label, content=messages.NEW_PRINTER)
    _type(user, "printer", "name", "Bambu Lab A1")
    _type(user, "printer", "power_watts", "1.500")
    _type(user, "printer", "spare_parts_cost", "500.000")
    await user.should_see("= 1.500 W")
    await user.should_see("= $ 500.000")
    await user.should_see("= 5.000 h")
    await user.should_see("Desgaste: $ 100 por hora.")
    user.find(marker="printer-save").click()
    await _should_notify(user, messages.PRINTER_SAVED)
    assert not _dialog_open(user, "printer")
    (printer,) = _printers(db, active_only=True)
    assert (printer.name, printer.power_watts, printer.spare_parts_cost, printer.useful_life_hours) == (
        "Bambu Lab A1", 1500, 500000, 5000
    )
    assert _rows(user, "printer") == [["Bambu Lab A1", "1.500 W", "$ 500.000", "5.000 h", "$ 100/h", "activo", "Editar", "Desactivar"]]


async def test_create_printer_ac_cat_01(user: User, db, ana):
    # AC-CAT-01: `Bambu Lab A1`, 150 W, wear 100
    await _open_catalogs(user)
    user.find(marker="printer-new").click()
    _type(user, "printer", "name", "Bambu Lab A1")
    _type(user, "printer", "power_watts", "150")
    _type(user, "printer", "spare_parts_cost", "500.000")
    user.find(marker="printer-save").click()
    await _should_notify(user, messages.PRINTER_SAVED)
    assert _rows(user, "printer") == [["Bambu Lab A1", "150 W", "$ 500.000", "5.000 h", "$ 100/h", "activo", "Editar", "Desactivar"]]
    assert [p.name for p in _printers(db, active_only=True)] == ["Bambu Lab A1"]


async def test_create_printer_at_maximum_power(user: User, db, ana):
    # AC-CAT-04 (D18): 10.000 W is the largest valid power
    await _open_catalogs(user)
    user.find(marker="printer-new").click()
    _type(user, "printer", "name", "Industrial")
    _type(user, "printer", "power_watts", "10.000")
    _type(user, "printer", "spare_parts_cost", "500.000")
    await user.should_see("= 10.000 W")
    user.find(marker="printer-save").click()
    await _should_notify(user, messages.PRINTER_SAVED)
    assert [p.power_watts for p in _printers(db, active_only=True)] == [10000]
    assert _rows(user, "printer") == [["Industrial", "10.000 W", "$ 500.000", "5.000 h", "$ 100/h", "activo", "Editar", "Desactivar"]]


async def test_create_filament_price_with_thousands(user: User, db, ana):
    # AC-PRS-04: `20.000` shows `= $ 20.000` and saves 20000
    await _open_catalogs(user)
    user.find(marker="filament-new").click()
    _type(user, "filament", "material", "PLA")
    _type(user, "filament", "color", "Negro")
    _type(user, "filament", "brand", "Grilon3")
    _type(user, "filament", "price_per_kg", "20.000")
    await user.should_see("= $ 20.000")
    user.find(marker="filament-save").click()
    await _should_notify(user, messages.FILAMENT_SAVED)
    (filament,) = _filaments(db)
    assert filament.price_per_kg == 20000


async def test_price_with_decimal_dot_is_rejected(user: User, db, ana):
    # AC-PRS-02 (catalog part)
    await _open_catalogs(user)
    user.find(marker="filament-new").click()
    _type(user, "filament", "material", "PLA")
    _type(user, "filament", "color", "Negro")
    _type(user, "filament", "brand", "Grilon3")
    _type(user, "filament", "price_per_kg", "27.32")
    (helper,) = user.find(marker="filament-price_per_kg-helper").elements
    assert helper.text == ""  # the Variables section shows its own `= $` helpers
    user.find(marker="filament-save").click()
    await user.should_see(messages.DECIMAL_COMMA)
    assert _dialog_open(user, "filament")
    assert _filaments(db) == []


async def test_inline_errors_all_at_once(user: User, db, ana):
    # AC-CAT-02, AC-PRS-07, AC-ERR-02
    await _open_catalogs(user)
    user.find(marker="printer-new").click()
    _type(user, "printer", "name", "   ")
    _type(user, "printer", "power_watts", "-5")
    _type(user, "printer", "spare_parts_cost", "27.3")
    user.find(marker="printer-save").click()
    await user.should_see(messages.REQUIRED)
    assert _error(user, "printer", "name") == "Completá este campo."
    assert _error(user, "printer", "power_watts") == "Tiene que ser al menos 1."
    assert _error(user, "printer", "spare_parts_cost") == messages.DECIMAL_COMMA
    assert _dialog_open(user, "printer")
    assert _value(user, "printer", "name") == "   "
    assert _printers(db) == []
    assert messages.PRINTER_SAVED not in user.notify.messages

    _type(user, "printer", "name", "Ender 3")
    _type(user, "printer", "power_watts", "10001")
    _type(user, "printer", "spare_parts_cost", "500.000")
    user.find(marker="printer-save").click()
    await user.should_see("El máximo es 10.000 W.")
    assert _error(user, "printer", "name") is None
    assert _error(user, "printer", "spare_parts_cost") is None
    assert _printers(db) == []


async def test_empty_number_is_a_parse_error(user: User, db, ana):
    await _open_catalogs(user)
    user.find(marker="printer-new").click()
    _type(user, "printer", "name", "Ender 3")
    user.find(marker="printer-save").click()
    await user.should_see(messages.INVALID_NUMBER)
    assert _error(user, "printer", "power_watts") == messages.INVALID_NUMBER
    assert _error(user, "printer", "spare_parts_cost") == messages.INVALID_NUMBER
    assert _error(user, "printer", "name") is None


async def test_cancel_writes_nothing_and_reopens_empty(user: User, db, ana):
    await _open_catalogs(user)
    user.find(marker="printer-new").click()
    _type(user, "printer", "name", "   ")
    _type(user, "printer", "power_watts", "abc")
    user.find(marker="printer-save").click()
    await user.should_see(messages.REQUIRED)
    user.find(marker="printer-cancel").click()
    assert _confirm_open(user, "printer")  # typed text: D17 asks first
    user.find(marker="printer-discard-discard").click()
    assert not _dialog_open(user, "printer")
    assert _printers(db) == []

    user.find(marker="printer-new").click()
    assert _dialog_open(user, "printer")
    for field in ("name", "power_watts", "spare_parts_cost"):
        assert _value(user, "printer", field) == ""
        assert _error(user, "printer", field) is None
    assert _value(user, "printer", "useful_life_hours") == "5.000"  # D30: the opening text


async def test_edit_opens_with_stored_values_and_no_change_is_a_no_op(user: User, db, ana):
    printer = _printer(db, "Prusa", 1500, 20000)
    await _open_catalogs(user)
    user.find(marker=f"printer-{printer.id}-edit").click()
    await user.should_see(kind=ui.label, content=messages.EDIT_PRINTER)
    assert _value(user, "printer", "name") == "Prusa"
    assert _value(user, "printer", "power_watts") == "1.500"
    assert _value(user, "printer", "spare_parts_cost") == "100.000.000"
    assert _value(user, "printer", "useful_life_hours") == "5.000"
    assert not _save_enabled(user, "printer")  # D20
    user.find(marker="printer-save").click()  # ignored: the button is disabled
    await asyncio.sleep(0.1)
    assert _dialog_open(user, "printer")
    _type(user, "printer", "name", "  Prusa ")  # another text, the same stored value
    assert _save_enabled(user, "printer")
    user.find(marker="printer-save").click()
    for _ in range(RETRIES):
        if not _dialog_open(user, "printer"):
            break
        await asyncio.sleep(0.01)
    assert not _dialog_open(user, "printer")
    assert user.notify.messages == []


async def test_edit_sends_only_changed_fields(user: User, db, ana, monkeypatch):
    filament = _filament(db, "PLA", "Negro", "Grilon3", 20000)
    sent = []
    real_save = catalogs._save_item

    def spy(catalog, item_id, payload):
        sent.append((item_id, payload.model_dump(exclude_unset=True)))
        return real_save(catalog, item_id, payload)

    monkeypatch.setattr(catalogs, "_save_item", spy)
    await _open_catalogs(user)
    user.find(marker=f"filament-{filament.id}-edit").click()
    _type(user, "filament", "price_per_kg", "21.000,4")
    await user.should_see("= $ 21.001")
    user.find(marker="filament-save").click()
    # AC-CAT-23 (edited filament)
    await _should_notify(user, messages.FILAMENT_SAVED)
    assert sent == [(filament.id, {"price_per_kg": 21001})]
    assert _row(user, "filament", filament.id)[3] == "$ 21.001/kg"


async def test_emptied_name_on_edit_is_rejected(user: User, db, ana):
    # Text fields are sent as typed, so an emptied name is not ignored.
    printer = _printer(db, "Prusa")
    await _open_catalogs(user)
    user.find(marker=f"printer-{printer.id}-edit").click()
    user.find(marker="printer-name").clear()
    user.find(marker="printer-save").click()
    await user.should_see(messages.REQUIRED)
    assert _dialog_open(user, "printer")
    assert [p.name for p in _printers(db)] == ["Prusa"]


async def test_deactivate_and_reactivate_printer(user: User, db, ana):
    # AC-CAT-22, AC-CAT-10, AC-CAT-11
    alfa = _printer(db, "Alfa")
    beta = _printer(db, "Beta")
    await _open_catalogs(user)
    assert _row(user, "printer", alfa.id)[-3:] == ["activo", "Editar", "Desactivar"]

    user.find(marker=f"printer-{alfa.id}-toggle").click()
    await _should_notify(user, messages.PRINTER_DEACTIVATED)
    assert [r[0] for r in _rows(user, "printer")] == ["Beta", "Alfa"]
    assert _row(user, "printer", alfa.id)[-3:] == ["inactivo", "Editar", "Reactivar"]
    assert [p.id for p in _printers(db, active_only=True)] == [beta.id]

    user.find(marker=f"printer-{alfa.id}-toggle").click()
    await _should_notify(user, messages.PRINTER_REACTIVATED)
    assert [r[0] for r in _rows(user, "printer")] == ["Alfa", "Beta"]
    assert _row(user, "printer", alfa.id)[-3:] == ["activo", "Editar", "Desactivar"]
    assert [p.id for p in _printers(db, active_only=True)] == [alfa.id, beta.id]


async def test_deactivate_and_reactivate_filament(user: User, db, ana):
    # AC-CAT-23 (reactivated filament), AC-CAT-10 / 11 for filaments
    filament = _filament(db, active=False)
    await _open_catalogs(user)
    user.find(marker=f"filament-{filament.id}-toggle").click()
    await _should_notify(user, messages.FILAMENT_REACTIVATED)
    assert _row(user, "filament", filament.id)[-3:] == ["activo", "Editar", "Desactivar"]
    user.find(marker=f"filament-{filament.id}-toggle").click()
    await _should_notify(user, messages.FILAMENT_DEACTIVATED)
    assert _filaments(db, active_only=True) == []


async def test_edit_inactive_printer_keeps_it_inactive(user: User, db, ana):
    # AC-CAT-17
    _printer(db, "Activa")
    inactive = _printer(db, "Apagada", wear=100, active=False)
    await _open_catalogs(user)
    user.find(marker=f"printer-{inactive.id}-edit").click()
    _type(user, "printer", "spare_parts_cost", "1.250.000")
    user.find(marker="printer-save").click()
    await _should_notify(user, messages.PRINTER_SAVED)
    assert _rows(user, "printer")[-1] == ["Apagada", "150 W", "$ 1.250.000", "5.000 h", "$ 250/h", "inactivo", "Editar", "Reactivar"]
    stored = [p for p in _printers(db) if p.id == inactive.id][0]
    assert (stored.is_active, stored.spare_parts_cost) == (False, 1250000)


async def test_deactivating_a_stale_row_still_notifies(user: User, db, ana):
    # D13
    printer = _printer(db, "Prusa")
    await _open_catalogs(user)
    printer_service.deactivate_printer(db, printer.id)  # another tab
    user.find(marker=f"printer-{printer.id}-toggle").click()
    await _should_notify(user, messages.PRINTER_DEACTIVATED)
    assert _row(user, "printer", printer.id)[-3:] == ["inactivo", "Editar", "Reactivar"]


async def test_not_found_on_toggle_and_on_edit(user: User, db, ana):
    printer = _printer(db, "Prusa")
    other = _printer(db, "Ender")
    await _open_catalogs(user)
    user.find(marker=f"printer-{other.id}-edit").click()
    db.delete(db.get(Printer, printer.id))
    db.delete(db.get(Printer, other.id))
    db.commit()

    _type(user, "printer", "name", "Ender 3")
    user.find(marker="printer-save").click()
    await _should_notify(user, messages.NOT_FOUND)
    assert not _dialog_open(user, "printer")
    await user.should_see(messages.NO_PRINTERS)


async def test_not_found_on_toggle(user: User, db, ana):
    printer = _printer(db, "Prusa")
    await _open_catalogs(user)
    db.delete(db.get(Printer, printer.id))
    db.commit()
    user.find(marker=f"printer-{printer.id}-toggle").click()
    await _should_notify(user, messages.NOT_FOUND)
    await user.should_see(messages.NO_PRINTERS)


async def test_unexpected_error_keeps_modal_open(user: User, db, ana, monkeypatch, caplog):
    def boom(*args):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(catalogs, "_save_item", boom)
    await _open_catalogs(user)
    user.find(marker="printer-new").click()
    _type(user, "printer", "name", "Ender 3")
    _type(user, "printer", "power_watts", "200")
    _type(user, "printer", "spare_parts_cost", "250.000")
    user.find(marker="printer-save").click()
    await _should_notify(user, messages.UNEXPECTED_ERROR)
    assert _dialog_open(user, "printer")
    assert _value(user, "printer", "name") == "Ender 3"
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert errors and errors[0].exc_info is not None
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs


async def test_failed_reload_shows_unexpected_error(user: User, db, ana, monkeypatch, caplog):
    printer = _printer(db, "Prusa")
    await _open_catalogs(user)

    def broken(_catalog):
        raise RuntimeError("read failed")

    monkeypatch.setattr(catalogs.Catalog, "load_rows", broken)
    user.find(marker=f"printer-{printer.id}-toggle").click()
    await _should_notify(user, messages.UNEXPECTED_ERROR)
    assert messages.PRINTER_DEACTIVATED not in user.notify.messages
    assert _printers(db, active_only=True) == []
    caplog.clear()


async def test_expired_session_blocks_reactivate(user: User, db, ana, monkeypatch):
    # AC-AUTH-16
    printer = _printer(db, "Prusa", active=False)
    await _open_catalogs(user)
    later = clock.now() + timedelta(days=2)
    monkeypatch.setattr(clock, "now", lambda: later)
    user.find(marker=f"printer-{printer.id}-toggle").click()
    await _should_notify(user, messages.SESSION_EXPIRED)
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    assert _printers(db, active_only=True) == []


async def test_long_values_wrap(user: User, db, ana):
    _printer(db, "x" * 100)
    _filament(db, "m" * 50)
    await _open_catalogs(user)
    await user.should_see("x" * 100)
    (table,) = user.find(marker="printer-table").elements
    assert "overflow-x-auto" in table.classes



# --- Unsaved changes (D17): AC-CAT-24 to AC-CAT-28 ---


async def test_dialogs_are_persistent(user: User, ana):
    await _open_catalogs(user)
    for key in ("printer", "filament"):
        (dialog,) = user.find(marker=f"{key}-dialog").elements
        assert dialog.props.get("persistent") is True
        (confirm,) = user.find(marker=f"{key}-discard").elements
        assert "persistent" not in confirm.props


@pytest.mark.parametrize("close", ["shake", "cancel"])
async def test_untouched_modal_closes_without_asking(user: User, ana, close):
    # AC-CAT-24 (outside click / Esc = shake; Cancelar)
    await _open_catalogs(user)
    user.find(marker="printer-new").click()
    assert _dialog_open(user, "printer")
    if close == "shake":
        _shake(user, "printer")
    else:
        user.find(marker="printer-cancel").click()
    assert not _dialog_open(user, "printer")
    assert not _confirm_open(user, "printer")


async def test_outside_click_with_changes_asks_and_keep_editing(user: User, db, ana):
    # AC-CAT-25
    await _open_catalogs(user)
    user.find(marker="filament-new").click()
    _type(user, "filament", "material", "PLA")
    _shake(user, "filament")
    assert _dialog_open(user, "filament")
    assert _confirm_open(user, "filament")
    await user.should_see(messages.DISCARD_TITLE)
    await user.should_see(messages.DISCARD_TEXT)
    # A second shake / Cancelar does not open a second confirmation
    _shake(user, "filament")
    user.find(marker="filament-cancel").click()
    assert len(user.find(marker="filament-discard").elements) == 1
    assert _confirm_open(user, "filament")

    user.find(marker="filament-discard-keep").click()
    assert not _confirm_open(user, "filament")
    assert _dialog_open(user, "filament")
    assert _value(user, "filament", "material") == "PLA"
    assert _filaments(db) == []


async def test_keep_editing_keeps_inline_errors(user: User, ana):
    await _open_catalogs(user)
    user.find(marker="printer-new").click()
    _type(user, "printer", "power_watts", "abc")
    user.find(marker="printer-save").click()
    await user.should_see(messages.REQUIRED)
    _shake(user, "printer")
    user.find(marker="printer-discard-keep").click()
    assert _dialog_open(user, "printer")
    assert _value(user, "printer", "power_watts") == "abc"
    assert _error(user, "printer", "name") == messages.REQUIRED
    assert _error(user, "printer", "power_watts") is not None


async def test_cancel_with_changes_then_discard(user: User, db, ana):
    # AC-CAT-26
    await _open_catalogs(user)
    user.find(marker="filament-new").click()
    _type(user, "filament", "material", "PLA")
    user.find(marker="filament-cancel").click()
    assert _dialog_open(user, "filament")
    assert _confirm_open(user, "filament")
    user.find(marker="filament-discard-discard").click()
    assert not _dialog_open(user, "filament")
    assert not _confirm_open(user, "filament")
    assert _filaments(db) == []
    assert user.notify.messages == []

    user.find(marker="filament-new").click()
    for field in ("material", "color", "brand", "price_per_kg"):
        assert _value(user, "filament", field) == ""
        assert _error(user, "filament", field) is None
    _shake(user, "filament")  # reopened and untouched: closes at once
    assert not _dialog_open(user, "filament")


async def test_edit_changed_back_is_not_a_change(user: User, db, ana):
    # AC-CAT-27
    printer = _printer(db, "Prusa", 1500, 20000)
    await _open_catalogs(user)
    user.find(marker=f"printer-{printer.id}-edit").click()
    _type(user, "printer", "power_watts", "1.600")
    _type(user, "printer", "power_watts", "1.500")
    user.find(marker="printer-cancel").click()
    assert not _dialog_open(user, "printer")
    assert not _confirm_open(user, "printer")

    user.find(marker=f"printer-{printer.id}-edit").click()
    _type(user, "printer", "power_watts", "1500")  # same number, other text: a change
    user.find(marker="printer-cancel").click()
    assert _dialog_open(user, "printer")
    assert _confirm_open(user, "printer")
    user.find(marker="printer-discard-discard").click()
    assert not _dialog_open(user, "printer")
    assert [p.power_watts for p in _printers(db)] == [1500]


async def test_added_space_is_a_change(user: User, db, ana):
    printer = _printer(db, "Prusa")
    await _open_catalogs(user)
    user.find(marker=f"printer-{printer.id}-edit").click()
    _type(user, "printer", "name", "Prusa ")
    _shake(user, "printer")
    assert _confirm_open(user, "printer")


async def _wait_closed(user: User, key: str) -> None:
    for _ in range(RETRIES):
        if not _dialog_open(user, key):
            break
        await asyncio.sleep(0.01)
    assert not _dialog_open(user, key)


async def test_saving_never_asks(user: User, db, ana):
    # AC-CAT-28: successful save, save after a change that parses to the stored value
    printer = _printer(db, "Prusa", 1500, 20000)
    await _open_catalogs(user)
    user.find(marker="printer-new").click()
    _type(user, "printer", "name", "Ender 3")
    _type(user, "printer", "power_watts", "200")
    _type(user, "printer", "spare_parts_cost", "250.000")
    user.find(marker="printer-save").click()
    await _should_notify(user, messages.PRINTER_SAVED)
    await _wait_closed(user, "printer")
    assert not _confirm_open(user, "printer")

    user.find(marker=f"printer-{printer.id}-edit").click()
    assert not _save_enabled(user, "printer")
    _type(user, "printer", "name", "  Prusa ")
    user.find(marker="printer-save").click()
    await _wait_closed(user, "printer")
    assert not _confirm_open(user, "printer")


async def test_not_found_save_never_asks(user: User, db, ana):
    # AC-CAT-28: not_found path
    printer = _printer(db, "Prusa")
    await _open_catalogs(user)
    user.find(marker=f"printer-{printer.id}-edit").click()
    db.delete(db.get(Printer, printer.id))
    db.commit()
    _type(user, "printer", "name", "Ender 3")
    user.find(marker="printer-save").click()
    await _should_notify(user, messages.NOT_FOUND)
    assert not _dialog_open(user, "printer")
    assert not _confirm_open(user, "printer")


async def test_save_with_errors_keeps_changes_unsaved(user: User, db, ana):
    # AC-CAT-28: inline errors keep the modal open; the changes still count
    await _open_catalogs(user)
    user.find(marker="filament-new").click()
    _type(user, "filament", "material", "PLA")
    user.find(marker="filament-save").click()
    await user.should_see(messages.REQUIRED)
    assert _dialog_open(user, "filament")
    _shake(user, "filament")
    assert _confirm_open(user, "filament")


async def test_discarding_works_with_an_expired_session(user: User, db, ana, monkeypatch):
    # Opening, Cancelar and the confirmation are not mutating
    await _open_catalogs(user)
    user.find(marker="filament-new").click()
    _type(user, "filament", "material", "PLA")
    later = clock.now() + timedelta(days=2)
    monkeypatch.setattr(clock, "now", lambda: later)
    user.find(marker="filament-cancel").click()
    user.find(marker="filament-discard-discard").click()
    assert not _dialog_open(user, "filament")
    assert user.notify.messages == []
    assert _filaments(db) == []


# --- Guardar disabled until something changes (D20): AC-CAT-29 ---


@pytest.mark.parametrize("key", ["printer", "filament"])
async def test_edit_save_follows_changes_and_create_is_enabled(user: User, db, ana, key):
    item = _printer(db, "Prusa", 1500, 20000) if key == "printer" else _filament(db)
    fields = (
        ("name", "power_watts", "spare_parts_cost", "useful_life_hours")
        if key == "printer"
        else ("material", "color", "brand", "price_per_kg")
    )
    await _open_catalogs(user)
    user.find(marker=f"{key}-{item.id}-edit").click()
    assert _dialog_open(user, key)
    assert not _save_enabled(user, key)
    for field in fields:
        opened = _value(user, key, field)
        _type(user, key, field, opened + "1")
        assert _save_enabled(user, key), field
        _type(user, key, field, opened)
        assert not _save_enabled(user, key), field
    _type(user, key, fields[0], _value(user, key, fields[0]) + " ")  # an added space
    assert _save_enabled(user, key)
    user.find(marker=f"{key}-cancel").click()
    user.find(marker=f"{key}-discard-discard").click()
    assert not _dialog_open(user, key)

    user.find(marker=f"{key}-new").click()
    assert _save_enabled(user, key)
    _type(user, key, fields[0], "x")
    _type(user, key, fields[0], "")
    assert _save_enabled(user, key)
    user.find(marker=f"{key}-save").click()
    await user.should_see(messages.REQUIRED)
    assert _dialog_open(user, key) and _save_enabled(user, key)


async def test_edit_save_enabled_again_after_errors(user: User, db, ana, monkeypatch, caplog):
    printer = _printer(db, "Prusa", 1500, 20000)
    await _open_catalogs(user)
    user.find(marker=f"printer-{printer.id}-edit").click()
    _type(user, "printer", "power_watts", "abc")
    user.find(marker="printer-save").click()
    for _ in range(RETRIES):
        if _error(user, "printer", "power_watts"):
            break
        await asyncio.sleep(0.01)
    assert _error(user, "printer", "power_watts")
    assert _dialog_open(user, "printer") and _save_enabled(user, "printer")

    def boom(*args):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(catalogs, "_save_item", boom)
    _type(user, "printer", "power_watts", "1.600")
    user.find(marker="printer-save").click()
    await _should_notify(user, messages.UNEXPECTED_ERROR)
    assert _dialog_open(user, "printer") and _save_enabled(user, "printer")
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs


async def test_edit_save_stays_disabled_while_in_flight(user: User, db, ana, monkeypatch):
    printer = _printer(db, "Prusa", 1500, 20000)
    started, release = threading.Event(), threading.Event()
    real_save = catalogs._save_item

    def slow(*args):
        started.set()
        release.wait(5)
        real_save(*args)

    monkeypatch.setattr(catalogs, "_save_item", slow)
    await _open_catalogs(user)
    user.find(marker=f"printer-{printer.id}-edit").click()
    _type(user, "printer", "name", "Prusa MK4")
    user.find(marker="printer-save").click()
    for _ in range(RETRIES):
        if started.is_set():
            break
        await asyncio.sleep(0.05)
    assert started.is_set()
    assert not _save_enabled(user, "printer")
    _type(user, "printer", "power_watts", "1.600")
    assert not _save_enabled(user, "printer")
    release.set()
    await _should_notify(user, messages.PRINTER_SAVED)


async def test_reopening_resets_the_save_button(user: User, db, ana):
    printer = _printer(db, "Prusa", 1500, 20000)
    gone = _printer(db, "Ender")
    await _open_catalogs(user)

    async def check_reopen() -> None:
        user.find(marker=f"printer-{printer.id}-edit").click()
        assert _dialog_open(user, "printer") and not _save_enabled(user, "printer")
        user.find(marker="printer-cancel").click()
        user.find(marker="printer-new").click()
        assert _dialog_open(user, "printer") and _save_enabled(user, "printer")
        user.find(marker="printer-cancel").click()
        assert not _dialog_open(user, "printer")

    # A successful save
    user.find(marker=f"printer-{printer.id}-edit").click()
    _type(user, "printer", "name", "Prusa MK4")
    user.find(marker="printer-save").click()
    await _should_notify(user, messages.PRINTER_SAVED)
    await _wait_closed(user, "printer")
    await check_reopen()
    # A save after a change that parses to the stored value
    user.find(marker=f"printer-{printer.id}-edit").click()
    _type(user, "printer", "power_watts", "1500")
    user.find(marker="printer-save").click()
    await _wait_closed(user, "printer")
    await check_reopen()
    # Descartar
    user.find(marker=f"printer-{printer.id}-edit").click()
    _type(user, "printer", "power_watts", "1.600")
    user.find(marker="printer-cancel").click()
    user.find(marker="printer-discard-discard").click()
    await check_reopen()
    # A `not_found` close
    user.find(marker=f"printer-{gone.id}-edit").click()
    db.delete(db.get(Printer, gone.id))
    db.commit()
    _type(user, "printer", "name", "Ender 3")
    user.find(marker="printer-save").click()
    await _should_notify(user, messages.NOT_FOUND)
    await _wait_closed(user, "printer")
    await check_reopen()


# --- Spare parts, useful life and wear (D30): AC-CAT-39, AC-CAT-40 ---


def _label_text(user: User, marker: str) -> str:
    (label,) = user.find(marker=marker).elements
    return label.text


async def test_new_printer_useful_life_helpers_and_wear_hint(user: User, db, ana):  # AC-CAT-39
    await _open_catalogs(user)
    user.find(marker="printer-new").click()
    await user.should_see(kind=ui.label, content=messages.NEW_PRINTER)
    assert _value(user, "printer", "useful_life_hours") == "5.000"
    assert _label_text(user, "printer-useful_life_hours-helper") == "= 5.000 h"
    assert _label_text(user, "printer-hint") == ""  # no spare-parts price yet
    _shake(user, "printer")  # Esc with nothing typed: the opening `5.000` is no change
    assert not _dialog_open(user, "printer")
    assert not _confirm_open(user, "printer")

    user.find(marker="printer-new").click()
    _type(user, "printer", "spare_parts_cost", "300.000")
    assert _label_text(user, "printer-spare_parts_cost-helper") == "= $ 300.000"
    await user.should_see("Desgaste: $ 60 por hora.")
    _type(user, "printer", "useful_life_hours", "0")
    assert _label_text(user, "printer-hint") == ""  # hidden while `L` is not valid
    _type(user, "printer", "useful_life_hours", "5.000")
    assert _label_text(user, "printer-hint") == "Desgaste: $ 60 por hora."
    _shake(user, "printer")  # Esc with a change asks first (D17)
    assert _dialog_open(user, "printer")
    assert _confirm_open(user, "printer")
    await user.should_see(messages.DISCARD_TITLE)
    user.find(marker="printer-discard-discard").click()
    assert not _dialog_open(user, "printer")
    assert _printers(db) == []


async def test_printer_table_spare_parts_life_and_wear(user: User, db, ana):  # AC-CAT-40
    _printer(db, "A", spare=500000, life=5000)
    _printer(db, "B", spare=100000, life=3000)
    await _open_catalogs(user)
    for header in (messages.HEADER_SPARE_PARTS, messages.HEADER_USEFUL_LIFE, messages.HEADER_WEAR):
        await user.should_see(kind=ui.label, content=header)
    assert _rows(user, "printer") == [
        ["A", "150 W", "$ 500.000", "5.000 h", "$ 100/h", "activo", "Editar", "Desactivar"],
        ["B", "150 W", "$ 100.000", "3.000 h", "$ 34/h", "activo", "Editar", "Desactivar"],
    ]


async def test_edit_printer_useful_life_saves(user: User, db, ana):  # D30
    printer = _printer(db, "Prusa", spare=500000, life=5000)
    await _open_catalogs(user)
    user.find(marker=f"printer-{printer.id}-edit").click()
    assert _label_text(user, "printer-hint") == "Desgaste: $ 100 por hora."
    _type(user, "printer", "useful_life_hours", "2.500")
    assert _label_text(user, "printer-hint") == "Desgaste: $ 200 por hora."
    user.find(marker="printer-save").click()
    await _should_notify(user, messages.PRINTER_SAVED)
    (stored,) = _printers(db)
    assert (stored.spare_parts_cost, stored.useful_life_hours) == (500000, 2500)
    assert _row(user, "printer", printer.id)[2:5] == ["$ 500.000", "2.500 h", "$ 200/h"]
