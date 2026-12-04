"""NiceGUI 3 smoke check (AC-UIT-01, AC-UIT-10, AC-UIT-11, AC-UIT-13).

Since M1.2b every page but `/login` needs a session, so each test logs in.
"""

import pytest
from nicegui import app as nicegui_app
from nicegui import ui
from nicegui.elements.upload_files import SmallFileUpload
from nicegui.testing import User
from starlette.middleware.sessions import SessionMiddleware

from printlog.models import Printer
from printlog.services import clock
from printlog.ui import auth_guard, messages, pages
from tests.helpers import ANA_PASSWORD, log_in

pytestmark = pytest.mark.asyncio


def _auth_indexes() -> list[int]:
    return [
        i for i, m in enumerate(nicegui_app.user_middleware) if m.cls is auth_guard.AuthMiddleware
    ]


async def test_empty_catalog_and_download(user: User, ana):
    await log_in(user, "ana", ANA_PASSWORD)
    await user.should_see(pages.NO_PRINTERS_TEXT)

    user.find("Descargar archivo de prueba").click()
    response = await user.download.next()
    assert response.content == pages.DOWNLOAD_BYTES


async def test_seeded_printer_is_listed(user: User, db, ana):
    db.add(Printer(name="Prusa MK4", power_watts=150, wear_cost_per_hour=100, created_at=clock.now()))
    db.commit()

    await log_in(user, "ana", ANA_PASSWORD)
    await user.should_see("Prusa MK4")
    await user.should_not_see(pages.NO_PRINTERS_TEXT)


async def test_upload_handler_receives_bytes(user: User, ana):
    await log_in(user, "ana", ANA_PASSWORD)
    upload = next(iter(user.find(ui.upload).elements))
    await upload.handle_uploads([SmallFileUpload("prueba.txt", "text/plain", b"hola")])
    await user.should_see("Archivo recibido: 4 bytes")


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
