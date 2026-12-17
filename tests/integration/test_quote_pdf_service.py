"""`services/pdf_generator.generate_quote_pdf` against the DB (spec §4.4).

AC-QTE-09, 10 (service), 11, 13; `not_found`; the job is re-read, never passed in.
"""

import io
from datetime import UTC, datetime

import pypdf
import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from printlog import config
from printlog.models import PrintJob
from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.schemas.print_job import PrintJobCreate
from printlog.schemas.printer import PrinterCreate, PrinterUpdate
from printlog.schemas.quote import QuoteRequest
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services.errors import DomainError, ErrorCode, NotFoundError
from printlog.services.pdf_generator import generate_quote_pdf

from tests.helpers import set_kwh

NOW = datetime(2026, 3, 1, 14, 37, 52, tzinfo=UTC)


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOW)


def make_catalog(db, power_watts=150, wear=100, price=20000):
    printer = printer_service.create_printer(
        db, PrinterCreate(name="Bambu Lab A1", power_watts=power_watts, spare_parts_cost=wear * 5000, useful_life_hours=5000)
    )
    filament = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PLA", color="Negro", price_per_kg=price)
    )
    return printer, filament


def make_job(db, printer, filament, **overrides) -> PrintJob:
    data = {
        "part_name": "Engranaje",
        "printer_id": printer.id,
        "filaments": [{"filament_id": filament.id, "grams_used": 27.19}],
        "print_time_minutes": 56,
        "status": "OK",
    } | overrides
    return job_service.create_job(db, PrintJobCreate(**data))


def pdf_lines(content: bytes) -> list[str]:
    reader = pypdf.PdfReader(io.BytesIO(content))
    assert len(reader.pages) == 1
    return [line.strip() for line in reader.pages[0].extract_text().splitlines()]


def quote(**data) -> QuoteRequest:
    return QuoteRequest(**({"quantity": 4, "selected_tier": "3x"} | data))


@pytest.fixture
def official_job(db, monkeypatch) -> PrintJob:
    set_kwh(150)
    printer, filament = make_catalog(db)
    job = make_job(db, printer, filament)
    assert (job.price_2x, job.price_3x, job.price_4x, job.price_5x) == (1400, 2000, 2700, 3300)
    return job


def test_not_found(db):
    with pytest.raises(NotFoundError) as exc:
        generate_quote_pdf(db, 999, quote())
    assert (exc.value.resource, exc.value.loc) == ("print_job", "job_id")


@pytest.mark.parametrize(
    "request_data",
    [
        {"selected_tier": "2x"},
        {"selected_tier": "3x"},
        {"selected_tier": "4x"},
        {"selected_tier": "5x"},
        {"selected_tier": "custom", "unit_price": 5000},
    ],
)
def test_failed_job_quote(db, monkeypatch, request_data):  # AC-QTE-10
    set_kwh(150)
    printer, filament = make_catalog(db)
    job = make_job(db, printer, filament, status="FAILED", failure_reason="Warping")
    with pytest.raises(DomainError) as exc:
        generate_quote_pdf(db, job.id, quote(**request_data))
    assert (exc.value.code, exc.value.field) == (ErrorCode.FAILED_JOB_QUOTE, None)


def test_failed_job_with_zero_cost_reports_failed_first(db, monkeypatch):
    set_kwh(0)
    printer, filament = make_catalog(db, wear=0, price=0)
    job = make_job(db, printer, filament, status="FAILED", failure_reason="Warping")
    with pytest.raises(DomainError) as exc:
        generate_quote_pdf(db, job.id, quote(selected_tier="2x"))
    assert exc.value.code == ErrorCode.FAILED_JOB_QUOTE


@pytest.mark.parametrize("tier", ["2x", "3x", "4x", "5x"])
def test_zero_unit_price(db, monkeypatch, tier):  # AC-QTE-11
    set_kwh(0)
    printer, filament = make_catalog(db, wear=0, price=0)
    job = make_job(db, printer, filament)
    assert job.production_cost == 0
    with pytest.raises(DomainError) as exc:
        generate_quote_pdf(db, job.id, quote(selected_tier=tier))
    assert (exc.value.code, exc.value.field) == (ErrorCode.ZERO_UNIT_PRICE, None)


def test_zero_cost_job_custom_price_works(db, monkeypatch):
    set_kwh(0)
    printer, filament = make_catalog(db, wear=0, price=0)
    job = make_job(db, printer, filament)
    result = generate_quote_pdf(
        db, job.id, quote(selected_tier="custom", unit_price=2500, discount_percent=0)
    )
    lines = pdf_lines(result.content)
    assert "Precio unitario $ 2.500" in lines
    assert "Total $ 10.000" in lines


def test_stored_tier_after_catalog_change(db, monkeypatch, official_job):  # AC-QTE-09
    job = official_job
    filament_id = job.filament_lines[0].filament_id
    filament_service.update_filament(db, filament_id, FilamentUpdate(price_per_kg=90000))
    printer_service.update_printer(db, job.printer_id, PrinterUpdate(spare_parts_cost=25000000, useful_life_hours=5000))
    set_kwh(900)
    result = generate_quote_pdf(db, job.id, quote(discount_percent=10))
    lines = pdf_lines(result.content)
    assert "Precio unitario $ 2.000" in lines
    assert "Total $ 7.200" in lines


def test_stored_tier_is_read_now(db, engine, official_job):
    """The service re-reads the row: a price stored after the job was loaded is used."""
    with Session(engine) as other:
        other.get(PrintJob, official_job.id).price_4x = 3000
        other.commit()
    db.expire_all()
    lines = pdf_lines(generate_quote_pdf(db, official_job.id, quote(selected_tier="4x")).content)
    assert "Precio unitario $ 3.000" in lines


def test_5x_tier(db, official_job):  # AC-QTE-42
    lines = pdf_lines(
        generate_quote_pdf(
            db, official_job.id, quote(selected_tier="5x", quantity=2, discount_percent=0)
        ).content
    )
    assert "Precio unitario $ 3.300" in lines
    assert "Total $ 6.600" in lines
    with pytest.raises(ValidationError) as exc:
        quote(selected_tier="5x", unit_price=5000)
    assert [e["type"] for e in exc.value.errors()] == ["unit_price_not_allowed"]


def test_5x_tier_above_custom_cap(db, official_job):  # AC-QTE-44
    """A stored tier has no cap (E9's `price_5x`); a typed custom price keeps it."""
    official_job.price_5x = 1_683_608_000_000
    db.commit()
    request = quote(selected_tier="5x", quantity=1000, discount_percent=0)
    lines = pdf_lines(generate_quote_pdf(db, official_job.id, request).content)
    assert "Precio unitario $ 1.683.608.000.000" in lines
    assert "Total $ 1.683.608.000.000.000" in lines
    with pytest.raises(ValidationError) as exc:
        quote(selected_tier="custom", unit_price=300_000_001)
    assert [(e["type"], e["loc"]) for e in exc.value.errors()] == [
        ("less_than_equal", ("unit_price",))
    ]


def test_custom_uses_request_price(db, official_job):
    lines = pdf_lines(
        generate_quote_pdf(
            db, official_job.id, quote(selected_tier="custom", unit_price=0.3, quantity=2)
        ).content
    )
    assert "Precio unitario $ 1" in lines
    assert "Subtotal $ 2" in lines


def test_filename_and_date_from_one_instant(db, monkeypatch):  # AC-QTE-13
    set_kwh(150)
    monkeypatch.setenv("TIMEZONE", "America/Argentina/Mendoza")
    config.get_settings.cache_clear()
    printer, filament = make_catalog(db)
    for _ in range(11):
        make_job(db, printer, filament)
    job = make_job(db, printer, filament, part_name="Engranaje ñandú")
    assert job.id == 12
    calls: list[int] = []

    def fake_now():
        calls.append(1)
        return datetime(2026, 12, 3, 1, 30, tzinfo=UTC)

    monkeypatch.setattr(clock, "now", fake_now)
    result = generate_quote_pdf(db, job.id, quote())
    assert result.filename == "cotizacion-12-engranaje-nandu-20261202.pdf"
    assert "Fecha: 02/12/2026" in pdf_lines(result.content)
    assert calls == [1]


def test_settings_read_at_call_time(db, monkeypatch, official_job):
    first = generate_quote_pdf(db, official_job.id, quote())
    monkeypatch.setenv("BUSINESS_NAME", "Otro Taller")
    monkeypatch.setenv("TIMEZONE", "Asia/Tokyo")
    config.get_settings.cache_clear()
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 3, 1, 20, 0, tzinfo=UTC))
    second = generate_quote_pdf(db, official_job.id, quote())
    assert pdf_lines(first.content)[0] == "3D Print Studio"
    assert pdf_lines(second.content)[0] == "Otro Taller"
    assert second.filename.endswith("-20260302.pdf")


def test_multi_line_job_shows_the_material_types(db, monkeypatch):  # AC-QTE-33, PLA + pla
    set_kwh(150)
    printer, filament = make_catalog(db)
    glow = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="pla", color="Glow", price_per_kg=35000)
    )
    filaments = [
        {"filament_id": filament.id, "grams_used": 27.19},
        {"filament_id": glow.id, "grams_used": 10.5},
    ]
    job = make_job(db, printer, filament, filaments=filaments)
    assert job.price_3x == 3100
    lines = pdf_lines(generate_quote_pdf(db, job.id, quote(discount_percent=0)).content)
    assert "Filamentos PLA" in lines
    assert "Precio unitario $ 3.100" in lines
