"""Quote PDF service (spec §4.4, §1.1 *PDF* and *Missing glyphs*).

Public API:

- `generate_quote_pdf(db, job_id, request) -> QuotePdf`: re-reads the job and
  returns the PDF bytes and the `cotizacion-{id}-{slug}-{AAAAMMDD}.pdf` name;
  the optional `Notas` and `Insumos utilizados` sections (D28) follow the table,
  and the PDF may run to several pages (nothing is cut)
- `slugify(part_name) -> str` and `fit_image(px_w, px_h, ...) -> (w_mm, h_mm)`:
  the pure helpers behind the filename and the image block

Synchronous and blocking (DB, disk, PDF build): the UI calls it through
`run.io_bound`. Log records carry the job id and counts only, never customer
text or file paths.
"""

import io
import logging
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from fpdf import FPDF, FontFace
from fpdf.enums import Align, TableBordersLayout, VAlign, XPos, YPos
from PIL import Image
from sqlalchemy.orm import Session

from printlog.config import get_settings
from printlog.schemas.quote import QuoteRequest
from printlog.services import clock, storage
from printlog.services.errors import DomainError, ErrorCode
from printlog.services.pricing import compute_quote, format_ars, format_int, material_types
from printlog.services.print_job import get_job

logger = logging.getLogger(__name__)

# fpdf2's own missing-glyph warning names the characters (customer text), so it
# is silenced here too, not only in `configure_logging()` (spec §1.1).
logging.getLogger("fpdf").setLevel(logging.ERROR)

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
FONT_FAMILY = "dejavu"
_FONT_FILES = {"": "DejaVuSans.ttf", "B": "DejaVuSans-Bold.ttf"}

SLUG_MAX_LENGTH = 40
SLUG_FALLBACK = "pieza"
_SLUG_SEPARATORS = re.compile(r"[^a-z0-9]+")

IMAGE_BOX_W_MM = 80
IMAGE_BOX_H_MM = 90
IMAGE_DPI = 150
_MM_PER_INCH = 25.4

# Layout (A4 portrait, mm and pt).
_MARGIN = 15
_HEADER_PT = 16
_TITLE_PT = 20
_BODY_PT = 11
_LINE_H = 6
_LABEL_COL_FRACTION = 3  # label : value = 3 : 7
_VALUE_COL_FRACTION = 7

# Spanish PDF texts (spec §4.4).
TITLE = "Presupuesto"
FILAMENTS_LABEL = "Filamentos"
NOTES_HEADING = "Notas"
SUPPLIES_HEADING = "Insumos utilizados"
BULLET = "•"
FOOTER = "Precios en ARS. Sin IVA."
_MINUS = "−"


@dataclass(frozen=True)
class QuotePdf:
    content: bytes
    filename: str


def slugify(part_name: str) -> str:
    """NFKD, ASCII only, lowercase, `-` runs, at most 40 chars; `"pieza"` when empty."""
    ascii_text = (
        unicodedata.normalize("NFKD", part_name).encode("ascii", "ignore").decode("ascii")
    )
    slug = _SLUG_SEPARATORS.sub("-", ascii_text.lower()).strip("-")
    slug = slug[:SLUG_MAX_LENGTH].rstrip("-")
    return slug or SLUG_FALLBACK


def fit_image(
    px_w: int,
    px_h: int,
    box_w_mm: float = IMAGE_BOX_W_MM,
    box_h_mm: float = IMAGE_BOX_H_MM,
    dpi: float = IMAGE_DPI,
) -> tuple[float, float]:
    """Size in mm that fits the box, keeps the aspect ratio and never upscales.

    The natural size is the pixel size at `dpi`; the scale is the largest one
    (at most 1) that keeps both sides inside the box.
    """
    if px_w <= 0 or px_h <= 0:
        raise ValueError("image size must be positive")
    natural_w = px_w / dpi * _MM_PER_INCH
    natural_h = px_h / dpi * _MM_PER_INCH
    scale = min(1.0, box_w_mm / natural_w, box_h_mm / natural_h)
    return natural_w * scale, natural_h * scale


def generate_quote_pdf(db: Session, job_id: int, request: QuoteRequest) -> QuotePdf:
    """The quote PDF for the stored job `job_id` (spec §4.4).

    Raises `NotFoundError` (no such job), `DomainError(FAILED_JOB_QUOTE)` (the
    job is `FAILED`, any tier) and `DomainError(ZERO_UNIT_PRICE)` (the resolved
    unit price is `0`), in that order. Tiers `2x`/`3x`/`4x` use the job's stored
    price; only `custom` uses `request.unit_price`. The job is never modified.
    """
    job = get_job(db, job_id)
    if job.status == "FAILED":
        raise DomainError(ErrorCode.FAILED_JOB_QUOTE, None)
    if request.selected_tier == "custom":
        unit_price = request.unit_price
    else:
        unit_price = getattr(job, f"price_{request.selected_tier}")
    if unit_price is None:
        # An `OK` job always has tier prices; a missing one is a data error.
        raise ValueError(f"job {job.id} has no stored price_{request.selected_tier}")
    if unit_price == 0:
        raise DomainError(ErrorCode.ZERO_UNIT_PRICE, None)

    totals = compute_quote(unit_price, request.quantity, request.discount_percent)
    settings = get_settings()
    # One instant for both the printed date and the filename (spec §4.4).
    local_now = clock.now().astimezone(ZoneInfo(settings.timezone))
    image = _load_image(job.id, job.image_path)
    # Stale ids (a line removed since the modal opened) drop out silently (D28).
    wanted = set(request.supply_line_ids)
    supplies = [line.name_snapshot for line in job.supply_lines if line.id in wanted]

    rows = [
        ("Pieza", job.part_name),
        (FILAMENTS_LABEL, material_types(job.filament_lines)),
        ("Cantidad", format_int(request.quantity)),
        ("Precio unitario", format_ars(unit_price)),
        ("Subtotal", format_ars(totals.subtotal)),
    ]
    if request.discount_percent > 0:
        rows.append(
            (
                f"Descuento ({request.discount_percent} %)",
                f"{_MINUS}{format_ars(totals.discount_amount)}",
            )
        )
    total_row = ("Total", format_ars(totals.total))

    pdf = _new_pdf()
    regular, bold = pdf.fonts[FONT_FAMILY], pdf.fonts[FONT_FAMILY + "B"]
    texts: list[tuple[str, object]] = []

    def write(text: str, size: float, style: str = "", height: float = _LINE_H) -> None:
        pdf.set_font(FONT_FAMILY, style, size)
        texts.append((text, bold if style else regular))
        pdf.multi_cell(
            0, height, text, align=Align.L, new_x=XPos.LMARGIN, new_y=YPos.NEXT
        )

    write(settings.business_name, _HEADER_PT, "B", 7)
    pdf.ln(2)
    write(TITLE, _TITLE_PT, "B", 9)
    pdf.ln(2)
    write(f"Fecha: {local_now:%d/%m/%Y}", _BODY_PT)
    if request.client_name is not None:
        write(f"Cliente: {request.client_name}", _BODY_PT)
    pdf.ln(4)

    if image is not None:
        data, (w_mm, h_mm) = image
        pdf.image(io.BytesIO(data), x=pdf.l_margin, y=pdf.get_y(), w=w_mm, h=h_mm)
        pdf.set_y(pdf.get_y() + h_mm + 4)

    pdf.set_font(FONT_FAMILY, "", _BODY_PT)
    bold_face = FontFace(emphasis="BOLD")
    with pdf.table(
        col_widths=(_LABEL_COL_FRACTION, _VALUE_COL_FRACTION),
        first_row_as_headings=False,
        v_align=VAlign.T,
        text_align=(Align.L, Align.L),
        borders_layout=TableBordersLayout.HORIZONTAL_LINES,
        line_height=_LINE_H,
        width=pdf.epw,
    ) as table:
        for label, value in rows:
            table.row((label, value))
            texts.extend(((label, regular), (value, regular)))
        total = table.row()
        for text in total_row:
            total.cell(text, style=bold_face)
            texts.append((text, bold))

    if request.notes is not None:
        pdf.ln(6)
        write(NOTES_HEADING, _BODY_PT, "B")
        write(request.notes, _BODY_PT)
    if supplies:
        pdf.ln(6)
        write(SUPPLIES_HEADING, _BODY_PT, "B")
        for name in supplies:
            write(f"{BULLET} {name}", _BODY_PT)

    pdf.ln(6)
    write(FOOTER, _BODY_PT)

    missing = _missing_glyph_count(
        (text, font.cmap) for text, font in texts  # type: ignore[attr-defined]
    )
    if missing > 0:
        logger.warning(
            "quote PDF for job_id=%s: font lacks glyphs, count=%s", job.id, missing
        )

    filename = f"cotizacion-{job.id}-{slugify(job.part_name)}-{local_now:%Y%m%d}.pdf"
    return QuotePdf(content=bytes(pdf.output()), filename=filename)


def _new_pdf() -> FPDF:
    pdf = FPDF(orientation="portrait", unit="mm", format="A4")
    pdf.set_margins(_MARGIN, _MARGIN, _MARGIN)
    pdf.set_auto_page_break(auto=True, margin=_MARGIN)
    for style, name in _FONT_FILES.items():
        pdf.add_font(FONT_FAMILY, style, FONT_DIR / name)
    pdf.add_page()
    return pdf


def _load_image(job_id: int, image_path: str | None) -> tuple[bytes, tuple[float, float]] | None:
    """The stored image bytes and their `fit_image()` size, or `None`.

    A file missing on disk logs one warning and is treated as "no image"
    (spec §1.1 *Missing file on disk*); any other error propagates.
    """
    if image_path is None:
        return None
    try:
        data = storage.image_file(image_path).read_bytes()
    except FileNotFoundError:
        logger.warning("quote PDF for job_id=%s: image file missing, omitted", job_id)
        return None
    with Image.open(io.BytesIO(data)) as img:
        size = fit_image(*img.size)
    return data, size


def _missing_glyph_count(texts: Iterable[tuple[str, dict[int, object]]]) -> int:
    """Distinct code points of the PDF text that the font drawing them lacks."""
    missing: set[int] = set()
    for text, cmap in texts:
        missing.update(ord(ch) for ch in text if ch not in "\n\r\t" and ord(ch) not in cmap)
    return len(missing)
