"""The print time input of the job modal and `/calculator` (spec §5 *Print time input*, D33).

`Horas` + `Minutos` by default (**split** mode), or the single
`Tiempo de impresión (min)` with the switch `Cargar solo minutos` on
(**minutes** mode). Either way the form value is one minutes text
(`PrintTimeInput.minutes_text()`), parsed and validated as
`print_time_minutes` by the callers exactly as before D33; the split-mode
checks (`split_errors()`) run in the UI before the schema.

`minutes_text()` is canonical, so the dirty check of the job modal compares
by total (D33 spec default 5): the total as plain digits while every field of
the current mode passes its own checks, `""` while empty, and otherwise text
that never equals an opening value (`INVALID`, or the raw minutes-mode text).

The mode is a per-user preference in `app.storage.general` (next to
`ui/column_prefs.py`), shared by both screens:

    general["print_time_prefs"] = {"<user_id>": "split" | "minutes"}

Anything else, or nothing stored, means split. Reading or writing it is not
mutating: no database access.
"""

from collections.abc import Callable, Mapping

from nicegui import app as nicegui_app
from nicegui import ui

from printlog.ui import messages
from printlog.ui.auth_guard import parse_session
from printlog.ui.formatting import format_duration
from printlog.ui.parsing import NumberParseError, minutes_helper, parse_int

SPLIT = "split"
MINUTES = "minutes"
STORAGE_KEY = "print_time_prefs"
HOURS_MAX = 336
MINUTES_MAX = 59
TOTAL_MAX = 20160
INVALID = "?"
"""`minutes_text()` of a split pair that fails a field's own check (`parse_int()` rejects it)."""
HOURS = "hours"
MINS = "minutes"
"""Keys of `split_errors()`: the field an error shows under."""
SPLIT_ERROR_KEYS = {HOURS: "print_time.hours", MINS: "print_time.minutes"}
"""A form's error keys for the split-mode errors (`show_errors()`)."""

_HELPER = "text-caption text-grey-7"


# --- Pure helpers ---


def _whole(text: str) -> int | None:
    """`text` as a whole number `0` or more, else `None` (empty included)."""
    try:
        value = parse_int(text)
    except NumberParseError:
        return None
    return value if value >= 0 else None


def field_error(text: str, maximum: int, max_message: str) -> str | None:
    """A split field's own error: invalid text, negative, over `maximum`; `None` when
    empty or valid."""
    if not text.strip():
        return None
    try:
        value = parse_int(text)
    except NumberParseError as exc:
        return exc.message
    if value < 0:
        return messages.NOT_NEGATIVE
    if value > maximum:
        return max_message
    return None


def split_errors(hours: str, minutes: str, *, require: bool = True) -> dict[str, str]:
    """The split-mode errors by field (`HOURS`, `MINS`).

    Each field's own check first; the pair checks (both empty, total `0`,
    total over `20160`, shown under `Horas`) only when both pass. Both empty
    is an error only with `require`.
    """
    errors: dict[str, str] = {}
    hours_error = field_error(hours, HOURS_MAX, messages.PRINT_TIME_HOURS_MAX)
    minutes_error = field_error(minutes, MINUTES_MAX, messages.PRINT_TIME_MINUTES_MAX)
    if hours_error:
        errors[HOURS] = hours_error
    if minutes_error:
        errors[MINS] = minutes_error
    if errors:
        return errors
    if not hours.strip() and not minutes.strip():
        if require:
            errors[HOURS] = messages.REQUIRED
        return errors
    total = split_total(hours, minutes)
    if total == 0:
        errors[HOURS] = messages.AT_LEAST.format(ge=1)
    elif total is not None and total > TOTAL_MAX:
        errors[HOURS] = messages.PRINT_TIME_HOURS_MAX
    return errors


def split_total(hours: str, minutes: str) -> int | None:
    """`horas × 60 + minutos` (an empty field is `0`) when both fields are empty or whole
    numbers `0` or more and not both empty; else `None`. No range check."""
    if not hours.strip() and not minutes.strip():
        return None
    parts = [0 if not text.strip() else _whole(text) for text in (hours, minutes)]
    if parts[0] is None or parts[1] is None:
        return None
    return parts[0] * 60 + parts[1]


def split_minutes_text(hours: str, minutes: str) -> str:
    """The canonical minutes text of a split pair (see the module docstring)."""
    if not hours.strip() and not minutes.strip():
        return ""
    own = (
        field_error(hours, HOURS_MAX, messages.PRINT_TIME_HOURS_MAX),
        field_error(minutes, MINUTES_MAX, messages.PRINT_TIME_MINUTES_MAX),
    )
    total = split_total(hours, minutes)
    if any(own) or total is None:
        return INVALID
    return str(total)


def minutes_mode_text(text: str) -> str:
    """The canonical minutes text in minutes mode: a whole number `0` or more as plain
    digits (`"1.230"` -> `"1230"`), anything else as typed (so its error stays)."""
    value = _whole(text)
    return text if value is None else str(value)


def split_helper(hours: str, minutes: str) -> str:
    """`= 2 h 15 min`; `""` while a field is invalid, both are empty, or the total is `0`
    or over `20160`."""
    if split_errors(hours, minutes, require=True):
        return ""
    total = split_total(hours, minutes)
    return "" if total is None else "= " + format_duration(total)


def to_split(minutes: str) -> tuple[str, str] | None:
    """Minutes -> split: `"135"` -> `("2", "15")`; empty stays empty; `None` (no
    conversion) for text that is not a whole number `0` or more. Out of range converts."""
    if not minutes.strip():
        return "", ""
    value = _whole(minutes)
    if value is None:
        return None
    return str(value // 60), str(value % 60)


def to_minutes(hours: str, minutes: str) -> str | None:
    """Split -> minutes: `("1", "90")` -> `"150"`, an empty field is `0`; both empty stay
    empty; `None` (no conversion) when a field is not a whole number `0` or more."""
    if not hours.strip() and not minutes.strip():
        return ""
    total = split_total(hours, minutes)
    return None if total is None else str(total)


def stored_mode(value: object) -> str:
    """A stored preference as a mode: `"minutes"` only for exactly that, else split."""
    return MINUTES if value == MINUTES else SPLIT


# --- Preference (app.storage.general) ---


def _all_prefs() -> Mapping[str, object]:
    stored = nicegui_app.storage.general.get(STORAGE_KEY)
    return stored if isinstance(stored, Mapping) else {}


def load_mode(user_id: int | None) -> str:
    """The user's mode (split when absent, broken, or no user)."""
    if user_id is None:
        return SPLIT
    try:
        return stored_mode(_all_prefs().get(str(user_id)))
    except Exception:  # noqa: BLE001 - storage content is untrusted
        return SPLIT


def save_mode(user_id: int | None, mode: str) -> None:
    """Store the user's mode, re-reading the entry and replacing only that user's value."""
    if user_id is None:
        return
    prefs = {k: v for k, v in _all_prefs().items() if isinstance(k, str)}
    prefs[str(user_id)] = stored_mode(mode)
    nicegui_app.storage.general[STORAGE_KEY] = prefs


def current_user_id() -> int | None:
    """The logged-in user's id from `app.storage.user` (`None` when there is none)."""
    session = parse_session(dict(nicegui_app.storage.user))
    return None if session is None else session.user_id


# --- The component ---


class PrintTimeInput:
    """Caption / title and switch, the split pair or the minutes input, and the helper.

    `prefix` is `job` or `calc` (markers per §5). `on_input(element)` runs after a
    typed change of one of the three inputs; `on_convert(old, new)` after an
    accepted toggle, with the old and new mode's inputs (the conversion's own
    value changes do not call `on_input`). Both callers refresh their form.
    """

    def __init__(
        self,
        prefix: str,
        title_classes: str,
        on_input: Callable[[ui.input], None],
        on_convert: Callable[[tuple[ui.input, ...], tuple[ui.input, ...]], None],
    ) -> None:
        self.on_input = on_input
        self.on_convert = on_convert
        self.mode = SPLIT
        self.user_id = current_user_id()  # read while the page is built
        self._busy = False  # our own value changes (conversion, revert, fill)
        with ui.column().classes("w-full gap-0"):
            with ui.row().classes("w-full no-wrap items-center justify-between"):
                ui.label(messages.PRINT_TIME).classes(title_classes)
                self.switch = ui.switch(messages.PRINT_TIME_MINUTES_ONLY).mark(
                    f"{prefix}-time-mode"
                )
            with ui.row().classes("w-full no-wrap gap-4") as self.split_row:
                self.hours = self._input(messages.PRINT_TIME_HOURS, f"{prefix}-time-hours", "col")
                self.mins = self._input(messages.PRINT_TIME_MINUTES, f"{prefix}-time-minutes", "col")
            self.minutes = self._input(messages.JOB_MINUTES, f"{prefix}-minutes", "w-full")
            self.helper = ui.label().classes(_HELPER).mark(f"{prefix}-minutes-helper")
        self.switch.on_value_change(self._on_switch)
        self._show_mode()

    def _input(self, label: str, marker: str, classes: str) -> ui.input:
        # No auto validation: it would clear the error a handler just set.
        element = ui.input(label).classes(classes).without_auto_validation().mark(marker)
        element.on_value_change(lambda: self._on_typed(element))
        return element

    # --- State ---

    def inputs(self, mode: str | None = None) -> tuple[ui.input, ...]:
        """The inputs of `mode` (default: the current one)."""
        return (self.hours, self.mins) if (mode or self.mode) == SPLIT else (self.minutes,)

    def minutes_text(self) -> str:
        """The form value: canonical minutes text (module docstring)."""
        if self.mode == SPLIT:
            return split_minutes_text(self.hours.value or "", self.mins.value or "")
        return minutes_mode_text(self.minutes.value or "")

    def split_errors(self, *, require: bool = True) -> dict[str, str]:
        """The split-mode errors (empty in minutes mode)."""
        if self.mode != SPLIT:
            return {}
        return split_errors(self.hours.value or "", self.mins.value or "", require=require)

    def helper_text(self) -> str:
        if self.mode == SPLIT:
            return split_helper(self.hours.value or "", self.mins.value or "")
        return minutes_helper(self.minutes.value or "")

    def refresh_helper(self) -> None:
        self.helper.text = self.helper_text()

    def load_mode(self) -> None:
        """Take the user's stored mode (when the modal or the page opens)."""
        self.set_mode(load_mode(self.user_id))

    def set_mode(self, mode: str) -> None:
        """Set the mode without converting or storing (the form is about to be filled)."""
        self.mode = stored_mode(mode)
        self._busy = True
        try:
            self.switch.value = self.mode == MINUTES
        finally:
            self._busy = False
        self._show_mode()

    def fill(self, minutes: str) -> None:
        """Show a minutes text (`""` or plain digits) in the current mode; clears errors."""
        self._busy = True
        try:
            split = to_split(minutes) or ("", "")
            self.hours.value, self.mins.value = split
            self.minutes.value = minutes
        finally:
            self._busy = False
        self.clear_errors()
        self.refresh_helper()

    def clear_errors(self) -> None:
        for element in (self.hours, self.mins, self.minutes):
            element.error = None

    def show_errors(self, minutes_error: str | None, split: Mapping[str, str]) -> None:
        """Minutes mode: `minutes_error` under the input. Split mode: each `split` error
        (keyed by `HOURS` / `MINS` or by `SPLIT_ERROR_KEYS`) under its field; with no
        `split` error, a `minutes_error` (e.g. from the service) under `Horas`."""
        split = {
            field: split.get(field) or split.get(key) or ""
            for field, key in SPLIT_ERROR_KEYS.items()
        }
        split = {k: v for k, v in split.items() if v}
        if self.mode == MINUTES:
            self.hours.error = self.mins.error = None
            self.minutes.error = minutes_error
            return
        self.minutes.error = None
        self.hours.error = split.get(HOURS) if split else minutes_error
        self.mins.error = split.get(MINS)

    # --- Handlers (not mutating) ---

    def _show_mode(self) -> None:
        self.split_row.set_visibility(self.mode == SPLIT)
        self.minutes.set_visibility(self.mode == MINUTES)

    def _on_typed(self, element: ui.input) -> None:
        if self._busy:
            return
        if element in (self.hours, self.mins):  # any edit clears the errors of both
            self.hours.error = self.mins.error = None
        self.refresh_helper()
        self.on_input(element)

    def _on_switch(self) -> None:
        if self._busy:
            return
        new = MINUTES if self.switch.value else SPLIT
        if new == self.mode:
            return
        old_inputs = self.inputs()
        if self.mode == SPLIT:
            converted = to_minutes(self.hours.value or "", self.mins.value or "")
            values: tuple[str, ...] | None = None if converted is None else (converted,)
        else:
            values = to_split(self.minutes.value or "")
        if values is None:
            self._reject()
            return
        self._busy = True
        try:
            for element, value in zip(self.inputs(new), values, strict=True):
                element.value = value
        finally:
            self._busy = False
        self.mode = new
        self._show_mode()
        self.clear_errors()
        self.refresh_helper()
        save_mode(self.user_id, new)
        self.on_convert(old_inputs, self.inputs())

    def _reject(self) -> None:
        """A field holds text that is not a whole number `0` or more: the switch goes back,
        nothing converts or is stored, and the field shows its own error."""
        self._busy = True
        try:
            self.switch.value = self.mode == MINUTES
        finally:
            self._busy = False
        for element in self.inputs():
            text = element.value or ""
            if text.strip() and _whole(text) is None:
                try:
                    parse_int(text)
                    element.error = messages.NOT_NEGATIVE
                except NumberParseError as exc:
                    element.error = exc.message
