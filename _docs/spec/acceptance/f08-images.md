Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F8. Images — §1.1 *Images*

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-IMG-01 | M3.2 | 3000×2000 PNG with transparency | Save job | Stored `<uuid>.jpg`, longest side 1600 px, transparency flattened on white, JPEG q85, no EXIF/GPS | §1.1 |
| AC-IMG-02 | M3.2 | JPEG with EXIF orientation 6 | Save job | Stored image is rotated upright | §1.1 |
| AC-IMG-03 | M3.5b | File of exactly 10 MiB / 10 MiB + 1 byte | Upload | Accepted / rejected by `ui.upload` (`on_rejected`) with *"La imagen es demasiado grande o no se pudo procesar. Probá con una más chica (JPG, PNG o WebP)."* below the upload control | §1.1 |
| AC-IMG-04 | M3.2 | GIF, BMP, TIFF, AVIF, HEIC, or a text file renamed `.jpg` | Save job | `invalid_image` (field `image`); nothing written | §1.1 |
| AC-IMG-05 | M3.2 | A PNG renamed `.webp` | Save job | Accepted (content-based check) | §1.1 |
| AC-IMG-06 | M3.2 | Image over 50 000 000 pixels | Save job | `invalid_image` (decompression-bomb guard) | §1.1 |
| AC-IMG-07 | M3.2 | Animated PNG/WebP, phone MPO, CMYK JPEG, palette PNG, 16-bit grayscale PNG | Save job | Each is accepted; first frame used; stored as RGB JPEG (unless contingency cut A is applied) | §1.1, §10 |
| AC-IMG-08 | M3.5b | New job modal with an uploaded image | **Cancelar** | No file written to `UPLOAD_DIR` | §1.1, checklist 4 |
| AC-IMG-09 | M3.5b | Job with a saved image | **Quitar imagen** → **Cancelar** / **Quitar imagen** → **Guardar** | Image kept / `image_path None` and the file deleted | §1.1 |
| AC-IMG-10 | M3.5b | Job modal | Upload A, then B, then **Guardar** | Only B is stored (last one wins) | §1.1 |
| AC-IMG-11 | M3.5b | Job with image A | Replace with B and save | New UUID file; A's file deleted; thumbnail URL changes without manual refresh; `updated_at` changes | §1.1, checklist 5 |
| AC-IMG-12 | M3.2 | DB commit fails during save with a new image | Save | New file deleted; error propagates; previous image untouched | §1.1 |
| AC-IMG-13 | M3.2 | Deleting the previous file fails during replace/remove | Save | One WARNING; save succeeds | §1.1 |
| AC-IMG-14 | M3.2, M3.5b | Disk error writing the new file | Save | Error logged and propagated; UI shows the generic unexpected-error notify | §1.1 |
| AC-IMG-15 | M3.5b | Edit modal of a job with saved image A | Upload a text file renamed `.jpg` | Cheap format check fails at once: image message below the upload control; nothing written; intent stays `keep` (A still previewed) | §1.1 |
| AC-IMG-16 | M3.5b | Job modal with a pending image that passes the cheap check but fails full processing | **Guardar** | `invalid_image` message below the upload control; modal stays open; nothing written | §1.1 |
| AC-IMG-17 | M3.5b | Saving a job with a ≥ 20 MP photo | Use a second open tab meanwhile | The second tab stays responsive (`run.io_bound`) | §1.1 *Event loop*, checklist 8 |
| AC-IMG-18 *(r3)* | M3.5b | (a) Edit modal of a job with saved image A: upload B (intent `replace`); (b) new-job modal with pending image B | Click **Quitar imagen** on the B preview, then **Guardar** | (a) intent `remove`: the job ends with no image and A's file is deleted (to get A back the user must click **Cancelar**); (b) the job is created with no image and nothing is written. Covered by the pure intent-helper unit test | §1.1 *Pending image*, M3.5b |
