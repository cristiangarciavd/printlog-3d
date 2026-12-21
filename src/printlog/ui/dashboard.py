"""The `/` page: the print jobs dashboard (spec §5 `/` -> *Job list*).

The list is one page of `job_service.list_jobs(db, filters, sort, page,
page_size)` (D31) in the service order, never re-sorted. Like
`ui/catalogs.py`, the table is a CSS grid of plain elements (one `display:
contents` wrapper per row, marked `job-row job-{id}`), so the `User` fixture
sees every cell text and finds each row's buttons by marker
(`job-{id}-edit`, `job-{id}-delete`, `job-{id}-quote`, `job-{id}-recalculate`).

States, in priority order (one message at a time): no active printer or
filament (the list is still shown below it); then, with an empty list, *no
jobs at all* or *no jobs with this filter* (with **Limpiar filtros**). Reads
run on the loop (non-mutating); names and labels come only from the job's
snapshot columns.

Filters, sort and pager (D31, #137): the status toggle, `Buscar pieza`
(debounced in the browser), `Impresora`, `Material`, `Desde` / `Hasta`
(applied on blur, Enter or a picker choice; an invalid text shows its error
and is not applied), **Limpiar filtros** and the *Filtros activos* badge;
`Ordenar por`, the direction button and the clickable `Fecha` / `Pieza` /
`Costo` headers; under the list the range, the `ui.pagination` and `Por
página`. A filter, sort or page-size change goes to page 1; an edit, delete,
recalculation or `not_found` reload keeps the page (the service clamps it); a
create opens the page of the new job (`job_page_of()`), or page 1 with its own
notify when the filters hide it. Code that sets a control (the pager after a
load, the selects after an options refresh, **Limpiar filtros**) does so under
`_syncing`, so its change handler does not run a second query. The filters,
sort and page size are stored per user in `job_list_prefs` (`column_prefs`)
and checked on load; the page is never stored.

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
exactly when the current filters have jobs and no date input holds an invalid
text (D31 default 17; then its tooltip says why). A click first applies the
`Buscar pieza` text the browser holds (a pending debounce), re-reads
`count_jobs(db, filters)` and opens the one bulk confirmation, built once
outside the container and not `persistent` either; it lists the filters under
its title and keeps the filters shown when it opened. Its **Recalcular** follows the delete pattern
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
import dataclasses
import logging
from collections.abc import Mapping
from datetime import date, datetime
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
from printlog.services.print_job import JobFilter, JobPage, JobSort
from printlog.services.pricing import filament_line_cost, filament_summary
from printlog.ui import column_prefs, layout, messages
from printlog.ui.auth_guard import parse_session, require_user
from printlog.ui.catalogs import go_to_catalogs_url
from printlog.ui.inflight import InFlightGuard
from printlog.ui.job_modal import JobModal
from printlog.ui.parsing import PrintedAtParseError, parse_printed_date
from printlog.ui.quote_modal import QuoteModal
from printlog.ui.formatting import (
    failure_reason_preview,
    format_ars,
    format_date,
    format_duration,
    format_grams,
    format_int,
    selector_labels,
)

logger = logging.getLogger(__name__)

DASHBOARD_PATH = "/"

ALL = "ALL"
"""Filter value for **Todos** (`status=None` in the job service)."""
FILTER_OPTIONS = {ALL: messages.FILTER_ALL, "OK": "OK", "FAILED": "FAILED"}
SORT_OPTIONS = {
    "printed_at": messages.HEADER_DATE,
    "total_cost": messages.HEADER_COST,
    "part_name": messages.HEADER_PART,
}
SORT_COLUMNS = {"date": "printed_at", "part": "part_name", "cost": "total_cost"}
"""The sortable columns (`column_prefs` key -> `JobSort.key`)."""
DATE_FIELDS = ("date_from", "date_to")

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
    if (moved) {{
      // The click after a drag must not reach the sortable header (D31).
      const swallow = (ev) => ev.stopPropagation();
      window.addEventListener("click", swallow, {{capture: true, once: true}});
      setTimeout(() => window.removeEventListener("click", swallow, {{capture: true}}), 0);
      emit({{column: "{key}", width: width}});
    }}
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


def _recalculate_jobs(filters: JobFilter) -> int:
    """The bulk recalculation worker (blocking; run in `run.io_bound`), with its own session."""
    with db_session() as db:
        return job_service.recalculate_jobs(db, filters)


def default_descending(key: str) -> bool:
    """A sort key's default direction: `Fecha` and `Costo` descending, `Pieza` ascending."""
    return key != "part_name"


def has_filters(filters: JobFilter) -> bool:
    """Whether any filter is set (a blank `Buscar pieza` is none)."""
    return bool(filters.part_name.strip()) or dataclasses.replace(filters, part_name="") != JobFilter()


def filters_summary(
    filters: JobFilter, printers: Mapping[int, str], materials: Mapping[str, str]
) -> str:
    """The bulk confirmation's filter line (D31 default 17), in toolbar order."""
    items: list[str] = []
    if filters.status is not None:
        items.append(filters.status)
    if text := filters.part_name.strip():
        items.append(messages.RECALCULATE_FILTER_PART.format(text=text))
    if filters.printer_id is not None:
        name = printers.get(filters.printer_id, f"#{filters.printer_id}")
        items.append(messages.RECALCULATE_FILTER_PRINTER.format(name=name))
    if filters.material_key is not None:
        material = materials.get(filters.material_key, filters.material_key)
        items.append(messages.RECALCULATE_FILTER_MATERIAL.format(material=material))
    if filters.date_from is not None:
        items.append(messages.RECALCULATE_FILTER_FROM.format(date=filters.date_from.strftime("%d/%m/%Y")))
    if filters.date_to is not None:
        items.append(messages.RECALCULATE_FILTER_TO.format(date=filters.date_to.strftime("%d/%m/%Y")))
    if not items:
        return messages.RECALCULATE_NO_FILTERS
    return messages.RECALCULATE_FILTERS.format(items=" · ".join(items))


def pager_range(page: JobPage, page_size: int) -> str:
    """*"{desde}–{hasta} de {total}"* of a non-empty page."""
    start = (page.page - 1) * page_size + 1
    return messages.PAGER_RANGE.format(
        start=format_int(start),
        end=format_int(start + len(page.items) - 1),
        total=format_int(page.total),
    )


def page_count(total: int, page_size: int) -> int:
    return max(1, -(-total // page_size))


def parse_filter_date(text: str) -> date | None:
    """A `Desde` / `Hasta` text as a date; raises `PrintedAtParseError` when invalid."""
    return parse_printed_date(text, "UTC").date()


@dataclasses.dataclass
class Loaded:
    """One read of the dashboard: states, the page and the filter options."""

    can_create: bool
    page: JobPage
    any_jobs: bool
    printers: dict[int, str]
    materials: dict[str, str]
    hidden_new: bool = False
    """After a create: the filters hide the new job."""


def _read_options(db) -> tuple[dict[int, str], dict[str, str]]:
    """The `Impresora` options (every catalog printer, *Duplicate names* suffix) and `Material`."""
    printers = printer_service.list_printers(db)
    labels = selector_labels([(p.id, p.name, True) for p in printers])
    return labels, dict(job_service.list_job_materials(db))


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
    """The section title, toolbar, filters, state message, list and pager."""

    def __init__(self) -> None:
        self.new_job_buttons: list[ui.button] = []
        self.modal = JobModal(self.reload, self.show_created)
        self.quote = QuoteModal(self.reload)
        self.deleting: int | None = None
        self._build_delete_dialog()
        self.recalculate_filters = JobFilter()
        self.row_recalculate_guards: dict[int, InFlightGuard] = {}
        self.row_recalculate_buttons: dict[int, ui.button] = {}
        self._build_recalculate_dialog()
        self._build_filaments_dialog()
        self._build_supplies_dialog()
        session = parse_session(dict(nicegui_app.storage.user))
        self.user_id = None if session is None else session.user_id
        entry = None if self.user_id is None else column_prefs.load_entry(self.user_id)
        self.hidden = column_prefs.hidden_columns(entry)
        self.widths: dict[str, int] = column_prefs.stored_widths(entry)
        with db_session() as db:
            self.printer_options, self.material_options = _read_options(db)
        # Stored values are checked against the current options (§5 *Remembered per user*).
        self.filters = column_prefs.stored_filters(
            entry, self.printer_options.keys(), self.material_options.keys()
        )
        self.sort = column_prefs.stored_sort(entry)
        self.page_size = column_prefs.stored_page_size(entry)
        self.page = 1
        self.date_invalid = {field: False for field in DATE_FIELDS}
        self._syncing = False
        self.grid: ui.element | None = None
        self.column_checks: dict[str, ui.checkbox] = {}
        self.loaded: Loaded | None = None
        ui.label(messages.NAV_JOBS).classes("text-h5")
        with ui.row().classes("w-full items-center gap-4"):
            self.status_toggle = ui.toggle(
                FILTER_OPTIONS, value=self.filters.status or ALL, on_change=self._on_filter
            ).mark("status-filter")
            with ui.element("span") as self.recalculate_wrap:
                self.recalculate_all_button = ui.button(messages.RECALCULATE_ALL).props(
                    "outline"
                ).mark("recalculate-all")
            self.recalculate_tooltip: ui.tooltip | None = None
            ui.space()
            self._new_job_button("new-job")
            self._column_picker()
        self._build_filters()
        # The browser sends the `Buscar pieza` text it holds, so a pending
        # debounce is applied before the count (D31 default 17).
        self.recalculate_all_button.on(
            "click", self._on_recalculate_all, js_handler=self._search_text_js()
        )
        self.content = ui.column().classes("w-full gap-4").mark("job-content")
        self._build_pager()
        self.render(self.load())

    # --- Toolbar: filters and sort (not mutating: a list query, §5) ---

    def _search_text_js(self) -> str:
        return (
            "() => { const el = getHtmlElement(%d); "
            "const input = el && el.querySelector('input'); "
            "emit(input ? input.value : null); }" % self.search.id
        )

    def _build_filters(self) -> None:
        filters = self.filters
        with ui.row().classes("w-full items-center gap-2") as self.filter_row:
            self.search = (
                ui.input(messages.SEARCH_PART, value=filters.part_name, on_change=self._on_filter)
                .props(f"clearable dense debounce=300 maxlength={column_prefs.PART_NAME_MAX}")
                .mark("job-list-search")
            )
            self.printer_select = (
                ui.select(
                    {ALL: messages.FILTER_ALL_F} | self.printer_options,
                    value=filters.printer_id or ALL,
                    label=messages.FILTER_PRINTER,
                    on_change=self._on_filter,
                )
                .props("dense")
                .classes("min-w-[8rem]")
                .mark("job-list-printer")
            )
            self.material_select = (
                ui.select(
                    {ALL: messages.FILTER_ALL} | self.material_options,
                    value=filters.material_key or ALL,
                    label=messages.FILTER_MATERIAL,
                    on_change=self._on_filter,
                )
                .props("dense")
                .classes("min-w-[7rem]")
                .mark("job-list-material")
            )
            self.date_inputs = {
                "date_from": self._date_input("date_from", messages.DATE_FROM, filters.date_from),
                "date_to": self._date_input("date_to", messages.DATE_TO, filters.date_to),
            }
            self.clear_button = (
                ui.button(messages.CLEAR_FILTERS, on_click=self.clear_filters)
                .props("flat")
                .mark("job-list-clear-filters")
            )
            self.filters_badge = ui.badge(messages.FILTERS_ACTIVE, color="warning").mark(
                "job-list-filters-active"
            )
            ui.space()
            self.sort_select = (
                ui.select(
                    SORT_OPTIONS,
                    value=self.sort.key,
                    label=messages.SORT_BY,
                    on_change=self._on_sort_select,
                )
                .props("dense")
                .classes("min-w-[7rem]")
                .mark("job-list-sort")
            )
            self.sort_button = (
                ui.button(on_click=self.toggle_direction)
                .props("flat round dense")
                .mark("job-list-sort-direction")
            )
            with self.sort_button:
                self.sort_tooltip = ui.tooltip("")
            self._sync_sort_controls()

    def _date_input(self, field: str, label: str, value: date | None) -> ui.input:
        """`Desde` / `Hasta`: `dd/mm/aaaa` with a picker, applied on blur, Enter or a pick."""
        text = "" if value is None else value.strftime("%d/%m/%Y")
        marker = "job-list-date-from" if field == "date_from" else "job-list-date-to"
        with ui.input(label, value=text).props("clearable dense").classes("w-36").mark(
            marker
        ) as date_input:
            with ui.menu().props("no-parent-event") as menu:
                picker = ui.date(
                    value=text or None,
                    mask="DD/MM/YYYY",
                    on_change=lambda e, f=field, m=menu: self._on_date_pick(f, e.value, m),
                )
            with date_input.add_slot("append"):
                ui.icon("event").classes("cursor-pointer").on("click", menu.open)
        date_input.on("blur", lambda f=field: self.apply_date(f))
        date_input.on("keydown.enter", lambda f=field: self.apply_date(f))
        date_input.on_value_change(lambda e, f=field: self._on_date_text(f, e.value))
        date_input.picker = picker  # type: ignore[attr-defined]
        return date_input

    def _on_date_text(self, field: str, value: str | None) -> None:
        """Emptying a date (or its clear icon) removes the bound at once; typing waits for blur."""
        if self._syncing or (value or "").strip():
            return
        self.apply_date(field)

    def _on_date_pick(self, field: str, value: str | None, menu: ui.menu) -> None:
        if self._syncing:
            return
        menu.close()
        self._set_silently(self.date_inputs[field], value or "")
        self.apply_date(field)

    def apply_date(self, field: str) -> None:
        """Check a date input's text; a valid one (or empty) is applied, an invalid one is not."""
        date_input = self.date_inputs[field]
        text = (date_input.value or "").strip()
        try:
            bound = parse_filter_date(text) if text else None
        except PrintedAtParseError:
            date_input.error = messages.INVALID_DATE
            self.date_invalid[field] = True
            self._sync_toolbar()
            return
        date_input.error = None
        self.date_invalid[field] = False
        self._set_silently(date_input.picker, None if bound is None else bound.strftime("%d/%m/%Y"))
        if getattr(self.filters, field) == bound:
            self._sync_toolbar()
            return
        self._apply_filters(dataclasses.replace(self.filters, **{field: bound}))

    def _set_silently(self, element: ui.element, value: object) -> None:
        self._syncing = True
        try:
            element.value = value  # type: ignore[attr-defined]
        finally:
            self._syncing = False

    def _on_filter(self) -> None:
        if self._syncing:
            return
        status = self.status_toggle.value
        printer = self.printer_select.value
        material = self.material_select.value
        filters = dataclasses.replace(
            self.filters,
            status=None if status in (ALL, None) else status,
            part_name=self.search.value or "",
            printer_id=None if printer in (ALL, None) else printer,
            material_key=None if material in (ALL, None) else material,
        )
        self._apply_filters(filters)

    def _apply_filters(self, filters: JobFilter) -> None:
        """A filter change: store it and go to page 1."""
        self.filters = filters
        self.page = 1
        if self.user_id is not None:
            column_prefs.save_list_key(
                self.user_id, column_prefs.FILTERS, column_prefs.filters_json(filters)
            )
        self.reload()

    def clear_filters(self) -> None:
        """**Limpiar filtros**: the filters only (not the sort or the page size)."""
        self._syncing = True
        try:
            self.status_toggle.value = ALL
            self.search.value = ""
            self.printer_select.value = ALL
            self.material_select.value = ALL
            for field, date_input in self.date_inputs.items():
                date_input.value = ""
                date_input.error = None
                date_input.picker.value = None  # type: ignore[attr-defined]
                self.date_invalid[field] = False
        finally:
            self._syncing = False
        self._apply_filters(JobFilter())

    def _on_sort_select(self, event) -> None:
        if self._syncing or event.value not in SORT_OPTIONS:
            return
        self.apply_sort(JobSort(key=event.value, descending=default_descending(event.value)))

    def toggle_direction(self) -> None:
        self.apply_sort(JobSort(key=self.sort.key, descending=not self.sort.descending))

    def sort_by_column(self, key: str) -> None:
        """A sortable header: toggle the sorted column, else sort by it in its default direction."""
        if key == self.sort.key:
            self.toggle_direction()
        else:
            self.apply_sort(JobSort(key=key, descending=default_descending(key)))  # type: ignore[arg-type]

    def apply_sort(self, sort: JobSort) -> None:
        self.sort = sort
        self.page = 1
        if self.user_id is not None:
            column_prefs.save_list_key(self.user_id, column_prefs.SORT, column_prefs.sort_json(sort))
        self._sync_sort_controls()
        self.reload()

    def _sync_sort_controls(self) -> None:
        self._set_silently(self.sort_select, self.sort.key)
        label = messages.SORT_DESCENDING if self.sort.descending else messages.SORT_ASCENDING
        self.sort_button.props(f"icon={_arrow(self.sort.descending)}")
        self.sort_button.props["aria-label"] = label
        self.sort_tooltip.text = label

    def _sync_toolbar(self) -> None:
        """**Limpiar filtros**, the badge and the bulk button after any filter or date change."""
        active = has_filters(self.filters)
        self.clear_button.set_enabled(active or any(self.date_invalid.values()))
        self.filters_badge.set_visibility(active)
        date_invalid = any(self.date_invalid.values())
        total = 0 if self.loaded is None else self.loaded.page.total
        self.recalculate_all_button.set_enabled(total > 0 and not date_invalid)
        if date_invalid and self.recalculate_tooltip is None:
            with self.recalculate_wrap:
                self.recalculate_tooltip = ui.tooltip(messages.RECALCULATE_FIX_DATE).mark(
                    "recalculate-all-tooltip"
                )
        elif not date_invalid and self.recalculate_tooltip is not None:
            self.recalculate_tooltip.delete()
            self.recalculate_tooltip = None

    def _sync_options(self, printers: dict[int, str], materials: dict[str, str]) -> None:
        """Refresh the `Impresora` and `Material` options; a selected one that is gone stays selected."""
        selected_printer, selected_material = self.filters.printer_id, self.filters.material_key
        if selected_printer is not None and selected_printer not in printers:
            printers = printers | {
                selected_printer: self.printer_options.get(selected_printer, f"#{selected_printer}")
            }
        if selected_material is not None and selected_material not in materials:
            materials = materials | {
                selected_material: self.material_options.get(selected_material, selected_material)
            }
        self.printer_options, self.material_options = printers, materials
        self._syncing = True
        try:
            self.printer_select.set_options(
                {ALL: messages.FILTER_ALL_F} | printers, value=selected_printer or ALL
            )
            self.material_select.set_options(
                {ALL: messages.FILTER_ALL} | materials, value=selected_material or ALL
            )
        finally:
            self._syncing = False

    # --- Pager ---

    def _build_pager(self) -> None:
        with ui.row().classes("items-center gap-4") as self.pager_row:
            self.range_label = ui.label().mark("job-list-range")
            self.pagination = (
                ui.pagination(1, 1, direction_links=True, on_change=self._on_page)
                .props("max-pages=7 boundary-links")
                .mark("job-list-pager")
            )
            self.page_size_select = (
                ui.select(
                    list(job_service.PAGE_SIZES),
                    value=self.page_size,
                    label=messages.PAGE_SIZE,
                    on_change=self._on_page_size,
                )
                .props("dense")
                .classes("min-w-[6rem]")
                .mark("job-list-page-size")
            )

    def _on_page(self, event) -> None:
        if self._syncing or event.value is None:
            return
        self.page = event.value
        self.reload()

    def _on_page_size(self, event) -> None:
        if self._syncing or event.value not in job_service.PAGE_SIZES:
            return
        self.page_size = event.value
        self.page = 1
        if self.user_id is not None:
            column_prefs.save_list_key(self.user_id, column_prefs.PAGE_SIZE, event.value)
        self.reload()

    def _sync_pager(self, page: JobPage) -> None:
        self.pager_row.set_visibility(page.total > 0)
        if page.total > 0:
            self.range_label.text = pager_range(page, self.page_size)
        pages = page_count(page.total, self.page_size)
        self._syncing = True
        try:
            self.pagination.max = pages
            self.pagination.value = page.page
        finally:
            self._syncing = False
        self.pagination.set_visibility(pages > 1)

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
            self.recalculate_scope = ui.label().style(_DIALOG_TEXT).mark("recalculate-filters")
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

    def _on_recalculate_all(self, event) -> None:
        """The bulk button: apply the browser's `Buscar pieza` text first, then ask."""
        text = event.args if isinstance(event.args, str) else None
        if text is not None and text != (self.search.value or ""):
            self._set_silently(self.search, text)
            self.filters = dataclasses.replace(self.filters, part_name=text)
            self.page = 1
            if self.user_id is not None:
                column_prefs.save_list_key(
                    self.user_id, column_prefs.FILTERS, column_prefs.filters_json(self.filters)
                )
            if not self.reload():
                return
        self.open_recalculate()

    def open_recalculate(self) -> None:
        """**Recalcular con precios actuales**: ask for confirmation (not mutating)."""
        if self.recalculate_dialog.value:  # one confirmation at a time
            return
        if any(self.date_invalid.values()):
            return
        filters = self.filters
        try:
            with db_session() as db:
                n = job_service.count_jobs(db, filters)
        except Exception as exc:  # noqa: BLE001 - never customer text in logs
            logger.error("Counting print jobs failed: %s", type(exc).__name__)
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        if n == 0:  # the jobs went away since the last render: disable the button
            self.reload()
            return
        self.recalculate_filters = filters
        self.recalculate_heading.set_text(recalculate_title(n))
        self.recalculate_scope.set_text(
            filters_summary(filters, self.printer_options, self.material_options)
        )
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
            changed = await run.io_bound(_recalculate_jobs, self.recalculate_filters)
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
            self.render(self.loaded)

    def _new_job_button(self, marker: str) -> ui.button:
        button = ui.button(messages.NEW_JOB, on_click=self.modal.open_create).mark(marker)
        self.new_job_buttons.append(button)
        return button

    def load(self, show_id: int | None = None) -> Loaded:
        """States, the current page and the filter options, read in one session on the loop.

        `show_id` (a created job): open the page that shows it, or page 1 when
        the filters hide it (`hidden_new`).
        """
        hidden_new = False
        with db_session() as db:
            has_printer = bool(printer_service.list_printers(db, active_only=True))
            has_filament = bool(filament_service.list_filaments(db, active_only=True))
            printers, materials = _read_options(db)
            page = self.page
            if show_id is not None:
                found = job_service.job_page_of(db, show_id, self.filters, self.sort, self.page_size)
                hidden_new = found is None
                page = found or 1
            listed = job_service.list_jobs(db, self.filters, self.sort, page, self.page_size)
            # "No jobs at all" is asked only when the filtered total is 0 (§5 *States*).
            any_jobs = listed.total > 0 or job_service.count_jobs(db) > 0
        return Loaded(has_printer and has_filament, listed, any_jobs, printers, materials, hidden_new)

    def reload(self) -> bool:
        """Re-read states, list and options keeping the filters, sort and page; `False` (logged) if it fails."""
        try:
            loaded = self.load()
        except Exception:
            logger.exception("Reloading the job list failed")
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return False
        self.render(loaded)
        return True

    def show_created(self, job_id: int) -> str | None:
        """After a create: the page of the new job; the notify text, or `None` if the reload failed."""
        try:
            loaded = self.load(show_id=job_id)
        except Exception:
            logger.exception("Reloading the job list failed")
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return None
        self.render(loaded)
        return messages.JOB_CREATED_HIDDEN if loaded.hidden_new else messages.JOB_CREATED

    def render(self, loaded: Loaded) -> None:
        self.loaded = loaded
        page = loaded.page
        self.page = page.page
        jobs = page.items
        can_create = loaded.can_create
        self._sync_options(loaded.printers, loaded.materials)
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
                    ui.label(messages.NO_FILTERED_JOBS if loaded.any_jobs else messages.NO_JOBS)
                    if loaded.any_jobs:
                        ui.button(messages.CLEAR_FILTERS, on_click=self.clear_filters).props(
                            "flat"
                        ).mark("job-list-no-results")
                    self._new_job_button("new-job-empty")
            if jobs:
                self._render_list(jobs)
        self.filter_row.set_visibility(loaded.any_jobs)
        self._sync_pager(page)
        for button in self.new_job_buttons:
            button.set_enabled(can_create)
        self._sync_toolbar()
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
        sort_key = SORT_COLUMNS.get(column.key)
        if sort_key is not None:
            # The header is the sort button (D31); the drag handle stops its
            # clicks, so releasing a drag never changes the sort.
            header.classes("cursor-pointer").mark(f"job-list-sort-header-{sort_key}")
            header.props["role"] = "button"
            header.on("click", lambda k=sort_key: self.sort_by_column(k))
            if self.sort.key == sort_key:
                with header:
                    ui.icon(_arrow(self.sort.descending)).classes("q-ml-xs").mark(
                        "job-list-sort-arrow"
                    )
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
            handle.props["onclick"] = "event.stopPropagation()"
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


def _arrow(descending: bool) -> str:
    return "arrow_downward" if descending else "arrow_upward"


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

