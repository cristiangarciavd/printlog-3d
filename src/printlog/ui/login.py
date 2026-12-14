"""The `/login` page (spec §5 `/login`, §1.1 *Authentication & Session Model*)."""

import logging

from nicegui import app as nicegui_app
from nicegui import run, ui
from starlette.responses import RedirectResponse

from printlog.config import get_settings
from printlog.database import db_session
from printlog.services import auth as auth_service
from printlog.ui import messages
from printlog.ui.auth_guard import check_current_session

logger = logging.getLogger(__name__)

HOME_PATH = "/"
SIGNUP_PATH = "/signup"


def login_session_values(username: str, password: str) -> dict[str, object] | None:
    """Session values for matching credentials, else `None` (blocking: argon2 is slow).

    The password is passed through untrimmed. Logs carry `user_id` only.
    """
    with db_session() as db:
        user = auth_service.authenticate(db, username, password)
        if user is None:
            logger.info("Login failed")
            return None
        logger.info("Login succeeded: user_id=%s", user.id)
        return auth_service.session_values(user)


async def login_page() -> RedirectResponse | None:
    if await check_current_session() is not None:
        return RedirectResponse(HOME_PATH, status_code=303)

    async def submit() -> None:
        values = await run.io_bound(login_session_values, username.value or "", password.value or "")
        if values is None:
            ui.notify(messages.LOGIN_FAILED, type="negative")
            return
        storage = nicegui_app.storage.user
        storage.clear()
        storage.update(values)
        ui.navigate.to(HOME_PATH)

    with ui.card().classes("absolute-center w-80"):
        ui.label(messages.LOGIN_TITLE).classes("text-h5")
        username = ui.input(messages.LOGIN_USERNAME).classes("w-full")
        password = ui.input(messages.LOGIN_PASSWORD, password=True).classes("w-full")
        username.on("keydown.enter", submit)
        password.on("keydown.enter", submit)
        ui.button(messages.LOGIN_BUTTON, on_click=submit).classes("w-full")
        if get_settings().allow_signup:  # D25
            ui.link(messages.SIGNUP_LINK, SIGNUP_PATH).mark("login-signup-link")
    return None
