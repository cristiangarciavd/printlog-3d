"""The module-level FastAPI `app` (spec §1.1 *App lifecycle*).

Built once per process. Importing this module opens no database connection
and runs no migration; `ui.run_with` reads `storage_secret` from the settings,
so `printlog.entry.run()` validates them before importing it. Order matters:
the image route first, then `register_ui()`, then `ui.run_with` last
(NiceGUI mounts at `/` and would shadow routes registered after it).
"""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from nicegui import ui

from printlog.api import images
from printlog.config import get_settings
from printlog.ui.pages import register_ui

logger = logging.getLogger(__name__)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(Exception)
async def internal_error(request: Request, exc: Exception) -> JSONResponse:
    """Any unexpected error -> `500` with the fixed §6 body.

    Logs the exception type and the path only: no query string (it may hold a
    signed URL's `sig`), no message, no traceback (they may name paths or data).
    """
    logger.error("Unhandled %s on %s", type(exc).__name__, request.url.path)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


app.include_router(images.router)

register_ui()

ui.run_with(app, storage_secret=get_settings().storage_secret)
