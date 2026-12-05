"""Job image storage (spec §1.1 *Images*).

Validates and processes image bytes with Pillow, writes and deletes
`<uuid>.jpg` files under `UPLOAD_DIR`, applies the `keep` / `replace` /
`remove` intents in the §1.1 save order around a caller-supplied commit, and
builds and verifies signed image URLs. Settings are read at call time.
Log records name only the image filename, never image content or job text.
"""

import hashlib
import hmac
import io
import logging
import re
import uuid
import warnings
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Literal

from PIL import Image, ImageOps, UnidentifiedImageError

from printlog.config import get_settings
from printlog.services.errors import DomainError, ErrorCode

logger = logging.getLogger(__name__)

# Decompression-bomb guard: a warning above this, Pillow's error above twice it.
Image.MAX_IMAGE_PIXELS = 50_000_000

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_SIDE = 1600
JPEG_QUALITY = 85
ACCEPTED_FORMATS = frozenset({"JPEG", "MPO", "PNG", "WEBP"})
_HIGH_BIT_GRAY_MODES = frozenset({"I;16", "I;16B", "I;16L", "I"})
_PILLOW_ERRORS = (
    UnidentifiedImageError,
    OSError,
    ValueError,
    Image.DecompressionBombError,
    Image.DecompressionBombWarning,
)

_IMAGE_PATH_RE = re.compile(
    r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.jpg\Z"
)
_SIG_RE = re.compile(r"\A[0-9a-f]{64}\Z")

ImageIntent = Literal["keep", "replace", "remove"]


def _invalid_image() -> DomainError:
    return DomainError(ErrorCode.INVALID_IMAGE, "image")


def _check_size(data: bytes) -> None:
    if len(data) > MAX_IMAGE_BYTES:
        raise _invalid_image()


def _open(data: bytes) -> Image.Image:
    """Open `data` and check its format; the caller wraps this in the bomb guard."""
    img = Image.open(io.BytesIO(data))
    if img.format not in ACCEPTED_FORMATS:
        raise _invalid_image()
    return img


def check_image_format(data: bytes) -> None:
    """The cheap check: size, `Image.open()` and the format whitelist, no `load()`.

    Raises `DomainError(invalid_image)`; writes nothing.
    """
    _check_size(data)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            _open(data).close()
    except _PILLOW_ERRORS as exc:
        raise _invalid_image() from exc


def _to_rgb(img: Image.Image) -> Image.Image:
    if img.mode in _HIGH_BIT_GRAY_MODES:
        # 16-bit range down to 8-bit before any other conversion.
        img = img.convert("I").point(lambda v: v * (1 / 256)).convert("L")
    if img.mode != "RGB":
        rgba = img.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(background, rgba)
    return img.convert("RGB")


def process_image(data: bytes) -> bytes:
    """Validate and process `data` into upright RGB JPEG bytes (q85, no EXIF).

    The first frame is used, the longest side is at most 1600 px (never
    upscaled). Raises `DomainError(invalid_image)`; writes nothing.
    """
    _check_size(data)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with _open(data) as img:
                img.seek(0)
                upright = ImageOps.exif_transpose(img)
                rgb = _to_rgb(upright)
                rgb.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
                # Pillow's encoders fall back to `info` (e.g. a JPEG comment):
                # drop it so no metadata from the input reaches the output.
                rgb.info = {}
                out = io.BytesIO()
                rgb.save(out, format="JPEG", quality=JPEG_QUALITY)
    except _PILLOW_ERRORS as exc:
        raise _invalid_image() from exc
    return out.getvalue()


def image_file(image_path: str) -> Path:
    """The file for a stored `image_path`; only the bare `<uuid>.jpg` shape is accepted."""
    if not isinstance(image_path, str) or not _IMAGE_PATH_RE.match(image_path):
        raise ValueError(f"not a stored image path: {image_path!r}")
    return get_settings().upload_dir / image_path


def _write_new(jpeg: bytes) -> str:
    """Write `jpeg` to a new `<uuid>.jpg`; returns the bare filename."""
    name = f"{uuid.uuid4()}.jpg"
    path = image_file(name)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(jpeg)
    except OSError as exc:
        logger.error("Could not write image file %s (%s)", name, type(exc).__name__)
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return name


def delete_image(image_path: str) -> None:
    """Delete a stored image; a failure logs one WARNING and returns normally."""
    path = image_file(image_path)
    try:
        path.unlink()
    except OSError as exc:
        logger.warning("Could not delete image file %s (%s)", image_path, type(exc).__name__)


def save_with_image(
    intent: ImageIntent,
    data: bytes | None,
    current_image_path: str | None,
    commit: Callable[[str | None], object],
) -> str | None:
    """Apply `intent` in the §1.1 save order around the caller's `commit`.

    `commit(image_path)` stores the resulting path in the database. Returns
    the image path after the save (`None` when there is no image).
    """
    if intent in ("replace", "remove") and current_image_path is not None:
        image_file(current_image_path)  # a malformed path fails before any write or commit
    if intent == "keep":
        if data is not None:
            raise ValueError("keep takes no image data")
        commit(current_image_path)
        return current_image_path
    if intent == "remove":
        if data is not None:
            raise ValueError("remove takes no image data")
        commit(None)
        if current_image_path is not None:
            delete_image(current_image_path)
        return None
    if intent == "replace":
        if data is None:
            raise ValueError("replace needs image data")
        jpeg = process_image(data)
        new_path = _write_new(jpeg)
        try:
            commit(new_path)
        except BaseException:
            delete_image(new_path)
            raise
        if current_image_path is not None:
            delete_image(current_image_path)
        return new_path
    raise ValueError(f"unknown image intent: {intent!r}")


def _expiry(now: datetime) -> int:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be an aware datetime")
    limit = now.astimezone(UTC) + timedelta(minutes=get_settings().session_expire_minutes)
    midnight = datetime.combine(limit.date(), time(), tzinfo=UTC) + timedelta(days=1)
    return int(midnight.timestamp())


def _signature(job_id: int, image_uuid: str, exp: int) -> str:
    key = (get_settings().secret_key or "").encode("utf-8")
    message = f"{job_id}:{image_uuid}:{exp}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def signed_image_url(job_id: int, uuid: str, now: datetime) -> str:
    """`/api/v1/jobs/{job_id}/image?v=...&exp=...&sig=...` valid until the next UTC midnight
    after `now + SESSION_EXPIRE_MINUTES`."""
    exp = _expiry(now)
    sig = _signature(job_id, uuid, exp)
    return f"/api/v1/jobs/{job_id}/image?v={uuid}&exp={exp}&sig={sig}"


def verify_image_signature(job_id: int, v: str, exp: int, sig: str, now: datetime) -> bool:
    """`True` only for an unexpired (`now < exp`) lowercase-hex signature of `job_id`, `v`, `exp`."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be an aware datetime")
    if not isinstance(sig, str) or not _SIG_RE.match(sig):
        return False
    if now.timestamp() >= exp:
        return False
    expected = _signature(job_id, v, exp)
    return hmac.compare_digest(expected.encode("ascii"), sig.encode("ascii"))
