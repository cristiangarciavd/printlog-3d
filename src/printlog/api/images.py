"""The signed image route (spec §6, §1.1 *Serving*).

`GET /api/v1/jobs/{id}/image?v=&exp=&sig=` is authenticated only by its
signed URL. Checks run in the §6 order: (1) a non-numeric `id` -> `404`;
(2) missing or malformed `v` / `exp` / `sig`, or a bad or expired signature
-> `401`; (3) no job, no image, a non-current `v`, or a missing file -> `404`.
No input produces FastAPI's `422`. Logs never carry `sig`, `exp` or the URL.
"""

import logging
import re

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy.orm import Session

from printlog.database import get_db
from printlog.services import clock, storage
from printlog.services import print_job as job_service
from printlog.services.errors import NotFoundError

logger = logging.getLogger(__name__)

router = APIRouter()

CACHE_CONTROL = "private, max-age=86400"

_DIGITS_RE = re.compile(r"[0-9]+")


def _not_found() -> JSONResponse:
    return JSONResponse({"detail": "Not found"}, status_code=404)


def _not_authenticated() -> JSONResponse:
    return JSONResponse({"detail": "Not authenticated"}, status_code=401)


@router.get("/api/v1/jobs/{id}/image", include_in_schema=False)
def job_image(
    id: str,
    v: str | None = None,
    exp: str | None = None,
    sig: str | None = None,
    db: Session = Depends(get_db),
) -> Response:
    """Serve the job's current image to an `<img>` tag (§6)."""
    if not _DIGITS_RE.fullmatch(id):
        return _not_found()
    job_id = int(id)

    if not v or not sig or not exp or not _DIGITS_RE.fullmatch(exp):
        return _not_authenticated()
    if not storage.verify_image_signature(job_id, v, int(exp), sig, clock.now()):
        return _not_authenticated()

    try:
        job = job_service.get_job(db, job_id)
    except NotFoundError:
        return _not_found()
    if job.image_path is None or f"{v}.jpg" != job.image_path:
        return _not_found()
    path = storage.image_file(job.image_path)
    if not path.is_file():
        logger.warning("Image file missing for job_id=%d (%s)", job_id, job.image_path)
        return _not_found()
    return FileResponse(
        path, media_type="image/jpeg", headers={"Cache-Control": CACHE_CONTROL}
    )
