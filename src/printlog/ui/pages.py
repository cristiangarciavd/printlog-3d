"""Pages and NiceGUI-side middleware, registered by one idempotent `register_ui()`.

`/` is the print jobs dashboard (`ui/dashboard.py`), `/catalogs` the catalogs
page, `/account` the user's own account (`ui/account.py`), `/calculator` the
calculator (`ui/calculator.py`, D32), `/login` the login form, `/signup` the public sign-up form (`ui/signup.py`, D25). The auth middleware (`ui/auth_guard.py`) runs
on NiceGUI's own app, inside NiceGUI's session middleware, both under the
parent app and under the `User` fixture.
"""

from nicegui import app as nicegui_app
from nicegui import ui
from nicegui.client import Client
from starlette.middleware.sessions import SessionMiddleware

from printlog.ui.account import ACCOUNT_PATH, account_page
from printlog.ui.auth_guard import LOGIN_PATH, AuthMiddleware
from printlog.ui.calculator import CALCULATOR_PATH, calculator_page
from printlog.ui.catalogs import CATALOGS_PATH, catalogs_page
from printlog.ui.dashboard import DASHBOARD_PATH, dashboard_page
from printlog.ui.login import SIGNUP_PATH, login_page
from printlog.ui.signup import signup_page

PAGES = {
    LOGIN_PATH: login_page,
    DASHBOARD_PATH: dashboard_page,
    CATALOGS_PATH: catalogs_page,
    ACCOUNT_PATH: account_page,
    CALCULATOR_PATH: calculator_page,
    SIGNUP_PATH: signup_page,
}


def _register_middleware() -> None:
    if nicegui_app.middleware_stack is not None:
        # Starlette refuses `add_middleware` once the stack is built and rebuilds
        # a dropped one on the next request. Dropping it here also lets a later
        # `ui.run_with` (`main.py` imported after `User` tests) add NiceGUI's own.
        nicegui_app.middleware_stack = None
    if any(m.cls is AuthMiddleware for m in nicegui_app.user_middleware):
        return
    nicegui_app.add_middleware(AuthMiddleware)
    # `add_middleware` inserts at index 0 (outermost). In `main.py` the list is
    # still empty, so `ui.run_with` later puts NiceGUI's own middleware in front
    # of it and it ends innermost. Once NiceGUI's session middleware is present
    # (after a `User` plugin reset), move it to that same innermost place.
    if any(m.cls is SessionMiddleware for m in nicegui_app.user_middleware):
        nicegui_app.user_middleware.append(nicegui_app.user_middleware.pop(0))


def register_ui() -> None:
    """Register the pages and the auth middleware on NiceGUI's app; idempotent.

    `main.py` calls it before `ui.run_with`; `tests/ui/conftest.py` calls it
    after every `User` plugin reset, which clears NiceGUI's routes and middleware.
    """
    _register_middleware()
    registered = set(Client.page_routes.values())
    for path, page_function in PAGES.items():
        if path not in registered:
            ui.page(path)(page_function)
