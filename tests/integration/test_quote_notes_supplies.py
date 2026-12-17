"""Quote PDF D28 content: `Filamentos`, `Fecha`, `Notas`, `Insumos utilizados` (spec §4.4).

AC-QTE-33, 34, 36, 38, 40; AC-LOG-01 (PDF with notes and supplies); prices
are identical with and without notes and selected supplies.
"""

import io
import logging
from datetime import UTC, datetime

import pypdf
import pytest

from printlog import config
from printlog.models import Filament, Printer, PrintJob, Supply
from printlog.schemas.filament import MATERIAL_MAX_LENGTH, FilamentCreate
from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.schemas.printer import PrinterCreate
from printlog.schemas.quote import QuoteRequest
from printlog.schemas.supply import NAME_MAX_LENGTH, SupplyCreate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services import supply as supply_service
from printlog.services.pdf_generator import generate_quote_pdf
from tests.helpers import assert_no_markers

NOW = datetime(2026, 3, 1, 14, 37, 52, tzinfo=UTC)
AC_QTE_31 = {"quantity": 4, "selected_tier": "3x", "discount_percent": 10}
AC_QTE_31_ROWS = [
    "Precio unitario $ 2.777",
    "Subtotal $ 11.108",
    "Descuento (10 %) −$ 1.110",
    "Total $ 9.998",
]


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOW)
    monkeypatch.setenv("DEFAULT_KWH_COST", "150")
    config.get_settings.cache_clear()


def make_printer(db) -> Printer:
    data = PrinterCreate(name="Bambu Lab A1", power_watts=150, wear_cost_per_hour=100)
    return printer_service.create_printer(db, data)


def make_filament(db, material="PLA", color="Negro", price=20000) -> Filament:
    data = FilamentCreate(brand="Grilon3", material=material, color=color, price_per_kg=price)
    return filament_service.create_filament(db, data)


def make_supply(db, name="Imán 10 mm", unit_cost=150) -> Supply:
    return supply_service.create_supply(db, SupplyCreate(name=name, unit_cost=unit_cost))


def otro(name, quantity=1, unit_cost=500) -> dict:
    return {"supply_id": None, "quantity": quantity, "name": name, "unit_cost": unit_cost}


def make_job(db, printer, filaments, supplies=(), **overrides) -> PrintJob:
    data = {
        "part_name": "Engranaje",
        "printer_id": printer.id,
        "filaments": [{"filament_id": f.id, "grams_used": g} for f, g in filaments],
        "supplies": list(supplies),
        "print_time_minutes": 56,
        "status": "OK",
    } | overrides
    return job_service.create_job(db, PrintJobCreate(**data))


def generate(db, job_id, **request):
    return generate_quote_pdf(db, job_id, QuoteRequest(**(AC_QTE_31 | request)))


def pages(content: bytes) -> list[str]:
    return [page.extract_text() for page in pypdf.PdfReader(io.BytesIO(content)).pages]


def one_page_lines(content: bytes) -> list[str]:
    (text,) = pages(content)
    return [line.strip() for line in text.splitlines()]


def squeezed(content: bytes) -> str:
    """All pages' text without whitespace: wrapped words and lines join again."""
    return "".join("".join(text.split()) for text in pages(content))


@pytest.fixture
def e4(db):
    """E4 (§4.3): E1 + `Imán 10 mm` 150 x 2 + Otro `Caja` 500 x 1."""
    printer, negro, iman = make_printer(db), make_filament(db), make_supply(db)
    job = make_job(
        db,
        printer,
        [(negro, 27.19)],
        [{"supply_id": iman.id, "quantity": 2}, otro("Caja", 1, 500)],
    )
    assert job.price_3x == 2777
    iman_line, caja_line = job.supply_lines
    return job, iman_line.id, caja_line.id


# --- Filamentos row (AC-QTE-33) -----------------------------------------------------


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        ((("PLA", "Negro"),), "PLA"),
        ((("PLA", "Blanco"), ("PLA", "Negro")), "PLA"),
        ((("PLA", "Negro"), ("PETG", "Rojo")), "PLA, PETG"),
        (
            (("PLA", "Negro"), ("PLA Silk", "Oro"), ("PLA Glow", "Verde"), ("PETG", "Rojo")),
            "PLA, PLA Silk, PLA Glow, PETG",
        ),
        ((("PLA", "Negro"), ("pla", "Glow")), "PLA"),
    ],
)
def test_filamentos_row(db, lines, expected):  # AC-QTE-33
    printer = make_printer(db)
    filaments = [(make_filament(db, material=m, color=c), 10) for m, c in lines]
    job = make_job(db, printer, filaments)
    rows = one_page_lines(generate(db, job.id).content)
    assert f"Filamentos {expected}" in rows
    assert not any(row.startswith("Filamento ") for row in rows)
    for _, color in lines:  # no colours or brands
        assert all(color not in row and "Grilon3" not in row for row in rows if row.startswith("Filamentos"))


# --- Fecha (AC-QTE-34) --------------------------------------------------------------


def test_fecha_is_the_generation_date(db, monkeypatch):  # AC-QTE-34
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 16, 15, 0, tzinfo=UTC))
    printer, negro = make_printer(db), make_filament(db)
    printed_at = datetime(2026, 3, 1, 15, 0, tzinfo=UTC)
    job = make_job(db, printer, [(negro, 27.19)], printed_at=printed_at)
    result = generate(db, job.id)
    rows = one_page_lines(result.content)
    assert "Fecha: 16/12/2026" in rows
    assert not any("01/03/2026" in row for row in rows)
    assert result.filename.endswith("-20261216.pdf")


# --- Notas and Insumos utilizados (AC-QTE-36, 38) -----------------------------------


def test_notes_and_one_supply(db, e4):  # AC-QTE-36
    job, _, caja = e4
    rows = one_page_lines(generate(db, job.id, notes="Entrega en 5 días", supply_line_ids=[caja]).content)
    for row in AC_QTE_31_ROWS:
        assert row in rows
    total = rows.index("Total $ 9.998")
    assert rows[total + 1 :] == [
        "Notas",
        "Entrega en 5 días",
        "Insumos utilizados",
        "• Caja",
        "Precios en ARS. Sin IVA.",
    ]
    assert not any("Imán" in row for row in rows)


def test_neither_section(db, e4):  # AC-QTE-36
    job, *_ = e4
    rows = one_page_lines(generate(db, job.id).content)
    total = rows.index("Total $ 9.998")
    assert rows[total + 1 :] == ["Precios en ARS. Sin IVA."]


def test_notes_only_and_supplies_only(db, e4):
    job, iman, caja = e4
    rows = one_page_lines(generate(db, job.id, notes="Línea 1\nLínea 2").content)
    assert rows[rows.index("Total $ 9.998") + 1 :] == [
        "Notas",
        "Línea 1",
        "Línea 2",
        "Precios en ARS. Sin IVA.",
    ]
    # Position order, whatever the request order.
    rows = one_page_lines(generate(db, job.id, supply_line_ids=[caja, iman]).content)
    assert rows[rows.index("Total $ 9.998") + 1 :] == [
        "Insumos utilizados",
        "• Imán 10 mm",
        "• Caja",
        "Precios en ARS. Sin IVA.",
    ]


def test_prices_do_not_depend_on_notes_or_supplies(db, e4):
    job, iman, caja = e4
    plain = one_page_lines(generate(db, job.id).content)
    full = one_page_lines(generate(db, job.id, notes="Nota", supply_line_ids=[iman, caja]).content)
    assert full[: plain.index("Total $ 9.998") + 1] == plain[: plain.index("Total $ 9.998") + 1]
    for row in AC_QTE_31_ROWS:
        assert row in full


def test_two_otro_lines_with_the_same_name_are_both_listed(db):
    printer, negro = make_printer(db), make_filament(db)
    job = make_job(db, printer, [(negro, 27.19)], [otro("Caja"), otro("Caja", 2, 300)])
    ids = [line.id for line in job.supply_lines]
    rows = one_page_lines(generate(db, job.id, supply_line_ids=ids).content)
    assert rows.count("• Caja") == 2


def test_stale_and_foreign_ids_drop_out(db, e4):  # AC-QTE-38
    job, iman, caja = e4
    printer, negro = make_printer(db), make_filament(db, color="Blanco")
    other = make_job(db, printer, [(negro, 10)], [otro("Ajena")])
    foreign = other.supply_lines[0].id
    # Another tab removes `Imán 10 mm`: the kept `Caja` line keeps its id.
    job_service.update_job(db, job.id, PrintJobUpdate(supplies=[otro("Caja", 1, 500)]))
    db.expire_all()
    stored = db.get(PrintJob, job.id)
    assert [line.id for line in stored.supply_lines] == [caja]
    price_3x = stored.price_3x
    rows = one_page_lines(generate(db, job.id, supply_line_ids=[iman, foreign, caja]).content)
    assert rows[rows.index(next(r for r in rows if r.startswith("Total"))) + 1 :] == [
        "Insumos utilizados",
        "• Caja",
        "Precios en ARS. Sin IVA.",
    ]
    assert f"Precio unitario $ {price_3x:,}".replace(",", ".") in rows
    # Only stale ids: no section, no error.
    rows = one_page_lines(generate(db, job.id, supply_line_ids=[iman]).content)
    assert "Insumos utilizados" not in rows


# --- Long content (AC-QTE-40) -------------------------------------------------------


def test_long_content_is_never_cut(db):  # AC-QTE-40
    printer = make_printer(db)
    materials = [f"Mat{i:02d}" + "q" * (MATERIAL_MAX_LENGTH - 5) for i in range(16)]
    assert all(len(m) == 50 for m in materials)
    filaments = [(make_filament(db, material=m), 1) for m in materials]
    names = [f"Ins{i:02d}" + "z" * (NAME_MAX_LENGTH - 5) for i in range(10)]
    supplies = [otro(name) for name in names]
    job = make_job(db, printer, filaments, supplies)
    word = "N" * 499
    notes = "\n".join([word] * 4) + "\n" + "N" * (2000 - 4 * 500)
    assert len(notes) == 2000 and " " not in notes
    ids = [line.id for line in job.supply_lines]
    result = generate(db, job.id, notes=notes, supply_line_ids=ids)
    assert len(pages(result.content)) >= 1
    text = squeezed(result.content)
    assert ", ".join(materials).replace(" ", "") in text
    assert notes.replace("\n", "") in text
    for name in names:
        assert name in text
    assert "Total" in text and "PreciosenARS.SinIVA." in text


# --- Logs (AC-LOG-01) ---------------------------------------------------------------


def test_no_notes_or_supply_names_in_logs(db, caplog):  # AC-LOG-01, PDF with notes and supplies
    caplog.set_level(logging.DEBUG)
    notes_marker = "markernotes-q7z 🦄"
    supply_marker = "markersupply-h2x"
    otro_marker = "markerotro-p5m"
    printer, negro = make_printer(db), make_filament(db)
    supply = make_supply(db, name=supply_marker)
    job = make_job(
        db, printer, [(negro, 27.19)], [{"supply_id": supply.id, "quantity": 1}, otro(otro_marker)]
    )
    caplog.clear()
    ids = [line.id for line in job.supply_lines]
    result = generate(db, job.id, notes=notes_marker, supply_line_ids=ids)
    assert supply_marker in squeezed(result.content)
    assert_no_markers(caplog, [notes_marker, "markernotes", "🦄", supply_marker, otro_marker])
