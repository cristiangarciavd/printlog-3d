"""Image storage service (spec §1.1 *Images*; §7 *Unit Tests* -> *Images*).

Every image is generated here with Pillow; no binary fixtures.
"""

import hashlib
import hmac
import io
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from PIL import Image, features

from printlog.services import storage
from printlog.services.errors import DomainError, ErrorCode

LOGGER = "printlog.services.storage"
RED = (255, 0, 0)
BLUE = (0, 0, 255)


# --- helpers -------------------------------------------------------------


def _encode(img: Image.Image, fmt: str, **kwargs) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt, **kwargs)
    return buf.getvalue()


def _png(size=(40, 30), color=RED, mode="RGB") -> bytes:
    return _encode(Image.new(mode, size, color), "PNG")


def _jpeg(size=(40, 30), color=RED) -> bytes:
    return _encode(Image.new("RGB", size, color), "JPEG")


def _open(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img.load()
    return img


def _upload_files(settings) -> list[str]:
    if not settings.upload_dir.exists():
        return []
    return sorted(p.name for p in settings.upload_dir.iterdir())


def _assert_invalid(exc_info) -> None:
    assert exc_info.value.code is ErrorCode.INVALID_IMAGE
    assert exc_info.value.field == "image"


def _is_red(pixel) -> bool:
    r, g, b = pixel
    return r > 200 and g < 60 and b < 60


def _heic_like() -> bytes:
    return b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic" + b"\x00" * 64


def _avif() -> bytes:
    if not features.check("avif"):
        pytest.skip("the installed Pillow cannot write AVIF")
    return _encode(Image.new("RGB", (20, 20), RED), "AVIF")


REJECTED = {
    "gif": lambda: _encode(Image.new("RGB", (20, 20), RED), "GIF"),
    "bmp": lambda: _encode(Image.new("RGB", (20, 20), RED), "BMP"),
    "tiff": lambda: _encode(Image.new("RGB", (20, 20), RED), "TIFF"),
    "avif": _avif,
    "heic_like": _heic_like,
    "text": lambda: b"just some text, not an image\n",
    "empty": lambda: b"",
    # Cut inside the header: even the cheap check (no `load()`) sees it.
    "truncated_jpeg_header": lambda: _jpeg()[:20],
}


# --- size rule -----------------------------------------------------------


def test_max_image_bytes():
    assert storage.MAX_IMAGE_BYTES == 10 * 1024 * 1024


@pytest.mark.parametrize("func", [storage.check_image_format, storage.process_image])
def test_over_size_rejected_before_pillow_opens(func, monkeypatch, settings):
    def fail_open(*args, **kwargs):
        raise AssertionError("Pillow must not open oversized data")

    monkeypatch.setattr(storage.Image, "open", fail_open)
    with pytest.raises(DomainError) as exc_info:
        func(b"\x00" * (storage.MAX_IMAGE_BYTES + 1))
    _assert_invalid(exc_info)
    assert _upload_files(settings) == []


@pytest.mark.parametrize("func", [storage.check_image_format, storage.process_image])
def test_exactly_max_size_reaches_pillow(func, monkeypatch):
    calls = []

    def recording_open(fp, *args, **kwargs):
        calls.append(len(fp.getvalue()))
        raise storage.UnidentifiedImageError("not an image")

    monkeypatch.setattr(storage.Image, "open", recording_open)
    with pytest.raises(DomainError):
        func(b"\x00" * storage.MAX_IMAGE_BYTES)
    assert calls == [storage.MAX_IMAGE_BYTES]


# --- format check --------------------------------------------------------


@pytest.mark.parametrize("func", [storage.check_image_format, storage.process_image])
@pytest.mark.parametrize("kind", list(REJECTED))
def test_rejected_formats(func, kind, settings):
    data = REJECTED[kind]()
    with pytest.raises(DomainError) as exc_info:
        func(data)
    _assert_invalid(exc_info)
    assert _upload_files(settings) == []


def test_truncated_jpeg_data_rejected_by_processing(settings):
    # A cut after the header passes the cheap check (no `load()`) by design,
    # and full processing rejects it.
    data = _encode(Image.effect_noise((300, 300), 64).convert("RGB"), "JPEG")
    truncated = data[: len(data) // 2]
    storage.check_image_format(truncated)
    with pytest.raises(DomainError) as exc_info:
        storage.process_image(truncated)
    _assert_invalid(exc_info)
    assert exc_info.value.__cause__ is not None
    assert _upload_files(settings) == []


@pytest.mark.parametrize(
    "data",
    [
        _png(),
        _jpeg(),
        _encode(Image.new("RGB", (20, 20), RED), "WEBP"),
        _encode(Image.new("RGB", (20, 20), RED), "MPO"),
    ],
    ids=["png", "jpeg", "webp", "mpo"],
)
def test_cheap_check_accepts_whitelisted_formats(data, settings):
    assert storage.check_image_format(data) is None
    assert _upload_files(settings) == []


def test_png_accepted_whatever_its_name():
    # The service only sees bytes: a PNG "renamed .webp" is still a PNG.
    jpeg = storage.process_image(_png())
    assert _open(jpeg).format == "JPEG"


def test_cheap_check_does_not_load(monkeypatch):
    data = _png()

    def fail_load(self):
        raise AssertionError("the cheap check must not call load()")

    monkeypatch.setattr(Image.Image, "load", fail_load)
    storage.check_image_format(data)


# --- decompression bombs ---------------------------------------------------


def test_max_image_pixels_set():
    assert Image.MAX_IMAGE_PIXELS == 50_000_000


@pytest.mark.parametrize("func", [storage.check_image_format, storage.process_image])
@pytest.mark.parametrize(
    ("side", "cause"),
    [(7100, Image.DecompressionBombWarning), (10100, Image.DecompressionBombError)],
    ids=["warning_range", "error_range"],
)
def test_decompression_bombs_rejected(func, side, cause, settings):
    data = _encode(Image.new("1", (side, side)), "PNG")
    with pytest.raises(DomainError) as exc_info:
        func(data)
    _assert_invalid(exc_info)
    assert isinstance(exc_info.value.__cause__, cause)
    assert _upload_files(settings) == []


def test_pillow_error_is_chained():
    with pytest.raises(DomainError) as exc_info:
        storage.process_image(b"not an image")
    assert isinstance(exc_info.value.__cause__, storage.UnidentifiedImageError)


# --- processing ----------------------------------------------------------


def test_large_rgba_png_resized_and_flattened_on_white():
    img = Image.new("RGBA", (3000, 2000), (255, 0, 0, 255))
    img.paste((0, 0, 0, 0), (0, 0, 1000, 2000))  # fully transparent left third
    out = _open(storage.process_image(_encode(img, "PNG")))
    assert out.format == "JPEG"
    assert out.mode == "RGB"
    assert out.width == 1600
    assert abs(out.height - 1067) <= 1
    assert all(channel >= 250 for channel in out.getpixel((50, 500)))
    assert _is_red(out.getpixel((1500, 500)))


@pytest.mark.parametrize("size", [(1600, 900), (300, 1600), (120, 80)])
def test_small_images_keep_their_size(size):
    out = _open(storage.process_image(_png(size=size)))
    assert out.size == size


def test_longest_side_capped_for_portrait():
    out = _open(storage.process_image(_png(size=(1000, 2400))))
    assert max(out.size) == 1600


def test_exif_orientation_applied():
    img = Image.new("RGB", (200, 100), (255, 255, 255))
    img.paste(RED, (0, 0, 200, 10))  # marked top row
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 degrees clockwise to display
    data = _encode(img, "JPEG", exif=exif.tobytes())
    out = _open(storage.process_image(data))
    assert out.size == (100, 200)
    # The top row ends up on the right edge.
    assert _is_red(out.getpixel((97, 100)))
    assert all(channel >= 230 for channel in out.getpixel((5, 100)))
    assert len(out.getexif()) == 0


def test_output_is_rgb_jpeg_q85_without_exif_or_gps(monkeypatch):
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"
    exif[0x8825] = {1: "N", 2: (34.0, 36.0, 0.0)}
    data = _encode(Image.new("RGB", (60, 40), RED), "JPEG", exif=exif.tobytes())
    assert _open(data).getexif().get_ifd(0x8825)  # the input does carry GPS

    saves = []
    real_save = Image.Image.save

    def recording_save(self, fp, format=None, **params):
        saves.append((format, params))
        return real_save(self, fp, format, **params)

    monkeypatch.setattr(Image.Image, "save", recording_save)
    out = _open(storage.process_image(data))
    assert saves == [("JPEG", {"quality": 85})]
    assert out.mode == "RGB"
    assert len(out.getexif()) == 0
    assert "exif" not in out.info


METADATA_MARKER = "META-MARKER-GPS-x7q"


def _jpeg_segments(data: bytes) -> list[int]:
    """The marker bytes of every segment before the scan data (SOS)."""
    markers, pos = [], 2
    while pos + 4 <= len(data) and data[pos] == 0xFF:
        marker = data[pos + 1]
        markers.append(marker)
        if marker == 0xDA:  # SOS: entropy-coded data follows
            break
        pos += 2 + int.from_bytes(data[pos + 2 : pos + 4], "big")
    return markers


def _metadata_inputs() -> dict[str, bytes]:
    from PIL import ImageCms, PngImagePlugin

    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    exif = Image.Exif()
    exif[0x010E] = METADATA_MARKER  # ImageDescription
    exif[0x8825] = {1: "N", 2: (34.0, 36.0, 0.0)}
    xmp = f'<x:xmpmeta xmlns:x="adobe:ns:meta/">{METADATA_MARKER}</x:xmpmeta>'.encode()
    img = Image.new("RGB", (60, 40), RED)
    jpeg = _encode(
        img,
        "JPEG",
        comment=METADATA_MARKER.encode(),
        exif=exif.tobytes(),
        xmp=xmp,
        icc_profile=icc,
    )
    text = PngImagePlugin.PngInfo()
    text.add_text("comment", METADATA_MARKER)
    text.add_text("Description", METADATA_MARKER)
    png = _encode(img, "PNG", pnginfo=text, icc_profile=icc, exif=exif.tobytes())
    return {"jpeg": jpeg, "png": png}


@pytest.mark.parametrize("kind", ["jpeg", "png"])
def test_no_input_metadata_in_output(kind):
    data = _metadata_inputs()[kind]
    assert METADATA_MARKER.encode() in data
    src = Image.open(io.BytesIO(data))
    assert "icc_profile" in src.info
    if kind == "jpeg":
        assert {"comment", "exif", "xmp"} <= set(src.info)

    out_bytes = storage.process_image(data)
    assert METADATA_MARKER.encode() not in out_bytes
    # Only JFIF (APP0) and image segments: no APPn (EXIF, XMP, ICC) and no COM.
    segments = _jpeg_segments(out_bytes)
    assert 0xFE not in segments
    assert [m for m in segments if 0xE0 <= m <= 0xEF] == [0xE0]
    out = _open(out_bytes)
    for key in ("comment", "exif", "xmp", "icc_profile"):
        assert key not in out.info
    assert len(out.getexif()) == 0


def _two_frames(fmt: str) -> bytes:
    red = Image.new("RGB", (40, 40), RED)
    blue = Image.new("RGB", (40, 40), BLUE)
    return _encode(red, fmt, save_all=True, append_images=[blue])


def _cmyk_jpeg() -> bytes:
    return _encode(Image.new("CMYK", (40, 40), (0, 255, 255, 0)), "JPEG")


def _palette_png() -> bytes:
    img = Image.new("P", (40, 40), 1)
    img.putpalette([0, 0, 0, 255, 0, 0] + [0] * (256 * 3 - 6))
    img.paste(0, (0, 0, 20, 40))  # index 0 is transparent
    return _encode(img, "PNG", transparency=0)


def test_inputs_have_the_intended_shape():
    assert _open(_two_frames("PNG")).n_frames == 2
    assert _open(_two_frames("WEBP")).n_frames == 2
    assert Image.open(io.BytesIO(_two_frames("MPO"))).format == "MPO"
    assert _open(_cmyk_jpeg()).mode == "CMYK"
    assert _open(_palette_png()).mode == "P"
    assert _open(_png(mode="LA", color=(0, 0))).mode == "LA"
    assert _open(_png(mode="I;16", color=32768)).mode.startswith("I;16")


@pytest.mark.parametrize("fmt", ["PNG", "WEBP", "MPO"], ids=["apng", "animated_webp", "mpo"])
def test_multi_frame_first_frame_used(fmt):
    out = _open(storage.process_image(_two_frames(fmt)))
    assert out.format == "JPEG"
    assert out.mode == "RGB"
    assert _is_red(out.getpixel((20, 20)))


def test_cmyk_jpeg_converted():
    out = _open(storage.process_image(_cmyk_jpeg()))
    assert out.mode == "RGB"
    assert _is_red(out.getpixel((20, 20)))


def test_palette_png_with_transparency_flattened():
    out = _open(storage.process_image(_palette_png()))
    assert out.mode == "RGB"
    assert all(channel >= 250 for channel in out.getpixel((5, 20)))
    assert _is_red(out.getpixel((35, 20)))


def test_la_png_transparent_becomes_white():
    out = _open(storage.process_image(_png(mode="LA", color=(0, 0))))
    assert out.mode == "RGB"
    assert all(channel >= 250 for channel in out.getpixel((10, 10)))


def test_16_bit_grayscale_scaled_to_mid_gray():
    out = _open(storage.process_image(_png(mode="I;16", color=32768)))
    assert out.mode == "RGB"
    assert all(118 <= channel <= 138 for channel in out.getpixel((10, 10)))


# --- files on disk ---------------------------------------------------------


UUID_JPG = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\.jpg$")


def test_image_file_accepts_only_uuid_jpg(settings):
    name = f"{uuid.uuid4()}.jpg"
    assert storage.image_file(name) == settings.upload_dir / name
    for bad in [
        "../x.jpg",
        str(settings.upload_dir / name),
        "/etc/passwd",
        "a/b.jpg",
        f"sub/{name}",
        name.upper(),
        f"{uuid.uuid4()}.png",
        f"{uuid.uuid4()}.jpg\n",
        "",
    ]:
        with pytest.raises(ValueError):
            storage.image_file(bad)


def _commits():
    calls = []

    def commit(image_path):
        calls.append(image_path)

    return calls, commit


def _failing_commit(exc):
    def commit(image_path):
        raise exc

    return commit


def _store(settings, data: bytes = b"old") -> str:
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4()}.jpg"
    (settings.upload_dir / name).write_bytes(data)
    return name


def test_replace_writes_uuid_jpg_and_creates_upload_dir(settings):
    assert not settings.upload_dir.exists()
    calls, commit = _commits()
    new = storage.save_with_image("replace", _png(), None, commit)
    assert UUID_JPG.match(new)
    assert len(new) <= 255
    assert calls == [new]
    assert _upload_files(settings) == [new]
    assert _open((settings.upload_dir / new).read_bytes()).format == "JPEG"
    # The stem is the `v` of the signed URL.
    url = storage.signed_image_url(1, Path(new).stem, datetime(2026, 1, 1, tzinfo=UTC))
    assert f"v={Path(new).stem}&" in url


def test_write_error_logged_propagated_no_partial_file(settings, monkeypatch, caplog):
    def partial_write(self, data):
        with open(self, "wb") as f:
            f.write(data[:10])
        raise OSError(28, "No space left on device")

    old = _store(settings)
    monkeypatch.setattr(Path, "write_bytes", partial_write)
    calls, commit = _commits()
    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        with pytest.raises(OSError) as exc_info:
            storage.save_with_image("replace", _png(), old, commit)
    assert not isinstance(exc_info.value, DomainError)
    assert calls == []
    assert _upload_files(settings) == [old]
    errors = [r for r in caplog.records if r.name == LOGGER and r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert re.search(r"[0-9a-f-]{36}\.jpg", errors[0].getMessage())


def test_delete_image_removes_file(settings):
    name = _store(settings)
    storage.delete_image(name)
    assert _upload_files(settings) == []


def _warnings(caplog):
    return [r for r in caplog.records if r.name == LOGGER and r.levelno == logging.WARNING]


def test_delete_missing_file_warns_once(settings, caplog):
    name = f"{uuid.uuid4()}.jpg"
    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        storage.delete_image(name)
    warnings = _warnings(caplog)
    assert len(warnings) == 1
    assert name in warnings[0].getMessage()


def test_delete_os_error_warns_once(settings, caplog, monkeypatch):
    name = _store(settings)

    def locked(self, missing_ok=False):
        raise PermissionError(13, "file in use")

    monkeypatch.setattr(Path, "unlink", locked)
    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        storage.delete_image(name)
    assert len(_warnings(caplog)) == 1
    monkeypatch.undo()
    assert _upload_files(settings) == [name]


def test_log_records_name_only_the_file(settings, caplog, monkeypatch):
    marker = b"IMAGE-CONTENT-MARKER-x9"
    name = _store(settings, marker)

    def locked(self, missing_ok=False):
        raise PermissionError(13, "file in use")

    monkeypatch.setattr(Path, "unlink", locked)
    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        storage.save_with_image("remove", None, name, lambda path: None)
    assert caplog.records
    for record in caplog.records:
        assert marker.decode() not in record.getMessage()
        assert str(settings.upload_dir) not in record.getMessage()


# --- save order with intents ---------------------------------------------------


def test_keep_commits_current_and_touches_nothing(settings):
    old = _store(settings)
    calls, commit = _commits()
    assert storage.save_with_image("keep", None, old, commit) == old
    assert calls == [old]
    assert _upload_files(settings) == [old]


def test_keep_without_image(settings):
    calls, commit = _commits()
    assert storage.save_with_image("keep", None, None, commit) is None
    assert calls == [None]
    assert _upload_files(settings) == []


def test_replace_order_and_old_file_deleted(settings):
    old = _store(settings)
    seen = []

    def commit(image_path):
        # Step 3 runs after the new file is written and before the old one goes.
        seen.append((image_path, _upload_files(settings)))

    new = storage.save_with_image("replace", _png(), old, commit)
    assert seen == [(new, sorted([old, new]))]
    assert _upload_files(settings) == [new]


def test_replace_invalid_image_stops_before_commit(settings):
    old = _store(settings)
    calls, commit = _commits()
    with pytest.raises(DomainError) as exc_info:
        storage.save_with_image("replace", b"not an image", old, commit)
    _assert_invalid(exc_info)
    assert calls == []
    assert _upload_files(settings) == [old]


def test_replace_commit_failure_deletes_new_keeps_old(settings):
    old = _store(settings)
    error = RuntimeError("database is locked")
    with pytest.raises(RuntimeError) as exc_info:
        storage.save_with_image("replace", _png(), old, _failing_commit(error))
    assert exc_info.value is error
    assert _upload_files(settings) == [old]
    assert (settings.upload_dir / old).read_bytes() == b"old"


def test_replace_commit_failure_without_old_image(settings):
    with pytest.raises(RuntimeError):
        storage.save_with_image("replace", _png(), None, _failing_commit(RuntimeError("x")))
    assert _upload_files(settings) == []


@pytest.mark.parametrize("intent", ["replace", "remove"])
def test_old_file_delete_failure_warns_and_succeeds(intent, settings, caplog, monkeypatch):
    old = _store(settings)
    real_unlink = Path.unlink

    def unlink(self, missing_ok=False):
        if self.name == old:
            raise PermissionError(13, "file in use")
        return real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)
    calls, commit = _commits()
    data = _png() if intent == "replace" else None
    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        result = storage.save_with_image(intent, data, old, commit)
    assert len(_warnings(caplog)) == 1
    assert calls == [result]
    # The failed delete leaves the old file (accepted orphan, spec §1.1).
    expected = sorted([old, result]) if intent == "replace" else [old]
    assert _upload_files(settings) == expected


def test_remove_commits_none_then_deletes_old(settings):
    old = _store(settings)
    seen = []

    def commit(image_path):
        seen.append((image_path, _upload_files(settings)))

    assert storage.save_with_image("remove", None, old, commit) is None
    assert seen == [(None, [old])]
    assert _upload_files(settings) == []


def test_remove_without_image_just_commits(settings, caplog):
    calls, commit = _commits()
    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        assert storage.save_with_image("remove", None, None, commit) is None
    assert calls == [None]
    assert _warnings(caplog) == []
    assert _upload_files(settings) == []


def test_remove_commit_failure_keeps_old(settings):
    old = _store(settings)
    error = RuntimeError("boom")
    with pytest.raises(RuntimeError) as exc_info:
        storage.save_with_image("remove", None, old, _failing_commit(error))
    assert exc_info.value is error
    assert _upload_files(settings) == [old]


@pytest.mark.parametrize(
    ("intent", "data"),
    [("replace", None), ("keep", b"data"), ("remove", b"data"), ("other", None)],
)
def test_wrong_combinations_raise_value_error(intent, data, settings):
    calls, commit = _commits()
    with pytest.raises(ValueError):
        storage.save_with_image(intent, data, None, commit)
    assert calls == []
    assert _upload_files(settings) == []


@pytest.mark.parametrize("intent", ["replace", "remove"])
def test_malformed_current_path_fails_before_commit(intent, settings):
    calls, commit = _commits()
    data = _png() if intent == "replace" else None
    with pytest.raises(ValueError):
        storage.save_with_image(intent, data, "../evil.jpg", commit)
    assert calls == []
    assert _upload_files(settings) == []


# --- signed URL ------------------------------------------------------------


IMAGE_UUID = "0b7c6f1e-3d2a-4c5b-9e8f-1a2b3c4d5e6f"
URL_RE = re.compile(r"^/api/v1/jobs/(\d+)/image\?v=([^&]+)&exp=(\d+)&sig=([0-9a-f]{64})$")


def _parts(url: str) -> tuple[int, str, int, str]:
    match = URL_RE.match(url)
    assert match, url
    return int(match[1]), match[2], int(match[3]), match[4]


def test_signed_url_shape_and_signature(settings):
    now = datetime(2026, 3, 10, 15, 30, tzinfo=UTC)
    job_id, v, exp, sig = _parts(storage.signed_image_url(42, IMAGE_UUID, now))
    assert (job_id, v) == (42, IMAGE_UUID)
    # Default 1440 minutes: 2026-03-11 15:30 -> next UTC midnight.
    assert exp == int(datetime(2026, 3, 12, tzinfo=UTC).timestamp())
    expected = hmac.new(
        settings.secret_key.encode("utf-8"),
        f"42:{IMAGE_UUID}:{exp}".encode(),
        hashlib.sha256,
    ).hexdigest()
    assert sig == expected


def test_signed_url_stable_within_a_utc_day():
    day = datetime(2026, 3, 10, tzinfo=UTC)
    early = storage.signed_image_url(1, IMAGE_UUID, day + timedelta(seconds=1))
    late = storage.signed_image_url(1, IMAGE_UUID, day + timedelta(hours=23, minutes=59, seconds=59))
    assert early == late


def test_exp_is_strictly_after_limit(monkeypatch):
    monkeypatch.setenv("SESSION_EXPIRE_MINUTES", "60")
    storage.get_settings.cache_clear()
    now = datetime(2026, 3, 10, 23, 0, tzinfo=UTC)  # now + 60 min is exactly midnight
    _, _, exp, _ = _parts(storage.signed_image_url(1, IMAGE_UUID, now))
    assert exp == int(datetime(2026, 3, 12, tzinfo=UTC).timestamp())


def test_non_utc_now_same_as_utc_equivalent():
    utc_now = datetime(2026, 3, 10, 2, 30, tzinfo=UTC)
    art = utc_now.astimezone(timezone(timedelta(hours=-3)))  # previous local day
    assert art.day == 9
    assert storage.signed_image_url(7, IMAGE_UUID, art) == storage.signed_image_url(
        7, IMAGE_UUID, utc_now
    )


def test_naive_now_rejected():
    with pytest.raises(ValueError):
        storage.signed_image_url(1, IMAGE_UUID, datetime(2026, 3, 10))
    job_id, v, exp, sig = _signed()
    with pytest.raises(ValueError):
        storage.verify_image_signature(job_id, v, exp, sig, datetime(2026, 3, 10, 12))


def _signed(job_id=5, now=datetime(2026, 3, 10, 12, tzinfo=UTC)):
    return _parts(storage.signed_image_url(job_id, IMAGE_UUID, now))


def test_verify_until_exp():
    job_id, v, exp, sig = _signed()
    before = datetime.fromtimestamp(exp - 1, UTC)
    at = datetime.fromtimestamp(exp, UTC)
    after = datetime.fromtimestamp(exp + 3600, UTC)
    assert storage.verify_image_signature(job_id, v, exp, sig, before) is True
    assert storage.verify_image_signature(job_id, v, exp, sig, at) is False
    assert storage.verify_image_signature(job_id, v, exp, sig, after) is False


def test_verify_rejects_tampering():
    job_id, v, exp, sig = _signed()
    now = datetime(2026, 3, 10, 12, tzinfo=UTC)
    tampered = ("0" if sig[0] != "0" else "1") + sig[1:]
    cases = [
        (job_id + 1, v, exp, sig),
        (job_id, str(uuid.uuid4()), exp, sig),
        (job_id, v, exp + 86400, sig),
        (job_id, v, exp, tampered),
        (job_id, v, exp, sig.upper()),
        (job_id, v, exp, "z" * 64),
        (job_id, v, exp, sig[:-1]),
        (job_id, v, exp, sig[:-1] + "é"),
        (job_id, v, exp, "ñ" * 64),
        (job_id, v, exp, ""),
    ]
    for case in cases:
        assert storage.verify_image_signature(*case, now) is False, case
