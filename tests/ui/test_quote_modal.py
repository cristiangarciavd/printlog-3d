"""**Presupuesto PDF** on `/` under the `User` fixture (spec §5 *Row Actions* -> *Quote PDF*).

UI test 5 / AC-UIT-06; AC-QTE-10 (UI part), -19, -21, -23 to -30; AC-PRS-10;
AC-ERR-03.

The modal is the one dialog marked `quote-dialog`; its inputs are
`quote-client_name`, `quote-tier`, `quote-unit_price`, `quote-quantity`,
`quote-discount_percent`; each preview row is `quote-row-{key}` (value) and
`quote-row-{key}-label`; the button is `quote-download`.
"""

import asyncio
import io
import logging
import re
import time
from datetime import timedelta

import pytest
from nicegui import ui
from nicegui.testing import User
from pypdf import PdfReader

from printlog.models import Filament, Printer, PrintJob
from printlog.schemas.filament import FilamentCreate
from printlog.schemas.print_job import PrintJobCreate
from printlog.schemas.quote import QuoteRequest
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import pdf_generator
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.schemas.printer import PrinterCreate
from printlog.services.errors import ErrorCode
from printlog.services.pricing import compute_quote
from printlog.ui import messages, quote_modal
from tests.helpers import ANA_PASSWORD, assert_no_markers, log_in

pytestmark = pytest.mark.asyncio

RETRIES = 50
FILENAME = re.compile(r"cotizacion-(\d+)-([a-z0-9-]+)-(\d{8})\.pdf")


def _catalogs(db) -> tuple[Printer, Filament]:
    printer = printer_service.create_printer(
        db, PrinterCreate(name="Bambu Lab A1", power_watts=150, wear_cost_per_hour=100)
    )
    filament = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PLA", color="Negro", price_per_kg=20000)
    )
    return printer, filament


def _official(db, **overrides) -> PrintJob:
    """The AC-PRC-01 / §4.3 job: `659` / `1318` / `1977` / `2636`."""
    printer, filament = _catalogs(db)
    data = {
        "part_name": "Engranaje ñandú",
        "printer_id": printer.id,
        "filaments": [{"filament_id": filament.id, "grams_used": 27.19}],
        "print_time_minutes": 56,
        "status": "OK",
    } | overrides
    job = job_service.create_job(db, PrintJobCreate(**data))
    if job.status == "OK":
        assert (job.price_2x, job.price_3x, job.price_4x) == (1318, 1977, 2636)
    return job


def _el(user: User, marker: str):
    """The element with `marker`, visible or not (`user.find` skips hidden ones)."""
    (element,) = [e for e in user.current_layout.descendants() if marker in e._markers]
    return element


def _dialog_open(user: User) -> bool:
    return _el(user, "quote-dialog").value


def _type(user: User, field: str, text: str) -> None:
    _el(user, f"quote-{field}").value = text


def _tier(user: User, tier: str) -> None:
    _el(user, "quote-tier").value = tier


def _row(user: User, key: str) -> tuple[str, str] | None:
    """`(label, value)` of a preview row, `None` while it is hidden."""
    label, value = _el(user, f"quote-row-{key}-label"), _el(user, f"quote-row-{key}")
    assert label.visible == value.visible
    return (label.text, value.text) if value.visible else None


def _error(user: User, field: str):
    return _el(user, f"quote-{field}").error


async def _open_page(user: User) -> None:
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open("/")
    await user.should_see(marker="status-filter")


async def _open_quote(user: User, job_id: int) -> None:
    user.find(marker=f"job-{job_id}-quote").click()
    await user.should_see(marker="quote-download")
    assert _dialog_open(user)


async def _notified(user: User, text: str) -> None:
    await user.should_see(text, retries=RETRIES)


@pytest.fixture
def downloads(monkeypatch) -> list[tuple[bytes, str]]:
    """Spy on `ui.download.content` (the `User` download keeps no filename)."""
    calls: list[tuple[bytes, str]] = []
    original = ui.download.content

    def spy(content, filename=None, media_type=""):
        calls.append((content, filename))
        original(content, filename, media_type)

    monkeypatch.setattr(ui.download, "content", spy)
    return calls


def _download(user: User) -> None:
    user.find(marker="quote-download").click()


def _pdf_text(content: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)


# --- UI test 5 and opening ---


async def test_download_official_quote(user: User, db, ana, downloads):
    # UI test 5 / AC-UIT-06
    job = _official(db)
    await _open_page(user)
    await _open_quote(user, job.id)
    _download(user)
    response = await user.download.next(timeout=10)
    assert response.content.startswith(b"%PDF")
    await _notified(user, messages.QUOTE_DOWNLOADED)
    ((content, filename),) = downloads
    assert content == response.content
    match = FILENAME.fullmatch(filename)
    assert match and match.group(1) == str(job.id) and match.group(2) == "engranaje-nandu"
    assert _dialog_open(user)  # the modal stays open


async def test_defaults_on_every_open(user: User, db, ana):
    # AC-QTE-23, AC-QTE-29 (tier buttons); the modal is not `persistent`
    job = _official(db)
    await _open_page(user)
    await _open_quote(user, job.id)
    await user.should_see(messages.QUOTE_PDF)
    assert _el(user, "quote-part").text == "Engranaje ñandú"
    assert _el(user, "quote-tier").options == {
        "2x": "2x $ 1.318",
        "3x": "3x $ 1.977",
        "4x": "4x $ 2.636",
        "custom": "Otro precio",
    }
    assert "persistent" not in _el(user, "quote-dialog").props

    def assert_defaults() -> None:
        assert _el(user, "quote-client_name").value == ""
        assert _el(user, "quote-quantity").value == "1"
        assert _el(user, "quote-tier").value == "3x"
        assert _el(user, "quote-discount_percent").value == "0"
        assert _el(user, "quote-unit_price").value == ""
        assert not _el(user, "quote-unit_price").visible
        assert _row(user, "total") == ("Total", "$ 1.977")

    assert_defaults()
    _type(user, "client_name", "Ana")
    _type(user, "quantity", "")
    _tier(user, "custom")
    _type(user, "unit_price", "500")
    _type(user, "discount_percent", "12,5")
    _el(user, "quote-dialog").close()
    await _open_quote(user, job.id)
    assert_defaults()


async def test_failed_row_quote_disabled(user: User, db, ana):
    # AC-QTE-10 (UI part)
    job = _official(db, status="FAILED", failure_reason="Se despegó")
    await _open_page(user)
    assert not _el(user, f"job-{job.id}-quote").enabled
    user.find(marker=f"job-{job.id}-quote").click()  # a disabled button runs no handler
    assert not _dialog_open(user)


# --- Live preview ---


async def test_preview_rows(user: User, db, ana):
    # AC-QTE-29, AC-QTE-19
    job = _official(db)
    await _open_page(user)
    await _open_quote(user, job.id)
    assert _row(user, "part") == ("Pieza", "Engranaje ñandú")
    assert _row(user, "filament") == ("Filamento", "PLA Negro (Grilon3)")
    assert _row(user, "discount") is None
    _type(user, "quantity", "4")
    _type(user, "discount_percent", "10")
    assert [_row(user, k) for k in ("quantity", "unit_price", "subtotal", "discount", "total")] == [
        ("Cantidad", "4"),
        ("Precio unitario", "$ 1.977"),
        ("Subtotal", "$ 7.908"),
        ("Descuento (10 %)", "−$ 790"),
        ("Total", "$ 7.118"),
    ]
    assert compute_quote(1977, 4, 10).total == 7118  # the same function the PDF uses
    assert "text-weight-bold" in _el(user, "quote-row-total").classes
    _type(user, "discount_percent", "0")
    assert _row(user, "discount") is None
    _tier(user, "2x")
    assert _row(user, "total") == ("Total", "$ 5.272")


@pytest.mark.parametrize(
    ("field", "text"),
    [("quantity", ""), ("quantity", "1,5"), ("quantity", "0"), ("discount_percent", "12,5")],
)
async def test_preview_invalid_inputs(user: User, db, ana, field, text):
    # AC-QTE-24, AC-PRS-10
    job = _official(db)
    await _open_page(user)
    await _open_quote(user, job.id)
    _type(user, field, text)
    assert _row(user, "total") == ("Total", "—")
    if field == "quantity":
        assert _row(user, "quantity") == ("Cantidad", "—")
        assert _row(user, "subtotal") == ("Subtotal", "—")
        assert _row(user, "unit_price") == ("Precio unitario", "$ 1.977")
    else:
        assert _row(user, "discount") == ("Descuento", "—")
        assert _row(user, "subtotal") == ("Subtotal", "$ 1.977")


async def test_preview_empty_discount_and_custom_price(user: User, db, ana):
    # AC-QTE-24
    job = _official(db)
    await _open_page(user)
    await _open_quote(user, job.id)
    _type(user, "discount_percent", "")
    assert _row(user, "discount") == ("Descuento", "—")
    _type(user, "discount_percent", "0")
    _tier(user, "custom")
    assert _el(user, "quote-unit_price").visible
    assert _row(user, "unit_price") == ("Precio unitario", "—")
    assert _row(user, "total") == ("Total", "—")


async def test_custom_price_rounds_up(user: User, db, ana):
    # AC-QTE-26: the `Money` rule of `QuoteRequest.unit_price`, not a second rounding
    job = _official(db)
    await _open_page(user)
    await _open_quote(user, job.id)
    _tier(user, "custom")
    _type(user, "unit_price", "1.500,5")
    assert _row(user, "unit_price") == ("Precio unitario", "$ 1.501")
    assert _row(user, "total") == ("Total", "$ 1.501")


# --- Download ---


async def test_custom_price_left_behind_is_not_sent(user: User, db, ana, downloads):
    # AC-QTE-30
    job = _official(db)
    await _open_page(user)
    await _open_quote(user, job.id)
    _tier(user, "custom")
    _type(user, "unit_price", "1.500")
    _tier(user, "3x")
    assert _el(user, "quote-unit_price").value == "1.500"
    assert not _el(user, "quote-unit_price").visible
    _download(user)
    await _notified(user, messages.QUOTE_DOWNLOADED)
    ((content, _),) = downloads
    assert "$ 1.977" in _pdf_text(content)
    assert messages.UNIT_PRICE_NOT_ALLOWED not in user.notify.messages


async def test_custom_price_download_with_discount(user: User, db, ana, downloads):
    # AC-QTE-19: the PDF total equals the live total
    job = _official(db)
    await _open_page(user)
    await _open_quote(user, job.id)
    _type(user, "client_name", "  Ana  ")
    _tier(user, "custom")
    _type(user, "unit_price", "1.500,5")
    _type(user, "quantity", "4")
    _type(user, "discount_percent", "10")
    live_total = _row(user, "total")[1]
    _download(user)
    await _notified(user, messages.QUOTE_DOWNLOADED)
    ((content, _),) = downloads
    text = _pdf_text(content)
    assert "Cliente: Ana" in text and "Descuento (10 %)" in text
    assert live_total == "$ 5.404" and f"Total {live_total}" in text


async def test_invalid_inputs_on_download(user: User, db, ana, downloads):
    # Errors under each field, nothing downloaded; an empty discount is not `0`
    job = _official(db)
    await _open_page(user)
    await _open_quote(user, job.id)
    _type(user, "client_name", "x" * 101)
    _type(user, "quantity", "1.001")
    _type(user, "discount_percent", "")
    _tier(user, "custom")
    _type(user, "unit_price", "0")
    _download(user)
    await user.should_see(marker="quote-download")
    await asyncio.sleep(0.1)
    assert _error(user, "client_name") == "Máximo 100 caracteres."
    assert _error(user, "quantity") == "El máximo es 1.000."
    assert _error(user, "discount_percent") == messages.REQUIRED
    assert _error(user, "unit_price") == messages.GREATER_THAN_ZERO
    _type(user, "quantity", "1,5")
    _type(user, "discount_percent", "101")
    _type(user, "unit_price", "")
    assert _error(user, "quantity") is None  # typing clears the field's error
    _download(user)
    await asyncio.sleep(0.1)
    assert _error(user, "quantity") == messages.INVALID_NUMBER
    assert _error(user, "discount_percent") == "El máximo es 100."
    assert _error(user, "unit_price") == messages.REQUIRED
    assert downloads == [] and user.download.http_responses == []
    assert _dialog_open(user)


async def test_stored_values_at_download_time(user: User, db, ana, downloads):
    # AC-QTE-28
    job = _official(db)
    await _open_page(user)
    await _open_quote(user, job.id)
    stored = db.get(PrintJob, job.id)
    stored.price_3x = 2100
    db.commit()
    _download(user)
    await _notified(user, messages.QUOTE_DOWNLOADED)
    ((content, _),) = downloads
    assert "Precio unitario $ 2.100" in _pdf_text(content)


async def test_job_turned_failed(user: User, db, ana, downloads):
    # AC-QTE-27a, AC-ERR-03
    job = _official(db)
    await _open_page(user)
    await _open_quote(user, job.id)
    stored = db.get(PrintJob, job.id)
    stored.status = "FAILED"
    stored.failure_reason = "Se despegó"
    db.commit()
    _download(user)
    await _notified(user, messages.ERROR_MESSAGES[ErrorCode.FAILED_JOB_QUOTE])
    assert downloads == []


async def test_job_deleted(user: User, db, ana, downloads):
    # AC-QTE-27b: the modal closes and the list reloads keeping the filter
    job = _official(db)
    other = _official(db, part_name="Soporte")
    await _open_page(user)
    _el(user, "status-filter").value = "OK"
    await _open_quote(user, job.id)
    job_service.delete_job(db, job.id)
    _download(user)
    await _notified(user, messages.NOT_FOUND)
    assert not _dialog_open(user)
    assert downloads == []
    markers = {m for e in user.current_layout.descendants() for m in e._markers}
    assert f"job-{job.id}" not in markers and f"job-{other.id}" in markers
    assert _el(user, "status-filter").value == "OK"


async def test_zero_unit_price(user: User, db, ana, downloads):
    # AC-QTE-25
    job = _official(db)
    stored = db.get(PrintJob, job.id)
    stored.production_cost = stored.price_2x = stored.price_3x = stored.price_4x = 0
    db.commit()
    await _open_page(user)
    await _open_quote(user, job.id)
    _tier(user, "2x")
    _download(user)
    await _notified(user, messages.ERROR_MESSAGES[ErrorCode.ZERO_UNIT_PRICE])
    assert downloads == []
    assert _error(user, "unit_price") is None


async def test_opening_a_job_deleted_meanwhile(user: User, db, ana):
    job = _official(db)
    await _open_page(user)
    job_service.delete_job(db, job.id)
    user.find(marker=f"job-{job.id}-quote").click()
    await _notified(user, messages.NOT_FOUND)
    assert not _dialog_open(user)


async def test_expired_session_on_download(user: User, db, ana, downloads, monkeypatch):
    job = _official(db)
    await _open_page(user)
    await _open_quote(user, job.id)
    later = clock.now() + timedelta(days=2)
    monkeypatch.setattr(clock, "now", lambda: later)
    _download(user)
    await _notified(user, messages.SESSION_EXPIRED)
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    assert downloads == []


async def test_unexpected_error(user: User, db, ana, downloads, monkeypatch, caplog):
    job = _official(db)

    def boom(*args):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(pdf_generator, "generate_quote_pdf", boom)
    await _open_page(user)
    await _open_quote(user, job.id)
    _type(user, "client_name", "CLIENTE-MARCADOR-1")
    _download(user)
    await _notified(user, messages.UNEXPECTED_ERROR)
    assert downloads == [] and _dialog_open(user)
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1 and "RuntimeError" in errors[0].getMessage()
    assert_no_markers(caplog, ["CLIENTE-MARCADOR-1", "Engranaje"])
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs


async def test_double_click_generates_one_pdf(user: User, db, ana, downloads, monkeypatch):
    # AC-QTE-21: **Descargar** is behind an `InFlightGuard`
    job = _official(db)
    calls: list[QuoteRequest] = []
    original = quote_modal._generate_pdf

    def slow(job_id, request):
        calls.append(request)
        time.sleep(0.3)
        return original(job_id, request)

    monkeypatch.setattr(quote_modal, "_generate_pdf", slow)
    await _open_page(user)
    await _open_quote(user, job.id)
    button = _el(user, "quote-download")
    _download(user)
    await asyncio.sleep(0.05)
    assert not button.enabled
    _download(user)  # disabled while in flight: no handler runs
    await _notified(user, messages.QUOTE_DOWNLOADED)
    assert len(calls) == 1 and len(downloads) == 1
    assert button.enabled


# --- Filament lines (D26, #92) ---


async def test_multi_line_job_preview_and_pdf(user: User, db, ana, downloads):
    # Until #99's `Filamentos` row, the `Filamento` row shows `filament_summary()`.
    printer, filament = _catalogs(db)
    petg = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PETG", color="Rojo", price_per_kg=30000)
    )
    data = {
        "part_name": "Soporte doble",
        "printer_id": printer.id,
        "filaments": [
            {"filament_id": filament.id, "grams_used": 27.19},
            {"filament_id": petg.id, "grams_used": 10},
        ],
        "print_time_minutes": 56,
        "status": "OK",
    }
    job = job_service.create_job(db, PrintJobCreate(**data))
    await _open_page(user)
    await _open_quote(user, job.id)
    assert _row(user, "filament") == ("Filamento", "Multifilamento")
    _download(user)
    await _notified(user, messages.QUOTE_DOWNLOADED)
    ((content, _),) = downloads
    assert len(PdfReader(io.BytesIO(content)).pages) == 1
    assert "Multifilamento" in _pdf_text(content)
