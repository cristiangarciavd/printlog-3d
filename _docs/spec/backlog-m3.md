## 10. Vertical Task Backlog (M0 -> M4) (continued)

### M3 — Print Jobs (Vertical Slices)
* **M3.1 — Pricing & Snapshot Service (`pricing.py` + Currency Formatter):**
  * *Read first:* §4.1, §4.2, §4.3, §4.4 *Currency*.
  * *Context:* Implement pure `Decimal` cost calculation with round-up-to-integer rules, snapshot rules (in the single function `compute_job_costs()`, §4.2), and locale-independent `es-AR` ARS formatting.
  * *Depends on:* `M2.1`.
  * *Acceptance Criteria:* Unit tests verify:
    * The official numerical example (`$ 659`, `$ 1.318 / $ 1.977 / $ 2.636`) and the quote total `$ 7.118` / discount `790`.
    * Preservation of all six snapshots on edit, and recapture of all six on printer/filament change, with `compute_job_costs()` always receiving the merged state.
    * The pure quote function `compute_quote()` (used later by the PDF service and the quote modal).
    * The maximum-bounds `Integer` test.
    * `compute_job_costs()` returns `None` tier prices for a `FAILED` state.
    * `7118` -> `"$ 7.118"`.
  * The quote example uses the official job (tier `3x` = `1977`), quantity `4`, discount `10` → subtotal `7908`, discount `790`, total `7118` (§4.3). `job_state` is a `JobState` frozen dataclass defined in `services/pricing.py` with no Pydantic dependency (`grams_used: Decimal`, `print_time_minutes: int`, `status: Literal["OK", "FAILED"]`, `printer_id: int`, `filament_id: int`); `M3.3a` builds it from the validated `PrintJobCreate` or from the stored job merged with the update (§4.2). It depends on `M2.1` for the schema bounds used by the maximum-bounds test.
  * *Tests:* the pricing, snapshot, quote and currency-formatter unit tests listed above.
* **M3.2 — Image Storage Service (`storage.py`):**
  * *Read first:* §1.1 *PDF Generation & Image Storage* (images, save order, serving, missing file, orphans).
  * *Context:* Handle local image validation, processing, replacement, removal, and deletion.
  * *Depends on:* `M1.1`, `M1.2a`.
  * *Acceptance Criteria:*
    * Accepts `JPG/PNG/WebP` (Pillow formats `JPEG`, `MPO`, `PNG`, `WEBP`) up to `10 MB`, and rejects HEIC, GIF, BMP, TIFF, and any other format; a separate cheap format check for the modal (§1.1).
    * Follows the §1.1 save order (process outside the transaction → write → commit → delete old; a failed commit deletes the new file).
    * Treats decompression-bomb warnings as errors (`MAX_IMAGE_PIXELS = 50_000_000`) and uses the first frame of animated images.
    * Normalizes color modes (including 16-bit grayscale), applies EXIF orientation, resizes to `1600 px` max, and stores JPEG q85 without metadata.
    * `signed_image_url()` and its verification (§1.1 *Serving*, expired when `now >= exp`).
    * Applies the `keep` / `replace` / `remove` intents.
    * Rejects invalid/unprocessable files with `DomainError` `invalid_image` (field `image`).
    * Deletes old/unused files on replace/remove/delete/error.
    * Logs disk-write errors and lets them propagate; logs a warning but succeeds if deleting an old image file fails.
  * *Tests:* the image unit tests of §7, using `tmp_path`.
* **M3.3a — Print Job Schemas & Service:**
  * *Read first:* §1.1 *Validation Boundary*, *Error Model*; §3.1, §3.2, §4.2.
  * *Context:* Implement the job schemas and the job orchestration service.
  * *Depends on:* `M2.1`, `M3.1`, `M3.2`.
  * *Acceptance Criteria:*
    * `schemas/print_job.py`: `PrintJobCreate` and `PrintJobUpdate` (`extra="forbid"`, the `null` rule of §3.1, aware `printed_at` truncated to minutes).
    * Jobs:
      * Creates and partially updates jobs (status transitions on the merged state; an empty update is a no-op; the `null` rule of §3.1) and deletes jobs + disk images, through a single create/update call that also applies the modal's image intent.
      * `list_jobs(db, status, limit=200)` and `count_jobs(db, status)` *(superseded by D31: `list_jobs(db, filters, sort, page, page_size)`, §5)*, ordered `printed_at DESC, id DESC`.
      * Rejects a future `printed_at`, requires an aware value, and truncates it to minutes.
    * Validation: inactive catalog references raise `DomainError` per §3.2 (printer checked first); `failure_reason` is trimmed and whitespace-only values are rejected on `FAILED` by `validate_job_state()` (same `type`/`loc` on create and update); unknown fields → `extra_forbidden`.
  * *Tests:* the job integration tests of §7; the no-customer-data log test (job-save case).
* **M3.3b — Signed Image Route:**
  * *Read first:* §1.1 *Serving*; §6.
  * *Context:* The only non-UI route, used by thumbnails.
  * *Depends on:* `M3.3a`.
  * *Acceptance Criteria:* `GET /api/v1/jobs/{id}/image` with signed-URL auth, the fixed `Cache-Control`, `404` on a non-current `v`, a missing file, or a deleted job, and the parameter-parsing rules of §6; an unexpected error returns `500` with `{"detail": "Internal server error"}` (§6) through an exception handler on the parent app.
  * *Tests:* the image-route integration tests of §7, including one `500` case.
* **M3.4 — Print Jobs Dashboard List (`/`):**
  * *Read first:* §5 `/` *Job list*, *States*; §1.1 *Serving*.
  * *Context:* Display print jobs, thumbnails, costs/prices, and status filter in NiceGUI.
  * *Depends on:* `M2.2`, `M3.3`.
  * *Acceptance Criteria:*
    * `/` renders jobs by `printed_at DESC, id DESC` from the job service, up to 200, with the *"Mostrando los 200 trabajos más recientes."* note when more exist (§5).
    * Shows snapshot names/labels and thumbnails loaded via signed image URLs, with one placeholder for a job without image or with a missing file, using the `M2.0` formatters.
    * The columns of §5, including *Impresora* (`printer_name_snapshot`) and the D12 failure line on `FAILED` rows; long text wraps per §5 *Text in the job list*; headers and labels from §5 *UI texts*.
    * Filters by **Todos**/`OK`/`FAILED`; reloads keep the filter.
    * Shows the states of §5 in priority order: *"Necesitás al menos…"* when no active printer or filament exists, otherwise the empty state with a **Nueva impresión** button when no jobs match.
    * Thumbnails use `loading="lazy"`.
    * Renders the **Nueva impresión** button and the row actions (**Editar**, **Eliminar**, **Presupuesto PDF** enabled only for `OK`), wired later by `M3.5a`, `M3.5c`, and `M4.2` (disabled until then).
    * Manual: checklist item 7, with a run-log row.
  * *Tests:* UI test (3) of §7.
* **M3.5a — Job Create/Edit Modal & Live Preview (no image):**
  * *Read first:* §5 *New / Edit Job Modal*, *Mutating handlers*, *No double submit*; §4.2; §1.1 *Where errors are shown*.
  * *Context:* Job creation and editing in the dashboard.
  * *Depends on:* `M3.4`.
  * *Acceptance Criteria:*
    * **Live preview:** computes cost and tiers via `pricing.compute_job_costs()` (the same function as the save path), shows `—` while inputs are incomplete or invalid, and `—` for the tiers on `FAILED`.
    * **Inputs:** es-AR numeric parsing with interpreted-value helpers, the duration helper, the grams "¿Quisiste decir…?" hint, the `printed_at` date and time inputs with their parse messages (§5), the defaults of §5, and the selectors with the `M2.0` label builder (duplicates as `(#id)`, unchanged inactive item as `(inactivo)`).
    * Validates and trims the `FAILED` reason.
    * Edit sends only changed fields (`diff_job_form()`); empty selectors and empty optional fields are omitted from the schema input (§5).
    * Success notifications *"Impresión registrada."* (create) and *"Cambios guardados."* (edit); a no-op save shows none.
    * **Snapshots and errors:** preserves or updates snapshots according to the spec, and shows errors in Spanish per §1.1, including the `not_found` message with a list refresh.
    * Mutating handlers use `@require_user`, the in-flight guard (the modal closes before the guard is released), and `run.io_bound` (§5).
    * Manual: checklist items 3 (grams part), 6 (job part), and 8 (double-click part), with a run-log row.
  * *Tests:* the "preview = saved" test; date/time parsing; grams hint; `diff_job_form()`; UI test (4) of §7; UI test (3) extended to assert **Nueva impresión** is enabled once an active printer and filament exist.
* **M3.5b — Job Image Input:**
  * *Read first:* §1.1 *Images* (input methods, pending image state, processing on save); §5 *Optional image*.
  * *Context:* The optional image in the job modal (`ui/image_input.py`).
  * *Depends on:* `M3.5a`.
  * *Acceptance Criteria:*
    * Accepts upload only (including the `on_rejected` message for oversized files and the cheap format check on receipt).
    * Keeps uploaded bytes in memory until save, shows a pending-image preview with **Quitar imagen**, and applies the `keep`/`replace`/`remove` intent only on **Guardar** (**Cancelar** keeps the saved image).
    * Shows the image error message below the upload control.
    * Manual: checklist items 4, 5, and 8 (large-photo part), with a run-log row.
  * *Tests:* intent-to-service mapping (`keep`/`replace`/`remove`, cancel, and **Quitar imagen** on a pending image over a saved one → `remove`) as a unit test of the pure intent helper.
* **M3.5c — Job Delete:**
  * *Read first:* §5 *Row Actions*; §3.2 *Print jobs*.
  * *Context:* Delete with confirmation.
  * *Depends on:* `M3.5a`.
  * *Acceptance Criteria:* deleting requires confirmation (texts of §5 *UI texts*), removes the job and its image, reloads the list, and shows *"Trabajo eliminado."*; a job already deleted in another tab shows the `not_found` message. Manual: checklist item 10, with a run-log row.
  * *Tests:* covered by the job-service delete integration test (`M3.3a`); the UI part (confirmation, stale-tab `not_found`) is checked only by manual item 10.
* **M3.6a — Recalculate with Current Prices: Service (decision D15):**
  * *Read first:* §4.2 *Manual snapshot refresh*, *Single cost function*; §1.1 *Database Sessions*, *Clock*.
  * *Context:* The manual snapshot refresh in the job service, per job and in bulk (#18). Nothing recalculates automatically.
  * *Depends on:* `M3.3a`.
  * *Acceptance Criteria:*
    * `update_job(..., refresh_snapshots=True)` calls the cost step with `existing_job=None`; the check order is unchanged; `PrintJobUpdate` is not changed.
    * `recalculate_jobs(db, status=None) -> int` refreshes every job of the filter in one transaction and returns the count of changed jobs, reusing the same cost step.
    * Inactive items allowed, `FAILED` tiers stay `None`, unchanged jobs not written, one `INFO` line without job text.
  * *Tests:* AC-PRC-06 to AC-PRC-15 as service integration tests (§7 *Jobs*).
* **M3.6b — Recalculate Checkbox in the Job Modal:**
  * *Read first:* §5 *New / Edit Job Modal* (*Recalcular con precios actuales*, *Live preview*, *Unsaved changes*); §5 *UI texts*.
  * *Context:* The edit-only checkbox (#50).
  * *Depends on:* `M3.5b`, `M3.6a`.
  * *Acceptance Criteria:* the checkbox and hint per *UI texts*, unchecked on open, edit only; while checked the preview and the save use current values (`refresh_snapshots=True`); it counts as a change (D17, and it enables **Guardar**, D20); with no other change **Guardar** saves and shows *"Cambios guardados."* only when the job was written; when the values were already current it just closes, with no notify (D20).
  * *Tests:* AC-JOB-45 to AC-JOB-49 as `User` tests (§7 UI test (6)).
  * *Superseded by D23 (#70):* the checkbox is removed; one job is recalculated from its job list row (§5 *Row Actions*, AC-DSH-27 to AC-DSH-37).
* **M3.6c — Recalculate Button in the Job List:**
  * *Read first:* §5 *Job list* (*Recalcular con precios actuales*), *Mutating handlers*, *No double submit*; §5 *UI texts*.
  * *Context:* The bulk button, its confirmation and notify (#51).
  * *Depends on:* `M3.5c`, `M3.6a`.
  * *Acceptance Criteria:* the button is enabled when the current filter has jobs; the confirmation shows the job count of the current filter (all matching jobs, not only 200); **Recalcular** calls `recalculate_jobs(db, status)`, reloads the list keeping the filter and shows the result notify (the changed count, es-AR format); on a service error it closes the confirmation and shows the unexpected-error notify without reloading; it is a mutating handler (`@require_user`, in-flight guard, `run.io_bound`).
  * *Tests:* AC-DSH-18 to AC-DSH-21, AC-DSH-23 and the expired-session half of AC-DSH-22 as `User` tests (§7 UI test (7)); the double-click half of AC-DSH-22 by the in-flight guard unit test and manual item 8.
