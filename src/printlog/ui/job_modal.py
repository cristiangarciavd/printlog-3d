"""The job create / edit modal on `/` (spec §5 *New / Edit Job Modal*).

One `JobModal` per page, built once outside the list container that
`Dashboard.reload()` re-renders. Opening it is not mutating: the job and the
selector options are read on the loop in one `db_session()` and copied into
plain dataclasses (`ui/job_form.py`), so the live preview never lazy-loads.

**Guardar** is guarded by an `InFlightGuard` (outer) and `@require_user`;
the service call runs in `run.io_bound` through `_save_job()`, which opens
its own session. A save closes the modal inside the guarded action, and a
click that finds the modal closed does nothing (§5 *No double submit*).
The modal is guarded by `guard_unsaved_changes()` (D17). In the edit modal
**Guardar** is disabled while `is_dirty()` is false (D20, `_sync_save_button()`);
the create modal keeps it enabled.

Markers: `job-dialog`, one per input (`job-part_name`, `job-printer_id`,
`job-filament_id`, `job-grams`, `job-minutes`, `job-date` (date only, D22),
`job-status`, `job-failure_reason`, `job-notes`), the helpers
(`job-grams-helper`, `job-grams-hint`, `job-minutes-helper`), the preview
(`job-preview-cost`, `job-preview-2x` / `3x` / `4x`, `job-preview-hint`),
`job-cancel`, `job-save`, the discard confirmation `job-discard`, the
`job-image-slot` with the image input (`ui/image_input.py`, its own markers).

The image intent (`ImageState.to_service()`) goes to the service with the
job input on **Guardar**; an edit with no field change but a `replace` or
`remove` intent is a real update (an empty `PrintJobUpdate`). Closing the
modal drops the pending image bytes.

The edit preview uses the loaded job's snapshots while the printer and the
set of filaments are unchanged; recalculating one job with current prices is
the job list's row action (D23, `ui/dashboard.py`).

Until #93 the modal edits the job's first filament line only (one
`Filamento` select and one `Gramos usados` input); a job with more lines
keeps the others, which `diff_job_form()` sends unchanged with the first.
"""

import logging
from collections.abc import Callable, Sequence
from typing import Any

from nicegui import run, ui
from pydantic import BaseModel, ValidationError

from printlog.config import get_settings
from printlog.database import db_session
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.schemas.print_job import PrintJobUpdate
from printlog.services.errors import DomainError, NotFoundError
from printlog.services.storage import ImageIntent
from printlog.ui import messages
from printlog.ui.auth_guard import require_user
from printlog.ui.dialogs import guard_unsaved_changes
from printlog.ui.image_input import KEEP, ImageInput
from printlog.ui.inflight import InFlightGuard
from printlog.ui.job_form import (
    OK,
    STATUS_OPTIONS,
    FAILED,
    FilamentOption,
    JobForm,
    LoadedJob,
    error_key,
    PrinterOption,
    build_job_input,
    diff_job_form,
    form_from_job,
    new_form,
    option_labels,
    preview_costs,
    preview_texts,
    selector_options,
)
from printlog.ui.parsing import grams_helper, grams_hint, minutes_helper

logger = logging.getLogger(__name__)

_PREVIEW_MARKERS = {
    messages.PREVIEW_COST: "job-preview-cost",
    messages.HEADER_2X: "job-preview-2x",
    messages.HEADER_3X: "job-preview-3x",
    messages.HEADER_4X: "job-preview-4x",
}
_HELPER = "text-caption text-grey-7"


def _save_job(
    job_id: int | None,
    payload: BaseModel,
    image_intent: ImageIntent = "keep",
    image_data: bytes | None = None,
) -> None:
    """Worker (`run.io_bound`): create or update the job and its image in its own session."""
    with db_session() as db:
        if job_id is None:
            job_service.create_job(db, payload, image_intent, image_data)  # type: ignore[arg-type]
        else:
            job_service.update_job(db, job_id, payload, image_intent, image_data)  # type: ignore[arg-type]


def _read_options(
    current_printer_id: int | None = None,
    current_filament_id: int | None = None,
    other_filament_ids: Sequence[int] = (),
) -> tuple[list[PrinterOption], list[FilamentOption], list[FilamentOption]]:
    """Active items in catalog order, plus the edited job's current ones when inactive.

    The third list holds the catalog rows of the job's other filament lines
    (the modal edits the first line only, until #93), for the preview.
    """
    with db_session() as db:
        printers = [
            PrinterOption.from_model(p) for p in printer_service.list_printers(db, active_only=True)
        ]
        filaments = [
            FilamentOption.from_model(f)
            for f in filament_service.list_filaments(db, active_only=True)
        ]
        current_printer = current_filament = None
        if current_printer_id is not None:
            try:
                current_printer = PrinterOption.from_model(
                    printer_service.get_printer(db, current_printer_id)
                )
            except NotFoundError:
                pass
        if current_filament_id is not None:
            try:
                current_filament = FilamentOption.from_model(
                    filament_service.get_filament(db, current_filament_id)
                )
            except NotFoundError:
                pass
        others: list[FilamentOption] = []
        for filament_id in other_filament_ids:
            try:
                others.append(
                    FilamentOption.from_model(filament_service.get_filament(db, filament_id))
                )
            except NotFoundError:
                pass
    return (
        selector_options(printers, current_printer),  # type: ignore[arg-type]
        selector_options(filaments, current_filament),  # type: ignore[arg-type]
        others,
    )


class JobModal:
    """The dialog, its inputs and handlers; `reload_list()` re-reads the list keeping the filter."""

    def __init__(self, reload_list: Callable[[], bool]) -> None:
        self.reload_list = reload_list
        self.loaded: LoadedJob | None = None
        self.opened = JobForm()
        self.printers: list[PrinterOption] = []
        self.filaments: list[FilamentOption] = []
        self.other_filaments: list[FilamentOption] = []
        self._placeholders: dict[ui.select, str] = {}
        self._build()

    # --- Building ---

    def _build(self) -> None:
        with ui.dialog().mark("job-dialog") as self.dialog, ui.card().classes(
            "w-full no-wrap q-pa-none gap-0"
        ).style(
            "max-width: 640px; max-height: calc(100vh - 48px); "
            "display: flex; flex-direction: column"
        ):
            self.title = ui.label().classes("text-h6 q-px-md q-pt-md q-pb-sm")
            with ui.column().classes("w-full no-wrap q-px-md gap-2").style(
                "flex: 1 1 auto; min-height: 0; overflow-y: auto"
            ).mark("job-body"):
                self._build_inputs()
                with ui.column().classes("w-full gap-1").mark("job-image-slot") as self.image_slot:
                    self.image = ImageInput(on_change=self._sync_save_button)
                self._build_preview()
            with ui.row().classes("w-full justify-end q-pa-md"):
                ui.button(messages.CANCEL, on_click=lambda: self.request_close()).props(
                    "flat"
                ).mark("job-cancel")
                self.save_button = ui.button(messages.SAVE, on_click=self._on_save).mark("job-save")
        self.save_guard = InFlightGuard(self.save_button)
        self.request_close = guard_unsaved_changes(self.dialog, self.is_dirty, marker="job-discard")
        self.dialog.on_value_change(lambda e: None if e.value else self.image.discard())

    def _build_inputs(self) -> None:
        self.part = ui.input(messages.HEADER_PART).classes("w-full").mark("job-part_name")
        self.part.on_value_change(lambda: self._on_change(self.part))
        self.printer = self._select(messages.HEADER_PRINTER, messages.CHOOSE_PRINTER, "job-printer_id")
        self.filament = self._select(
            messages.HEADER_FILAMENT, messages.CHOOSE_FILAMENT, "job-filament_id"
        )
        with ui.row().classes("w-full no-wrap gap-4"):
            with ui.column().classes("col gap-0"):
                self.grams = ui.input(messages.JOB_GRAMS).classes("w-full").mark("job-grams")
                self.grams_helper = ui.label().classes(_HELPER).mark("job-grams-helper")
                self.grams_hint = ui.label().classes("text-caption text-warning").mark(
                    "job-grams-hint"
                )
            with ui.column().classes("col gap-0"):
                self.minutes = ui.input(messages.JOB_MINUTES).classes("w-full").mark("job-minutes")
                self.minutes_helper = ui.label().classes(_HELPER).mark("job-minutes-helper")
        self.grams.on_value_change(lambda: self._on_change(self.grams))
        self.minutes.on_value_change(lambda: self._on_change(self.minutes))
        with ui.row().classes("w-full no-wrap gap-4"):
            self.date = self._date_input()
            ui.element("div").classes("col")  # keeps the date input as wide as grams
        self.date.on_value_change(lambda: self._on_change(self.date))
        ui.label(messages.HEADER_STATUS).classes("text-caption text-grey-8")
        self.status = ui.toggle(STATUS_OPTIONS, value=OK).mark("job-status")
        self.status.on_value_change(self._on_status_change)
        self.reason = ui.textarea(messages.JOB_FAILURE_REASON).classes("w-full").props(
            "autogrow"
        ).mark("job-failure_reason")
        self.reason.on_value_change(lambda: self._on_change(self.reason))
        self.notes = ui.textarea(messages.JOB_NOTES).classes("w-full").props("autogrow").mark(
            "job-notes"
        )
        self.notes.on_value_change(lambda: self._on_change(self.notes))

    def _select(self, label: str, placeholder: str, marker: str) -> ui.select:
        select = ui.select({}, label=label).classes("w-full").props("stack-label").mark(marker)
        self._placeholders[select] = placeholder
        select.on_value_change(lambda: self._on_change(select))
        return select

    def _date_input(self) -> ui.input:
        """`Fecha de impresión`: `dd/mm/aaaa` text with a date picker (Quasar mask `DD/MM/YYYY`)."""
        with ui.input(messages.JOB_DATE).classes("col").mark("job-date") as field:
            with ui.menu().props("no-parent-event") as menu:
                ui.date(mask="DD/MM/YYYY").bind_value(field)
            with field.add_slot("append"):
                ui.icon("event").classes("cursor-pointer").on("click", menu.open)
        return field

    def _build_preview(self) -> None:
        self.preview_values: dict[str, ui.label] = {}
        with ui.element("div").classes("gap-x-6 gap-y-1 q-mt-sm").style(
            "display: grid; grid-template-columns: auto auto; justify-content: start"
        ).mark("job-preview"):
            for label, marker in _PREVIEW_MARKERS.items():
                ui.label(label)
                self.preview_values[label] = ui.label().classes("text-right text-weight-medium").mark(
                    marker
                )
        self.preview_hint = ui.label(messages.PREVIEW_HINT).classes(_HELPER).mark(
            "job-preview-hint"
        )

    # --- Form state ---

    def _error_inputs(self) -> dict[str, Any]:
        return {
            "part_name": self.part,
            "printer_id": self.printer,
            "filament_id": self.filament,
            "grams_used": self.grams,
            "print_time_minutes": self.minutes,
            "printed_at": self.date,
            "failure_reason": self.reason,
            "notes": self.notes,
        }

    def form(self) -> JobForm:
        """The modal's current values."""
        return JobForm(
            part_name=self.part.value or "",
            printer_id=self.printer.value,
            filament_id=self.filament.value,
            grams=self.grams.value or "",
            minutes=self.minutes.value or "",
            date=self.date.value or "",
            status=self.status.value or OK,
            failure_reason=self.reason.value or "",
            notes=self.notes.value or "",
        )

    def is_dirty(self) -> bool:
        """Any text, selector, status or the date differs from its opening value,
        or an image is pending, or **Quitar imagen** is pending (D17)."""
        return self.form() != self.opened or self.image.state.is_changed()

    def _set_options(self) -> None:
        for select, options in ((self.printer, self.printers), (self.filament, self.filaments)):
            labels = option_labels(options)
            value = select.value if select.value in labels else None
            select.set_options(labels, value=value)
            self._update_placeholder(select)

    def _update_placeholder(self, select: ui.select) -> None:
        """Show the placeholder (`display-value`) only while nothing is selected.

        Quasar's `QSelect` has no `placeholder` without `use-input`.
        """
        if select.value is None:
            select.props["display-value"] = self._placeholders[select]
        else:
            select.props.pop("display-value", None)

    def _fill(self, form: JobForm) -> None:
        self.part.value = form.part_name
        self.printer.value = form.printer_id
        self.filament.value = form.filament_id
        self.grams.value = form.grams
        self.minutes.value = form.minutes
        self.date.value = form.date
        self.status.value = form.status
        self.reason.value = form.failure_reason
        self.notes.value = form.notes

    def show_errors(self, errors: dict[str, str]) -> None:
        """Each message under its input (any `printed_at` error under the date input)."""
        for key, element in self._error_inputs().items():
            element.error = errors.get(key)

    # --- Change handlers (not mutating) ---

    def _on_change(self, element: Any) -> None:
        element.error = None
        if element in (self.printer, self.filament):
            self._update_placeholder(element)
        self.grams_helper.text = grams_helper(self.grams.value or "")
        self.grams_hint.text = grams_hint(self.grams.value or "")
        self.minutes_helper.text = minutes_helper(self.minutes.value or "")
        self.refresh_preview()
        self._sync_save_button()

    def _on_status_change(self) -> None:
        self.reason.set_visibility(self.status.value == FAILED)
        self.refresh_preview()
        self._sync_save_button()

    def _sync_save_button(self) -> None:
        """D20: in the edit modal **Guardar** is enabled only while the form is dirty
        and no save is in flight; the create modal keeps it enabled."""
        create = self.loaded is None
        self.save_button.set_enabled(
            create or (self.is_dirty() and not self.save_guard.in_flight)
        )

    def refresh_preview(self) -> None:
        costs = preview_costs(
            self.form(),
            self.loaded,
            self.printers,
            self.filaments,
            get_settings().default_kwh_cost,
            self.other_filaments,
        )
        for label, text in preview_texts(costs).items():
            self.preview_values[label].text = text
        self.preview_hint.set_visibility(costs is None)

    # --- Opening (not mutating) ---

    def _open(self, loaded: LoadedJob | None, form: JobForm) -> None:
        self.loaded = loaded
        self.title.text = messages.NEW_JOB if loaded is None else messages.EDIT_JOB
        self.printer.set_value(None)
        self.filament.set_value(None)
        self._set_options()
        self._fill(form)
        self.show_errors({})
        self._on_status_change()
        self._on_change(self.part)
        self.opened = self.form()
        if loaded is None:
            self.image.open(None, None)
        else:
            self.image.open(loaded.id, loaded.image_path)
        self._sync_save_button()  # after `opened` and the image state are set
        self.dialog.open()

    def open_create(self) -> None:
        """**Nueva impresión**: defaults per §5 (single active item preselected, `OK`, now)."""
        try:
            self.printers, self.filaments, self.other_filaments = _read_options()
        except Exception:
            logger.exception("Reading the job modal options failed")
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        settings = get_settings()
        self._open(None, new_form(self.printers, self.filaments, clock.now(), settings.timezone))

    def open_edit(self, job_id: int) -> None:
        """**Editar**: the job read again; `NOT_FOUND` and a list reload if it no longer exists."""
        with self.dialog:  # stable slot: the reload deletes the clicked row button
            try:
                with db_session() as db:
                    loaded = LoadedJob.from_model(job_service.get_job(db, job_id))
                self.printers, self.filaments, self.other_filaments = _read_options(
                    loaded.printer_id, loaded.filament_id, loaded.other_filament_ids
                )
            except NotFoundError:
                self._job_not_found()
                return
            except Exception:
                logger.exception("Reading print job %d failed", job_id)
                ui.notify(messages.UNEXPECTED_ERROR, type="negative")
                return
            self._open(loaded, form_from_job(loaded, get_settings().timezone))

    def _job_not_found(self) -> None:
        self.dialog.close()
        self.reload_list()
        ui.notify(messages.NOT_FOUND, type="negative")

    # --- Saving (mutating) ---

    async def _on_save(self) -> None:
        if not self.dialog.value:  # a queued click after the modal closed
            return
        await self.save_guard.run(self.save)
        self._sync_save_button()  # the guard's `finally` re-enabled the button

    @require_user
    async def save(self) -> None:
        if not self.dialog.value:
            return
        loaded = self.loaded
        timezone = get_settings().timezone
        if loaded is None:
            result = build_job_input(self.form(), timezone)
        else:
            result = diff_job_form(loaded, self.form(), self.opened, timezone)
        self.show_errors(result.errors)
        if result.errors:
            return
        image_intent, image_data = self.image.state.to_service()
        payload = result.payload
        if payload is None:
            if (image_intent, image_data) == KEEP:
                self.dialog.close()  # edit with no change: no write, no notify
                return
            payload = PrintJobUpdate()  # only the image changes
        job_id = None if loaded is None else loaded.id
        try:
            await run.io_bound(_save_job, job_id, payload, image_intent, image_data)
        except ValidationError as exc:
            self.show_errors(_validation_errors(exc))
            return
        except DomainError as exc:
            self._domain_error(exc)
            return
        except NotFoundError as exc:
            self._not_found(exc)
            return
        except Exception as exc:  # noqa: BLE001 - AC-ERR-05: never customer text in logs
            logger.error("Saving print job %s failed: %s", job_id or "(new)", type(exc).__name__)
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        self.dialog.close()  # inside the guarded action (§5 *No double submit*)
        if self.reload_list():
            ui.notify(messages.JOB_CREATED if loaded is None else messages.JOB_SAVED, type="positive")

    def _domain_error(self, exc: DomainError) -> None:
        message = messages.ERROR_MESSAGES.get(exc.code, messages.UNEXPECTED_ERROR)
        if exc.field == "image":  # the pending image stays, so it can be removed
            self.image.show_error(message)
        elif exc.field in self._error_inputs():
            self.show_errors({exc.field: message})
        else:
            ui.notify(message, type="negative")

    def _not_found(self, exc: NotFoundError) -> None:
        if exc.loc not in ("printer_id", "filament_id"):
            self._job_not_found()
            return
        loaded = self.loaded
        try:
            self.printers, self.filaments, self.other_filaments = _read_options(
                None if loaded is None else loaded.printer_id,
                None if loaded is None else loaded.filament_id,
                () if loaded is None else loaded.other_filament_ids,
            )
        except Exception:
            logger.exception("Reading the job modal options failed")
        self._set_options()
        self.refresh_preview()
        self.show_errors({exc.loc: messages.NOT_FOUND})


def _validation_errors(exc: ValidationError) -> dict[str, str]:
    errors: dict[str, str] = {}
    for error in exc.errors():
        name = error_key(error["loc"])
        if name is not None and name not in errors:
            errors[name] = messages.validation_message(error)
    return errors
