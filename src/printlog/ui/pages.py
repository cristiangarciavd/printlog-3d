"""Pages and NiceGUI-side middleware, registered by one idempotent `register_ui()`.

M1.1c walking skeleton: the page at `/` lists printers (UI -> service -> DB)
and holds one upload and one download for the NiceGUI 3 smoke check. M3.4
replaces it with the job list. The stub middleware stands in for the auth
middleware of M1.2b: it proves a middleware on NiceGUI's own app runs, inside
NiceGUI's session middleware, both under the parent app and under the `User`
fixture.
"""

import logging

from nicegui import app as nicegui_app
from nicegui import events, ui
from nicegui.client import Client
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import Request
from starlette.responses import Response

from printlog.database import db_session
from printlog.services import printer as printer_service

logger = logging.getLogger(__name__)

STUB_COUNTER_KEY = "stub_middleware_counter"
DOWNLOAD_FILENAME = "printlog-prueba.txt"
DOWNLOAD_BYTES = "Archivo de prueba de PrintLog 3D.\n".encode("utf-8")

NO_PRINTERS_TEXT = "Todavía no hay impresoras cargadas."


class StubMiddleware(BaseHTTPMiddleware):
    """Pass-through: counts the non-internal HTTP requests of each session."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not request.url.path.startswith("/_nicegui"):
            storage = nicegui_app.storage.user
            storage[STUB_COUNTER_KEY] = storage.get(STUB_COUNTER_KEY, 0) + 1
        return await call_next(request)


async def _handle_upload(event: events.UploadEventArguments) -> None:
    data = await event.file.read()
    logger.info("Smoke upload received: %d bytes", len(data))
    ui.notify(f"Archivo recibido: {len(data)} bytes")


def _download_sample() -> None:
    ui.download.content(DOWNLOAD_BYTES, DOWNLOAD_FILENAME)


def index_page() -> None:
    ui.label("PrintLog 3D").classes("text-h5")
    ui.label(f"Contador de la sesión: {nicegui_app.storage.user.get(STUB_COUNTER_KEY, 0)}")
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


PAGES = {"/": index_page}


def _register_middleware() -> None:
    if any(m.cls is StubMiddleware for m in nicegui_app.user_middleware):
        return
    if nicegui_app.middleware_stack is not None:
        # Starlette refuses `add_middleware` once the stack is built.
        nicegui_app.middleware_stack = None
    nicegui_app.add_middleware(StubMiddleware)
    # `add_middleware` inserts at index 0 (outermost). In `main.py` the list is
    # still empty, so `ui.run_with` later puts NiceGUI's own middleware in front
    # of it and it ends innermost. Once NiceGUI's session middleware is present
    # (after a `User` plugin reset), move it to that same innermost place.
    if any(m.cls is SessionMiddleware for m in nicegui_app.user_middleware):
        nicegui_app.user_middleware.append(nicegui_app.user_middleware.pop(0))


def register_ui() -> None:
    """Register the pages and the stub middleware on NiceGUI's app; idempotent.

    `main.py` calls it before `ui.run_with`; `tests/ui/conftest.py` calls it
    after every `User` plugin reset, which clears NiceGUI's routes and middleware.
    """
    _register_middleware()
    registered = set(Client.page_routes.values())
    for path, page_function in PAGES.items():
        if path not in registered:
            ui.page(path)(page_function)
