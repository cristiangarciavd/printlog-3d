"""The public `/signup` page: create a user from the browser (D25, behind `ALLOW_SIGNUP`).

Same rules and hashing as the CLI: the user is created by
`services/user.create_user()` (argon2, in `run.io_bound` with a
`db_session()` opened inside the worker). Public, so no `@require_user`; the
handler has an `InFlightGuard` and re-reads `ALLOW_SIGNUP` before creating
anything, so a stale page cannot create a user once sign-up is turned off.

Logs carry the user id only; usernames and passwords never reach a log record.
"""

import logging

from nicegui import app as nicegui_app
from nicegui import run, ui
from starlette.responses import RedirectResponse

from printlog.config import get_settings
from printlog.database import db_session
from printlog.services import auth as auth_service
from printlog.services import user as user_service
from printlog.ui import messages
from printlog.ui.auth_guard import LOGIN_PATH, check_current_session
from printlog.ui.inflight import InFlightGuard
from printlog.ui.login import HOME_PATH, SIGNUP_PATH

logger = logging.getLogger(__name__)


def signup_form_errors(username: str, password: str, repeat: str) -> dict[str, str]:
    """Checks that need no database, by field (`username`, `password`, `repeat`); never trims passwords."""
    errors: dict[str, str] = {}
    try:
        user_service.normalize_username(username)
    except user_service.InvalidUsernameError:
        errors["username"] = messages.INVALID_USERNAME
    if len(password) < user_service.MIN_PASSWORD_LENGTH:
        errors["password"] = messages.PASSWORD_TOO_SHORT
    elif password != repeat:
        errors["repeat"] = messages.PASSWORDS_DIFFER
    return errors


def create_user_session(username: str, password: str) -> dict[str, object]:
    """Create the user and return its session values (blocking: argon2 is slow)."""
    with db_session() as db:
        user = user_service.create_user(db, username, password)
        logger.info("Created user %s via sign-up", user.id)
        return auth_service.session_values(user)


class SignupForm:
    """The **Crear usuario** card."""

    def __init__(self) -> None:
        with ui.card().classes("absolute-center w-80"):
            ui.label(messages.SIGNUP_TITLE).classes("text-h5")
            self.inputs = {
                "username": ui.input(messages.LOGIN_USERNAME).classes("w-full").mark("signup-username"),
                "password": ui.input(messages.LOGIN_PASSWORD, password=True)
                .classes("w-full")
                .mark("signup-password"),
                "repeat": ui.input(messages.SIGNUP_REPEAT_PASSWORD, password=True)
                .classes("w-full")
                .mark("signup-repeat"),
            }
            for field_input in self.inputs.values():
                field_input.on_value_change(lambda _, f=field_input: setattr(f, "error", None))
                field_input.on("keydown.enter", lambda: self.guard.run(self.create))
            button = (
                ui.button(messages.SIGNUP_BUTTON, on_click=lambda: self.guard.run(self.create))
                .classes("w-full")
                .mark("signup-button")
            )
            self.guard = InFlightGuard(button)
            ui.link(messages.SIGNUP_LOGIN_LINK, LOGIN_PATH).mark("signup-login-link")

    async def create(self) -> None:
        if not get_settings().allow_signup:  # a stale page after ALLOW_SIGNUP=false
            ui.navigate.to(LOGIN_PATH)
            return
        values = {key: field_input.value or "" for key, field_input in self.inputs.items()}
        errors = signup_form_errors(values["username"], values["password"], values["repeat"])
        for key, field_input in self.inputs.items():
            field_input.error = errors.get(key)
        if errors:
            return
        try:
            session = await run.io_bound(create_user_session, values["username"], values["password"])
        except user_service.UserExistsError:
            self.inputs["username"].error = messages.USERNAME_TAKEN
            return
        except Exception as exc:  # no traceback: SQL errors can carry the parameters
            logger.error("Sign-up failed: %s", type(exc).__name__)
            ui.notify(messages.UNEXPECTED_ERROR, type="negative")
            return
        storage = nicegui_app.storage.user
        storage.clear()
        storage.update(session)
        ui.notify(messages.USER_CREATED, type="positive")
        ui.navigate.to(HOME_PATH)


async def signup_page() -> RedirectResponse | None:
    if not get_settings().allow_signup:
        return RedirectResponse(LOGIN_PATH, status_code=303)
    if await check_current_session() is not None:
        return RedirectResponse(HOME_PATH, status_code=303)
    SignupForm()
    return None
