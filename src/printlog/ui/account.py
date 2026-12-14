"""The `/account` page: the logged-in user's own username and password (D25).

A page, not a modal, so the D17 discard guard does not apply. Two forms,
each a mutating handler guarded by its own `InFlightGuard` (outer) and
`@require_user`; the service call (argon2 hash / verify for the password)
runs in `run.io_bound` with a `db_session()` opened inside the worker.

Logs carry the user id only (the service logs the change); usernames and
passwords never reach a log record.
"""

import logging

from nicegui import app as nicegui_app
from nicegui import run, ui
from starlette.responses import RedirectResponse

from printlog.database import db_session
from printlog.services import user as user_service
from printlog.ui import layout, messages
from printlog.ui.auth_guard import LOGIN_PATH, check_current_session, require_user
from printlog.ui.inflight import InFlightGuard

logger = logging.getLogger(__name__)

ACCOUNT_PATH = "/account"


def _rename(user_id: int, new_username: str) -> bool:
    with db_session() as db:
        return user_service.rename_user(db, user_id, new_username)


def _change_password(user_id: int, current: str, new: str) -> int:
    with db_session() as db:
        return user_service.change_password(db, user_id, current, new)


def password_form_errors(current: str, new: str, repeat: str) -> dict[str, str]:
    """Checks that need no hashing, by field (`current`, `new`, `repeat`); never trims."""
    errors: dict[str, str] = {}
    if not current:
        errors["current"] = messages.REQUIRED
    if len(new) < user_service.MIN_PASSWORD_LENGTH:
        errors["new"] = messages.PASSWORD_TOO_SHORT
    elif new != repeat:
        errors["repeat"] = messages.PASSWORDS_DIFFER
    return errors


class AccountPage:
    """The two forms of `/account` for one user id."""

    def __init__(self, user_id: int, username: str) -> None:
        self.user_id = user_id
        self.username = username
        with ui.column().classes("w-full max-w-screen-sm mx-auto q-pa-md gap-4"):
            ui.label(messages.NAV_ACCOUNT).classes("text-h5")
            self.current_label = ui.label().mark("account-current")
            self._show_username()
            with ui.card().classes("w-full"):
                ui.label(messages.ACCOUNT_USERNAME_SECTION).classes("text-h6")
                self.username_input = (
                    ui.input(messages.ACCOUNT_USERNAME, value=username)
                    .classes("w-full")
                    .mark("account-username")
                )
                self.username_input.on_value_change(lambda: self._clear(self.username_input))
                with ui.row().classes("w-full justify-end"):
                    button = ui.button(
                        messages.SAVE_USERNAME, on_click=lambda: self.username_guard.run(self.save_username)
                    ).mark("account-save-username")
                self.username_guard = InFlightGuard(button)
            with ui.card().classes("w-full"):
                ui.label(messages.ACCOUNT_PASSWORD_SECTION).classes("text-h6")
                self.password_inputs = {
                    key: ui.input(label, password=True).classes("w-full").mark(f"account-{key}-password")
                    for key, label in (
                        ("current", messages.CURRENT_PASSWORD),
                        ("new", messages.NEW_PASSWORD),
                        ("repeat", messages.REPEAT_PASSWORD),
                    )
                }
                for field_input in self.password_inputs.values():
                    field_input.on_value_change(lambda _, f=field_input: self._clear(f))
                with ui.row().classes("w-full justify-end"):
                    button = ui.button(
                        messages.CHANGE_PASSWORD, on_click=lambda: self.password_guard.run(self.change_password)
                    ).mark("account-change-password")
                self.password_guard = InFlightGuard(button)

    @staticmethod
    def _clear(field_input: ui.input) -> None:
        field_input.error = None

    def _show_username(self) -> None:
        self.current_label.text = messages.ACCOUNT_CURRENT_USER.format(username=self.username)

    @require_user
    async def save_username(self) -> None:
        text = self.username_input.value or ""
        try:
            normalized = user_service.normalize_username(text)
        except user_service.InvalidUsernameError:
            self.username_input.error = messages.INVALID_USERNAME
            return
        if normalized == self.username:  # nothing changed: no write, no notify (D20)
            return
        try:
            changed = await run.io_bound(_rename, self.user_id, text)
        except user_service.UserExistsError:
            self.username_input.error = messages.USERNAME_TAKEN
            return
        except Exception:
            logger.exception("Renaming user %s failed", self.user_id)
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        self.username = normalized
        self.username_input.value = normalized
        self._show_username()
        if changed:
            ui.notify(messages.USERNAME_SAVED, type="positive")

    @require_user
    async def change_password(self) -> None:
        values = {key: field_input.value or "" for key, field_input in self.password_inputs.items()}
        errors = password_form_errors(values["current"], values["new"], values["repeat"])
        for key, field_input in self.password_inputs.items():
            field_input.error = errors.get(key)
        if errors:
            return
        try:
            token_version = await run.io_bound(
                _change_password, self.user_id, values["current"], values["new"]
            )
        except user_service.WrongPasswordError:
            self.password_inputs["current"].error = messages.WRONG_CURRENT_PASSWORD
            return
        except Exception:
            logger.exception("Changing the password of user %s failed", self.user_id)
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        # Keep this session: every other session of the user is now revoked.
        nicegui_app.storage.user["token_version"] = token_version
        for field_input in self.password_inputs.values():
            field_input.value = ""
            field_input.error = None
        ui.notify(messages.PASSWORD_CHANGED, type="positive")


async def account_page() -> RedirectResponse | None:
    user = await check_current_session()
    if user is None:  # the middleware already checked; a race with a revoke lands here
        return RedirectResponse(LOGIN_PATH, status_code=303)
    layout.header()
    AccountPage(user.id, user.username)
    return None
