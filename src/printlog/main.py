"""The module-level FastAPI `app` (spec §1.1 *App lifecycle*).

Built once per process. Importing this module opens no database connection
and runs no migration; `ui.run_with` reads `storage_secret` from the settings,
so `printlog.entry.run()` validates them before importing it. Order matters:
the image route first, then `register_ui()`, then `ui.run_with` last
(NiceGUI mounts at `/` and would shadow routes registered after it).
"""

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from nicegui import ui

from printlog.config import get_settings
from printlog.ui.pages import register_ui

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/api/v1/jobs/{job_id}/image", include_in_schema=False)
def job_image(job_id: str) -> JSONResponse:
    """Placeholder for the signed image route (§6); the real one is M3.3b."""
    return JSONResponse({"detail": "Not found"}, status_code=404)


register_ui()

ui.run_with(app, storage_secret=get_settings().storage_secret)
