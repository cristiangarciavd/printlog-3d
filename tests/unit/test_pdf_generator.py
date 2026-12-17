"""Quote PDF service: helpers, layout, images, glyphs and logs (spec §4.4, §1.1).

AC-QTE-01 to 03, 12, 14 to 18 (16 reworded for D28), 20, 22; AC-QTE-19 (service side: live total =
PDF total); AC-LOG-01 (PDF case), AC-LOG-04 to 06.
"""

import io
import logging
from datetime import UTC, datetime

import pypdf
import pytest
from PIL import Image

from printlog import config, logging_setup
from printlog.models import PrintJob
from printlog.schemas.filament import (
    BRAND_MAX_LENGTH,
    COLOR_MAX_LENGTH,
    MATERIAL_MAX_LENGTH,
    FilamentCreate,
)
from printlog.schemas.print_job import PrintJobCreate
from printlog.schemas.printer import PrinterCreate
from printlog.schemas.quote import QuoteRequest
from printlog.services import clock, pdf_generator, storage
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services.pricing import compute_quote, format_ars
from tests.helpers import assert_no_markers, set_kwh, set_margin

NOW = datetime(2026, 3, 1, 14, 37, 52, tzinfo=UTC)
LOGGER = "printlog.services.pdf_generator"
OFFICIAL = {"quantity": 4, "selected_tier": "3x", "discount_percent": 10}


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOW)


@pytest.fixture
def catalog(db, monkeypatch):
    """The AC-PRC-01 printer and filament, at kWh 150 and the default margin 15 (E10)."""
    set_kwh(150)
    set_margin(15)
    printer = printer_service.create_printer(
        db, PrinterCreate(name="Bambu Lab A1", power_watts=150, spare_parts_cost=500000, useful_life_hours=5000)
    )
    filament = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PLA", color="Negro", price_per_kg=20000)
    )
    return printer, filament


def make_job(db, catalog, part_name="Engranaje", image: bytes | None = None) -> PrintJob:
    """The official job (§4.3, AC-PRC-31: `price_3x` 2300), optionally with an image."""
    printer, filament = catalog
    data = PrintJobCreate(
        part_name=part_name,
        printer_id=printer.id,
        filaments=[{"filament_id": filament.id, "grams_used": 27.19}],
        print_time_minutes=56,
        status="OK",
    )
    if image is None:
        return job_service.create_job(db, data)
    return job_service.create_job(db, data, image_intent="replace", image_data=image)


def png(width: int, height: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), (30, 120, 200)).save(out, format="PNG")
    return out.getvalue()


def generate(db, job, **request) -> pdf_generator.QuotePdf:
    return pdf_generator.generate_quote_pdf(db, job.id, QuoteRequest(**(OFFICIAL | request)))


def pdf_reader(result) -> pypdf.PdfReader:
    return pypdf.PdfReader(io.BytesIO(result.content))


def pdf_lines(result) -> list[str]:
    reader = pdf_reader(result)
    assert len(reader.pages) == 1
    return [line.strip() for line in reader.pages[0].extract_text().splitlines()]


def pdf_text(result) -> str:
    """All page text with line breaks removed (wrapped words join again)."""
    return "".join(pdf_lines(result))


def image_count(result) -> int:
    return sum(len(page.images) for page in pdf_reader(result).pages)


def records(caplog, name, level=logging.WARNING) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == name and r.levelno >= level]


def loaded_cmap() -> dict[int, str]:
    """The character map of the DejaVu Sans regular font, as the service loads it."""
    return pdf_generator._new_pdf().fonts[pdf_generator.FONT_FAMILY].cmap


# --- slug (AC-QTE-14) -------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Engranaje ñandú", "engranaje-nandu"),
        ("🙂", "pieza"),
        ("---", "pieza"),
        ("", "pieza"),
        ("  Soporte  #2 (v3) ", "soporte-2-v3"),
        ("ÀÉÎÕÜ ça", "aeiou-ca"),
        ("中 🙂 Tapa", "tapa"),
    ],
)
def test_slugify(name, slug):
    assert pdf_generator.slugify(name) == slug


def test_slugify_truncates_without_trailing_dash():
    name = "abcdefghi " * 6  # 60 chars; position 40 falls right after a space
    slug = pdf_generator.slugify(name)
    assert len(slug) <= 40
    assert not slug.endswith("-")
    assert slug == "abcdefghi-abcdefghi-abcdefghi-abcdefghi"


def test_slugify_long_word_is_cut_at_40():
    assert pdf_generator.slugify("x" * 60) == "x" * 40


# --- fit_image (AC-QTE-20) --------------------------------------------------------


@pytest.mark.parametrize(
    ("px", "mm"),
    [
        ((900, 1950), (41.538, 90.0)),
        ((3000, 2000), (80.0, 53.333)),
        ((300, 200), (50.8, 33.867)),
    ],
)
def test_fit_image(px, mm):
    w, h = pdf_generator.fit_image(*px)
    assert w == pytest.approx(mm[0], abs=0.01)
    assert h == pytest.approx(mm[1], abs=0.01)


def test_fit_image_box_and_dpi_arguments():
    assert pdf_generator.fit_image(1500, 1500, box_w_mm=10, box_h_mm=20, dpi=300) == (10, 10)


def test_fonts_ship_inside_the_package():
    names = {p.name for p in pdf_generator.FONT_DIR.iterdir()}
    assert {"DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "LICENSE"} <= names
    assert pdf_generator.FONT_DIR.parent.parent.name == "printlog"


# --- Content and layout -----------------------------------------------------------


def test_official_example(db, catalog, monkeypatch):  # AC-QTE-01, AC-QTE-18
    monkeypatch.setenv("BUSINESS_NAME", "Taller Ñandú 3D")
    config.get_settings.cache_clear()
    job = make_job(db, catalog)
    result = generate(db, job, client_name="Ana Pérez")
    lines = pdf_lines(result)
    expected = [
        "Taller Ñandú 3D",
        "Presupuesto",
        "Fecha: 01/03/2026",
        "Cliente: Ana Pérez",
        "Pieza Engranaje",
        "Filamentos PLA",
        "Cantidad 4",
        "Precio unitario $ 2.300",
        "Subtotal $ 9.200",
        "Descuento (10 %) −$ 920",
        "Total $ 8.280",
        "Precios en ARS. Sin IVA.",
    ]
    assert lines == expected
    assert result.content.startswith(b"%PDF")


def test_total_row_is_bold(db, catalog):  # AC-QTE-01
    job = make_job(db, catalog)
    page = pdf_reader(generate(db, job)).pages[0]
    fonts_by_text: dict[str, str] = {}

    def visitor(text, cm, tm, font_dict, font_size):
        if text.strip() and font_dict:
            fonts_by_text[text.strip()] = font_dict["/BaseFont"]

    page.extract_text(visitor_text=visitor)
    assert "Bold" in fonts_by_text["$ 8.280"]
    assert "Bold" in fonts_by_text["Total"]
    assert "Bold" not in fonts_by_text["$ 9.200"]


def test_full_discount(db, catalog):  # AC-QTE-02
    job = make_job(db, catalog)
    lines = pdf_lines(generate(db, job, discount_percent=100))
    assert "Descuento (100 %) −$ 9.200" in lines
    assert "Total $ 0" in lines


@pytest.mark.parametrize("request_data", [{"discount_percent": 0}, {}])
def test_no_discount_row(db, catalog, request_data):  # AC-QTE-03
    job = make_job(db, catalog)
    quote = QuoteRequest(quantity=4, selected_tier="3x", **request_data)
    result = pdf_generator.generate_quote_pdf(db, job.id, quote)
    text = pdf_text(result)
    assert "Descuento" not in text
    assert "Total $ 9.200" in pdf_lines(result)


@pytest.mark.parametrize("client_name", [None, "", "   "])
def test_no_client_line(db, catalog, client_name):  # AC-QTE-12
    job = make_job(db, catalog)
    assert "Cliente" not in pdf_text(generate(db, job, client_name=client_name))


def test_quantity_thousands(db, catalog):  # AC-QTE-22
    job = make_job(db, catalog)
    lines = pdf_lines(generate(db, job, quantity=1000, discount_percent=0))
    assert "Cantidad 1.000" in lines
    assert "Subtotal $ 2.300.000" in lines


@pytest.mark.parametrize(
    "request_data",
    [
        OFFICIAL,
        {"quantity": 7, "selected_tier": "2x", "discount_percent": 33},
        {"quantity": 1000, "selected_tier": "4x", "discount_percent": 1},
        {"quantity": 3, "selected_tier": "custom", "unit_price": 12345.4, "discount_percent": 17},
    ],
)
def test_live_total_equals_pdf_total(db, catalog, request_data):  # §7, AC-QTE-19
    job = make_job(db, catalog)
    quote = QuoteRequest(**request_data)
    unit_price = (
        quote.unit_price
        if quote.selected_tier == "custom"
        else getattr(job, f"price_{quote.selected_tier}")
    )
    live = format_ars(compute_quote(unit_price, quote.quantity, quote.discount_percent).total)
    lines = pdf_lines(pdf_generator.generate_quote_pdf(db, job.id, quote))
    assert f"Total {live}" in lines


def test_job_text_unchanged(db, catalog, engine):  # AC-QTE-17
    job = make_job(db, catalog, part_name="Soporte 🙂 中")
    generate(db, job)
    db.expire_all()
    assert db.get(PrintJob, job.id).part_name == "Soporte 🙂 中"


# --- Images (AC-QTE-15) -----------------------------------------------------------


def test_with_image(db, catalog):
    job = make_job(db, catalog, image=png(900, 1950))
    result = generate(db, job)
    assert image_count(result) == 1
    text = pdf_text(result)
    assert "Engranaje" in text and "$ 8.280" in text


def table_top(result) -> float:
    """The PDF y (from the bottom) where the `Pieza` label is drawn."""
    found: list[float] = []

    def visitor(text, cm, tm, font_dict, font_size):
        if text.strip() == "Pieza":
            found.append(tm[5])

    pdf_reader(result).pages[0].extract_text(visitor_text=visitor)
    (y,) = found
    return y


def test_no_image_leaves_no_gap(db, catalog, caplog):
    caplog.set_level(logging.DEBUG, logger="printlog")
    plain = make_job(db, catalog)
    with_image = make_job(db, catalog, image=png(900, 1950))
    no_image = generate(db, plain)
    image = generate(db, with_image)
    assert image_count(no_image) == 0
    # The image (90 mm tall) pushes the table down; without it the table moves up.
    gap_pt = table_top(no_image) - table_top(image)
    assert gap_pt == pytest.approx((90 + 4) / 25.4 * 72, abs=1)
    assert records(caplog, LOGGER) == []


def test_missing_image_file(db, catalog, caplog, settings):
    caplog.set_level(logging.DEBUG, logger="printlog")
    plain = make_job(db, catalog)
    job = make_job(db, catalog, image=png(300, 200))
    storage.image_file(job.image_path).unlink()
    result = generate(db, job)
    assert image_count(result) == 0
    assert table_top(result) == pytest.approx(table_top(generate(db, plain)))
    (warning,) = records(caplog, LOGGER)
    assert warning.levelno == logging.WARNING
    assert str(job.id) in warning.getMessage()
    assert job.image_path not in warning.getMessage()


def test_unreadable_image_propagates(db, catalog):
    job = make_job(db, catalog, image=png(300, 200))
    storage.image_file(job.image_path).write_bytes(b"not an image")
    with pytest.raises(Exception):
        generate(db, job)


# --- Single page (AC-QTE-16) ------------------------------------------------------


def test_worst_case_is_one_page(db, catalog, monkeypatch):  # AC-QTE-16 (reworded, D28)
    business = "B" * 100
    part = "P" * 150
    client = "C" * 100
    monkeypatch.setenv("BUSINESS_NAME", business)
    config.get_settings.cache_clear()
    printer, _ = catalog
    materials = [letter * MATERIAL_MAX_LENGTH for letter in "MNOQ"]
    filaments = [
        filament_service.create_filament(
            db,
            FilamentCreate(
                brand="b" * BRAND_MAX_LENGTH,
                material=material,
                color="c" * COLOR_MAX_LENGTH,
                price_per_kg=20000,
            ),
        )
        for material in materials
    ]
    data = PrintJobCreate(
        part_name=part,
        printer_id=printer.id,
        filaments=[{"filament_id": f.id, "grams_used": 10} for f in filaments],
        print_time_minutes=56,
        status="OK",
    )
    job = job_service.create_job(db, data, image_intent="replace", image_data=png(900, 1950))
    value = ", ".join(materials)
    assert len(value) == 206
    result = generate(db, job, client_name=client)
    assert len(pdf_reader(result).pages) == 1
    assert image_count(result) == 1
    text = pdf_text(result)
    for expected in (business, part, client, "Descuento (10 %) −$"):
        assert expected in text
    # The value wraps at its spaces, and a wrapped line's last space is not drawn.
    assert value.replace(" ", "") in text.replace(" ", "")
    assert "Notas" not in text and "Insumos utilizados" not in text


# --- Missing glyphs and logs (§1.1, AC-LOG-01, 04 to 06) --------------------------


def test_fpdf_logger_set_at_import():
    assert logging.getLogger("fpdf").level == logging.ERROR


def test_missing_glyphs_counted_once_each(db, catalog, caplog, engine):  # AC-LOG-05
    cmap = loaded_cmap()
    assert ord("🙂") not in cmap and ord("中") not in cmap
    caplog.set_level(logging.DEBUG)
    job = make_job(db, catalog, part_name="🙂🙂 中")
    result = generate(db, job)
    assert result.content.startswith(b"%PDF")
    (warning,) = records(caplog, LOGGER)
    message = warning.getMessage()
    assert f"job_id={job.id}" in message
    assert "count=2" in message
    assert not any(
        r.name.startswith("fpdf") and r.levelno >= logging.WARNING for r in caplog.records
    )
    db.expire_all()
    assert db.get(PrintJob, job.id).part_name == "🙂🙂 中"


def test_job_7_missing_glyphs(db, catalog, caplog):  # AC-LOG-05 with job id 7
    for _ in range(6):
        make_job(db, catalog)
    job = make_job(db, catalog, part_name="🙂🙂 中")
    assert job.id == 7
    caplog.set_level(logging.DEBUG)
    generate(db, job)
    (warning,) = records(caplog, LOGGER)
    assert "job_id=7" in warning.getMessage() and "count=2" in warning.getMessage()


def test_missing_glyphs_with_configure_logging(db, catalog, caplog):  # AC-LOG-04
    logging_setup.configure_logging()
    for _ in range(6):
        make_job(db, catalog)
    job = make_job(db, catalog, part_name="Soporte 🙂 中")
    assert job.id == 7
    caplog.set_level(logging.DEBUG, logger="printlog")
    result = generate(db, job)
    assert result.content.startswith(b"%PDF")
    assert not any(
        r.name.startswith("fpdf") and r.levelno >= logging.WARNING for r in caplog.records
    )
    (warning,) = records(caplog, LOGGER)
    assert "7" in warning.getMessage()
    assert_no_markers(caplog, ["🙂", "中"])


def test_covered_text_logs_nothing(db, catalog, caplog):  # AC-LOG-06
    caplog.set_level(logging.DEBUG)
    job = make_job(db, catalog, part_name="Engranaje ñandú — «Ω» Жук")
    generate(db, job, client_name="José Ángel Müller-Peña")
    assert records(caplog, LOGGER) == []


def test_business_name_glyphs_are_counted(db, catalog, caplog, monkeypatch):
    monkeypatch.setenv("BUSINESS_NAME", "Estudio 中")
    config.get_settings.cache_clear()
    caplog.set_level(logging.DEBUG)
    job = make_job(db, catalog, part_name="Tapa 中")
    generate(db, job, client_name="Ana 🙂")
    (warning,) = records(caplog, LOGGER)
    assert "count=2" in warning.getMessage()


def test_no_markers_in_pdf_logs(db, catalog, caplog):  # AC-LOG-01, PDF case
    caplog.set_level(logging.DEBUG)
    client_marker = "markerclient-k3j"
    part_marker = "markerpart-w8v"
    emoji_marker = "🦄🦄"
    markers = [client_marker, part_marker, emoji_marker, "🦄"]
    plain = make_job(db, catalog, part_name=f"{part_marker} 中")
    emoji_only = make_job(db, catalog, part_name=emoji_marker, image=png(300, 200))
    storage.image_file(emoji_only.image_path).unlink()  # adds the missing-image warning
    generate(db, plain, client_name=client_marker)
    generate(db, emoji_only, client_name=client_marker)
    assert len(records(caplog, LOGGER)) == 3  # 2 glyph warnings + 1 missing image
    assert_no_markers(caplog, markers)
