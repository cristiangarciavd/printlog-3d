"""Pages and NiceGUI-side middleware, registered by one idempotent `register_ui()`.

M1.1c walking skeleton: the page at `/` lists printers (UI -> service -> DB)
and holds one upload and one download for the NiceGUI 3 smoke check. M3.4
replaces it with the job list. The auth middleware (`ui/auth_guard.py`) runs
on NiceGUI's own app, inside NiceGUI's session middleware, both under the
parent app and under the `User` fixture.
"""

import logging

from nicegui import app as nicegui_app
from nicegui import events, ui
from nicegui.client import Client
from starlette.middleware.sessions import SessionMiddleware

from printlog.database import db_session
from printlog.services import printer as printer_service
from printlog.ui import layout
from printlog.ui.auth_guard import LOGIN_PATH, AuthMiddleware
from printlog.ui.catalogs import CATALOGS_PATH, catalogs_page
from printlog.ui.login import login_page

logger = logging.getLogger(__name__)

DOWNLOAD_FILENAME = "printlog-prueba.txt"
DOWNLOAD_BYTES = "Archivo de prueba de PrintLog 3D.\n".encode("utf-8")

NO_PRINTERS_TEXT = "Todavía no hay impresoras cargadas."


async def _handle_upload(event: events.UploadEventArguments) -> None:
    data = await event.file.read()
    logger.info("Smoke upload received: %d bytes", len(data))
    ui.notify(f"Archivo recibido: {len(data)} bytes")


def _download_sample() -> None:
    ui.download.content(DOWNLOAD_BYTES, DOWNLOAD_FILENAME)


def index_page() -> None:
    layout.header()
    ui.label("PrintLog 3D").classes("text-h5")
    ui.label("Impresoras").classes("text-h6")
    with db_session() as db:
        names = [printer.name for printer in printer_service.list_printers(db)]
    if names:
        for name in names:
            ui.label(name)
    else:
        ui.label(NO_PRINTERS_TEXT)
    ui.upload(label="Subir archivo de prueba", auto_upload=True, on_upload=_handle_upload)
    ui.button("Descargar archivo de prueba", on_click=_download_sample)


PAGES = {LOGIN_PATH: login_page, "/": index_page, CATALOGS_PATH: catalogs_page}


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
