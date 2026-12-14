"""The job modal's optional image under the `User` fixture (spec §1.1 *Images*, §5).

AC-IMG-03 (`on_rejected` part), 08, 09, 10, 11, 14, 15, 16; AC-JOB-44
(pending-image part); AC-JOB-50 (image part). Files are uploaded with `handle_uploads()`; the
upload handler runs as a background task, so the tests wait for its result.
"""

import asyncio
import io

import pytest
from nicegui.elements.upload_files import SmallFileUpload
from nicegui import ui
from nicegui.testing import User
from PIL import Image

from printlog.config import get_settings
from printlog.services import storage
from printlog.services.errors import ErrorCode
from printlog.ui import messages
from printlog.ui.image_input import data_uri
from tests.ui.test_job_modal import (
    RETRIES,
    _closed,
    _create_via_modal,
    _dialog_open,
    _edit,
    _el,
    _fill,
    _filament,
    _jobs,
    _new,
    _notified,
    _open_page,
    _printer,
    _save,
    _save_enabled,
)

pytestmark = pytest.mark.asyncio


def _png(size=(8, 8), color="red") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="PNG")
    return out.getvalue()


def _files() -> list[str]:
    upload_dir = get_settings().upload_dir
    return sorted(p.name for p in upload_dir.iterdir()) if upload_dir.exists() else []


async def _wait(condition, what: str) -> None:
    for _ in range(RETRIES):
        if condition():
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"timed out waiting for {what}")


def _upload_control(user: User):
    """The job modal's `ui.upload`."""
    return _el(user, "job-image-upload")


async def _upload(user: User, data: bytes, name: str = "foto.png", content_type="image/png"):
    """Upload `data` and wait until the handler showed it as pending or showed the message."""
    error = _el(user, "job-image-error")
    thumb = _el(user, "job-image-thumb")
    error_before = error.text
    await _upload_control(user).handle_uploads([SmallFileUpload(name, content_type, data)])
    await _wait(
        lambda: thumb.props.get("src") == data_uri(data) or error.text != error_before,
        "the upload handler",
    )


def _pending(user: User) -> bool:
    return _el(user, "job-image-pending-note").visible


def _preview_shown(user: User) -> bool:
    return _el(user, "job-image-preview").visible


def _remove_shown(user: User) -> bool:
    return _el(user, "job-image-remove").visible


def _error(user: User) -> str:
    error = _el(user, "job-image-error")
    return error.text if error.visible else ""


def _invalid_image() -> str:
    return messages.ERROR_MESSAGES[ErrorCode.INVALID_IMAGE]


async def _create_with_image(user: User, db, data: bytes):
    await _new(user)
    _fill(user)
    await _upload(user, data)
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    (job,) = _jobs(db)
    return job


async def test_controls_and_texts(user: User, db, ana):
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    upload = _upload_control(user)
    assert upload.props["auto-upload"] is True
    assert not upload.props.get("multiple")
    assert upload.props["max-file-size"] == storage.MAX_IMAGE_BYTES
    assert upload.props["accept"].startswith(".jpg,.jpeg,.png,.webp")
    await user.should_see(messages.JOB_IMAGE)
    await user.should_see(messages.IMAGE_HINT)
    await user.should_see(messages.CHOOSE_IMAGE)
    # A new job: no thumbnail and no **Quitar imagen**, only **Elegir imagen**
    assert not _preview_shown(user)
    assert not _remove_shown(user)
    assert _error(user) == ""


async def test_compact_control(user: User, db, ana):
    # #71: the QUploader box is hidden; **Elegir imagen** opens its picker on the client
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    upload = _upload_control(user)
    assert upload._style.get("display") == "none"
    choose = _el(user, "job-image-choose")
    assert isinstance(choose, ui.button) and choose.text == messages.CHOOSE_IMAGE
    assert choose.visible and not choose.props.get("disable")
    (listener,) = (lst for lst in choose._event_listeners.values() if lst.type == "click")
    assert listener.handler is None  # no server round-trip: the picker opens in the click
    assert listener.js_handler == f"() => runMethod({upload.id}, 'pickFiles', [])"
    # Still visible with a pending image, next to **Quitar imagen**
    await _upload(user, _png())
    assert choose.visible and _remove_shown(user) and _preview_shown(user)


async def test_size_limit_boundary(user: User, db, ana):
    # AC-IMG-03: exactly 10 MiB is accepted, one byte more is rejected (message below)
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    png = _png()
    at_limit = png + b"\0" * (storage.MAX_IMAGE_BYTES - len(png))
    await _upload(user, at_limit)
    assert _pending(user) and _error(user) == ""
    await _upload(user, at_limit + b"\0")
    assert _error(user) == _invalid_image()
    assert _el(user, "job-image-thumb").props["src"] == data_uri(at_limit)  # previous stays


async def test_same_file_again_after_remove(user: User, db, ana):
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    data = _png()
    await _upload(user, data)
    user.find(marker="job-image-remove").click()
    assert not _preview_shown(user) and not _remove_shown(user)
    await _upload(user, data)
    assert _pending(user) and _preview_shown(user) and _remove_shown(user)


async def test_create_with_image(user: User, db, ana):
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    _fill(user)
    data = _png()
    await _upload(user, data)
    assert _pending(user) and _preview_shown(user)
    assert _el(user, "job-image-thumb").props["src"].startswith("data:image/png;base64,")
    await user.should_see(messages.IMAGE_PENDING)
    assert _files() == []  # nothing written before **Guardar**
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    (job,) = _jobs(db)
    assert job.image_path is not None
    assert _files() == [job.image_path]
    stem = job.image_path.removesuffix(".jpg")
    assert f"v={stem}&" in _el(user, f"job-{job.id}-thumb").props["src"]


async def test_cancel_new_job_writes_nothing(user: User, db, ana):
    # AC-IMG-08, AC-JOB-44 (pending image)
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)  # untouched
    await _upload(user, _png())
    user.find(marker="job-cancel").click()
    await user.should_see(messages.DISCARD_TITLE)
    assert _dialog_open(user)
    user.find(marker="job-discard-discard").click()
    await _closed(user)
    assert _files() == [] and _jobs(db) == []
    # Reopening starts without the dropped image
    await _new(user)
    assert not _preview_shown(user)


@pytest.mark.parametrize("close", ["shake", "cancel"])
async def test_upload_then_remove_on_new_job_is_no_change(user: User, db, ana, close):
    # AC-JOB-44, AC-IMG-18 b
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    await _upload(user, _png())
    user.find(marker="job-image-remove").click()
    assert not _preview_shown(user)
    if close == "shake":
        user.find(marker="job-dialog").trigger("shake")
    else:
        user.find(marker="job-cancel").click()
    await _closed(user)
    assert not _el(user, "job-discard").value


async def test_remove_then_cancel_keeps_then_save_removes(user: User, db, ana):
    # AC-IMG-09
    _printer(db)
    _filament(db)
    await _open_page(user)
    job = await _create_with_image(user, db, _png())
    image_path = job.image_path
    await _edit(user, job.id)
    thumb = _el(user, "job-image-thumb")
    assert _preview_shown(user) and _remove_shown(user) and not _pending(user)
    assert _el(user, "job-image-choose").visible
    assert f"/api/v1/jobs/{job.id}/image?v=" in thumb.props["src"]
    assert thumb.props["onerror"].startswith("this.onerror=null")
    user.find(marker="job-image-remove").click()
    assert not _preview_shown(user)
    user.find(marker="job-dialog").trigger("shake")  # a pending **Quitar imagen** is a change
    await user.should_see(messages.DISCARD_TITLE)
    user.find(marker="job-discard-discard").click()
    await _closed(user)
    assert _jobs(db)[0].image_path == image_path and _files() == [image_path]
    # Cancel discarded the state: the next opening previews the saved image again
    await _edit(user, job.id)
    assert _preview_shown(user)
    user.find(marker="job-image-remove").click()
    user.notify.messages.clear()
    _save(user)
    await _notified(user, messages.JOB_SAVED)  # an image-only change is a real update
    assert _jobs(db)[0].image_path is None
    assert _files() == []


async def test_replace_last_upload_wins(user: User, db, ana):
    # AC-IMG-10, AC-IMG-11
    _printer(db)
    _filament(db)
    await _open_page(user)
    job = await _create_with_image(user, db, _png())
    old_path, old_updated = job.image_path, job.updated_at
    old_src = _el(user, f"job-{job.id}-thumb").props["src"]
    await _edit(user, job.id)
    await _upload(user, _png((10, 6), "green"))
    await _upload(user, _png((12, 4), "blue"))
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    saved = _jobs(db)[0]
    assert saved.image_path not in (None, old_path)
    assert _files() == [saved.image_path]  # A's file deleted, one new file
    with Image.open(get_settings().upload_dir / saved.image_path) as stored:
        assert stored.size == (12, 4)  # the last upload
    assert saved.updated_at != old_updated
    new_src = _el(user, f"job-{job.id}-thumb").props["src"]
    assert new_src != old_src and f"v={saved.image_path.removesuffix('.jpg')}&" in new_src


async def test_not_an_image_is_rejected_at_once(user: User, db, ana):
    # AC-IMG-15
    _printer(db)
    _filament(db)
    await _open_page(user)
    job = await _create_with_image(user, db, _png())
    files = _files()
    await _edit(user, job.id)
    saved_src = _el(user, "job-image-thumb").props["src"]
    await _upload(user, b"just some text, not a picture", "foto.jpg", "image/jpeg")
    assert _error(user) == _invalid_image()
    assert _el(user, "job-image-thumb").props["src"] == saved_src and not _pending(user)
    assert _files() == files
    # The intent stayed `keep`: closing does not ask
    user.find(marker="job-cancel").click()
    await _closed(user)
    assert not _el(user, "job-discard").value


async def test_upload_or_remove_clears_the_message(user: User, db, ana):
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    await _upload(user, b"nope", "x.jpg", "image/jpeg")
    assert _error(user) == _invalid_image()
    await _upload(user, _png())
    assert _error(user) == "" and _pending(user)
    user.find(marker="job-image-upload").trigger("rejected")
    await _wait(lambda: _error(user) != "", "the rejected message")
    user.find(marker="job-image-remove").click()
    assert _error(user) == ""


async def test_rejected_by_the_control(user: User, db, ana):
    # AC-IMG-03: over `max_file_size` the control emits `rejected`; the intent stays
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    await _upload(user, _png())
    user.find(marker="job-image-upload").trigger("rejected")
    await _wait(lambda: _error(user) == _invalid_image(), "the rejected message")
    assert _pending(user)


async def test_full_processing_fails_on_save(user: User, db, ana):
    # AC-IMG-16: a truncated PNG passes the cheap check, fails on **Guardar**
    _printer(db)
    _filament(db)
    data = _png((64, 64))
    truncated = data[: len(data) - 30]
    storage.check_image_format(truncated)  # the cheap check passes
    await _open_page(user)
    await _new(user)
    _fill(user)
    await _upload(user, truncated)
    assert _pending(user)
    _save(user)
    await _wait(lambda: _error(user) == _invalid_image(), "the image message")
    assert _dialog_open(user) and _pending(user)
    assert _files() == [] and _jobs(db) == []
    user.find(marker="job-image-remove").click()  # it can still be removed
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    assert _jobs(db)[0].image_path is None


async def test_disk_error_shows_generic_notify(user: User, db, ana, monkeypatch, caplog):
    # AC-IMG-14
    _printer(db)
    _filament(db)

    def full_disk(jpeg: bytes) -> str:
        raise OSError("disk full")

    monkeypatch.setattr(storage, "_write_new", full_disk)
    await _open_page(user)
    await _new(user)
    _fill(user)
    await _upload(user, _png())
    _save(user)
    await _notified(user, messages.UNEXPECTED_ERROR)
    assert _dialog_open(user) and _pending(user)
    assert _jobs(db) == []
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs


async def test_saved_image_on_a_job_without_image(user: User, db, ana):
    # Edit of a job without image and nothing pending: only the upload control
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    (job,) = _jobs(db)
    await _edit(user, job.id)
    assert not _preview_shown(user) and not _remove_shown(user)


# --- Guardar disabled until something changes (D20) ---


async def test_edit_with_saved_image_save_button(user: User, db, ana):
    # AC-JOB-50 (image), AC-IMG-18 a: on a saved image, upload then remove is `remove`
    _printer(db)
    _filament(db)
    await _open_page(user)
    job = await _create_with_image(user, db, _png())
    await _edit(user, job.id)
    assert _preview_shown(user)
    assert not _save_enabled(user)  # a saved image is no change
    user.find(marker="job-image-remove").click()
    assert _save_enabled(user)
    user.find(marker="job-cancel").click()
    user.find(marker="job-discard-discard").click()
    await _closed(user)
    await _edit(user, job.id)
    assert not _save_enabled(user)
    await _upload(user, _png(color="blue"))
    assert _save_enabled(user)
    user.find(marker="job-image-remove").click()
    assert _save_enabled(user)  # `remove` of the saved image


async def test_edit_without_image_save_button(user: User, db, ana):
    # AC-JOB-50 (image), AC-IMG-18 b: on a job without image, upload then remove is `keep`
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    (job,) = _jobs(db)
    await _edit(user, job.id)
    assert not _save_enabled(user)
    # A rejected upload (wrong type, or over the size limit) is no change
    await _upload(user, b"not an image", name="nota.txt", content_type="text/plain")
    assert _error(user) == _invalid_image()
    assert not _save_enabled(user)
    user.find(marker="job-image-upload").trigger("rejected")
    await asyncio.sleep(0.1)
    assert not _save_enabled(user)
    await _upload(user, _png())
    assert _save_enabled(user)
    user.find(marker="job-image-remove").click()
    assert not _save_enabled(user)  # back to `keep`
