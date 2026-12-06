"""The pure image intent helper of the job modal (spec §1.1 *Pending image state*).

AC-IMG-10, AC-IMG-18 a / b; cancel discards the state.
"""

import base64
import io

import pytest
from PIL import Image

from printlog.ui.image_input import KEEP, ImageState, data_uri, image_mime

A = b"image-a"
B = b"image-b"


@pytest.mark.parametrize("has_saved", [False, True])
def test_opened_nothing_done_is_keep(has_saved):
    state = ImageState(has_saved=has_saved)
    assert state.to_service() == ("keep", None)
    assert not state.is_changed()
    assert state.shows_saved is has_saved


@pytest.mark.parametrize("has_saved", [False, True])
def test_upload_is_replace_and_last_one_wins(has_saved):
    # AC-IMG-10
    state = ImageState(has_saved=has_saved)
    state.upload(A)
    assert state.to_service() == ("replace", A)
    state.upload(B)
    assert state.to_service() == ("replace", B)
    assert state.is_changed()
    assert not state.shows_saved


def test_remove_saved_is_remove():
    state = ImageState(has_saved=True)
    state.remove()
    assert state.to_service() == ("remove", None)
    assert state.is_changed()
    assert not state.shows_saved


def test_remove_pending_over_saved_is_remove():
    # AC-IMG-18 a: the saved image is not shown back
    state = ImageState(has_saved=True)
    state.upload(B)
    state.remove()
    assert state.to_service() == ("remove", None)
    assert not state.shows_saved


def test_remove_pending_without_saved_is_keep():
    # AC-IMG-18 b: nothing written, no change (D17)
    state = ImageState(has_saved=False)
    state.upload(B)
    state.remove()
    assert state.to_service() == ("keep", None)
    assert not state.is_changed()


def test_remove_on_a_job_without_image_is_keep():
    state = ImageState(has_saved=False)
    state.remove()
    assert state.to_service() == KEEP


@pytest.mark.parametrize("has_saved", [False, True])
def test_upload_after_remove_is_replace(has_saved):
    state = ImageState(has_saved=has_saved)
    state.remove()
    state.upload(A)
    assert state.to_service() == ("replace", A)


@pytest.mark.parametrize(
    "steps",
    [
        [],
        [("upload", A)],
        [("remove",)],
        [("upload", A), ("remove",)],
        [("remove",), ("upload", B)],
    ],
)
@pytest.mark.parametrize("has_saved", [False, True])
def test_is_changed_iff_not_keep(steps, has_saved):
    state = ImageState(has_saved=has_saved)
    for name, *args in steps:
        getattr(state, name)(*args)
    assert state.is_changed() == (state.to_service() != ("keep", None))


def test_cancel_discards_the_state():
    # Cancel: the bytes are dropped and the next opening starts from `has_saved`
    state = ImageState(has_saved=True)
    state.upload(A)
    state.discard()
    assert state.pending is None
    assert state.to_service() == KEEP
    assert state.shows_saved
    state.remove()
    state.discard()
    assert state.to_service() == KEEP and state.shows_saved


def _encoded(fmt: str) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(out, format=fmt)
    return out.getvalue()


@pytest.mark.parametrize(
    ("fmt", "mime"), [("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp")]
)
def test_image_mime(fmt, mime):
    data = _encoded(fmt)
    assert image_mime(data) == mime
    assert data_uri(data) == f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def test_image_mime_mpo_is_jpeg():
    # An MPO file starts with the JPEG SOI marker
    assert image_mime(b"\xff\xd8\xff\xe1rest") == "image/jpeg"
