"""The `/catalogs` page, *Catálogos y variables*: the Variables section
(`ui/variables_section.py`), then printers, filaments and supplies
(spec §5 `/catalogs`, §3.2; D27, D30).

One section per catalog, each with a table and one modal for create and
edit. Tables are built from plain elements (a CSS grid, one `display:
contents` wrapper per row) so the `User` fixture sees every cell text and
can click each row's buttons by marker (`printer-{id}-edit`,
`printer-{id}-toggle`; `filament-...` and `supply-...` likewise).

Mutating handlers (save, deactivate, reactivate) are `async`, guarded by an
`InFlightGuard` (outer) and `@require_user`, and run their service call in
`run.io_bound` with a `db_session()` opened inside the worker. List reads run
on the loop.

Each modal is guarded by `ui/dialogs.guard_unsaved_changes()` (D17): an
outside click, Esc or **Cancelar** asks before discarding typed changes;
saving and `not_found` close it with `dialog.close()`, which never asks.
In the edit modal **Guardar** is disabled while `is_dirty()` is false (D20,
`_sync_save_button()`); the create modal keeps it enabled.

The printer modal (D30) has `Precio de repuestos ($)` and `Vida útil (h)`
(opening text `5.000` on create, so that text alone is not a change) and the
line *"Desgaste: $ n por hora."* (`ceil(R / L)`) while both are valid; the
printers table shows `Repuestos`, `Vida útil` and the display-only `Desgaste`.

Tabs, paging and filters (D31): the page has three tabs (`variables`: the
Variables section and printers; `filaments`; `supplies`), opened from
`?tab=`, else the user's stored tab, else the first; the URL is then replaced
by `/catalogs`. Each table shows one page (printers 5, filaments 15, supplies
15) of the rows the page loaded, filtered in Python
(`services/catalog_list.py`); the filters and the tab are stored per user
(`ui/catalogs_prefs.py`), the pages are not. Filters, pages and tabs never
read the database.
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from nicegui import app as nicegui_app
from nicegui import run, ui
from pydantic import BaseModel, TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from printlog.database import db_session
from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.schemas.printer import (
    USEFUL_LIFE_HOURS_DEFAULT,
    PrinterCreate,
    PrinterUpdate,
    SparePartsCost,
    UsefulLifeHours,
)
from printlog.schemas.supply import SupplyCreate, SupplyUpdate
from printlog.services import catalog_list
from printlog.services import filament as filament_service
from printlog.services import printer as printer_service
from printlog.services import supply as supply_service
from printlog.services.errors import NotFoundError
from printlog.services.pricing import wear_per_hour_display
from printlog.ui import catalogs_prefs, layout, messages
from printlog.ui.auth_guard import parse_session, require_user
from printlog.ui.catalogs_prefs import MATERIAL_KEY, STATUS, TEXT as FILTER_TEXT
from printlog.ui.dialogs import guard_unsaved_changes, texts_changed
from printlog.ui.formatting import format_ars, format_int
from printlog.ui.inflight import InFlightGuard
from printlog.ui.parsing import (
    NumberParseError,
    money_helper,
    parse_decimal,
    parse_int,
    watts_helper,
)
from printlog.ui.variables_section import VariablesSection

logger = logging.getLogger(__name__)

CATALOGS_PATH = "/catalogs"

TEXT, INT, HOURS, MONEY = "text", "int", "hours", "money"
INT_KINDS = (INT, HOURS)

_SPARE_PARTS = TypeAdapter(SparePartsCost)
_USEFUL_LIFE = TypeAdapter(UsefulLifeHours)


@dataclass(frozen=True)
class FormField:
    """One modal input: schema field name, label, kind (`text`, `int`, `hours`,
    `money`) and its opening text on create."""

    name: str
    label: str
    kind: str = TEXT
    default: str = ""


@dataclass(frozen=True)
class Column:
    """One table column: header and the cell text for a row (a plain dict).

    `right` right-aligns the header and the cells (numeric columns).
    """

    header: str
    cell: Callable[[dict[str, Any]], str]
    width: str = "minmax(0, 1fr)"
    right: bool = False


@dataclass(frozen=True)
class Catalog:
    """What differs between the catalog sections."""

    key: str
    title: str
    new_button: str
    new_title: str
    edit_title: str
    empty_text: str
    saved: str
    deactivated: str
    reactivated: str
    fields: Sequence[FormField]
    columns: Sequence[Column]
    create_schema: type[BaseModel]
    update_schema: type[BaseModel]
    list_items: Callable[[Session], Sequence[Any]]
    create: Callable[[Session, Any], Any]
    update: Callable[[Session, int, Any], Any]
    deactivate: Callable[[Session, int], Any]
    reactivate: Callable[[Session, int], Any]
    # The line below the inputs, from the texts (`""`: hidden); printers only (D30).
    hint: Callable[[Mapping[str, str]], str] | None = None
    # Paging and filters (D31): the plural key of the prefs and filter markers.
    table: str = ""
    page_size: int = 15
    search_label: str = ""
    search_hint: str | None = None
    no_results: str = ""
    status_options: Mapping[str, str] | None = None
    material_filter: bool = False

    def filter_rows(self, rows: Sequence[dict[str, Any]], filters: Mapping[str, Any]) -> list[dict[str, Any]]:
        """The rows the table's filters keep, in the service order."""
        if self.material_filter:
            return catalog_list.filter_filaments(
                rows, filters[FILTER_TEXT], filters[STATUS], filters.get(MATERIAL_KEY)
            )
        return catalog_list.filter_by_name(rows, filters[FILTER_TEXT], filters[STATUS])

    def load_rows(self) -> list[dict[str, Any]]:
        """Plain values of every item, in the service order (no re-sort)."""
        names = [f.name for f in self.fields]
        with db_session() as db:
            return [
                {"id": item.id, "is_active": item.is_active}
                | {name: getattr(item, name) for name in names}
                for item in self.list_items(db)
            ]


PRINTERS = Catalog(
    key="printer",
    title=messages.PRINTERS_TITLE,
    new_button=messages.NEW_PRINTER,
    new_title=messages.NEW_PRINTER,
    edit_title=messages.EDIT_PRINTER,
    empty_text=messages.NO_PRINTERS,
    saved=messages.PRINTER_SAVED,
    deactivated=messages.PRINTER_DEACTIVATED,
    reactivated=messages.PRINTER_REACTIVATED,
    fields=(
        FormField("name", messages.PRINTER_NAME),
        FormField("power_watts", messages.PRINTER_POWER, INT),
        FormField("spare_parts_cost", messages.PRINTER_SPARE_PARTS, MONEY),
        FormField(
            "useful_life_hours",
            messages.PRINTER_USEFUL_LIFE,
            HOURS,
            default=format_int(USEFUL_LIFE_HOURS_DEFAULT),
        ),
    ),
    columns=(
        Column(messages.HEADER_NAME, lambda r: r["name"], "minmax(0, 3fr)"),
        Column(messages.HEADER_POWER, lambda r: f"{format_int(r['power_watts'])} W"),
        Column(messages.HEADER_SPARE_PARTS, lambda r: format_ars(r["spare_parts_cost"])),
        Column(messages.HEADER_USEFUL_LIFE, lambda r: f"{format_int(r['useful_life_hours'])} h"),
        Column(
            messages.HEADER_WEAR,
            lambda r: f"{format_ars(wear_per_hour_display(r['spare_parts_cost'], r['useful_life_hours']))}/h",
        ),
    ),
    create_schema=PrinterCreate,
    update_schema=PrinterUpdate,
    list_items=printer_service.list_printers,
    create=printer_service.create_printer,
    update=printer_service.update_printer,
    deactivate=printer_service.deactivate_printer,
    reactivate=printer_service.reactivate_printer,
    hint=lambda texts: wear_hint(texts.get("spare_parts_cost", ""), texts.get("useful_life_hours", "")),
    table="printers",
    page_size=5,
    search_label=messages.SEARCH_PRINTER,
    no_results=messages.NO_MATCHING_PRINTERS,
    status_options={
        catalog_list.ALL: messages.STATUS_ALL_F,
        catalog_list.ACTIVE: messages.STATUS_ACTIVE_F,
        catalog_list.INACTIVE: messages.STATUS_INACTIVE_F,
    },
)

FILAMENTS = Catalog(
    key="filament",
    title=messages.FILAMENTS_TITLE,
    new_button=messages.NEW_FILAMENT,
    new_title=messages.NEW_FILAMENT,
    edit_title=messages.EDIT_FILAMENT,
    empty_text=messages.NO_FILAMENTS,
    saved=messages.FILAMENT_SAVED,
    deactivated=messages.FILAMENT_DEACTIVATED,
    reactivated=messages.FILAMENT_REACTIVATED,
    fields=(
        FormField("material", messages.FILAMENT_MATERIAL),
        FormField("color", messages.FILAMENT_COLOR),
        FormField("brand", messages.FILAMENT_BRAND),
        FormField("price_per_kg", messages.FILAMENT_PRICE, MONEY),
    ),
    columns=(
        Column(messages.HEADER_MATERIAL, lambda r: r["material"], "minmax(0, 2fr)"),
        Column(messages.HEADER_COLOR, lambda r: r["color"], "minmax(0, 2fr)"),
        Column(messages.HEADER_BRAND, lambda r: r["brand"], "minmax(0, 2fr)"),
        Column(messages.HEADER_PRICE, lambda r: f"{format_ars(r['price_per_kg'])}/kg"),
    ),
    create_schema=FilamentCreate,
    update_schema=FilamentUpdate,
    list_items=filament_service.list_filaments,
    create=filament_service.create_filament,
    update=filament_service.update_filament,
    deactivate=filament_service.deactivate_filament,
    reactivate=filament_service.reactivate_filament,
    table="filaments",
    search_label=messages.SEARCH_FILAMENT,
    search_hint=messages.SEARCH_FILAMENT_HINT,
    no_results=messages.NO_MATCHING_FILAMENTS,
    status_options={
        catalog_list.ALL: messages.STATUS_ALL_M,
        catalog_list.ACTIVE: messages.STATUS_ACTIVE_M,
        catalog_list.INACTIVE: messages.STATUS_INACTIVE_M,
    },
    material_filter=True,
)

SUPPLIES = Catalog(
    key="supply",
    title=messages.SUPPLIES_TITLE,
    new_button=messages.NEW_SUPPLY,
    new_title=messages.NEW_SUPPLY,
    edit_title=messages.EDIT_SUPPLY,
    empty_text=messages.NO_SUPPLIES,
    saved=messages.SUPPLY_SAVED,
    deactivated=messages.SUPPLY_DEACTIVATED,
    reactivated=messages.SUPPLY_REACTIVATED,
    fields=(
        FormField("name", messages.SUPPLY_NAME),
        FormField("unit_cost", messages.SUPPLY_UNIT_COST, MONEY),
    ),
    columns=(
        Column(messages.HEADER_NAME, lambda r: r["name"], "minmax(0, 3fr)"),
        Column(messages.HEADER_UNIT_COST, lambda r: format_ars(r["unit_cost"]), right=True),
    ),
    create_schema=SupplyCreate,
    update_schema=SupplyUpdate,
    list_items=supply_service.list_supplies,
    create=supply_service.create_supply,
    update=supply_service.update_supply,
    deactivate=supply_service.deactivate_supply,
    reactivate=supply_service.reactivate_supply,
    table="supplies",
    search_label=messages.SEARCH_SUPPLY,
    no_results=messages.NO_MATCHING_SUPPLIES,
    status_options={
        catalog_list.ALL: messages.STATUS_ALL_M,
        catalog_list.ACTIVE: messages.STATUS_ACTIVE_M,
        catalog_list.INACTIVE: messages.STATUS_INACTIVE_M,
    },
)

CATALOGS = (PRINTERS, FILAMENTS, SUPPLIES)

# Tab key -> label, in order (D31); keys as in `catalogs_prefs.TABS`.
TABS = {
    "variables": messages.TAB_VARIABLES,
    "filaments": messages.TAB_FILAMENTS,
    "supplies": messages.TAB_SUPPLIES,
}
ALL_MATERIALS = ""
"""The `Material` select's `Todos` option (stored as `material_key: None`)."""


# --- Form logic (pure) ---


def initial_text(field: FormField, value: Any) -> str:
    """The edit-modal text of a stored value; parses back to the same value."""
    return value if field.kind == TEXT else format_int(value)


def parse_field(field: FormField, text: str) -> Any:
    """The value to send for a field's text; `NumberParseError` for a bad number.

    Text fields are sent as typed (the schema trims them), empty included.
    """
    if field.kind in INT_KINDS:
        return parse_int(text)
    if field.kind == MONEY:
        return parse_decimal(text)
    return text


def same_value(field: FormField, parsed: Any, loaded: Any) -> bool:
    """Whether a parsed value equals the loaded one (text compared trimmed)."""
    if field.kind == TEXT:
        return parsed.strip() == loaded
    return parsed == loaded


def helper_text(field: FormField, text: str) -> str:
    """The interpreted-value helper below a numeric input."""
    if field.kind == INT:
        return watts_helper(text)
    if field.kind == HOURS:
        return hours_helper(text)
    if field.kind == MONEY:
        return money_helper(text)
    return ""


def hours_helper(text: str) -> str:
    """`"= 5.000 h"` for the useful life input; `""` if not shown."""
    try:
        value = parse_int(text)
    except NumberParseError:
        return ""
    return "" if value < 0 else f"= {format_int(value)} h"


def wear_hint(spare_parts_text: str, useful_life_text: str) -> str:
    """*"Desgaste: $ 60 por hora."* (`ceil(R / L)`) while both texts are valid, else `""` (D30)."""
    try:
        spare_parts = _SPARE_PARTS.validate_python(parse_decimal(spare_parts_text))
        useful_life = _USEFUL_LIFE.validate_python(parse_int(useful_life_text))
    except (NumberParseError, ValidationError):
        return ""
    return messages.PRINTER_WEAR_HINT.format(
        n=format_int(wear_per_hour_display(spare_parts, useful_life))
    )


@dataclass
class FormResult:
    """`errors` by field; else `payload` (a schema object), or `None` for a no-op edit."""

    errors: dict[str, str]
    payload: BaseModel | None = None


def build_payload(
    catalog: Catalog, texts: dict[str, str], loaded: dict[str, Any] | None
) -> FormResult:
    """Parse and validate the modal texts; `loaded` is the edited row (`None` on create).

    Every field error at once: parse errors first; schema errors for the
    other fields. On edit only the changed fields are sent.
    """
    errors: dict[str, str] = {}
    values: dict[str, Any] = {}
    for field in catalog.fields:
        try:
            values[field.name] = parse_field(field, texts.get(field.name) or "")
        except NumberParseError as exc:
            errors[field.name] = exc.message
    if loaded is None:
        schema, data = catalog.create_schema, values
    else:
        schema = catalog.update_schema
        by_name = {f.name: f for f in catalog.fields}
        data = {
            name: value
            for name, value in values.items()
            if not same_value(by_name[name], value, loaded[name])
        }
        if not errors and not data:
            return FormResult({})
    try:
        payload = schema.model_validate(data)
    except ValidationError as exc:
        for error in exc.errors():
            name = next((p for p in error["loc"] if isinstance(p, str)), None)
            if name is not None and name not in errors:
                errors[name] = messages.validation_message(error)
        return FormResult(errors)
    return FormResult(errors) if errors else FormResult({}, payload)


# --- Workers (run in `run.io_bound`; return plain values) ---


def _save_item(catalog: Catalog, item_id: int | None, payload: BaseModel) -> int:
    """Create or update; the saved item's id."""
    with db_session() as db:
        if item_id is None:
            return catalog.create(db, payload).id
        catalog.update(db, item_id, payload)
        return item_id


def _set_active(catalog: Catalog, item_id: int, active: bool) -> None:
    with db_session() as db:
        (catalog.reactivate if active else catalog.deactivate)(db, item_id)


# --- Page ---


class CatalogSection:
    """One catalog's title, **Nuevo** button, filters, table, pager and modal."""

    def __init__(self, catalog: Catalog, user_id: int | None = None) -> None:
        self.catalog = catalog
        self.user_id = user_id
        self.editing: dict[str, Any] | None = None
        self.opened_texts: dict[str, str] = {}
        self.inputs: dict[str, ui.input] = {}
        self.helpers: dict[str, ui.label] = {}
        self.filters = (
            catalogs_prefs.default_filters(catalog.table)
            if user_id is None
            else catalogs_prefs.load_filters(user_id, catalog.table)
        )
        self.page = 1
        self.rows: list[dict[str, Any]] = []
        self._syncing = False  # set while the code (not the user) changes a filter or the pager
        self._build()

    def _build(self) -> None:
        catalog = self.catalog
        ui.label(catalog.title).classes("text-h6")
        with ui.row().classes("w-full items-center gap-4"):
            ui.button(catalog.new_button, on_click=self.open_create).mark(f"{catalog.key}-new")
            self._build_filters()
        self.table = ui.element("div").classes("w-full overflow-x-auto").mark(f"{catalog.key}-table")
        with ui.row().classes("items-center gap-4") as self.pager_row:
            self.range_label = ui.label().mark(f"{catalog.table}-range")
            self.pagination = (
                ui.pagination(1, 1, direction_links=True, on_change=self._on_page)
                .props("max-pages=7 boundary-numbers")
                .mark(f"{catalog.table}-pager")
            )
        self._build_dialog()
        self.set_rows(catalog.load_rows())

    def _build_filters(self) -> None:
        catalog, table = self.catalog, self.catalog.table
        with ui.row().classes("items-center gap-2") as self.filter_row:
            self.search = (
                ui.input(catalog.search_label, value=self.filters[FILTER_TEXT], on_change=self._on_filter)
                .props(f"clearable dense debounce=300 maxlength={catalog_list.TEXT_MAX_LENGTH}")
                .mark(f"{table}-search")
            )
            if catalog.search_hint:
                self.search.props(f'hint="{catalog.search_hint}"')
            self.material_select = (
                ui.select(
                    {ALL_MATERIALS: messages.FILTER_ALL},
                    value=ALL_MATERIALS,
                    label=messages.FILTER_MATERIAL,
                    on_change=self._on_filter,
                )
                .props("dense")
                .classes("min-w-[8rem]")
                .mark(f"{table}-material")
                if catalog.material_filter
                else None
            )
            self.status_select = (
                ui.select(
                    dict(catalog.status_options or {}),
                    value=self.filters[STATUS],
                    label=messages.FILTER_STATUS,
                    on_change=self._on_filter,
                )
                .props("dense")
                .classes("min-w-[7rem]")
                .mark(f"{table}-status")
            )
            self.clear_button = (
                ui.button(messages.CLEAR_FILTERS, on_click=self.clear_filters)
                .props("flat")
                .mark(f"{table}-clear-filters")
            )

    # --- Filters and paging (not mutating: no database access) ---

    def has_filters(self) -> bool:
        return bool(
            self.filters[FILTER_TEXT].strip()
            or self.filters[STATUS] != catalog_list.ALL
            or self.filters.get(MATERIAL_KEY) is not None
        )

    def _read_filters(self) -> dict[str, Any]:
        filters: dict[str, Any] = {
            FILTER_TEXT: self.search.value or "",
            STATUS: self.status_select.value or catalog_list.ALL,
        }
        if self.material_select is not None:
            filters[MATERIAL_KEY] = self.material_select.value or None
        return filters

    def _on_filter(self) -> None:
        if self._syncing:
            return
        self.filters = self._read_filters()
        self.page = 1
        if self.user_id is not None:
            catalogs_prefs.save_filters(self.user_id, self.catalog.table, self.filters)
        self.render()

    def clear_filters(self) -> None:
        self._syncing = True
        try:
            self.search.value = ""
            self.status_select.value = catalog_list.ALL
            if self.material_select is not None:
                self.material_select.value = ALL_MATERIALS
        finally:
            self._syncing = False
        self._on_filter()

    def _on_page(self, event: Any) -> None:
        if self._syncing or event.value is None:
            return
        self.page = event.value
        self.render()

    def _sync_material_options(self) -> None:
        """The `Material` options from the loaded rows; a key no longer offered falls back to `Todos`."""
        if self.material_select is None:
            return
        options = catalog_list.material_options(r["material"] for r in self.rows)
        if self.filters.get(MATERIAL_KEY) not in options:
            self.filters[MATERIAL_KEY] = None
        self._syncing = True
        try:
            self.material_select.set_options(
                {ALL_MATERIALS: messages.FILTER_ALL} | options,
                value=self.filters[MATERIAL_KEY] or ALL_MATERIALS,
            )
        finally:
            self._syncing = False

    def set_rows(self, rows: Sequence[dict[str, Any]], show_id: int | None = None) -> None:
        """Keep the loaded rows and render the current page (or the page of `show_id`)."""
        self.rows = list(rows)
        self._sync_material_options()
        self.render(show_id)

    def render(self, show_id: int | None = None) -> None:
        """Filter, page and draw the table; `show_id`: open the page that shows that
        item when the filters show it, else keep the current page (clamped)."""
        catalog, size = self.catalog, self.catalog.page_size
        filtered = catalog.filter_rows(self.rows, self.filters)
        if show_id is not None:
            index = next((i for i, r in enumerate(filtered) if r["id"] == show_id), None)
            if index is not None:
                self.page = catalog_list.page_of(index, size)
        page = catalog_list.paginate(filtered, self.page, size)
        self.page = page.page
        self.filter_row.set_visibility(bool(self.rows))
        self.clear_button.set_enabled(self.has_filters())
        if not self.rows:
            self.render_rows([], catalog.empty_text, f"{catalog.key}-empty")
        elif not filtered:
            self.render_rows([], catalog.no_results, f"{catalog.table}-no-results")
        else:
            self.render_rows(page.items)
        self.pager_row.set_visibility(bool(page.items))
        if page.items:
            start = (page.page - 1) * size + 1
            self.range_label.text = messages.PAGER_RANGE.format(
                start=format_int(start),
                end=format_int(start + len(page.items) - 1),
                total=format_int(page.total),
            )
        pages = catalog_list.page_count(page.total, size)
        self._syncing = True
        try:
            self.pagination.max = pages
            self.pagination.value = page.page
        finally:
            self._syncing = False
        self.pagination.set_visibility(pages > 1)

    # --- Modal ---

    def _build_dialog(self) -> None:
        with ui.dialog().mark(f"{self.catalog.key}-dialog") as self.dialog, ui.card().classes("w-96"):
            self.dialog_title = ui.label().classes("text-h6")
            for field in self.catalog.fields:
                field_input = ui.input(field.label).classes("w-full").mark(f"{self.catalog.key}-{field.name}")
                self.inputs[field.name] = field_input
                if field.kind != TEXT:
                    self.helpers[field.name] = (
                        ui.label().classes("text-caption text-grey-7").mark(f"{self.catalog.key}-{field.name}-helper")
                    )
                field_input.on_value_change(lambda _, f=field: self._on_change(f))
            self.hint = (
                ui.label().classes("text-caption text-grey-8").mark(f"{self.catalog.key}-hint")
                if self.catalog.hint is not None
                else None
            )
            with ui.row().classes("w-full justify-end"):
                ui.button(messages.CANCEL, on_click=lambda: self.request_close()).props("flat").mark(
                    f"{self.catalog.key}-cancel"
                )
                self.save_button = ui.button(
                    messages.SAVE, on_click=self._on_save
                ).mark(f"{self.catalog.key}-save")
        self.save_guard = InFlightGuard(self.save_button)
        self.request_close = guard_unsaved_changes(
            self.dialog, self.is_dirty, marker=f"{self.catalog.key}-discard"
        )

    def _texts(self) -> dict[str, str]:
        return {name: field_input.value or "" for name, field_input in self.inputs.items()}

    def is_dirty(self) -> bool:
        """Any input text differs from its text when the modal opened (D17)."""
        return texts_changed(self.opened_texts, self._texts())

    def _on_change(self, field: FormField) -> None:
        field_input = self.inputs[field.name]
        field_input.error = None
        if field.name in self.helpers:
            self.helpers[field.name].text = helper_text(field, field_input.value or "")
        if self.hint is not None and self.catalog.hint is not None:
            self.hint.text = self.catalog.hint(self._texts())
        self._sync_save_button()

    def _sync_save_button(self) -> None:
        """D20: in the edit modal **Guardar** is enabled only while the form is dirty
        and no save is in flight; the create modal keeps it enabled."""
        create = self.editing is None
        self.save_button.set_enabled(
            create or (self.is_dirty() and not self.save_guard.in_flight)
        )

    async def _on_save(self) -> None:
        await self.save_guard.run(self.save)
        self._sync_save_button()  # the guard's `finally` re-enabled the button

    def _open(self, row: dict[str, Any] | None) -> None:
        self.editing = row
        self.dialog_title.text = self.catalog.new_title if row is None else self.catalog.edit_title
        for field in self.catalog.fields:
            text = field.default if row is None else initial_text(field, row[field.name])
            self.inputs[field.name].value = text
            self._on_change(field)
        self.opened_texts = self._texts()
        self._sync_save_button()  # after `opened_texts` is set
        self.dialog.open()

    def open_create(self) -> None:
        self._open(None)

    def open_edit(self, row: dict[str, Any]) -> None:
        self._open(row)

    def reload(self, show_id: int | None = None) -> bool:
        """Rebuild the table from the database, keeping filters and page (or opening
        the page of `show_id`); `False` (logged) if the read fails."""
        try:
            rows = self.catalog.load_rows()
        except Exception:
            logger.exception("Reloading the %s catalog failed", self.catalog.key)
            return False
        self.set_rows(rows, show_id)
        return True

    def _reload_and_notify(self, text: str, show_id: int | None = None) -> None:
        if self.reload(show_id):
            ui.notify(text, type="positive")
        else:
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")

    def _not_found(self) -> None:
        self.dialog.close()
        self.reload()
        ui.notify(messages.NOT_FOUND, type="negative")

    @require_user
    async def save(self) -> None:
        result = build_payload(self.catalog, self._texts(), self.editing)
        for name, field_input in self.inputs.items():
            field_input.error = result.errors.get(name)
        if result.errors:
            return
        if result.payload is None:  # edit with no changes: no write, no notify
            self.dialog.close()
            return
        item_id = None if self.editing is None else self.editing["id"]
        try:
            saved_id = await run.io_bound(_save_item, self.catalog, item_id, result.payload)
        except NotFoundError:
            self._not_found()
            return
        except Exception:
            logger.exception("Saving a %s failed", self.catalog.key)
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        self.dialog.close()  # inside the guarded action (§5 *No double submit*)
        self._reload_and_notify(self.catalog.saved, saved_id)

    @require_user
    async def set_active(self, row: dict[str, Any], active: bool) -> None:
        # The reload deletes the clicked button, so the UI work after the
        # service call runs in the table's (stable) slot, not the button's.
        with self.table:
            try:
                await run.io_bound(_set_active, self.catalog, row["id"], active)
            except NotFoundError:
                self._not_found()
                return
            except Exception:
                logger.exception("Changing the state of a %s failed", self.catalog.key)
                ui.notify(messages.UNEXPECTED_ERROR, type="negative")
                return
            self._reload_and_notify(self.catalog.reactivated if active else self.catalog.deactivated)

    def render_rows(
        self, rows: Sequence[dict[str, Any]], message: str = "", marker: str = ""
    ) -> None:
        """The table with `rows`; with none, `message` (empty catalog or no results)."""
        catalog = self.catalog
        self.table.clear()
        with self.table:
            if not rows:
                ui.label(message).classes("text-grey-7 q-pa-sm").mark(marker)
                return
            template = " ".join([c.width for c in catalog.columns] + ["auto", "auto"])
            with ui.element("div").classes("w-full items-center gap-x-4 gap-y-2").style(
                f"display: grid; grid-template-columns: {template}; min-width: 640px"
            ):
                for column in catalog.columns:
                    ui.label(column.header).classes(
                        "text-weight-bold" + (" text-right" if column.right else "")
                    )
                for header in (messages.HEADER_STATUS, messages.HEADER_ACTIONS):
                    ui.label(header).classes("text-weight-bold")
                for row in rows:
                    self._render_row(row)

    def _render_row(self, row: dict[str, Any]) -> None:
        key = f"{self.catalog.key}-{row['id']}"
        active = row["is_active"]
        with ui.element("div").style("display: contents").mark(f"{self.catalog.key}-row {key}"):
            muted = "" if active else "text-grey-6"
            for column in self.catalog.columns:
                align = "text-right" if column.right else ""
                ui.label(column.cell(row)).classes(f"{muted} {align}".strip()).style(
                    "overflow-wrap: anywhere"
                )
            with ui.element("div"):
                if active:
                    ui.badge(messages.ACTIVE, color="positive").mark(f"{key}-badge")
                else:
                    ui.badge(messages.INACTIVE, color="grey").mark(f"{key}-badge")
            with ui.row().classes("no-wrap gap-2"):
                ui.button(messages.EDIT, on_click=lambda r=row: self.open_edit(r)).props(
                    "flat dense"
                ).mark(f"{key}-edit")
                toggle = ui.button(
                    messages.DEACTIVATE if active else messages.REACTIVATE,
                    on_click=lambda: guard.run(self.set_active, row, not active),
                ).props("flat dense").mark(f"{key}-toggle")
                guard = InFlightGuard(toggle)


def go_to_catalogs_url() -> str:
    """**Ir a Catálogos** on `/` (D31): the tab of the missing item, read on the loop.

    No active printer opens `Variables e impresoras`; else `Filamentos`.
    """
    with db_session() as db:
        has_printer = bool(printer_service.list_printers(db, active_only=True))
    return f"{CATALOGS_PATH}?tab={'filaments' if has_printer else 'variables'}"


def _current_user_id() -> int | None:
    session = parse_session(dict(nicegui_app.storage.user))
    return None if session is None else session.user_id


def catalogs_page(tab: str | None = None) -> None:
    """`/catalogs[?tab=<key>]`: the tab from the URL, else the stored one, else the first."""
    user_id = _current_user_id()
    url_tab = catalogs_prefs.clean_tab(tab)
    stored_tab = None if user_id is None else catalogs_prefs.load_tab(user_id)
    current = url_tab or stored_tab or next(iter(TABS))
    if url_tab is not None and user_id is not None:
        catalogs_prefs.save_tab(user_id, url_tab)
    if tab is not None:  # a reload opens the stored (last used) tab, not the link's
        ui.navigate.history.replace(CATALOGS_PATH)

    def on_tab_change(event: Any) -> None:
        if user_id is not None and isinstance(event.value, str):
            catalogs_prefs.save_tab(user_id, event.value)

    layout.header()
    with ui.column().classes("w-full max-w-screen-xl mx-auto q-pa-md gap-4"):
        ui.label(messages.CATALOGS_AND_VARIABLES).classes("text-h5")
        ui.label(messages.CATALOGS_HINT).classes("text-grey-8")
        with ui.tabs(value=current, on_change=on_tab_change).classes("w-full").props(
            "align=left"
        ).mark("catalogs-tabs") as tabs:
            for key, label in TABS.items():
                ui.tab(key, label).mark(f"catalogs-tab-{key}")
        with ui.tab_panels(tabs, value=current).classes("w-full").mark("catalogs-panels"):
            with ui.tab_panel("variables").classes("column gap-4").mark("catalogs-panel-variables"):
                VariablesSection()
                CatalogSection(PRINTERS, user_id)
            with ui.tab_panel("filaments").classes("column gap-4").mark("catalogs-panel-filaments"):
                CatalogSection(FILAMENTS, user_id)
            with ui.tab_panel("supplies").classes("column gap-4").mark("catalogs-panel-supplies"):
                CatalogSection(SUPPLIES, user_id)
