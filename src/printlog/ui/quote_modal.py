"""The quote modal: **Presupuesto PDF** on a job row (spec §5 `/` -> *Row Actions*).

Opening is not mutating: the job is read on the loop, every input is reset to
the defaults (client empty, quantity `1`, tier `3x`, discount `0`, custom
price empty, no notes, **Incluir insumos** unchecked) and the dialog opens.
While `Notas (opcional)` is empty it is not `persistent`, so an outside click
or Esc closes it; while the notes hold text (after trimming) the D17 guard
asks *¿Descartar los cambios?* first (D28).

**Notes and supplies (D28):** **Incluir insumos** is shown only for a job with
supply lines; checking it shows one checkbox per line (`position` order, all
checked again on every check). The request carries `notes` and the checked
lines' ids (`[]` while **Incluir insumos** is unchecked); prices never change.

The live preview shows the §4.4 table rows. Each numeric input is parsed with
`parse_int()` / `parse_decimal()` and then validated by the `QuoteRequest`
rule of its field (`_validated()`), so the custom price is rounded up by the
schema's `Money` type, not by a second rounding here. A row whose inputs are
empty or invalid shows `—`; totals come from `pricing.compute_quote()`.

**Descargar** is guarded by an `InFlightGuard` (outer) and `@require_user`;
`_generate_pdf()` runs in `run.io_bound` with its own session and re-reads the
job, so the PDF uses the stored values at that moment. `unit_price` is sent
only for **Otro precio**. Errors: inline under the field (validation),
notify (`failed_job_quote`, `zero_unit_price`, unexpected), or `not_found`
(the modal closes and the list reloads keeping the filter).
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from nicegui import run, ui
from pydantic import ValidationError

from printlog.database import db_session
from printlog.models import PrintJob
from printlog.schemas.quote import QuoteRequest, Tier
from printlog.services import pdf_generator
from printlog.services import print_job as job_service
from printlog.services.errors import DomainError, ErrorCode, NotFoundError
from printlog.services.pricing import compute_quote, material_types
from printlog.ui import messages
from printlog.ui.auth_guard import require_user
from printlog.ui.dialogs import guard_unsaved_changes
from printlog.ui.formatting import format_ars, format_int
from printlog.ui.inflight import InFlightGuard
from printlog.ui.parsing import NumberParseError, parse_decimal, parse_int

logger = logging.getLogger(__name__)

CUSTOM: Tier = "custom"
DEFAULT_TIER: Tier = "3x"
PRICE_TIERS: tuple[Tier, ...] = ("2x", "3x", "4x", "5x")
DEFAULT_QUANTITY = "1"
DEFAULT_DISCOUNT = "0"
MINUS = "−"

# Preview row keys (marker `quote-row-{key}` on the value, `-label` on the label).
ROW_KEYS = (
    "part",
    "filament",
    "quantity",
    "unit_price",
    "subtotal",
    "discount",
    "total",
    "notes",
    "supplies",
)

_TEXT = "overflow-wrap: anywhere"


@dataclass(frozen=True)
class QuoteJob:
    """What the modal shows of a job, read when it opens."""

    id: int
    part_name: str
    filament_label: str
    prices: Mapping[str, int | None]
    supplies: tuple[tuple[int, str], ...] = ()
    """`(id, name_snapshot)` of each supply line, in `position` order."""

    @classmethod
    def from_model(cls, job: PrintJob) -> "QuoteJob":
        return cls(
            id=job.id,
            part_name=job.part_name,
            filament_label=material_types(job.filament_lines),
            prices={
                "2x": job.price_2x,
                "3x": job.price_3x,
                "4x": job.price_4x,
                "5x": job.price_5x,
            },
            supplies=tuple((line.id, line.name_snapshot) for line in job.supply_lines),
        )


@dataclass
class QuoteForm:
    """Per-field validated values and the Spanish error of each invalid field."""

    tier: Tier
    values: dict[str, Any] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)

    def request(self) -> QuoteRequest:
        """The `QuoteRequest` to send; `unit_price` only for `custom` (AC-QTE-30)."""
        data = {"selected_tier": self.tier} | {
            k: v for k, v in self.values.items() if k != "unit_price" or self.tier == CUSTOM
        }
        return QuoteRequest.model_validate(data)


def _validated(name: str, value: Any) -> Any:
    """`value` after the `QuoteRequest` rule of field `name` (raises `ValidationError`)."""
    data: dict[str, Any] = {"quantity": 1, "selected_tier": CUSTOM if name == "unit_price" else "3x"}
    data[name] = value
    return getattr(QuoteRequest.model_validate(data), name)


def _first_error(exc: ValidationError) -> str:
    return messages.validation_message(exc.errors()[0])


def _notes_error(text: str | None) -> str | None:
    """The Spanish error of the notes text, or `None` when it is valid."""
    try:
        _validated("notes", text or "")
    except ValidationError as exc:
        return _first_error(exc)
    return None


def read_quote_form(
    client: str,
    tier: Tier,
    quantity: str,
    discount: str,
    custom_price: str,
    notes: str = "",
    supply_line_ids: Sequence[int] = (),
) -> QuoteForm:
    """Parse and validate each input on its own (an empty number is `Completá este campo.`)."""
    form = QuoteForm(tier=tier)
    for name, text in (("client_name", client), ("notes", notes)):
        try:
            form.values[name] = _validated(name, text)
        except ValidationError as exc:
            form.errors[name] = _first_error(exc)
    form.values["supply_line_ids"] = list(supply_line_ids)
    numbers: list[tuple[str, str, Callable[[str], Any]]] = [
        ("quantity", quantity, parse_int),
        ("discount_percent", discount, parse_int),
    ]
    if tier == CUSTOM:
        numbers.append(("unit_price", custom_price, parse_decimal))
    for name, text, parse in numbers:
        if not text.strip():
            form.errors[name] = messages.REQUIRED
            continue
        try:
            form.values[name] = _validated(name, parse(text))
        except NumberParseError as exc:
            form.errors[name] = exc.message
        except ValidationError as exc:
            form.errors[name] = _first_error(exc)
    return form


@dataclass(frozen=True)
class PreviewRow:
    label: str
    value: str
    visible: bool = True


def preview_rows(job: QuoteJob, form: QuoteForm) -> dict[str, PreviewRow]:
    """The §4.4 rows for the current inputs; `—` where an input they need is not valid."""
    quantity = form.values.get("quantity")
    discount = form.values.get("discount_percent")
    if form.tier == CUSTOM:
        unit_price = form.values.get("unit_price")
    else:
        unit_price = job.prices.get(form.tier)
    base = None if quantity is None or unit_price is None else compute_quote(unit_price, quantity, 0)
    totals = None if base is None or discount is None else compute_quote(unit_price, quantity, discount)

    # Only what the PDF will print: valid notes, and the checked lines (D28).
    notes = form.values.get("notes")
    wanted = set(form.values.get("supply_line_ids", ()))
    supplies = [name for line_id, name in job.supplies if line_id in wanted]

    def show(value: Any, fmt: Callable[[Any], str]) -> str:
        return messages.NO_VALUE if value is None else fmt(value)

    if discount is None:
        discount_row = PreviewRow(messages.QUOTE_ROW_DISCOUNT, messages.NO_VALUE)
    else:
        discount_row = PreviewRow(
            messages.QUOTE_ROW_DISCOUNT_PERCENT.format(n=discount),
            show(totals, lambda t: MINUS + format_ars(t.discount_amount)),
            visible=discount > 0,
        )
    return {
        "part": PreviewRow(messages.QUOTE_ROW_PART, job.part_name),
        "filament": PreviewRow(messages.QUOTE_ROW_FILAMENT, job.filament_label),
        "quantity": PreviewRow(messages.QUOTE_ROW_QUANTITY, show(quantity, format_int)),
        "unit_price": PreviewRow(messages.QUOTE_ROW_UNIT_PRICE, show(unit_price, format_ars)),
        "subtotal": PreviewRow(messages.QUOTE_ROW_SUBTOTAL, show(base, lambda t: format_ars(t.subtotal))),
        "discount": discount_row,
        "total": PreviewRow(messages.QUOTE_ROW_TOTAL, show(totals, lambda t: format_ars(t.total))),
        "notes": PreviewRow(messages.QUOTE_ROW_NOTES, notes or "", visible=notes is not None),
        "supplies": PreviewRow(messages.QUOTE_ROW_SUPPLIES, ", ".join(supplies), visible=bool(supplies)),
    }


def tier_options(job: QuoteJob) -> dict[str, str]:
    """Tier button labels: `2x $ 1.600` to `5x $ 3.300` (`—` when unset), then `Otro precio`."""
    options: dict[str, str] = {}
    for tier in PRICE_TIERS:
        price = job.prices.get(tier)
        options[tier] = f"{tier} {messages.NO_VALUE if price is None else format_ars(price)}"
    options[CUSTOM] = messages.QUOTE_CUSTOM_TIER
    return options


def _generate_pdf(job_id: int, request: QuoteRequest) -> pdf_generator.QuotePdf:
    """The PDF worker (blocking; run in `run.io_bound`), with its own session."""
    with db_session() as db:
        return pdf_generator.generate_quote_pdf(db, job_id, request)


def _validation_errors(exc: ValidationError) -> dict[str, str]:
    errors: dict[str, str] = {}
    for error in exc.errors():
        name = next((p for p in error["loc"] if isinstance(p, str)), None)
        if name is not None and name not in errors:
            errors[name] = messages.validation_message(error)
    return errors


class QuoteModal:
    """The one quote dialog of the dashboard; `reload_list()` re-reads the list keeping the filter."""

    def __init__(self, reload_list: Callable[[], bool]) -> None:
        self.reload_list = reload_list
        self.job: QuoteJob | None = None
        self._build()

    def _build(self) -> None:
        with ui.dialog().mark("quote-dialog") as self.dialog, ui.card().classes("w-full").style(
            "max-width: 560px"
        ):
            ui.label(messages.QUOTE_PDF).classes("text-h6")
            self.part_label = ui.label().classes("text-subtitle1 text-grey-8").style(_TEXT).mark(
                "quote-part"
            )
            self.client = ui.input(messages.QUOTE_CLIENT).classes("w-full").mark("quote-client_name")
            ui.label(messages.QUOTE_TIER).classes("text-caption text-grey-8")
            self.tier = ui.toggle({}, value=None).mark("quote-tier")
            self.custom_price = ui.input(messages.QUOTE_UNIT_PRICE).classes("w-full").mark(
                "quote-unit_price"
            )
            with ui.row().classes("w-full no-wrap gap-4"):
                self.quantity = ui.input(messages.QUOTE_QUANTITY).classes("col").mark("quote-quantity")
                self.discount = ui.input(messages.QUOTE_DISCOUNT).classes("col").mark(
                    "quote-discount_percent"
                )
            # The 2000-character limit shows at once, under the field (AC-QTE-39):
            # NiceGUI re-validates after the change handlers, so it is the validation.
            self.notes = ui.textarea(messages.QUOTE_NOTES, validation=_notes_error).classes(
                "w-full"
            ).props("autogrow").mark("quote-notes")
            self.include_supplies = ui.checkbox(messages.QUOTE_INCLUDE_SUPPLIES).mark(
                "quote-include-supplies"
            )
            self.supplies_box = ui.column().classes("q-pl-lg gap-0").mark("quote-supplies")
            self.supply_checks: list[tuple[int, ui.checkbox]] = []
            self._build_preview()
            with ui.row().classes("w-full justify-end"):
                self.download_button = ui.button(messages.DOWNLOAD, on_click=self._on_download).mark(
                    "quote-download"
                )
        self.download_guard = InFlightGuard(self.download_button)
        # D17 guard, active only while the notes hold text (D28): `_sync_guard()`
        # drops `persistent` again while they are empty, so Esc closes at once.
        guard_unsaved_changes(self.dialog, self.has_notes, marker="quote-discard")
        self._sync_guard()
        for name, element in self._error_inputs().items():
            if name != "notes":
                element.on_value_change(lambda _, e=element: self._on_change(e))
        self.notes.on_value_change(self._on_notes_change)
        self.tier.on_value_change(self._on_tier_change)
        self.include_supplies.on_value_change(self._on_include_change)

    def _build_preview(self) -> None:
        self.row_labels: dict[str, ui.label] = {}
        self.row_values: dict[str, ui.label] = {}
        with ui.element("div").classes("w-full gap-x-6 gap-y-1 q-mt-sm").style(
            "display: grid; grid-template-columns: auto minmax(0, 1fr)"
        ).mark("quote-preview"):
            for key in ROW_KEYS:
                bold = " text-weight-bold" if key == "total" else ""
                self.row_labels[key] = ui.label().classes(bold).mark(f"quote-row-{key}-label")
                style = _TEXT + ("; white-space: pre-line" if key == "notes" else "")
                self.row_values[key] = ui.label().classes(bold).style(style).mark(f"quote-row-{key}")

    def _error_inputs(self) -> dict[str, ui.input]:
        return {
            "client_name": self.client,
            "quantity": self.quantity,
            "discount_percent": self.discount,
            "unit_price": self.custom_price,
            "notes": self.notes,
        }

    # --- Form state (not mutating) ---

    def form(self) -> QuoteForm:
        return read_quote_form(
            self.client.value or "",
            self.tier.value or DEFAULT_TIER,
            self.quantity.value or "",
            self.discount.value or "",
            self.custom_price.value or "",
            self.notes.value or "",
            self.selected_supply_ids(),
        )

    def selected_supply_ids(self) -> list[int]:
        """The checked lines' ids; `[]` while **Incluir insumos** is unchecked."""
        if not self.include_supplies.value:
            return []
        return [line_id for line_id, check in self.supply_checks if check.value]

    def has_notes(self) -> bool:
        return bool((self.notes.value or "").strip())

    def _sync_guard(self) -> None:
        if self.has_notes():
            self.dialog.props("persistent")
        else:
            self.dialog.props(remove="persistent")

    def show_errors(self, errors: Mapping[str, str]) -> None:
        for name, element in self._error_inputs().items():
            element.error = errors.get(name)

    def refresh_preview(self) -> None:
        if self.job is None:
            return
        for key, row in preview_rows(self.job, self.form()).items():
            self.row_labels[key].text = row.label
            self.row_values[key].text = row.value
            self.row_labels[key].set_visibility(row.visible)
            self.row_values[key].set_visibility(row.visible)

    def _on_change(self, element: ui.input) -> None:
        element.error = None
        self.refresh_preview()

    def _on_notes_change(self) -> None:
        self._sync_guard()
        self.refresh_preview()

    def _on_include_change(self) -> None:
        included = bool(self.include_supplies.value)
        if included:  # every check starts with all lines checked again
            for _, check in self.supply_checks:
                check.value = True
        self.supplies_box.set_visibility(included)
        self.refresh_preview()

    def _set_supplies(self, supplies: Sequence[tuple[int, str]]) -> None:
        self.supplies_box.clear()
        self.supply_checks = []
        with self.supplies_box:
            for i, (line_id, name) in enumerate(supplies):
                check = ui.checkbox(name, value=True).style(_TEXT).mark(f"quote-supply-{i}")
                check.on_value_change(self.refresh_preview)
                self.supply_checks.append((line_id, check))
        self.include_supplies.value = False
        self.include_supplies.set_visibility(bool(supplies))
        self.supplies_box.set_visibility(False)

    def _on_tier_change(self) -> None:
        self.custom_price.set_visibility(self.tier.value == CUSTOM)
        self.refresh_preview()

    # --- Opening (not mutating) ---

    def open(self, job_id: int) -> None:
        """**Presupuesto PDF**: the job read again, every input back to its default."""
        with self.dialog:  # stable slot: a reload deletes the clicked row button
            try:
                with db_session() as db:
                    job = job_service.get_job(db, job_id)
                    failed = job.status == "FAILED"
                    loaded = QuoteJob.from_model(job)
            except NotFoundError:
                self._job_not_found()
                return
            except Exception as exc:  # noqa: BLE001 - never customer text in logs
                logger.error("Reading print job %d failed: %s", job_id, type(exc).__name__)
                ui.notify(messages.UNEXPECTED_ERROR, type="negative")
                return
            if failed:  # turned `FAILED` in another tab since the list was rendered
                self.reload_list()
                ui.notify(messages.ERROR_MESSAGES[ErrorCode.FAILED_JOB_QUOTE], type="negative")
                return
            self.job = loaded
            self.part_label.text = loaded.part_name
            self.tier.options = tier_options(loaded)
            self.tier.update()
            self.client.value = ""
            self.quantity.value = DEFAULT_QUANTITY
            self.discount.value = DEFAULT_DISCOUNT
            self.custom_price.value = ""
            self.notes.value = ""
            self._set_supplies(loaded.supplies)
            self._sync_guard()
            self.tier.value = DEFAULT_TIER
            self._on_tier_change()
            self.show_errors({})
            self.dialog.open()

    def _job_not_found(self) -> None:
        self.dialog.close()
        self.reload_list()
        ui.notify(messages.NOT_FOUND, type="negative")

    # --- Download (mutating: a session check, a guarded service call) ---

    async def _on_download(self) -> None:
        if not self.dialog.value:  # a queued click after the modal closed
            return
        await self.download_guard.run(self.download)

    @require_user
    async def download(self) -> None:
        job = self.job
        if not self.dialog.value or job is None:
            return
        form = self.form()
        self.show_errors(form.errors)
        if form.errors:
            return
        try:
            request = form.request()
        except ValidationError as exc:
            self.show_errors(_validation_errors(exc))
            return
        try:
            pdf = await run.io_bound(_generate_pdf, job.id, request)
        except DomainError as exc:
            ui.notify(
                messages.ERROR_MESSAGES.get(exc.code, messages.UNEXPECTED_ERROR), type="negative"
            )
            return
        except NotFoundError:
            self._job_not_found()
            return
        except Exception as exc:  # noqa: BLE001 - never customer text in logs
            logger.error("Generating the quote PDF for job %d failed: %s", job.id, type(exc).__name__)
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        ui.download.content(pdf.content, pdf.filename)
        ui.notify(messages.QUOTE_DOWNLOADED, type="positive")
