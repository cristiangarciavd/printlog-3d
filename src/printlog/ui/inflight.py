"""In-flight guard for mutating handlers (spec §5 *No double submit*).

Disabling a button on the server does not stop clicks the browser already
sent, so each modal or row action owns one `InFlightGuard`: a second call
while the first is running returns at once without doing anything.
"""

from collections.abc import Awaitable, Callable
from typing import ParamSpec, Protocol, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


class Disableable(Protocol):
    """Anything with `disable()` / `enable()` (e.g. a NiceGUI button)."""

    def disable(self) -> None: ...

    def enable(self) -> None: ...


class InFlightGuard:
    """One flag for one modal or row action; separate instances never block each other.

    `run()` checks and sets the flag and disables the button synchronously,
    before the first `await`, so two queued clicks cannot both pass. The flag
    is cleared and the button re-enabled in a `finally` (success, exception,
    cancellation); an exception still propagates to the caller.

    Usage rules for callers:

    1. A save closes its modal **inside** the guarded action, so the flag is
       still set when the modal closes and a queued second click finds no
       modal to act on.
    2. Order: the guard is the outer layer, then `@require_user`, then
       `run.io_bound` for the blocking service call. The flag is set before
       the session check awaits, so a queued click returns at once::

           @require_user
           async def save() -> None:
               await run.io_bound(service.save, payload)
               dialog.close()  # inside the guarded action (rule 1)
               ui.notify(messages.SAVED, type="positive")

           save_button = ui.button(..., on_click=lambda: guard.run(save))
           guard = InFlightGuard(save_button)  # one per modal or row action
    """

    def __init__(self, button: Disableable | None = None) -> None:
        self.button = button
        self._in_flight = False

    @property
    def in_flight(self) -> bool:
        """`True` while a guarded action is running."""
        return self._in_flight

    async def run(
        self,
        action: Callable[P, Awaitable[R]],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> R | None:
        """Run `action(*args, **kwargs)` unless one is in flight; `None` when skipped."""
        if self._in_flight:
            return None
        self._in_flight = True
        button = self.button
        if button is not None:
            button.disable()
        try:
            return await action(*args, **kwargs)
        finally:
            self._in_flight = False
            if button is not None:
                button.enable()
