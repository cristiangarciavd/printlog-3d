"""The `/` page: the print jobs dashboard (spec §5 `/` -> *Job list*).

The list comes from `job_service.list_jobs(db, status)` in the service order
(`printed_at DESC, id DESC`, at most 200) and is never re-sorted; the limit
note shows when `count_jobs(db, status)` is over the limit. Like
`ui/catalogs.py`, the table is a CSS grid of plain elements (one `display:
contents` wrapper per row, marked `job-row job-{id}`), so the `User` fixture
sees every cell text and finds each row's buttons by marker
(`job-{id}-edit`, `job-{id}-delete`, `job-{id}-quote`, `job-{id}-recalculate`).

States, in priority order (one message at a time): no active printer or
filament (the list is still shown below it); then, with an empty list, *no
jobs at all* or *no jobs with this filter*. The status filter is kept per
page instance (every page load starts on **Todos**). Reads run on the loop
(non-mutating); names and labels come only from the job's snapshot columns.

**Nueva impresión** (enabled exactly when `can_create`) and each row's
**Editar** open the one `JobModal` (`ui/job_modal.py`), built once outside
the re-rendered container; a save reloads the list keeping the filter.

Each row's **Eliminar** opens the one delete confirmation, also built once
outside the container. It is not `persistent` (nothing to lose, §5 *Unsaved
changes*): **Cancelar**, Esc or an outside click close it. Its **Eliminar**
is guarded by an `InFlightGuard` (outer) and `@require_user`; the service
call runs in `run.io_bound` through `_delete_job()`, which opens its own
session.

Each row's **Presupuesto PDF** (enabled for `OK` jobs only) opens the one
`QuoteModal` (`ui/quote_modal.py`), also built once outside the container.

**Recalcular con precios actuales** (D15), next to the filter, is enabled
exactly when the current filter has jobs (re-evaluated on every render). A
click re-reads `count_jobs(db, status)` and opens the one bulk confirmation,
built once outside the container and not `persistent` either; it keeps the
filter shown when it opened. Its **Recalcular** follows the delete pattern
(`InFlightGuard`, `@require_user`, `_recalculate_jobs()` in `run.io_bound`)
and always closes the confirmation; only a success reloads the list.

Each row's **Recalcular con precios actuales** icon (D23) recalculates that
one job in one click, with no confirmation: an `InFlightGuard` per job id
(kept across renders, so a re-rendered button of a job in flight starts
disabled; the guard holds no button, the row's current one is looked up),
`@require_user`, and `_recalculate_job()` in `run.io_bound`. A
success reloads the list keeping the filter; the notify says whether the job
was written.

The gear **Columnas** (D24) at the right end of the toolbar hides or shows
columns: a hidden column has no header, cell or grid track. The choice is per
user in `app.storage.general` (`ui/column_prefs.py`); changing it is not
mutating and re-renders the last loaded list without reading the database.

Each resizable header (D24, #76) has a drag handle on its right edge
(`job-list-resize-{key}`). The drag runs in the browser (`_RESIZE_JS`): it
sets the column's CSS variables on the grid, so header and rows change width
together, and on release sends one `{column, width}` event; `_on_resize`
validates it, stores the width per user and keeps it for the next render.
Not mutating either: no `@require_user`, no guard, no database access.

A job with two or more filament lines ends its `Filamento` cell with an info
icon (D26, marker `job-filaments-info-{id}`). A click opens the one filament
dialog, built once outside the container and not `persistent` (outside click,
Esc or **Cerrar** close it; not guarded by D17). It shows the rows captured when the list was
rendered (`filament_dialog_rows()`), so it is not mutating and never reads
the database; a job edited in another tab shows its old lines until the list
reloads, like the other cells.

The `Insumos` column (D27, #98) shows `supplies_cost` (`—` with no supply
line). A job with one or more supply lines, `FAILED` too, ends that cell with
an info icon (marker `job-supplies-info-{id}`) that opens the one supplies
dialog, built and behaving like the filament dialog (`supply_dialog_rows()`:
the lines as rendered, then a bold `Total` row with `supplies_cost`).
"""

import base64
import logging
from datetime import datetime
from decimal import Decimal
from pathlib import PurePosixPath

from nicegui import app as nicegui_app
from nicegui import run, ui

from printlog.database import db_session
from printlog.models import PrintJob, PrintJobFilament, PrintJobSupply
from printlog.schemas.print_job import PrintJobUpdate
from printlog.services import clock, storage
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services.errors import NotFoundError
from printlog.services.pricing import filament_line_cost, filament_summary
from printlog.ui import column_prefs, layout, messages
from printlog.ui.auth_guard import parse_session, require_user
from printlog.ui.catalogs import go_to_catalogs_url
from printlog.ui.inflight import InFlightGuard
from printlog.ui.job_modal import JobModal
from printlog.ui.quote_modal import QuoteModal
from printlog.ui.formatting import (
    failure_reason_preview,
    format_ars,
    format_date,
    format_duration,
    format_grams,
    format_int,
)

logger = logging.getLogger(__name__)

DASHBOARD_PATH = "/"

ALL = "ALL"
"""Filter value for **Todos** (`status=None` in the job service)."""
FILTER_OPTIONS = {ALL: messages.FILTER_ALL, "OK": "OK", "FAILED": "FAILED"}

NO_PRICE = "—"
"""`2x` to `5x` cell of a `FAILED` job; `Insumos` cell of a job without supply lines."""

_PLACEHOLDER_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 48 48">'
    '<rect width="48" height="48" fill="#e0e0e0"/>'
    '<path d="M12 34l8-10 6 7 4-5 6 8z" fill="#9e9e9e"/>'
    '<circle cx="30" cy="17" r="3" fill="#9e9e9e"/></svg>'
)
PLACEHOLDER_SRC = "data:image/svg+xml;base64," + base64.b64encode(
    _PLACEHOLDER_SVG.encode("ascii")
).decode("ascii")
"""The one placeholder thumbnail: the `src` of a job without image and the
`onerror` target of a missing file (the image route answers `404`)."""
THUMBNAIL_ONERROR = f"this.onerror=null;this.src='{PLACEHOLDER_SRC}'"

_DIALOG_TEXT = "overflow-wrap: anywhere"
# Job list cells (spec §5 *Text in the job list*). Text wraps only between
# words; `break-word` (unlike `anywhere`) leaves a cell's min-content at its
# longest word, so a `minmax(min-content, …)` track is never narrower than a
# word and nothing overlaps. `max-width` caps that min-content: a word longer
# than 16rem (no real column is that wide at 1280 px) is the only text broken
# inside the word.
_TEXT_CLASSES = "text-left"
_TEXT_STYLE = "overflow-wrap: break-word; word-break: normal"
_LEFT = "whitespace-nowrap text-left"
_NUMBER = "whitespace-nowrap text-right"

# The columns, their grid tracks and which ones the user may hide (D24) are
# in `ui/column_prefs.py`; a hidden column has no header, cell or track. A
# text cell's `max-width` is its column's width variable once resized (#76),
# else 16rem.


def _text_style(column: column_prefs.Column) -> str:
    return f"{_TEXT_STYLE}; max-width: var({column.width_var}, {column_prefs.TEXT_CELL_MAX})"


# The drag of one header's handle (#76), run in the browser on `pointerdown`.
# `{key}`, `{min}`, `{max}`, `{track}` and `{width}` are filled per column
# (constants, never user text). Live updates set the grid's CSS variables; a
# release after a move emits `{column, width}` once (not per pixel).
_RESIZE_JS = """(e) => {{
  if (e.button !== 0) return;
  e.preventDefault();
  e.stopPropagation();
  const head = e.currentTarget.parentElement;
  const grid = head.parentElement;
  const startX = e.clientX;
  const startW = head.getBoundingClientRect().width;
  const clamp = (w) => Math.round(Math.min({max}, Math.max({min}, w)));
  let width = clamp(startW);
  let moved = false;
  const move = (ev) => {{
    moved = true;
    width = clamp(startW + ev.clientX - startX);
    grid.style.setProperty("{track}", `minmax(min-content, ${{width}}px)`);
    grid.style.setProperty("{width}", `${{width}}px`);
  }};
  const up = () => {{
    document.removeEventListener("pointermove", move);
    document.removeEventListener("pointerup", up);
    document.removeEventListener("pointercancel", up);
    document.body.style.removeProperty("cursor");
    document.body.style.removeProperty("user-select");
    if (moved) emit({{column: "{key}", width: width}});
  }};
  document.body.style.cursor = "col-resize";
  document.body.style.userSelect = "none";
  document.addEventListener("pointermove", move);
  document.addEventListener("pointerup", up);
  document.addEventListener("pointercancel", up);
}}"""

_HANDLE_STYLE = (
    "position: absolute; top: 0; bottom: 0; right: -9px; width: 10px; "
    "cursor: col-resize; touch-action: none; z-index: 1"
)


def resize_js(column: column_prefs.Column) -> str:
    """The `pointerdown` handler of `column`'s drag handle."""
    assert column.min_width is not None
    return _RESIZE_JS.format(
        key=column.key,
        min=column.min_width,
        max=column_prefs.MAX_WIDTH,
        track=column.track_var,
        width=column.width_var,
    )


def thumbnail_src(job: PrintJob, now: datetime) -> str:
    """Signed URL of the job's image (`v` = stem of `image_path`), else the placeholder."""
    if job.image_path is None:
        return PLACEHOLDER_SRC
    return storage.signed_image_url(job.id, PurePosixPath(job.image_path).stem, now)


def _delete_job(job_id: int) -> None:
    """The delete worker (blocking; run in `run.io_bound`), with its own session."""
    with db_session() as db:
        job_service.delete_job(db, job_id)


def _recalculate_job(job_id: int) -> bool:
    """The row recalculation worker (blocking; run in `run.io_bound`), with its own session.

    `True` when the job was written (D23). The service writes only when a
    value changes, so this compares the stored values, not `updated_at`
    (the clock may not tick between two fast calls).
    """
    with db_session() as db:
        before = _stored_values(job_service.get_job(db, job_id))
        job = job_service.update_job(db, job_id, PrintJobUpdate(), refresh_snapshots=True)
        return _stored_values(job) != before


def _stored_values(job: PrintJob) -> dict[str, object]:
    """The job's columns and every filament line's columns but `id` (new ids on a rewrite)."""
    values: dict[str, object] = {
        column.key: getattr(job, column.key) for column in PrintJob.__table__.columns
    }
    values["filament_lines"] = [
        {
            column.key: getattr(line, column.key)
            for column in PrintJobFilament.__table__.columns
            if column.key != "id"
        }
        for line in job.filament_lines
    ]
    return values


def _recalculate_jobs(status: job_service.JobStatus | None) -> int:
    """The bulk recalculation worker (blocking; run in `run.io_bound`), with its own session."""
    with db_session() as db:
        return job_service.recalculate_jobs(db, job_service.JobFilter(status=status))


def recalculate_title(n: int) -> str:
    """The bulk confirmation title for `n` matching jobs (singular for `1`)."""
    if n == 1:
        return messages.RECALCULATE_TITLE_ONE
    return messages.RECALCULATE_TITLE.format(n=format_int(n))


def recalculated_message(changed: int) -> str:
    """The bulk recalculation notify for `changed` jobs (`0`: already current)."""
    if changed == 0:
        return messages.JOBS_ALREADY_CURRENT
    if changed == 1:
        return messages.JOB_RECALCULATED_ONE
    return messages.JOBS_RECALCULATED.format(n=format_int(changed))


FilamentDialogRow = tuple[str, str, str, str, str]
"""Material, color, brand, grams and line cost of one line, as shown."""

_FILAMENT_DIALOG_HEADERS = (
    (messages.HEADER_MATERIAL, False),
    (messages.HEADER_COLOR, False),
    (messages.HEADER_BRAND, False),
    (messages.HEADER_GRAMS, True),
    (messages.HEADER_COST, True),
)
"""The filament dialog's headers and whether the column is numeric."""


def filament_dialog_rows(lines: list[PrintJobFilament]) -> list[FilamentDialogRow]:
    """The filament dialog's rows, in `position` order, from the line snapshots (D26)."""
    return [
        (
            line.filament_material_snapshot,
            line.filament_color_snapshot,
            line.filament_brand_snapshot,
            format_grams(line.grams_used),
            format_ars(filament_line_cost(line.grams_used, line.filament_price_kg_snapshot)),
        )
        for line in sorted(lines, key=lambda line: line.position)
    ]


SupplyDialogRow = tuple[str, str, str, str]
"""Name, quantity, unit cost and line total of one supply line, as shown."""

_SUPPLY_DIALOG_HEADERS = (
    (messages.HEADER_SUPPLY, False),
    (messages.HEADER_QUANTITY, True),
    (messages.HEADER_UNIT_COST, True),
    (messages.HEADER_TOTAL, True),
)
"""The supplies dialog's headers and whether the column is numeric."""


def supply_dialog_rows(lines: list[PrintJobSupply]) -> list[SupplyDialogRow]:
    """The supplies dialog's line rows, in `position` order, from the line snapshots (D27)."""
    return [
        (
            line.name_snapshot,
            format_int(line.quantity),
            format_ars(line.unit_cost_snapshot),
            format_ars(line.quantity * line.unit_cost_snapshot),
        )
        for line in sorted(lines, key=lambda line: line.position)
    ]


def quote_enabled(job: PrintJob) -> bool:
    """**Presupuesto PDF** only for `OK` jobs (AC-QTE-10)."""
    return job.status == "OK"


class Dashboard:
    """The section title, filter, **Nueva impresión**, state message, list and note."""

    def __init__(self) -> None:
        self.status = ALL
        self.new_job_buttons: list[ui.button] = []
        self.modal = JobModal(self.reload)
        self.quote = QuoteModal(self.reload)
        self.deleting: int | None = None
        self._build_delete_dialog()
        self.recalculate_status: job_service.JobStatus | None = None
        self.row_recalculate_guards: dict[int, InFlightGuard] = {}
        self.row_recalculate_buttons: dict[int, ui.button] = {}
        self._build_recalculate_dialog()
        self._build_filaments_dialog()
        self._build_supplies_dialog()
        session = parse_session(dict(nicegui_app.storage.user))
        self.user_id = None if session is None else session.user_id
        self.hidden = (
            frozenset() if self.user_id is None else column_prefs.load_hidden(self.user_id)
        )
        self.widths: dict[str, int] = (
            {} if self.user_id is None else column_prefs.load_widths(self.user_id)
        )
        self.grid: ui.element | None = None
        self.column_checks: dict[str, ui.checkbox] = {}
        self.loaded: tuple[bool, list[PrintJob], int, int] | None = None
        ui.label(messages.NAV_JOBS).classes("text-h5")
        with ui.row().classes("w-full items-center gap-4"):
            ui.toggle(FILTER_OPTIONS, value=ALL, on_change=self._on_filter).mark("status-filter")
            self.recalculate_all_button = ui.button(
                messages.RECALCULATE_ALL, on_click=self.open_recalculate
            ).props("outline").mark("recalculate-all")
            ui.space()
            self._new_job_button("new-job")
            self._column_picker()
        self.content = ui.column().classes("w-full gap-4").mark("job-content")
        self.render(*self.load())

    def _build_delete_dialog(self) -> None:
        with ui.dialog().mark("delete-dialog") as self.delete_dialog, ui.card().classes("max-w-md"):
            self.delete_title = ui.label().classes("text-h6").style(_DIALOG_TEXT).mark("delete-title")
            ui.label(messages.DELETE_JOB_TEXT)
            with ui.row().classes("w-full justify-end"):
                ui.button(messages.CANCEL, on_click=self.delete_dialog.close).props("flat").mark(
                    "delete-cancel"
                )
                self.delete_button = ui.button(
                    messages.DELETE, color="negative", on_click=self._on_delete
                ).mark("delete-confirm")
        self.delete_guard = InFlightGuard(self.delete_button)

    def open_delete(self, job_id: int, part_name: str) -> None:
        """**Eliminar** on a row: ask for confirmation (not mutating)."""
        self.deleting = job_id
        self.delete_title.set_text(messages.DELETE_JOB_TITLE.format(part_name=part_name))
        self.delete_dialog.open()

    async def _on_delete(self) -> None:
        if not self.delete_dialog.value:  # a queued click after the confirmation closed
            return
        await self.delete_guard.run(self.delete)

    @require_user
    async def delete(self) -> None:
        job_id = self.deleting
        if not self.delete_dialog.value or job_id is None:
            return
        try:
            await run.io_bound(_delete_job, job_id)
        except NotFoundError:
            self.delete_dialog.close()
            self.reload()
            ui.notify(messages.NOT_FOUND, type="negative")
            return
        except Exception as exc:  # noqa: BLE001 - never customer text in logs
            logger.error("Deleting print job %d failed: %s", job_id, type(exc).__name__)
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        self.delete_dialog.close()  # inside the guarded action (§5 *No double submit*)
        if self.reload():
            ui.notify(messages.JOB_DELETED, type="positive")

    def _build_recalculate_dialog(self) -> None:
        with ui.dialog().mark("recalculate-dialog") as self.recalculate_dialog, ui.card().classes(
            "max-w-md"
        ):
            self.recalculate_heading = ui.label().classes("text-h6").mark("recalculate-title")
            ui.label(messages.RECALCULATE_TEXT).mark("recalculate-text")
            with ui.row().classes("w-full justify-end"):
                ui.button(messages.CANCEL, on_click=self.recalculate_dialog.close).props(
                    "flat"
                ).mark("recalculate-cancel")
                self.recalculate_button = ui.button(
                    messages.RECALCULATE, on_click=self._on_recalculate
                ).mark("recalculate-confirm")
        self.recalculate_guard = InFlightGuard(self.recalculate_button)

    def _build_filaments_dialog(self) -> None:
        with ui.dialog().mark("filaments-dialog") as self.filaments_dialog, ui.card().classes(
            "max-w-2xl"
        ):
            ui.label(messages.FILAMENTS_TITLE).classes("text-h6")
            self.filaments_part = ui.label().style(_DIALOG_TEXT).mark("filaments-part")
            self.filaments_table = ui.element("div").classes("w-full gap-x-4 gap-y-1").style(
                "display: grid; grid-template-columns: repeat(3, minmax(0, auto)) auto auto"
            ).mark("filaments-table")
            with ui.row().classes("w-full justify-end"):
                ui.button(messages.CLOSE, on_click=self.filaments_dialog.close).props("flat").mark(
                    "filaments-close"
                )

    def open_filaments(self, part_name: str, rows: list[FilamentDialogRow]) -> None:
        """The row's info icon: show the lines the list rendered (no database access)."""
        self.filaments_part.set_text(part_name)
        self.filaments_table.clear()
        with self.filaments_table:
            for header, numeric in _FILAMENT_DIALOG_HEADERS:
                ui.label(header).classes(f"text-weight-bold {_NUMBER if numeric else _LEFT}")
            for row in rows:
                with ui.element("div").style("display: contents").mark("filaments-row"):
                    for text, (_header, numeric) in zip(row, _FILAMENT_DIALOG_HEADERS, strict=True):
                        if numeric:
                            ui.label(text).classes(_NUMBER)
                        else:
                            ui.label(text).classes("text-left").style(_DIALOG_TEXT)
        self.filaments_dialog.open()

    def _build_supplies_dialog(self) -> None:
        with ui.dialog().mark("supplies-dialog") as self.supplies_dialog, ui.card().classes(
            "max-w-2xl"
        ):
            ui.label(messages.HEADER_SUPPLIES).classes("text-h6")
            self.supplies_part = ui.label().style(_DIALOG_TEXT).mark("supplies-part")
            self.supplies_table = ui.element("div").classes("w-full gap-x-4 gap-y-1").style(
                "display: grid; grid-template-columns: minmax(0, auto) auto auto auto"
            ).mark("supplies-table")
            with ui.row().classes("w-full justify-end"):
                ui.button(messages.CLOSE, on_click=self.supplies_dialog.close).props("flat").mark(
                    "supplies-close"
                )

    def open_supplies(self, part_name: str, rows: list[SupplyDialogRow], total: str) -> None:
        """The row's `Insumos` icon: show the lines the list rendered (no database access)."""
        self.supplies_part.set_text(part_name)
        self.supplies_table.clear()
        with self.supplies_table:
            for header, numeric in _SUPPLY_DIALOG_HEADERS:
                ui.label(header).classes(f"text-weight-bold {_NUMBER if numeric else _LEFT}")
            for row in rows:
                with ui.element("div").style("display: contents").mark("supplies-row"):
                    for text, (_header, numeric) in zip(row, _SUPPLY_DIALOG_HEADERS, strict=True):
                        if numeric:
                            ui.label(text).classes(_NUMBER)
                        else:
                            ui.label(text).classes("text-left").style(_DIALOG_TEXT)
            with ui.element("div").style("display: contents").mark("supplies-total"):
                ui.label(messages.HEADER_TOTAL).classes("text-weight-bold text-left").style(
                    "grid-column: 1 / 4"
                )
                ui.label(total).classes(f"text-weight-bold {_NUMBER}")
        self.supplies_dialog.open()

    def open_recalculate(self) -> None:
        """**Recalcular con precios actuales**: ask for confirmation (not mutating)."""
        if self.recalculate_dialog.value:  # one confirmation at a time
            return
        status = self.filter_status
        try:
            with db_session() as db:
                n = job_service.count_jobs(db, job_service.JobFilter(status=status))
        except Exception as exc:  # noqa: BLE001 - never customer text in logs
            logger.error("Counting print jobs failed: %s", type(exc).__name__)
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        if n == 0:  # the jobs went away since the last render: disable the button
            self.reload()
            return
        self.recalculate_status = status
        self.recalculate_heading.set_text(recalculate_title(n))
        self.recalculate_dialog.open()

    async def _on_recalculate(self) -> None:
        if not self.recalculate_dialog.value:  # a queued click after the confirmation closed
            return
        await self.recalculate_guard.run(self.recalculate)

    @require_user
    async def recalculate(self) -> None:
        if not self.recalculate_dialog.value:
            return
        try:
            changed = await run.io_bound(_recalculate_jobs, self.recalculate_status)
        except Exception as exc:  # noqa: BLE001 - the service rolled back
            logger.error("Recalculating print jobs failed: %s", type(exc).__name__)
            self.recalculate_dialog.close()
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        self.recalculate_dialog.close()  # inside the guarded action (§5 *No double submit*)
        if self.reload():
            ui.notify(recalculated_message(changed), type="positive")

    async def _on_recalculate_job(self, job_id: int) -> None:
        guard = self.row_recalculate_guards.setdefault(job_id, InFlightGuard())
        with self.content:  # stable slot: the reload deletes the clicked row button
            await guard.run(self._recalculate_row, job_id)

    async def _recalculate_row(self, job_id: int) -> None:
        """Disable the job's current button around the call; a reload replaces
        the button, so it is looked up again at the end, not kept."""
        self._set_recalculate_enabled(job_id, False)
        try:
            await self.recalculate_job(job_id)
        finally:
            self._set_recalculate_enabled(job_id, True)

    def _set_recalculate_enabled(self, job_id: int, enabled: bool) -> None:
        button = self.row_recalculate_buttons.get(job_id)
        if button is not None:
            button.set_enabled(enabled)

    @require_user
    async def recalculate_job(self, job_id: int) -> None:
        """The row's **Recalcular con precios actuales** (D23): one job, no confirmation."""
        try:
            written = await run.io_bound(_recalculate_job, job_id)
        except NotFoundError:
            self.reload()
            ui.notify(messages.NOT_FOUND, type="negative")
            return
        except Exception as exc:  # noqa: BLE001 - never customer text in logs
            logger.error("Recalculating print job %d failed: %s", job_id, type(exc).__name__)
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        if self.reload():
            message = messages.JOB_PRICES_UPDATED if written else messages.JOB_ALREADY_CURRENT
            ui.notify(message, type="positive")

    def _column_picker(self) -> None:
        """The gear (D24): one checkbox per hideable column and **Restablecer columnas**.

        Not mutating (§5 *Mutating handlers*): no `@require_user`, no guard, no
        database access; the list is re-rendered from the last load. The menu
        stays open across checkbox clicks (only a `ui.menu_item` closes it).
        """
        gear = ui.button(icon="settings").props("flat round").tooltip(messages.COLUMNS)
        gear.props["aria-label"] = messages.COLUMNS
        gear.mark("job-columns")
        with gear, ui.menu().mark("job-columns-menu"), ui.column().classes("gap-0 q-pa-sm"):
            for column in column_prefs.HIDEABLE:
                self.column_checks[column.key] = ui.checkbox(
                    column.header,
                    value=column.key not in self.hidden,
                    on_change=lambda e, key=column.key: self._on_column(key, e.value),
                ).mark(f"job-column-{column.key}")
            ui.button(messages.RESET_COLUMNS, on_click=self.reset_columns).props(
                "flat dense no-caps"
            ).mark("job-columns-reset")

    def _on_column(self, key: str, shown: bool) -> None:
        hidden = self.hidden - {key} if shown else self.hidden | {key}
        if hidden == self.hidden:  # a checkbox synced by **Restablecer columnas**
            return
        self.hidden = hidden
        if self.user_id is not None:
            column_prefs.save_hidden(self.user_id, hidden)
        self._rerender()

    def reset_columns(self) -> None:
        """**Restablecer columnas**: every column shown again, default widths (#76)."""
        self.hidden = frozenset()
        self.widths = {}
        if self.user_id is not None:
            column_prefs.reset_prefs(self.user_id)
        for check in self.column_checks.values():
            check.value = True  # `_on_column` sees no change
        self._rerender()

    def _on_resize(self, event) -> None:
        """A drag ended (#76): store the column's width; an invalid payload is ignored.

        The browser already shows the width; the grid's style is synced so a
        later update of the element keeps it.
        """
        parsed = column_prefs.parse_resize(event.args)
        if parsed is None:
            return
        key, width = parsed
        self.widths = {**self.widths, key: width}
        if self.user_id is not None:
            column_prefs.save_width(self.user_id, key, width)
        if self.grid is not None and not self.grid.is_deleted:
            self.grid.style(replace=self._grid_style(column_prefs.visible_columns(self.hidden)))

    def _grid_style(self, columns: tuple[column_prefs.Column, ...]) -> str:
        style = f"display: grid; grid-template-columns: {column_prefs.grid_template(columns, self.widths)}"
        widths = column_prefs.width_style(columns, self.widths)
        return f"{style}; {widths}" if widths else style

    def _rerender(self) -> None:
        if self.loaded is not None:
            self.render(*self.loaded)

    def _new_job_button(self, marker: str) -> ui.button:
        button = ui.button(messages.NEW_JOB, on_click=self.modal.open_create).mark(marker)
        self.new_job_buttons.append(button)
        return button

    @property
    def filter_status(self) -> job_service.JobStatus | None:
        return None if self.status == ALL else self.status

    def load(self) -> tuple[bool, list[PrintJob], int, int]:
        """`(can_create, jobs, matching, total)`, read in one session on the loop."""
        status = self.filter_status
        with db_session() as db:
            has_printer = bool(printer_service.list_printers(db, active_only=True))
            has_filament = bool(filament_service.list_filaments(db, active_only=True))
            # Until the paged list (#137): the first `LIST_LIMIT` jobs of the status.
            listed = job_service.list_jobs(
                db, job_service.JobFilter(status=status), page_size=job_service.LIST_LIMIT
            )
            jobs, matching = listed.items, listed.total
            total = matching if status is None else job_service.count_jobs(db)
        return has_printer and has_filament, jobs, matching, total

    def reload(self) -> bool:
        """Re-read states, list and note keeping the filter; `False` (logged) if it fails."""
        try:
            loaded = self.load()
        except Exception:
            logger.exception("Reloading the job list failed")
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return False
        self.render(*loaded)
        return True

    def _on_filter(self, event) -> None:
        self.status = event.value
        self.reload()

    def render(self, can_create: bool, jobs: list[PrintJob], matching: int, total: int) -> None:
        self.loaded = (can_create, jobs, matching, total)
        self.new_job_buttons = self.new_job_buttons[:1]
        self.row_recalculate_buttons = {}
        self.content.clear()
        with self.content:
            if not can_create:
                with ui.row().classes("items-center gap-4").mark("state-message"):
                    ui.label(messages.NO_ACTIVE_CATALOG)
                    ui.button(
                        messages.GO_TO_CATALOGS, on_click=lambda: ui.navigate.to(go_to_catalogs_url())
                    ).props("outline").mark("go-to-catalogs")
            elif not jobs:
                with ui.column().classes("items-start gap-2").mark("state-message"):
                    ui.label(messages.NO_JOBS if total == 0 else messages.NO_FILTERED_JOBS)
                    self._new_job_button("new-job-empty")
            if jobs:
                self._render_list(jobs)
                if matching > job_service.LIST_LIMIT:
                    ui.label(messages.LIST_LIMIT_NOTE).classes("text-grey-8").mark("list-note")
        for button in self.new_job_buttons:
            button.set_enabled(can_create)
        self.recalculate_all_button.set_enabled(matching > 0)
        # Keep only the guards of shown jobs, and any still in flight.
        self.row_recalculate_guards = {
            job_id: guard
            for job_id, guard in self.row_recalculate_guards.items()
            if job_id in self.row_recalculate_buttons or guard.in_flight
        }
        # One **Nueva impresión** at a time: the empty state's replaces the toolbar's.
        self.new_job_buttons[0].set_visibility(len(self.new_job_buttons) == 1)

    def _render_list(self, jobs: list[PrintJob]) -> None:
        now = clock.now()
        columns = column_prefs.visible_columns(self.hidden)
        # Wider than the window (below 1280 px, D11): scroll here, not the page.
        with ui.element("div").classes("w-full").style("overflow-x: auto").mark("job-list-scroll"):
            with ui.element("div").classes("w-full items-center gap-x-3 gap-y-2").style(
                self._grid_style(columns)
            ).mark("job-list") as self.grid:
                for column in columns:
                    if column.key == "image":
                        # An in-flow cell: an `sr-only` (absolute) grid child takes no
                        # grid cell and shifts every later cell one slot (#68).
                        with ui.element("div").mark("job-list-image-header"):
                            ui.label(column.header).classes("sr-only")
                    else:
                        self._render_header(column)
                for job in jobs:
                    self._render_row(job, now, columns)

    def _render_header(self, column: column_prefs.Column) -> None:
        """A header cell; a resizable one has the drag handle on its right edge (#76)."""
        align = _NUMBER if column.numeric else _LEFT
        header = ui.label(column.header).classes(f"text-weight-bold {align}")
        if not column.resizable:
            return
        # `relative` anchors the handle (inside the cell, not a grid child);
        # `min-width` keeps the track at least the chosen width (D11 scroll).
        header.style(f"position: relative; min-width: var({column.width_var}, 0px)")
        with header:
            handle = ui.element("div").classes("hover:bg-gray-300 rounded").style(
                _HANDLE_STYLE
            ).mark(f"job-list-resize-{column.key}")
            handle.props["aria-hidden"] = "true"
            handle.on("pointerdown", self._on_resize, js_handler=resize_js(column))

    def _render_row(
        self, job: PrintJob, now: datetime, columns: tuple[column_prefs.Column, ...]
    ) -> None:
        key = f"job-{job.id}"
        with ui.element("div").style("display: contents").mark(f"job-row {key}"):
            for column in columns:
                self._render_cell(column.key, job, key, now)

    def _render_cell(self, column: str, job: PrintJob, key: str, now: datetime) -> None:
        """One in-flow cell of `job` for the column keyed `column`."""
        failed = job.status == "FAILED"
        match column:
            case "image":
                img = ui.element("img").classes("rounded-borders").style(
                    "width: 48px; height: 48px; object-fit: cover"
                ).mark(f"{key}-thumb")
                img.props["src"] = thumbnail_src(job, now)
                img.props["alt"] = ""
                img.props["loading"] = "lazy"
                img.props["onerror"] = THUMBNAIL_ONERROR
            case "date":
                ui.label(format_date(job.printed_at)).classes(_LEFT)
            case "filament" if len(job.filament_lines) > 1:
                self._render_multi_filament(job, key)
            case "part" | "printer" | "filament":
                text = {
                    "part": job.part_name,
                    "printer": job.printer_name_snapshot,
                    "filament": filament_summary(job.filament_lines),
                }[column]
                ui.label(text).classes(_TEXT_CLASSES).style(
                    _text_style(column_prefs.RESIZABLE[column])
                )
            case "grams":
                grams = sum((line.grams_used for line in job.filament_lines), Decimal(0))
                ui.label(format_grams(grams)).classes(_NUMBER)
            case "duration":
                ui.label(format_duration(job.print_time_minutes)).classes(_NUMBER)
            case "status":
                with ui.column().classes("gap-1 items-start text-left"):
                    ui.badge(job.status, color="negative" if failed else "positive").mark(
                        f"{key}-status"
                    )
                    if failed and job.failure_reason:
                        ui.label(failure_reason_preview(job.failure_reason)).classes(
                            f"text-caption text-grey-8 {_TEXT_CLASSES}"
                        ).style(_text_style(column_prefs.RESIZABLE["status"])).mark(
                            f"{key}-reason"
                        )
            case "supplies" if job.supply_lines:
                self._render_supplies(job, key)
            case "supplies":
                ui.label(NO_PRICE).classes(_NUMBER)
            case "cost":
                ui.label(format_ars(job.total_cost)).classes(_NUMBER)
            case "x2" | "x3" | "x4" | "x5":
                price = getattr(job, f"price_{column[1:]}x")
                text = NO_PRICE if failed or price is None else format_ars(price)
                ui.label(text).classes(_NUMBER)
            case "actions":
                self._render_actions(job, key)
            case _:
                raise ValueError(column)

    def _render_multi_filament(self, job: PrintJob, key: str) -> None:
        """The `Filamento` summary of a multi-line job, then its info icon (D26).

        The icon sits inside the cell (a no-wrap flex row), so the cell's
        min-content includes it and the `minmax(min-content, …)` track never
        lets it overlap the next column; the text keeps the #68 / #76 rules.
        """
        rows = filament_dialog_rows(job.filament_lines)
        with ui.element("div").classes(f"row no-wrap items-start gap-1 {_TEXT_CLASSES}").mark(
            f"{key}-filament"
        ):
            ui.label(filament_summary(job.filament_lines)).classes(_TEXT_CLASSES).style(
                f"{_text_style(column_prefs.RESIZABLE['filament'])}; min-width: 0"
            )
            button = ui.button(
                icon="info",
                on_click=lambda name=job.part_name, r=rows: self.open_filaments(name, r),
            ).props("flat dense round size=sm").classes("shrink-0").tooltip(
                messages.VIEW_FILAMENTS
            ).mark(f"job-filaments-info-{job.id}")
            button.props["aria-label"] = messages.VIEW_FILAMENTS

    def _render_supplies(self, job: PrintJob, key: str) -> None:
        """The `Insumos` amount of a job with supply lines, then its info icon (D27).

        One no-wrap flex row, right-aligned like the other numeric cells; the
        icon does not shrink, so the `auto` track always includes it.
        """
        rows = supply_dialog_rows(job.supply_lines)
        total = format_ars(job.supplies_cost)
        with ui.element("div").classes(
            "row no-wrap items-center justify-end gap-1 text-right"
        ).mark(f"{key}-supplies"):
            ui.label(total).classes(_NUMBER)
            button = ui.button(
                icon="info",
                on_click=lambda name=job.part_name, r=rows, t=total: self.open_supplies(name, r, t),
            ).props("flat dense round size=sm").classes("shrink-0").tooltip(
                messages.VIEW_SUPPLIES
            ).mark(f"job-supplies-info-{job.id}")
            button.props["aria-label"] = messages.VIEW_SUPPLIES

    def _render_actions(self, job: PrintJob, key: str) -> None:
        with ui.row().classes("no-wrap gap-1"):
            _action(
                key, "edit", "edit", messages.EDIT, True, lambda j=job.id: self.modal.open_edit(j)
            )
            _action(
                key,
                "delete",
                "delete",
                messages.DELETE,
                True,
                lambda j=job.id, name=job.part_name: self.open_delete(j, name),
            )
            _action(
                key,
                "quote",
                "picture_as_pdf",
                messages.QUOTE_PDF,
                quote_enabled(job),
                lambda j=job.id: self.quote.open(j),
            )
            self._recalculate_action(key, job.id)

    def _recalculate_action(self, key: str, job_id: int) -> None:
        """The row's recalculation icon; its guard outlives the re-rendered button."""
        guard = self.row_recalculate_guards.get(job_id)
        self.row_recalculate_buttons[job_id] = _action(
            key,
            "recalculate",
            "autorenew",
            messages.RECALCULATE_ALL,
            guard is None or not guard.in_flight,
            lambda j=job_id: self._on_recalculate_job(j),
        )


def _action(
    key: str, name: str, icon: str, label: str, enabled: bool, on_click=None
) -> ui.button:
    """An icon button whose tooltip and `aria-label` are the *UI texts* label."""
    button = ui.button(icon=icon, on_click=on_click).props("flat dense round").tooltip(label).mark(f"{key}-{name}")
    button.props["aria-label"] = label
    button.set_enabled(enabled)
    return button


def dashboard_page() -> None:
    layout.header()
    with ui.column().classes("w-full max-w-screen-xl mx-auto q-pa-md gap-4"):
        Dashboard()

