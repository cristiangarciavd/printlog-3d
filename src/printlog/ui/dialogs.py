"""Modal helpers: confirm before discarding unsaved changes (spec §5 *Unsaved changes*, D17).

`guard_unsaved_changes()` makes a create/edit dialog `persistent`, so an
outside click or Esc no longer closes it: Quasar's `QDialog` emits `shake`
instead, and the helper handles it like **Cancelar**. With no changes the
dialog closes at once; with changes a confirmation asks before discarding.
Saving closes the dialog with `dialog.close()`, which never asks.

Nothing here is mutating (no `@require_user`, no in-flight guard): an
expired session never blocks discarding.
"""

from collections.abc import Callable, Mapping

from nicegui import ui

from printlog.ui import messages


def texts_changed(initial: Mapping[str, str], current: Mapping[str, str]) -> bool:
    """Whether any current text differs from its opening text (exact comparison).

    A key missing from `initial` counts as an empty opening text.
    """
    return any(text != initial.get(name, "") for name, text in current.items())


def guard_unsaved_changes(
    dialog: ui.dialog, is_dirty: Callable[[], bool], marker: str | None = None
) -> Callable[[], None]:
    """Guard `dialog` against losing changes; return its `request_close()`.

    **Cancelar** and any close button call `request_close()`; an outside
    click or Esc (the `shake` event) calls it too. `marker` (optional) marks
    the confirmation `{marker}` and its buttons `{marker}-keep` /
    `{marker}-discard`. The confirmation itself is not persistent: Esc or an
    outside click on it means **Seguir editando**.
    """
    dialog.props("persistent")
    confirm = ui.dialog()

    def discard() -> None:
        confirm.close()
        dialog.close()

    with confirm, ui.card():
        ui.label(messages.DISCARD_TITLE).classes("text-h6")
        ui.label(messages.DISCARD_TEXT)
        with ui.row().classes("w-full justify-end"):
            keep = ui.button(messages.KEEP_EDITING, on_click=confirm.close).props("flat")
            drop = ui.button(messages.DISCARD, on_click=discard)
    if marker is not None:
        confirm.mark(marker)
        keep.mark(f"{marker}-keep")
        drop.mark(f"{marker}-discard")

    def request_close() -> None:
        if confirm.value:  # already asking: never a second confirmation
            return
        if is_dirty():
            confirm.open()
        else:
            dialog.close()

    dialog.on("shake", request_close)
    return request_close
