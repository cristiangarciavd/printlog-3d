"""The **Variables** section of `/catalogs` (spec §5 `/catalogs` *Variables*, decision D30).

A form, not a table: `Precio del kWh ($)` (`parse_decimal`), `Margen de error
(%)` (`parse_int`) and `Tarifa de mano de obra ($/h)` (`parse_decimal`),
pre-filled with the stored values, and **Guardar variables**. Like an edit
modal (D20) the button stays disabled until an input text differs from its
loaded text, and while a save is in flight. A save sends only the changed
fields (`CostVariablesUpdate`) to `update_variables()`; on a write it shows
*"Variables guardadas."* and the saved texts become the loaded texts.

It is a page section, not a modal: the D17 discard guard does not apply.
Saving never changes a job (§4.2). Markers `variables-<field>`,
`variables-<field>-helper`, `variables-save`.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from nicegui import run, ui
from pydantic import ValidationError

from printlog.database import db_session
from printlog.schemas.cost_variables import CostVariablesUpdate
from printlog.services import variables as variables_service
from printlog.services.variables import CostVariables
from printlog.ui import messages
from printlog.ui.auth_guard import require_user
from printlog.ui.dialogs import texts_changed
from printlog.ui.formatting import format_int
from printlog.ui.inflight import InFlightGuard
from printlog.ui.parsing import NumberParseError, money_helper, parse_decimal, parse_int

logger = logging.getLogger(__name__)


def percent_helper(text: str) -> str:
    """`"= 15 %"` for the margin input; `""` for invalid or negative text."""
    try:
        value = parse_int(text)
    except NumberParseError:
        return ""
    return "" if value < 0 else messages.PERCENT_HELPER.format(n=format_int(value))


@dataclass(frozen=True)
class VariableField:
    """One input: `CostVariables` field name, label, parser and helper."""

    name: str
    label: str
    parse: Callable[[str], Any]
    helper: Callable[[str], str]


FIELDS = (
    VariableField("kwh_cost", messages.VARIABLES_KWH, parse_decimal, money_helper),
    VariableField("error_margin_percent", messages.VARIABLES_MARGIN, parse_int, percent_helper),
    VariableField(
        "labour_rate_per_hour", messages.VARIABLES_LABOUR_RATE, parse_decimal, money_helper
    ),
)


def loaded_texts(values: CostVariables) -> dict[str, str]:
    """The input texts of the stored values (`150`, `15`, `5.000`)."""
    return {field.name: format_int(getattr(values, field.name)) for field in FIELDS}


@dataclass
class FormResult:
    """`errors` by field; else `payload`, or `None` when no text changed."""

    errors: dict[str, str]
    payload: CostVariablesUpdate | None = None


def build_payload(texts: dict[str, str], loaded: dict[str, str]) -> FormResult:
    """Parse and validate the changed inputs; every error at once.

    An empty input is *"Completá este campo."*; a parse error comes before
    the schema errors of the other fields.
    """
    errors: dict[str, str] = {}
    data: dict[str, Any] = {}
    for field in FIELDS:
        text = texts.get(field.name) or ""
        if text == loaded[field.name]:
            continue
        if not text.strip():
            errors[field.name] = messages.REQUIRED
            continue
        try:
            data[field.name] = field.parse(text)
        except NumberParseError as exc:
            errors[field.name] = exc.message
    try:
        payload = CostVariablesUpdate.model_validate(data)
    except ValidationError as exc:
        for error in exc.errors():
            name = next((p for p in error["loc"] if isinstance(p, str)), None)
            if name is not None and name not in errors:
                errors[name] = messages.validation_message(error)
        return FormResult(errors)
    if errors:
        return FormResult(errors)
    return FormResult({}, payload if data else None)


def _load() -> CostVariables:
    with db_session() as db:
        return variables_service.get_variables(db)


def _save(payload: CostVariablesUpdate) -> bool:
    with db_session() as db:
        return variables_service.update_variables(db, payload)


class VariablesSection:
    """Title, hint, the three inputs and **Guardar variables**."""

    def __init__(self) -> None:
        self.inputs: dict[str, ui.input] = {}
        self.helpers: dict[str, ui.label] = {}
        self.loaded = loaded_texts(_load())
        self._build()

    def _build(self) -> None:
        ui.label(messages.VARIABLES_TITLE).classes("text-h6")
        ui.label(messages.VARIABLES_HINT).classes("text-grey-8")
        with ui.row().classes("items-start gap-4"):
            for field in FIELDS:
                with ui.column().classes("gap-0"):
                    field_input = ui.input(field.label, value=self.loaded[field.name]).classes(
                        "w-64"
                    ).mark(f"variables-{field.name}")
                    self.inputs[field.name] = field_input
                    self.helpers[field.name] = (
                        ui.label(field.helper(self.loaded[field.name]))
                        .classes("text-caption text-grey-7")
                        .mark(f"variables-{field.name}-helper")
                    )
                field_input.on_value_change(lambda _, f=field: self._on_change(f))
        self.save_button = ui.button(messages.SAVE_VARIABLES, on_click=self._on_save).mark(
            "variables-save"
        )
        self.save_guard = InFlightGuard(self.save_button)
        self._sync_save_button()

    def _texts(self) -> dict[str, str]:
        return {name: field_input.value or "" for name, field_input in self.inputs.items()}

    def is_dirty(self) -> bool:
        """Any input text differs from its loaded text (D20)."""
        return texts_changed(self.loaded, self._texts())

    def _on_change(self, field: VariableField) -> None:
        field_input = self.inputs[field.name]
        field_input.error = None
        self.helpers[field.name].text = field.helper(field_input.value or "")
        self._sync_save_button()

    def _sync_save_button(self) -> None:
        """D20: enabled only while the form is dirty and no save is in flight."""
        self.save_button.set_enabled(self.is_dirty() and not self.save_guard.in_flight)

    async def _on_save(self) -> None:
        await self.save_guard.run(self.save)
        self._sync_save_button()  # the guard's `finally` re-enabled the button

    @require_user
    async def save(self) -> None:
        texts = self._texts()
        result = build_payload(texts, self.loaded)
        for name, field_input in self.inputs.items():
            field_input.error = result.errors.get(name)
        if result.errors:
            return
        if result.payload is None:
            return
        try:
            wrote = await run.io_bound(_save, result.payload)
        except Exception:
            logger.exception("Saving the cost variables failed")
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        self.loaded = texts
        if wrote:
            ui.notify(messages.VARIABLES_SAVED, type="positive")
