"""The `/calculator` page under the `User` fixture (spec §5 `/calculator`, D32, #149).

AC-CALC-11 to 24 (#149) and 25 to 30 (#150). Catalog of the F19 preamble:
printers `A1` and `P1S`, filaments `PLA Negro (Grilon3)` and `PETG Gris
(Printalot)`, supply `Imán 10 mm` (`$ 150`), variables kWh `150`, margin
`15 %`, labour rate `5.000`.
"""

import logging
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from nicegui import ui
from nicegui.testing import User
from sqlalchemy import func, select

from printlog.models import Base
from printlog.schemas.cost_variables import CostVariablesUpdate
from printlog.schemas.filament import FilamentCreate
from printlog.schemas.print_job import PrintJobCreate
from printlog.schemas.printer import PrinterCreate
from printlog.schemas.supply import SupplyCreate
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services import supply as supply_service
from printlog.services.variables import update_variables
from printlog.ui import messages
from printlog.ui.calculator import CALCULATOR_PATH
from printlog.ui.job_form import FIXED, HOURLY, NO, OTRO
from tests.helpers import ANA_PASSWORD, current_variables, log_in, set_print_time_mode

pytestmark = pytest.mark.asyncio

RETRIES = 50
DASH = messages.NO_VALUE
AMOUNTS = (
    "calc-material", "calc-electricity", "calc-wear", "calc-error-margin",
    "calc-production", "calc-supplies", "calc-labour", "calc-total",
    *(f"calc-tier-{k}-{c}" for k in (2, 3, 4, 5) for c in ("price", "profit", "commission")),
)
NAV = [
    messages.NAV_JOBS,
    messages.NAV_CALCULATOR,
    messages.CATALOGS_AND_VARIABLES,
    messages.NAV_ACCOUNT,
]


def _printer(db, name, watts, spare, life=5000):
    return printer_service.create_printer(
        db, PrinterCreate(name=name, power_watts=watts, spare_parts_cost=spare, useful_life_hours=life)
    )


def _filament(db, material, color, brand, price):
    return filament_service.create_filament(
        db, FilamentCreate(material=material, color=color, brand=brand, price_per_kg=price)
    )


def _variables(db):
    update_variables(
        db, CostVariablesUpdate(kwh_cost=150, error_margin_percent=15, labour_rate_per_hour=5000)
    )


@pytest.fixture
def catalog(db, ana, user):
    # These cases type `Tiempo de impresión (min)` (D33 minutes mode); split mode:
    # `test_opening_state` and `tests/ui/test_calculator_print_time.py`.
    set_print_time_mode(ana.id, "minutes")
    _variables(db)
    printers = {"A1": _printer(db, "A1", 150, 500000), "P1S": _printer(db, "P1S", 120, 300000)}
    filaments = {
        "PLA": _filament(db, "PLA", "Negro", "Grilon3", 20000),
        "PETG": _filament(db, "PETG", "Gris", "Printalot", 32000),
    }
    supply_service.create_supply(db, SupplyCreate(name="Imán 10 mm", unit_cost=150))
    return printers, filaments


@pytest.fixture
def magnet(db, catalog) -> int:
    """The id of the catalog supply `Imán 10 mm` (`$ 150`)."""
    (supply,) = supply_service.list_supplies(db, active_only=True)
    return supply.id


async def _open(user: User) -> None:
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open(CALCULATOR_PATH)
    await user.should_see(messages.CALC_HINT, retries=RETRIES)


def _el(user: User, marker: str):
    """The element with `marker`, visible or not (`user.find` skips hidden ones)."""
    (element,) = [e for e in user.current_layout.descendants() if marker in e._markers]
    return element


def _exists(user: User, marker: str) -> bool:
    return any(marker in e._markers for e in user.current_layout.descendants())


def _set(user: User, marker: str, value) -> None:
    _el(user, marker).value = value


def _text(user: User, marker: str) -> str:
    return _el(user, marker).text


def _line_count(user: User) -> int:
    return sum(
        1
        for e in user.current_layout.descendants()
        if any(m.startswith("calc-grams-") and m[11:].isdigit() for m in e._markers)
    )


def _enter_e13(user: User) -> None:
    _set(user, "calc-grams-0", "50")
    _set(user, "calc-price-0", "32.000")
    _set(user, "calc-minutes", "150")
    _set(user, "calc-power", "120")
    _set(user, "calc-spare-parts", "300.000")
    _set(user, "calc-useful-life", "5.000")
    _set(user, "calc-kwh", "460")
    _set(user, "calc-margin", "15")


def _assert_opening_state(user: User) -> None:
    assert _line_count(user) == 1
    assert _el(user, "calc-filament_id-0").value is None
    assert _el(user, "calc-grams-0").value == ""
    assert _el(user, "calc-price-0").value == ""
    assert _el(user, "calc-minutes").value == ""
    assert _el(user, "calc-printer").value is None
    assert _el(user, "calc-power").value == ""
    assert _el(user, "calc-spare-parts").value == ""
    assert _el(user, "calc-useful-life").value == "5.000"
    assert _el(user, "calc-kwh").value == "150"
    assert _el(user, "calc-margin").value == "15"
    assert not _exists(user, "calc-supply_id-0")
    assert _el(user, "calc-design-mode").value == NO
    assert _el(user, "calc-postprocess-mode").value == NO
    assert _el(user, "calc-commission").value == ""
    assert all(_text(user, m) == DASH for m in AMOUNTS)
    hint = _el(user, "calc-hint")
    assert hint.visible and hint.text == messages.CALC_PRODUCTION_HINT
    inputs = [e for e in user.current_layout.descendants() if isinstance(e, ui.input)]
    assert all(not e.error for e in inputs)


# --- AC-CALC-11: header and guard ---


async def test_header_order_on_every_page(user: User, catalog):  # AC-CALC-11, supersedes AC-USR-01's header
    await log_in(user, "ana", ANA_PASSWORD)
    for path, content in (
        ("/", messages.NEW_JOB),
        ("/catalogs", messages.VARIABLES_HINT),
        ("/account", messages.CHANGE_PASSWORD),
        (CALCULATOR_PATH, messages.CALC_HINT),
    ):
        await user.open(path)
        await user.should_see(content, retries=RETRIES)
        links = [e for e in user.current_layout.descendants() if isinstance(e, ui.link)]
        assert [link.text for link in links] == NAV, path
        assert links[1].props["href"] == CALCULATOR_PATH
        await user.should_see(kind=ui.button, content=messages.NAV_LOGOUT)


async def test_header_link_opens_calculator(user: User, catalog):  # AC-CALC-11
    await log_in(user, "ana", ANA_PASSWORD)
    user.find(kind=ui.link, content=messages.NAV_CALCULATOR).click()
    await user.should_see(messages.CALC_HINT, retries=RETRIES)


async def test_without_session_goes_to_login(user: User):  # AC-CALC-11
    await user.open(CALCULATOR_PATH)
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    await user.should_not_see(messages.CALC_HINT)


# --- AC-CALC-12: opening state ---


async def test_opening_state(user: User, catalog, ana):  # AC-CALC-12 (D33: split mode)
    set_print_time_mode(ana.id, "split")  # as with nothing stored
    await _open(user)
    await user.should_see(kind=ui.label, content=messages.NAV_CALCULATOR)
    assert _el(user, "calc-time-mode").value is False
    assert _el(user, "calc-time-hours").value == "" and _el(user, "calc-time-minutes").value == ""
    assert not _el(user, "calc-minutes").visible
    for text in (
        messages.CALC_FILAMENTS, messages.CALC_TIME, messages.CALC_PRINTER_AND_POWER,
        messages.CALC_RESULT, messages.PRINT_TIME_HOURS, messages.PRINT_TIME_MINUTES,
        messages.PRINT_TIME_MINUTES_ONLY, messages.CALC_ROUNDING_NOTE,
        messages.CALC_PRICE, messages.CALC_PROFIT, messages.CALC_WITH_COMMISSION,
    ):
        await user.should_see(text)
    _assert_opening_state(user)
    assert _el(user, "calc-filament_id-0").props["display-value"] == messages.CHOOSE_FILAMENT
    assert _el(user, "calc-printer").props["display-value"] == messages.CHOOSE_PRINTER
    assert _text(user, "calc-kwh-helper") == "= $ 150"
    assert _text(user, "calc-margin-helper") == "= 15 %"
    assert not _el(user, "calc-filament-remove-0").visible


# --- AC-CALC-13: filament pre-fill, typed price, Otro ---


async def test_filament_prefill_typed_price_and_otro(user: User, catalog):  # AC-CALC-13
    _, filaments = catalog
    await _open(user)
    _set(user, "calc-filament_id-0", filaments["PETG"].id)
    assert _el(user, "calc-price-0").value == "32.000"
    assert _text(user, "calc-price-helper-0") == "= $ 32.000"
    # complete the rest (E13 without the price) so the price drives Material
    for marker, value in (
        ("calc-grams-0", "50"), ("calc-minutes", "150"), ("calc-power", "120"),
        ("calc-spare-parts", "300.000"), ("calc-kwh", "460"),
    ):
        _set(user, marker, value)
    assert _text(user, "calc-material") == "$ 1.600"
    _set(user, "calc-price-0", "30.000")
    assert _text(user, "calc-material") == "$ 1.500"  # 50 g at 30000
    _set(user, "calc-filament_id-0", OTRO)
    assert _el(user, "calc-price-0").value == "30.000"
    assert _text(user, "calc-material") == "$ 1.500"


# --- AC-CALC-14: inactive items are not offered ---


async def test_inactive_items_not_offered(user: User, db, catalog):  # AC-CALC-14
    glow = _filament(db, "PLA", "Glow", "Grilon3", 25000)
    x1 = _printer(db, "X1", 300, 900000)
    filament_service.deactivate_filament(db, glow.id)
    printer_service.deactivate_printer(db, x1.id)
    await _open(user)
    filament_labels = list(_el(user, "calc-filament_id-0").options.values())
    printer_labels = list(_el(user, "calc-printer").options.values())
    # catalog order (material first), `Otro` last
    assert filament_labels == ["PETG Gris (Printalot)", "PLA Negro (Grilon3)", messages.CALC_OTRO]
    assert printer_labels == ["A1", "P1S"]


# --- AC-CALC-15: add up to 16, remove, re-index ---


async def test_add_and_remove_lines(user: User, catalog):  # AC-CALC-15
    await _open(user)
    for i in range(15):
        _set(user, f"calc-grams-{i}", str(i + 1))
        user.find(marker="calc-filament-add").click()
    assert _line_count(user) == 16
    assert not _el(user, "calc-filament-add").enabled
    user.find(marker="calc-filament-remove-3").click()
    assert _line_count(user) == 15
    assert _el(user, "calc-filament-add").enabled
    assert [_el(user, f"calc-grams-{i}").value for i in range(15)] == [
        "1", "2", "3", *(str(n) for n in range(5, 16)), "",
    ]
    assert all(_exists(user, f"calc-price-{i}") for i in range(15))
    assert not _exists(user, "calc-grams-15")
    for _ in range(14):
        user.find(marker="calc-filament-remove-0").click()
    assert _line_count(user) == 1
    assert not _el(user, "calc-filament-remove-0").visible


# --- AC-CALC-16: printer pre-fill ---


async def test_printer_prefill_edit_and_clear(user: User, catalog):  # AC-CALC-16
    printers, _ = catalog
    await _open(user)
    _set(user, "calc-printer", printers["P1S"].id)
    assert [_el(user, m).value for m in ("calc-power", "calc-spare-parts", "calc-useful-life")] == [
        "120", "300.000", "5.000",
    ]
    assert _text(user, "calc-wear-helper") == "Desgaste: $ 60 por hora."
    for marker, value in (
        ("calc-grams-0", "50"), ("calc-price-0", "32.000"), ("calc-minutes", "150"), ("calc-kwh", "460"),
    ):
        _set(user, marker, value)
    assert _text(user, "calc-electricity") == "$ 138"
    _set(user, "calc-power", "130")
    assert _text(user, "calc-electricity") == "$ 150"  # 0,13 kW · 2,5 h · 460 = 149,5
    _set(user, "calc-printer", None)
    assert [_el(user, m).value for m in ("calc-power", "calc-spare-parts", "calc-useful-life")] == [
        "130", "300.000", "5.000",
    ]


# --- AC-CALC-17 / 18: results ---


async def test_e13_result(user: User, catalog):  # AC-CALC-17 (E17)
    await _open(user)
    _enter_e13(user)
    expected = {
        "calc-material": "$ 1.600",
        "calc-electricity": "$ 138",
        "calc-wear": "$ 150",
        "calc-error-margin": "$ 284",
        "calc-production": "$ 2.172",
        "calc-supplies": "$ 0",
        "calc-labour": "$ 0",
        "calc-total": "$ 2.172",
    }
    tiers = {2: ("4.400", "2.228"), 3: ("6.600", "4.428"), 4: ("8.700", "6.528"), 5: ("10.900", "8.728")}
    for k, (price, profit) in tiers.items():
        expected |= {
            f"calc-tier-{k}-price": f"$ {price}",
            f"calc-tier-{k}-profit": f"$ {profit}",
            f"calc-tier-{k}-commission": f"$ {price}",
        }
    assert {m: _text(user, m) for m in expected} == expected
    assert not _el(user, "calc-hint").visible
    assert _el(user, "calc-printer").value is None


async def test_e2_result_rows_need_not_add_up(user: User, catalog):  # AC-CALC-18 (E21)
    await _open(user)
    user.find(marker="calc-filament-add").click()
    for marker, value in (
        ("calc-grams-0", "27,2"), ("calc-price-0", "20.000"),
        ("calc-grams-1", "10,5"), ("calc-price-1", "35.000"),
        ("calc-minutes", "56"), ("calc-power", "150"), ("calc-spare-parts", "500.000"),
        ("calc-useful-life", "5.000"), ("calc-kwh", "150"), ("calc-margin", "0"),
    ):
        _set(user, marker, value)
    assert [_text(user, m) for m in (
        "calc-material", "calc-electricity", "calc-wear", "calc-error-margin", "calc-production",
    )] == ["$ 912", "$ 21", "$ 94", "$ 0", "$ 1.026"]
    await user.should_see(messages.CALC_ROUNDING_NOTE)


# --- AC-CALC-19: kWh here never changes the variable ---


async def test_kwh_change_does_not_touch_variables(user: User, catalog):  # AC-CALC-19
    before = current_variables()
    await _open(user)
    _enter_e13(user)
    _set(user, "calc-kwh", "200")
    assert _text(user, "calc-electricity") == "$ 60"
    assert _text(user, "calc-production") == "$ 2.082"
    assert [_text(user, f"calc-tier-{k}-price") for k in (2, 3, 4, 5)] == [
        "$ 4.200", "$ 6.300", "$ 8.400", "$ 10.500",
    ]
    assert current_variables() == before
    await user.open("/catalogs")
    await user.should_see(messages.VARIABLES_HINT, retries=RETRIES)
    assert _el(user, "variables-kwh_cost").value == "150"


# --- AC-CALC-20: errors under the inputs ---


async def test_errors_under_inputs_and_dash(user: User, catalog):  # AC-CALC-20
    await _open(user)
    _enter_e13(user)
    assert _text(user, "calc-production") == "$ 2.172"
    _set(user, "calc-grams-0", "5.000,1")
    assert _el(user, "calc-grams-0").error == "El máximo es 5.000,0 g."
    assert all(_text(user, m) == DASH for m in AMOUNTS)
    assert _el(user, "calc-hint").visible
    _set(user, "calc-grams-0", "27.32")
    assert _el(user, "calc-grams-0").error == messages.DECIMAL_COMMA
    _set(user, "calc-power", "0")
    assert _el(user, "calc-power").error == "Tiene que ser al menos 1."
    _set(user, "calc-price-0", "2.000.001")
    assert _el(user, "calc-price-0").error == "El máximo es $ 2.000.000."
    assert all(_text(user, m) == DASH for m in AMOUNTS)


async def test_empty_input_shows_no_error_until_edited(user: User, catalog):  # §5 *Bounds*
    await _open(user)
    _set(user, "calc-grams-0", "10")
    assert not _el(user, "calc-minutes").error  # empty, never edited
    assert not _el(user, "calc-price-0").error
    _set(user, "calc-minutes", "5")
    _set(user, "calc-minutes", "")
    assert _el(user, "calc-minutes").error == messages.REQUIRED


# --- AC-CALC-21 / 22: Limpiar and reload ---


async def test_clear_restores_opening_state(user: User, catalog):  # AC-CALC-21
    await _open(user)
    _enter_e13(user)
    user.find(marker="calc-filament-add").click()
    _set(user, "calc-power", "0")
    assert _el(user, "calc-power").error
    user.find(marker="calc-clear").click()
    _assert_opening_state(user)
    await user.should_not_see(messages.DISCARD_TITLE)  # no confirmation
    # the next edit after Limpiar behaves as on open (empty untouched inputs show nothing)
    _set(user, "calc-grams-0", "10")
    assert not _el(user, "calc-minutes").error


async def test_reload_drops_inputs(user: User, catalog):  # AC-CALC-22
    await _open(user)
    _enter_e13(user)
    await user.open(CALCULATOR_PATH)
    await user.should_see(messages.CALC_HINT, retries=RETRIES)
    _assert_opening_state(user)


# --- AC-CALC-23: nothing is written, nothing logged ---


def _snapshot(db) -> dict[str, tuple]:
    db.expire_all()
    state = {}
    for table in Base.metadata.sorted_tables:
        count = db.execute(select(func.count()).select_from(table)).scalar_one()
        stamps = ()
        if "updated_at" in table.c:
            stamps = tuple(db.execute(select(table.c.updated_at)).scalars())
        state[table.name] = (count, stamps)
    return state


async def test_database_unchanged_and_nothing_logged(user: User, db, catalog, settings, caplog):  # AC-CALC-23
    printers, filaments = catalog
    job_service.create_job(
        db,
        PrintJobCreate(
            part_name="Soporte",
            printer_id=printers["A1"].id,
            filaments=[{"filament_id": filaments["PLA"].id, "grams_used": Decimal("27.2")}],
            print_time_minutes=56,
            status="OK",
            printed_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
    )
    before = _snapshot(db)
    uploads = settings.upload_dir
    files_before = sorted(uploads.rglob("*")) if uploads.exists() else []
    caplog.set_level(logging.DEBUG, logger="printlog")
    await _open(user)
    caplog.clear()
    _set(user, "calc-filament_id-0", filaments["PETG"].id)
    _enter_e13(user)
    _set(user, "calc-printer", printers["P1S"].id)
    _enter_e13(user)
    user.find(marker="calc-filament-add").click()
    _set(user, "calc-filament_id-1", OTRO)
    _set(user, "calc-grams-1", "1")
    _set(user, "calc-price-1", "1")
    user.find(marker="calc-filament-remove-1").click()
    _set(user, "calc-printer", None)
    assert _text(user, "calc-production") == "$ 2.172"
    _set(user, "calc-time-mode", False)  # D33: the mode goes only to app.storage.general
    _set(user, "calc-time-mode", True)
    user.find(marker="calc-clear").click()
    await user.open(CALCULATOR_PATH)
    await user.should_see(messages.CALC_HINT, retries=RETRIES)
    assert _snapshot(db) == before
    assert (sorted(uploads.rglob("*")) if uploads.exists() else []) == files_before
    for record in caplog.records:
        if record.name == "printlog" or record.name.startswith("printlog."):
            text = record.getMessage() + repr(record.args)
            assert "2172" not in text and "32000" not in text and "2.172" not in text, record.name


# --- AC-CALC-24: single active items preselected, same filament twice ---


async def test_single_items_preselected_and_same_filament_twice(user: User, db, catalog):  # AC-CALC-24
    printers, filaments = catalog
    printer_service.deactivate_printer(db, printers["A1"].id)
    filament_service.deactivate_filament(db, filaments["PLA"].id)
    await _open(user)
    assert _el(user, "calc-printer").value == printers["P1S"].id
    assert [_el(user, m).value for m in ("calc-power", "calc-spare-parts", "calc-useful-life")] == [
        "120", "300.000", "5.000",
    ]
    assert _el(user, "calc-filament_id-0").value == filaments["PETG"].id
    assert _el(user, "calc-price-0").value == "32.000"
    user.find(marker="calc-filament-add").click()
    _set(user, "calc-filament_id-1", filaments["PETG"].id)
    _set(user, "calc-grams-0", "50")
    _set(user, "calc-grams-1", "50")
    _set(user, "calc-minutes", "150")
    _set(user, "calc-kwh", "460")
    assert not _el(user, "calc-filament_id-1").error
    assert _text(user, "calc-material") == "$ 3.200"
    # Limpiar keeps the preselection (§5 *Limpiar*)
    user.find(marker="calc-clear").click()
    assert _line_count(user) == 1
    assert _el(user, "calc-filament_id-0").value == filaments["PETG"].id
    assert _el(user, "calc-printer").value == printers["P1S"].id


# --- #150: supplies, labour, commission (AC-CALC-25 to 30) ---


def _enter_e18(user: User, margin: str = "15") -> None:
    """The official inputs (E18; E1 with margin `0`)."""
    _set(user, "calc-grams-0", "27,2")
    _set(user, "calc-price-0", "20.000")
    _set(user, "calc-minutes", "56")
    _set(user, "calc-power", "150")
    _set(user, "calc-spare-parts", "500.000")
    _set(user, "calc-useful-life", "5.000")
    _set(user, "calc-kwh", "150")
    _set(user, "calc-margin", margin)


def _shown(user: User, marker: str) -> bool:
    """The element and every ancestor are visible."""
    element = _el(user, marker)
    while element is not None:
        if not element.visible:
            return False
        element = element.parent_slot.parent if element.parent_slot else None
    return True


def _column(user: User, column: str) -> list[str]:
    return [_text(user, f"calc-tier-{k}-{column}") for k in (2, 3, 4, 5)]


def _money(*values: str) -> list[str]:
    return [f"$ {v}" for v in values]


def _add_supply(user: User) -> None:
    user.find(marker="calc-supply-add").click()


def _enter_e11_labour(user: User) -> None:
    _set(user, "calc-design-mode", FIXED)
    _set(user, "calc-design-amount", "3.000")
    _set(user, "calc-postprocess-mode", HOURLY)
    _set(user, "calc-postprocess-minutes", "30")


async def test_e4_supplies(user: User, magnet):  # AC-CALC-25 (E4)
    await _open(user)
    _enter_e18(user, margin="0")
    _add_supply(user)
    _set(user, "calc-supply_id-0", magnet)
    _set(user, "calc-supply-quantity-0", "2")
    assert not _shown(user, "calc-supply-name-0")  # only for Otro
    _add_supply(user)
    _set(user, "calc-supply_id-1", OTRO)
    assert _shown(user, "calc-supply-name-1")
    _set(user, "calc-supply-name-1", "Caja")
    _set(user, "calc-supply-unit_cost-1", "500")
    _set(user, "calc-supply-quantity-1", "1")
    assert _text(user, "calc-supply-total-0") == "= $ 300"
    assert _text(user, "calc-supply-total-1") == "= $ 500"
    assert _text(user, "calc-production") == "$ 659"
    assert _text(user, "calc-supplies") == "$ 800"
    assert _text(user, "calc-total") == "$ 1.459"
    assert _column(user, "price") == _money("2.200", "2.800", "3.500", "4.100")
    assert _column(user, "profit") == _money("741", "1.341", "2.041", "2.641")
    assert _column(user, "commission") == _column(user, "price")
    assert not _el(user, "calc-hint").visible


async def test_supply_options_same_supply_twice_and_ten_lines(user: User, db, magnet):  # §5 *Insumos*, D32 default 8
    await _open(user)
    assert _el(user, "calc-supply-add").enabled
    _add_supply(user)
    assert list(_el(user, "calc-supply_id-0").options.values()) == ["Imán 10 mm", messages.SUPPLY_OTRO]
    _enter_e18(user, margin="0")
    for i in range(2):
        if i:
            _add_supply(user)
        _set(user, f"calc-supply_id-{i}", magnet)
        _set(user, f"calc-supply-quantity-{i}", "1")
    assert not _el(user, "calc-supply_id-1").error
    assert _text(user, "calc-supplies") == "$ 300"
    for _ in range(8):
        _add_supply(user)
    assert _exists(user, "calc-supply_id-9")
    assert not _el(user, "calc-supply-add").enabled
    user.find(marker="calc-supply-remove-1").click()
    assert not _exists(user, "calc-supply_id-9")
    assert _el(user, "calc-supply-add").enabled
    assert _el(user, "calc-supply_id-0").value == magnet  # re-indexed: line 0 kept
    user.find(marker="calc-supply-remove-0").click()  # every line can be removed
    for i in range(7, -1, -1):
        user.find(marker=f"calc-supply-remove-{i}").click()
    assert not _exists(user, "calc-supply_id-0")
    assert _text(user, "calc-supplies") == "$ 0"


async def test_otro_supply_needs_name_and_cost(user: User, catalog):  # §5 *The `—` state*
    await _open(user)
    _enter_e18(user)
    _add_supply(user)
    _set(user, "calc-supply_id-0", OTRO)
    _set(user, "calc-supply-quantity-0", "1")
    _set(user, "calc-supply-unit_cost-0", "100")
    assert all(_text(user, m) == DASH for m in AMOUNTS)
    assert _text(user, "calc-hint") == messages.PREVIEW_SUPPLIES_HINT
    _set(user, "calc-supply-name-0", "Caja")
    _set(user, "calc-supply-name-0", "")
    assert _el(user, "calc-supply-name-0").error == messages.REQUIRED
    _set(user, "calc-supply-name-0", "Caja")
    assert _text(user, "calc-supplies") == "$ 100"
    _set(user, "calc-supply-quantity-0", "101")
    assert _el(user, "calc-supply-quantity-0").error == "El máximo es 100."
    assert _text(user, "calc-total") == DASH


async def test_e11_labour(user: User, catalog):  # AC-CALC-26 (E11, E20)
    await _open(user)
    _enter_e18(user)
    assert not _shown(user, "calc-design-amount")
    _set(user, "calc-design-mode", FIXED)
    assert _shown(user, "calc-design-amount")
    _set(user, "calc-design-amount", "3.000")
    _set(user, "calc-postprocess-mode", HOURLY)
    assert _el(user, "calc-postprocess-rate").value == "5.000"  # the labour rate variable
    _set(user, "calc-postprocess-minutes", "30")
    assert _text(user, "calc-postprocess-total") == "= $ 2.500"
    assert _text(user, "calc-labour") == "$ 5.500"
    assert _text(user, "calc-total") == "$ 6.258"
    assert _column(user, "price") == _money("7.100", "7.800", "8.600", "9.300")
    assert _text(user, "calc-tier-3-profit") == "$ 1.542"


async def test_rate_prefilled_once_and_again_after_clear(user: User, catalog):  # §5 *Mano de obra*
    await _open(user)
    _set(user, "calc-design-mode", HOURLY)
    assert _el(user, "calc-design-rate").value == "5.000"
    _set(user, "calc-design-rate", "")
    _set(user, "calc-design-mode", NO)
    _set(user, "calc-design-mode", HOURLY)
    assert _el(user, "calc-design-rate").value == ""  # only the first switch pre-fills
    user.find(marker="calc-clear").click()
    _set(user, "calc-design-mode", HOURLY)
    assert _el(user, "calc-design-rate").value == "5.000"


async def test_incomplete_supply_then_labour_hint(user: User, catalog):  # AC-CALC-27
    await _open(user)
    _enter_e13(user)
    _add_supply(user)
    assert all(_text(user, m) == DASH for m in AMOUNTS)
    assert _text(user, "calc-hint") == messages.PREVIEW_SUPPLIES_HINT
    assert _el(user, "calc-hint").visible
    user.find(marker="calc-supply-remove-0").click()
    assert _text(user, "calc-total") == "$ 2.172"
    _set(user, "calc-design-mode", FIXED)
    assert all(_text(user, m) == DASH for m in AMOUNTS)
    assert _text(user, "calc-hint") == messages.PREVIEW_LABOUR_HINT
    assert not _el(user, "calc-design-amount").error  # empty, never edited
    # production first: an empty minutes input names the production group
    _set(user, "calc-minutes", "")
    assert _text(user, "calc-hint") == messages.CALC_PRODUCTION_HINT


async def test_commission(user: User, catalog):  # AC-CALC-28 (E18, E19, E20)
    await _open(user)
    _enter_e18(user)
    prices = _money("1.600", "2.300", "3.100", "3.800")
    profits = _money("842", "1.542", "2.342", "3.042")
    assert _column(user, "commission") == prices
    _set(user, "calc-commission", "0")
    assert _column(user, "commission") == prices
    _set(user, "calc-commission", "10")
    assert _text(user, "calc-commission-helper") == "= 10 %"
    assert _column(user, "commission") == _money("1.800", "2.600", "3.500", "4.300")
    assert _column(user, "price") == prices
    assert _column(user, "profit") == profits
    _enter_e11_labour(user)
    _set(user, "calc-commission", "13")
    assert _column(user, "price") == _money("7.100", "7.800", "8.600", "9.300")
    assert _column(user, "commission") == _money("8.200", "9.000", "9.900", "10.700")


async def test_invalid_commission_blanks_only_its_column(user: User, catalog):  # AC-CALC-29
    await _open(user)
    _enter_e18(user)
    prices = _money("1.600", "2.300", "3.100", "3.800")
    for text, error in (
        ("100", "El máximo es 99."),
        ("-1", messages.NOT_NEGATIVE),
        ("12,5", messages.INVALID_NUMBER),
    ):
        _set(user, "calc-commission", text)
        assert _el(user, "calc-commission").error == error, text
        assert _column(user, "commission") == [DASH] * 4
        assert _column(user, "price") == prices
        assert _column(user, "profit") == _money("842", "1.542", "2.342", "3.042")
        assert _text(user, "calc-production") == "$ 758"
        assert not _el(user, "calc-hint").visible
    _set(user, "calc-commission", "99")
    assert not _el(user, "calc-commission").error
    assert _column(user, "commission") == _money("160.000", "230.000", "310.000", "380.000")


async def test_clear_resets_supplies_labour_and_commission(user: User, db, magnet):  # AC-CALC-30
    before = _snapshot(db)
    await _open(user)
    _enter_e18(user)
    _add_supply(user)
    _set(user, "calc-supply_id-0", magnet)
    _set(user, "calc-supply-quantity-0", "2")
    _enter_e11_labour(user)
    _set(user, "calc-commission", "13")
    _set(user, "calc-design-amount", "")
    assert _el(user, "calc-design-amount").error
    user.find(marker="calc-clear").click()
    _assert_opening_state(user)
    assert _el(user, "calc-design-amount").value == ""
    assert _el(user, "calc-postprocess-rate").value == ""
    assert _el(user, "calc-postprocess-minutes").value == ""
    assert _el(user, "calc-supply-add").enabled
    assert _snapshot(db) == before


async def test_result_card_is_sticky(user: User, catalog):  # AC-CALC-30 (automatable part), §5 *Layout*
    await _open(user)
    assert _el(user, "calc-result")._style.get("position") == "sticky"
    titles = [messages.JOB_SUPPLIES, messages.JOB_LABOUR, messages.CALC_COMMISSION]
    for title in titles:
        await user.should_see(title)
    await user.should_see(messages.CALC_COMMISSION_HINT)
