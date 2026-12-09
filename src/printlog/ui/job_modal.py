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
`job-filament_id`, `job-grams`, `job-minutes`, `job-date`, `job-time`,
`job-status`, `job-failure_reason`, `job-notes`), the helpers
(`job-grams-helper`, `job-grams-hint`, `job-minutes-helper`), the preview
(`job-preview-cost`, `job-preview-2x` / `3x` / `4x`, `job-preview-hint`),
`job-cancel`, `job-save`, the discard confirmation `job-discard`, the
`job-image-slot` with the image input (`ui/image_input.py`, its own markers)
and, in the edit modal only, `job-refresh-slot` with the **Recalcular con
precios actuales** checkbox `job-refresh` and its hint `job-refresh-hint` (D15).

The image intent (`ImageState.to_service()`) goes to the service with the
job input on **Guardar**; an edit with no field change but a `replace` or
`remove` intent is a real update (an empty `PrintJobUpdate`). Closing the
modal drops the pending image bytes.

A checked **Recalcular con precios actuales** (edit only, unchecked on every
open) makes the preview use `existing_job=None` and the save call
`update_job(..., refresh_snapshots=True)`, also with no other change; it
counts as a change for D17 and D20. When that save writes nothing (the
returned `updated_at` equals the loaded one) the modal just closes: no list
reload, no notify (D20).
"""

import logging
from collections.abc import Callable
from datetime import datetime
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
    TIME_ERROR,
    FAILED,
    FilamentOption,
    JobForm,
    LoadedJob,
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
    refresh_snapshots: bool = False,
) -> datetime:
    """Worker (`run.io_bound`): create or update the job and its image in its own session.

    Returns the saved job's `updated_at`, read while the session is open.
    """
    with db_session() as db:
        if job_id is None:
            job = job_service.create_job(db, payload, image_intent, image_data)  # type: ignore[arg-type]
        else:
            job = job_service.update_job(
                db,
                job_id,
                payload,  # type: ignore[arg-type]
                image_intent,
                image_data,
                refresh_snapshots=refresh_snapshots,
            )
        return job.updated_at


def _read_options(
    current_printer_id: int | None = None, current_filament_id: int | None = None
) -> tuple[list[PrinterOption], list[FilamentOption]]:
    """Active items in catalog order, plus the edited job's current ones when inactive."""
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
    return (
        selector_options(printers, current_printer),  # type: ignore[arg-type]
        selector_options(filaments, current_filament),  # type: ignore[arg-type]
    )


class JobModal:
    """The dialog, its inputs and handlers; `reload_list()` re-reads the list keeping the filter."""

    def __init__(self, reload_list: Callable[[], bool]) -> None:
        self.reload_list = reload_list
        self.loaded: LoadedJob | None = None
        self.opened = JobForm()
        self.printers: list[PrinterOption] = []
        self.filaments: list[FilamentOption] = []
        self._printed_at_error = False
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
                self._build_refresh()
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
            self.date = self._picker_input(
                messages.JOB_DATE, "job-date", "event", lambda: ui.date(mask="DD/MM/YYYY")
            )
            self.time = self._picker_input(
                messages.JOB_TIME,
                "job-time",
                "schedule",
                lambda: ui.time(mask="HH:mm").props("format24h"),
            )
        self.date.on_value_change(lambda: self._on_date_time_change(self.date))
        self.time.on_value_change(lambda: self._on_date_time_change(self.time))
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

    def _picker_input(
        self, label: str, marker: str, icon: str, picker: Callable[[], Any]
    ) -> ui.input:
        with ui.input(label).classes("col").mark(marker) as field:
            with ui.menu().props("no-parent-event") as menu:
                picker().bind_value(field)
            with field.add_slot("append"):
                ui.icon(icon).classes("cursor-pointer").on("click", menu.open)
        return field

    def _build_refresh(self) -> None:
        with ui.column().classes("w-full gap-0").mark("job-refresh-slot") as self.refresh_slot:
            self.refresh = ui.checkbox(messages.JOB_REFRESH, value=False).mark("job-refresh")
            ui.label(messages.JOB_REFRESH_HINT).classes(_HELPER).mark("job-refresh-hint")
        self.refresh.on_value_change(self._on_refresh_change)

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
            TIME_ERROR: self.time,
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
            time=self.time.value or "",
            status=self.status.value or OK,
            failure_reason=self.reason.value or "",
            notes=self.notes.value or "",
        )

    def is_dirty(self) -> bool:
        """Any text, selector, status or date/time differs from its opening value,
        or an image is pending, or **Quitar imagen** is pending, or
        **Recalcular con precios actuales** is checked (D17, D15)."""
        return (
            self.form() != self.opened
            or self.image.state.is_changed()
            or bool(self.refresh.value)
        )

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
        self.time.value = form.time
        self.status.value = form.status
        self.reason.value = form.failure_reason
        self.notes.value = form.notes

    def show_errors(self, errors: dict[str, str]) -> None:
        """Each message under its input; the time input gets the error state with any date error."""
        for key, element in self._error_inputs().items():
            element.error = errors.get(key)
        if TIME_ERROR not in errors and "printed_at" in errors:
            self.time.error = ""
        self._printed_at_error = "printed_at" in errors and TIME_ERROR not in errors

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

    def _on_date_time_change(self, element: ui.input) -> None:
        if self._printed_at_error:  # one `printed_at` error shown on both inputs
            self.date.error = None
            self.time.error = None
            self._printed_at_error = False
        self._on_change(element)

    def _on_status_change(self) -> None:
        self.reason.set_visibility(self.status.value == FAILED)
        self.refresh_preview()
        self._sync_save_button()

    def _on_refresh_change(self) -> None:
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
            None if self.refresh.value else self.loaded,  # D15: current values
            self.printers,
            self.filaments,
            get_settings().default_kwh_cost,
        )
        for label, text in preview_texts(costs).items():
            self.preview_values[label].text = text
        self.preview_hint.set_visibility(costs is None)

    # --- Opening (not mutating) ---

    def _open(self, loaded: LoadedJob | None, form: JobForm) -> None:
        self.loaded = loaded
        self.title.text = messages.NEW_JOB if loaded is None else messages.EDIT_JOB
        self.refresh.value = False  # unchecked on every open (D15)
        self.refresh_slot.set_visibility(loaded is not None)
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
            self.printers, self.filaments = _read_options()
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
                self.printers, self.filaments = _read_options(loaded.printer_id, loaded.filament_id)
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
        refresh = loaded is not None and bool(self.refresh.value)
        payload = result.payload
        if payload is None:
            if (image_intent, image_data) == KEEP and not refresh:
                self.dialog.close()  # edit with no change: no write, no notify
                return
            payload = PrintJobUpdate()  # only the image changes, or only the refresh
        job_id = None if loaded is None else loaded.id
        try:
            updated_at = await run.io_bound(
                _save_job, job_id, payload, image_intent, image_data, refresh
            )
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
        if refresh and loaded is not None and updated_at == loaded.updated_at:
            return  # D20: the values were already current, nothing written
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
            self.printers, self.filaments = _read_options(
                None if loaded is None else loaded.printer_id,
                None if loaded is None else loaded.filament_id,
            )
        except Exception:
            logger.exception("Reading the job modal options failed")
        self._set_options()
        self.refresh_preview()
        self.show_errors({exc.loc: messages.NOT_FOUND})


def _validation_errors(exc: ValidationError) -> dict[str, str]:
    errors: dict[str, str] = {}
    for error in exc.errors():
        name = next((p for p in error["loc"] if isinstance(p, str)), None)
        if name is not None and name not in errors:
            errors[name] = messages.validation_message(error)
    return errors
