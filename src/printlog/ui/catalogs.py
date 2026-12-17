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
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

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
from printlog.services import filament as filament_service
from printlog.services import printer as printer_service
from printlog.services import supply as supply_service
from printlog.services.errors import NotFoundError
from printlog.services.pricing import wear_per_hour_display
from printlog.ui import layout, messages
from printlog.ui.auth_guard import require_user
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
)

CATALOGS = (PRINTERS, FILAMENTS, SUPPLIES)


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


def _save_item(catalog: Catalog, item_id: int | None, payload: BaseModel) -> None:
    with db_session() as db:
        if item_id is None:
            catalog.create(db, payload)
        else:
            catalog.update(db, item_id, payload)


def _set_active(catalog: Catalog, item_id: int, active: bool) -> None:
    with db_session() as db:
        (catalog.reactivate if active else catalog.deactivate)(db, item_id)


# --- Page ---


class CatalogSection:
    """One catalog's title, **Nuevo** button, table and modal."""

    def __init__(self, catalog: Catalog) -> None:
        self.catalog = catalog
        self.editing: dict[str, Any] | None = None
        self.opened_texts: dict[str, str] = {}
        self.inputs: dict[str, ui.input] = {}
        self.helpers: dict[str, ui.label] = {}
        self._build()

    def _build(self) -> None:
        catalog = self.catalog
        ui.label(catalog.title).classes("text-h6")
        ui.button(catalog.new_button, on_click=self.open_create).mark(f"{catalog.key}-new")
        self.table = ui.element("div").classes("w-full overflow-x-auto").mark(f"{catalog.key}-table")
        self._build_dialog()
        self.render_rows(catalog.load_rows())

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

    def reload(self) -> bool:
        """Rebuild the table from the database; `False` (logged) if the read fails."""
        try:
            rows = self.catalog.load_rows()
        except Exception:
            logger.exception("Reloading the %s catalog failed", self.catalog.key)
            return False
        self.render_rows(rows)
        return True

    def _reload_and_notify(self, text: str) -> None:
        if self.reload():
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
            await run.io_bound(_save_item, self.catalog, item_id, result.payload)
        except NotFoundError:
            self._not_found()
            return
        except Exception:
            logger.exception("Saving a %s failed", self.catalog.key)
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        self.dialog.close()  # inside the guarded action (§5 *No double submit*)
        self._reload_and_notify(self.catalog.saved)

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

    def render_rows(self, rows: Sequence[dict[str, Any]]) -> None:
        catalog = self.catalog
        self.table.clear()
        with self.table:
            if not rows:
                ui.label(catalog.empty_text).classes("text-grey-7 q-pa-sm")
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


def catalogs_page() -> None:
    layout.header()
    with ui.column().classes("w-full max-w-screen-xl mx-auto q-pa-md gap-4"):
        ui.label(messages.CATALOGS_AND_VARIABLES).classes("text-h5")
        VariablesSection()
        ui.label(messages.CATALOGS_HINT).classes("text-grey-8")
        for catalog in CATALOGS:
            CatalogSection(catalog)
