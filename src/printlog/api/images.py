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

# Bounds checked on the text before `int()`: Python refuses to parse over
# 4300 digits (a `ValueError`, so a `500`), and SQLite stores ids as signed
# 64-bit integers. No real job id or `exp` timestamp comes near either.
_MAX_JOB_ID = 2**63 - 1
_MAX_DIGITS = len(str(_MAX_JOB_ID))  # 19


def _bounded_int(text: str) -> int | None:
    """`int(text)` for ASCII digits within the SQLite integer range, else `None`."""
    if not _DIGITS_RE.fullmatch(text):
        return None
    significant = text.lstrip("0") or "0"  # `007` is 7, however many zeros lead
    if len(significant) > _MAX_DIGITS:
        return None
    value = int(significant)
    return value if value <= _MAX_JOB_ID else None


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
    job_id = _bounded_int(id)
    if job_id is None:  # not ASCII digits, or no job could have this id
        return _not_found()

    exp_value = _bounded_int(exp) if exp else None
    if not v or not sig or exp_value is None:
        return _not_authenticated()
    if not storage.verify_image_signature(job_id, v, exp_value, sig, clock.now()):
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
