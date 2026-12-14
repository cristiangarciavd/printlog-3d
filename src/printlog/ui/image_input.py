"""The job modal's optional image (spec §1.1 *Images*, §5 *Optional image*).

Two parts:

- `ImageState` (pure, no NiceGUI): the pending upload and **Quitar imagen**
  turned into the `keep` / `replace` / `remove` intent the job service takes
  (`to_service()`). Nothing is written before **Guardar**: the pending bytes
  live only here, and `discard()` drops them on a close or after a save.
- `ImageInput`: the compact image control, its hint and message. One row
  holds the preview, **Elegir imagen** and **Quitar imagen**; a hidden
  `ui.upload` is the transport, its file picker opened from the button on the
  client. The preview shows the pending bytes as a `data:` URI, or the saved
  image through its signed URL with the dashboard's placeholder `onerror`.
  Receiving a file and **Quitar imagen** are not mutating: no `@require_user`,
  no in-flight guard, no service call, no disk write. On receipt only
  `storage.check_image_format()` runs (size, `Image.open()`, the format
  whitelist); full processing happens in the save worker.

Markers: `job-image-upload` (the hidden `ui.upload`), `job-image-choose`,
`job-image-hint`, `job-image-error`, `job-image-preview`, `job-image-thumb`,
`job-image-pending-note`, `job-image-remove`.
"""

import base64
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath

from nicegui import events, ui

from printlog.services import clock, storage
from printlog.services.errors import DomainError, ErrorCode
from printlog.services.storage import ImageIntent
from printlog.ui import messages

KEEP: tuple[ImageIntent, None] = ("keep", None)


# --- Pure state ---


@dataclass
class ImageState:
    """The image intent of one modal opening; `has_saved`: the job has a stored image."""

    has_saved: bool = False
    pending: bytes | None = None
    removed: bool = False

    def upload(self, data: bytes) -> None:
        """A file that passed the cheap check; the last one wins (AC-IMG-10)."""
        self.pending = data

    def remove(self) -> None:
        """**Quitar imagen**: drops the pending image, or else the saved one.

        On a pending image over a saved one the result is `remove`: the saved
        image is not shown back (AC-IMG-18 a); **Cancelar** brings it back.
        """
        self.pending = None
        self.removed = True

    def to_service(self) -> tuple[ImageIntent, bytes | None]:
        """`(image_intent, image_data)` for `create_job` / `update_job`."""
        if self.pending is not None:
            return "replace", self.pending
        if self.removed and self.has_saved:
            return "remove", None
        return KEEP

    def is_changed(self) -> bool:
        """A pending image or a pending **Quitar imagen** (D17)."""
        return self.to_service() != KEEP

    @property
    def shows_saved(self) -> bool:
        """The saved image is previewed: it exists, nothing pending, not removed."""
        return self.has_saved and self.pending is None and not self.removed

    def discard(self) -> None:
        """Back to `keep` and the pending bytes dropped (a close or a save)."""
        self.pending = None
        self.removed = False


_MAGIC = (
    (b"\xff\xd8\xff", "image/jpeg"),  # JPEG and MPO
    (b"\x89PNG\r\n\x1a\n", "image/png"),
)


def image_mime(data: bytes) -> str:
    """The MIME type of accepted image bytes, from their signature (no Pillow)."""
    for magic, mime in _MAGIC:
        if data.startswith(magic):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "application/octet-stream"


def data_uri(data: bytes) -> str:
    """`data:<mime>;base64,...` for the pending-image thumbnail."""
    return f"data:{image_mime(data)};base64,{base64.b64encode(data).decode('ascii')}"


# --- The component ---

_THUMB_STYLE = "width: 96px; height: 96px; object-fit: cover"


class ImageInput:
    """Image control, message and preview; built inside the modal's `job-image-slot`."""

    def __init__(self, on_change: Callable[[], None] | None = None) -> None:
        """`on_change`: called after `open()`, an accepted upload and **Quitar imagen**."""
        self.state = ImageState()
        self._on_change = on_change
        self._saved_src: str | None = None
        ui.label(messages.JOB_IMAGE).classes("text-caption text-grey-8")
        with ui.row().classes("items-center gap-3 no-wrap"):
            with ui.element("div").mark("job-image-preview") as self.preview:
                self.thumb = ui.element("img").classes("rounded-borders block").style(
                    _THUMB_STYLE
                ).mark("job-image-thumb")
                self.thumb.props["alt"] = ""
            with ui.column().classes("gap-1"):
                with ui.row().classes("items-center gap-2 no-wrap"):
                    self.choose = ui.button(messages.CHOOSE_IMAGE, icon="image").props(
                        "outline no-caps"
                    ).mark("job-image-choose")
                    self.remove_button = ui.button(
                        messages.REMOVE_IMAGE, on_click=self._on_remove
                    ).props("flat no-caps").mark("job-image-remove")
                self.pending_note = ui.label(messages.IMAGE_PENDING).classes(
                    "text-caption text-grey-7"
                ).mark("job-image-pending-note")
        # The hidden QUploader is the transport (10 MiB `max_file_size`, `on_rejected`);
        # its own box (header, `+`, size / percentage, file list) is never shown.
        self.upload = ui.upload(
            auto_upload=True,
            multiple=False,
            max_file_size=storage.MAX_IMAGE_BYTES,
            on_upload=self._on_upload,
            on_rejected=self._on_rejected,
        ).props("accept=.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp").style(
            "display: none"
        ).mark("job-image-upload")
        # Opened on the client within the click (or Enter / Space): a server round-trip
        # could lose the browser's user activation and the picker would not open.
        self.choose.on("click", js_handler=f"() => runMethod({self.upload.id}, 'pickFiles', [])")
        ui.label(messages.IMAGE_HINT).classes("text-caption text-grey-7").mark("job-image-hint")
        self.error = ui.label().classes("text-caption text-negative").mark("job-image-error")
        self._render()

    def open(self, job_id: int | None, image_path: str | None) -> None:
        """A fresh state for one modal opening (the saved image, if any, previewed)."""
        self.state = ImageState(has_saved=image_path is not None)
        self._saved_src = None
        if job_id is not None and image_path is not None:
            stem = PurePosixPath(image_path).stem
            self._saved_src = storage.signed_image_url(job_id, stem, clock.now())
        self.show_error(None)
        self._render()
        self._changed()

    def discard(self) -> None:
        """Drop the pending bytes (the modal closed or saved)."""
        self.state.discard()
        self._render()

    def show_error(self, message: str | None) -> None:
        """The image message below the image control (`None` hides it)."""
        self.error.text = message or ""
        self.error.set_visibility(bool(message))

    def show_invalid_image(self) -> None:
        self.show_error(messages.ERROR_MESSAGES[ErrorCode.INVALID_IMAGE])

    def _render(self) -> None:
        from printlog.ui.dashboard import THUMBNAIL_ONERROR  # import cycle: dashboard -> modal

        state = self.state
        if state.pending is not None:
            self.thumb.props["src"] = data_uri(state.pending)
            self.thumb.props.pop("onerror", None)
        elif state.shows_saved and self._saved_src is not None:
            self.thumb.props["src"] = self._saved_src
            self.thumb.props["onerror"] = THUMBNAIL_ONERROR
        else:
            self.thumb.props.pop("src", None)
            self.thumb.props.pop("onerror", None)
        self.thumb.update()
        has_image = state.pending is not None or state.shows_saved
        self.pending_note.set_visibility(state.pending is not None)
        self.preview.set_visibility(has_image)
        self.remove_button.set_visibility(has_image)

    def _changed(self) -> None:
        if self._on_change is not None:
            self._on_change()

    # --- Handlers (not mutating) ---

    async def _on_upload(self, e: events.UploadEventArguments) -> None:
        try:
            data = await e.file.read()
            storage.check_image_format(data)
        except DomainError:
            self.show_invalid_image()  # the intent and the preview stay
            return
        finally:
            self.upload.reset()  # the same file can be picked again
        self.state.upload(data)
        self.show_error(None)
        self._render()
        self._changed()

    def _on_rejected(self) -> None:
        self.show_invalid_image()

    def _on_remove(self) -> None:
        self.state.remove()
        self.show_error(None)
        self._render()
        self._changed()
