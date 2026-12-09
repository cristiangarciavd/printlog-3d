"""NiceGUI 3 smoke check (AC-UIT-10, AC-UIT-11, AC-UIT-13).

Since M1.2b every page but `/login` needs a session, so each test logs in.
The M1.1c skeleton page tests left with that page in M3.4.
"""

import pytest
from nicegui import app as nicegui_app
from nicegui.testing import User
from starlette.middleware.sessions import SessionMiddleware

from printlog.ui import auth_guard, messages, pages
from tests.helpers import ANA_PASSWORD, log_in

pytestmark = pytest.mark.asyncio


def _auth_indexes() -> list[int]:
    return [
        i for i, m in enumerate(nicegui_app.user_middleware) if m.cls is auth_guard.AuthMiddleware
    ]


async def test_register_ui_rebuilds_middleware_inside_session(user: User, ana):
    await log_in(user, "ana", ANA_PASSWORD)
    assert nicegui_app.middleware_stack is not None  # a request was served

    # What a plugin reset does to the middleware list, with the stack built.
    nicegui_app.user_middleware.pop(_auth_indexes()[0])
    pages.register_ui()
    assert nicegui_app.middleware_stack is None
    pages.register_ui()  # second call: nothing added, the page is not re-registered

    (auth_index,) = _auth_indexes()
    session_index = next(
        i for i, m in enumerate(nicegui_app.user_middleware) if m.cls is SessionMiddleware
    )
    assert auth_index == len(nicegui_app.user_middleware) - 1 > session_index

    # The rebuilt middleware reads the same session storage.
    await user.open("/")
    await user.should_see(messages.NAV_LOGOUT)
