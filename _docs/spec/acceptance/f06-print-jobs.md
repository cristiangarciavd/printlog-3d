Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F6. Print jobs: create, edit, delete — §3.1, §3.2, §4.2, §5

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-JOB-01 | M3.3a | Clock at 14:37:52 local | Create job without `printed_at` | `printed_at` = 14:37 local (stored UTC); `created_at` and `updated_at` set | §3.1 |
| AC-JOB-02 | M2.1, M3.3a | Job schema | `grams_used` `27.3` (float) / `27.19` / `0.01` / `4999.91` / `5000.01` / `0` / `-0.5` / `NaN` | `27.3` / `27.2` / `0.1` / `5000.0` valid; `5000.1` → `less_than_equal`; `0` and `-0.5` → `greater_than`; `NaN` → `finite_number` | §1.1, §3.1 |
| AC-JOB-03 | M3.3a | Job schema | `print_time_minutes` `0` / `20161` / `20160` / `"56"` | `0`, `20161` rejected; `20160` valid; `"56"` rejected (strict int) | §3.1 |
| AC-JOB-04 | M3.3a | Job schema | `part_name` `"  Engranaje  "` / 151 chars | `"Engranaje"` / `string_too_long` | §3.1 |
| AC-JOB-05 | M3.3a | Create | `status FAILED` with `failure_reason` omitted, or `"   "` | `failure_reason_required` on `failure_reason`, same type/loc on create and update | §1.1, §4.2 |
| AC-JOB-06 | M3.3a | Create | `FAILED` with `"  warping  "` | Stored `"warping"`; tiers `None` | §4.2 |
| AC-JOB-07 | M3.3a | Create | `OK` with `failure_reason "x"` | `failure_reason` stored `None` | §3.1 |
| AC-JOB-08 | M3.3a | OK job | Patch only `status=FAILED` | `failure_reason_required`; nothing changes | §4.2 |
| AC-JOB-09 | M3.3a | OK job | Patch `status=FAILED`, reason `" capa "` | Reason `"capa"`; `production_cost` recalculated with preserved snapshots; tiers `None` | §4.2 |
| AC-JOB-10 | M3.3a | FAILED job | Patch `status=OK` with reason `"x"` | `failure_reason None`; cost and tiers recalculated | §4.2 |
| AC-JOB-11 | M3.3a | Any job | Empty patch `{}` | No change; `updated_at` unchanged | §7, M3.3a |
| AC-JOB-12 | M3.3a | Job schema | Naive `printed_at` | `timezone_aware` | §1.2 |
| AC-JOB-13 | M3.3a | Create or patch | `printed_at = null` | Rejected (`missing`) on both | §3.1 |
| AC-JOB-14 | M3.3a | Clock 10:30:45 | `printed_at` 10:30:59 / 10:31:00 | 10:30:59 is truncated to 10:30 and accepted; 10:31 → `printed_at_in_future` | §1.2, §3.1 |
| AC-JOB-15 | M3.3a, M3.5a | No printer `999` | Create with `printer_id=999` | `NotFoundError` with `loc "printer_id"`; shown inline under the printer select | §1.1, §3.2 |
| AC-JOB-16 | M3.3a | Inactive printer | Create a job with it | `DomainError inactive_printer` (field `printer_id`); same for filament: `inactive_filament` (field `filament_id`) | §1.1, §3.2 |
| AC-JOB-17 | M3.3a | Job whose printer is now inactive | Edit only `grams_used` | Allowed; all six snapshots preserved; costs recalculated from them | §3.2, §4.2 |
| AC-JOB-18 | M3.3a | Job whose printer is now inactive and was edited in the catalog | Edit changing only `filament_id` to an active filament | Allowed; all six snapshots recaptured, including the inactive printer's current values and the current `DEFAULT_KWH_COST` (and the same with printer and filament swapped) | §4.2 |
| AC-JOB-19 | M3.3a | Existing job | Change `printer_id` to another active printer | All six snapshots recaptured; costs recalculated | §4.2 |
| AC-JOB-20 | M3.3a | Existing job | Change `printer_id` to another inactive printer | `inactive_printer` | §3.2 |
| AC-JOB-21 | M3.3a | Filament price and `DEFAULT_KWH_COST` changed after the job was saved | Edit only `print_time_minutes` | Old snapshots used for the new cost | §4.2 |
| AC-JOB-22 | M3.3a | Job schema | Unknown field `production_cost`; `printer_id` `"1"` or `1.0` | `extra_forbidden`; strict-int rejection | §1.1, §3.1 |
| AC-JOB-23 | M3.3a | Job with notes | Create with notes `"   "`; patch with `notes=""` or `notes=null` | Stored `None`; notes cleared | §3.1 |
| AC-JOB-24 | M3.5c | Job with image | **Eliminar**, then confirm | Row deleted, then image file removed; list reloads keeping the filter. Cancelling the confirmation changes nothing. (UI part checked by manual item 10; the service part by the `M3.3a` delete integration test) | §3.2, §5, M3.5c *Tests* |
| AC-JOB-25 | M3.3a | Job with image whose file cannot be deleted | Delete | Row deleted; one WARNING; operation succeeds | §1.1 |
| AC-JOB-26 | M3.5a, M3.5c | Job deleted in tab A | Tab B saves an edit of it, or deletes it | *"Este elemento ya no existe. Se actualizó la lista."*; modal closes; list reloads (the delete part is checked by manual item 10) | §1.1, M3.5c *Tests* |
| AC-JOB-27 | M3.1, M3.3a | Create / edit same items / edit changed item | Compare `compute_job_costs()` output with the persisted values | Equal in all three scenarios | §4.2, §7 |
| AC-JOB-28 | M3.5a | Job modal | Grams field empty or `27.32` | Every preview value shows `—` | §5 |
| AC-JOB-29 | M3.5a | Job modal, valid inputs | Double-click **Guardar** quickly | Exactly one job is created; the modal closes before the guard is released | §5 |
| AC-JOB-30 | M3.5a | Editing a job whose printer is inactive | Open the edit modal | Printer selector shows the current printer marked `(inactivo)`; other inactive printers are absent | §3.2 |
| AC-JOB-31 | M3.3a | Job schema | `notes` / `failure_reason` of 2000 chars / 2001 chars (after trimming) | Valid / `string_too_long` | §3.1 |
| AC-JOB-32 | M3.3a | `PrintJobUpdate` | `part_name`, `status`, `grams_used`, `printer_id`, or `printed_at` set to `null` | Rejected (`missing`) on that field; `notes: null` and `failure_reason: null` are accepted | §3.1 |
| AC-JOB-33 | M3.3a | Printer `999` missing and filament inactive; or both inactive | Create | Only the printer error is raised (`NotFoundError` `printer_id` / `inactive_printer`) | §1.1 |
| AC-JOB-34 | M3.5a, #58 | Edit modal of an existing job | Open it and change nothing (image intent `keep`); then change a text to one that parses to the stored value (grams `27,2` → `27,20`) and **Guardar** | Unchanged: **Guardar** disabled (D20). Same-value change: the modal closes, no service call, `updated_at` unchanged, no notify | §5 (D20) |
| AC-JOB-35 | M3.5a | Edit modal | Change only grams, then **Guardar** | `diff_job_form()` builds a `PrintJobUpdate` with only `grams_used` | §5 |
| AC-JOB-36 | M3.5a | Modal open; printer deactivated in another tab | **Guardar** a new job with it | `inactive_printer` message inline under the printer select; modal stays open | §1.1 |
| AC-JOB-37 | M3.5a | Job modal, valid inputs, status `FAILED` | View preview | `production_cost` shown; `2x/3x/4x` show `—` | §5 |
| AC-JOB-38 | M3.5a | One active printer, two active filaments | Open **Nueva impresión** | Printer preselected; filament empty; status `OK`; date = today in `TIMEZONE` (no time input, D22) | §5 *Defaults* |
| AC-JOB-39 | M3.3a | Job schema | `part_name "   "` | `string_too_short` | §3.1 |
| AC-JOB-40 | M3.5a | Job modal | Switch status to `FAILED`, type a reason, switch back to `OK`, save | Saved `OK` with `failure_reason None` | §3.1, §4.2 |
| AC-JOB-41 *(D22)* | M3.5a, #69 | Job modal, clock `14/12/2026 10:30` local | Date `15/12/2026`, **Guardar**; then date `14/12/2026`, **Guardar** | Tomorrow: *`printed_at_in_future`* message shown **below the date input**; modal stays open; nothing saved. Today: saved with `printed_at` = 00:00 local (`2026-12-14T03:00Z` in Mendoza) | §5 *Printed date* |
| AC-JOB-42 *(r3)* | M3.3a | Jobs #1..#5 exist (SQLite) | Delete #5, then create a new job | The new job gets id `6`, not `5` (`sqlite_autoincrement`); an edit from a stale tab of #5 gets `not_found` | §3.1 *print_jobs* |
| AC-JOB-43 *(ui)* | M3.5a | Two active filaments, job modal open on create | **Guardar** with the filament selector empty | *"Elegí una opción."* under the filament selector (the field is omitted, so the error is `missing`); nothing is saved | §5 *Empty inputs* |
| AC-JOB-44 *(ui)* | M3.5a | Job modal open | Outside click, Esc, or **Cancelar**, with a changed field (or a pending image); then with no changes | With changes: the modal stays open and *"¿Descartar los cambios?"* appears; with no changes: closes at once | §5 *Unsaved changes* (D17) |
| AC-JOB-45 *(ui; superseded by D23, #70: the checkbox is removed, see AC-DSH-27 to AC-DSH-37)* | M3.6b | A saved job | Open the edit modal; open the create modal | Edit: checkbox **Recalcular con precios actuales**, unchecked, with the hint *"Usa los valores actuales de la impresora, el filamento y el costo del kWh."*; **Guardar** disabled until the box is checked (or another field changes) and disabled again when it is unchecked (D20, #58); create: no checkbox | §5 *New / Edit Job Modal* (D15) |
| AC-JOB-46 *(ui; superseded by D23, #70: the checkbox is removed, see AC-DSH-27 to AC-DSH-37)* | M3.6b | AC-PRC-01's job (`659`), then its filament price changed to `30000` | Open the edit modal, check the box, uncheck it | Preview `659` / `1.318 / 1.977 / 2.636`; checked: `931` / `1.862 / 2.793 / 3.724` (current filament price); unchecked again: `659` | §5 *Live preview* (D15) |
| AC-JOB-47 *(ui; superseded by D23, #70: the checkbox is removed, see AC-DSH-27 to AC-DSH-37)* | M3.6b | AC-JOB-46's job | Check the box, change nothing else, **Guardar** | `update_job(..., refresh_snapshots=True)` is called; the list shows `$ 931`; *"Cambios guardados."*. Then reopen it (values now current), check the box, **Guardar**: the modal closes, nothing is written (`updated_at` unchanged), no notify | §5 (D15, D20) |
| AC-JOB-48 *(ui; superseded by D23, #70: the checkbox is removed, see AC-DSH-27 to AC-DSH-37)* | M3.6b | AC-JOB-46's job | Check the box and change the minutes to `112`, **Guardar** | One save: minutes `112` and the current values (with no catalog change in between, the preview and the list show the same cost) | §5 (D15) |
| AC-JOB-49 *(ui; superseded by D23, #70: the checkbox is removed, see AC-DSH-27 to AC-DSH-37)* | M3.6b | Edit modal open | Check the box, then outside click / Esc / **Cancelar**; then uncheck it and close | Checked: *"¿Descartar los cambios?"*; unchecked again: closes at once, nothing saved | §5 *Unsaved changes* (D15, D17) |
| AC-JOB-50 *(ui)* | M3.5a, #58 | A saved job (with or without an image) | Open **Editar**; change any input, then set it back to the exact opening text; choose an image, **Quitar imagen**; save with inline errors or a failed save; open **Nueva impresión** | Edit: **Guardar** disabled on open (also with a saved image or an inactive printer / filament), enabled by any change, disabled again when every text is back to its opening text; choosing an image, or **Quitar imagen** on a saved image, enables it; on a job without a saved image, choose then **Quitar imagen** disables it again; a rejected upload does not enable it; it stays disabled while a save is in flight and is enabled again after inline errors or a failed save; every new opening of **Editar** starts disabled. Create: **Guardar** always enabled | §5 *Edit sends only changes* (D20) |
