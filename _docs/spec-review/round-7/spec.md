# Spec Review — Round 7

**Reviewed:** the changes on branch `spec-printer-column` (PR #3) against `main`, in `spec-v1.8.md` (repo root, 1092 lines) and `_docs/spec/acceptance-cases.md` (382 lines). The changes are the ones listed in the §11 lines l.1090–1091: printer column, D12 failure line, one placeholder, D11 desktop target, quote preview rows and **Otro precio**, success notifications, catalog `activo`/**Desactivar**/empty messages, the §5 *UI texts (canonical)* table with the §1.1 "verbatim" rule, the §8 duplicate-names edge case, and the *(ui)* acceptance rows.
**Owner decisions consulted:** `_docs/spec-review/decisions.md` (D1–D12). D11 (desktop only, from 1280 px) and D12 (60-character failure line, no `notes` in the list) are not reopened. Only how they are written down and wired into tasks and tests is reviewed here.
**Method note:** this reviewer has read-only file tools and could not run `git diff main...HEAD`. The changed text was found from the §11 lines and the brief, then read in full in its context. Line numbers refer to the files as they are on this branch.
**Previous rounds:** r1 (5 high, 15 medium), r2 (3/7), r3 (1/5), r4 (2/4), r5 (1/3), r6 (0/3).

---

## 0. Summary and cut condition

- **No high findings.** None of the changes breaks a product rule, the error model, the §4.4 PDF labels, or an existing acceptance case in a way that forces a guess or a rewrite. Every `ErrorCode` member (7 of 7) has a row in the *UI texts* table. `not_found`, the image error, the login error and the session-expired notify are taken from §1.1 as the table says. **Presupuesto PDF**, **Descargar**, **Guardar**, **Quitar imagen**, **Ir a Catálogos** and **Reactivar** match the labels the acceptance cases already use (AC-QTE-10, AC-QTE-27, AC-AUTH-09, AC-IMG-09, AC-DSH-04, AC-AUTH-16). The quote preview rows match §4.4 exactly (`Descuento (n %)`, `−$ 790`, bold `Total`).
- **7 medium findings, all fixable.** Two are about wiring: the new rules have acceptance cases but no §10 task acceptance criteria or §7 test entries (F-M1, F-M2). Four are about mismatches between the *UI texts* messages and what the schemas actually raise in the UI (F-M3, F-M4, F-M5, F-M7). One is about D11 not being checkable (F-M6).
- **Cut condition (as I read it: zero high findings and every medium fixable from the spec or an existing decision, with no new owner decision needed): met.** I recommend fixing F-M1 to F-M4 in this PR before the owner approves it, because each is a small text edit and three of them change what an implementer would build. F-M5 to F-M7 can also go in this PR or be noted in the target task issues. The repository defines no written cut condition. If the owner's condition is "zero high and zero medium", this PR does not meet it until the fixes are applied.
- **Scorecard (criteria 1–6):** still 12/12 reachable. The changes touch none of the criteria inputs (README, tracker, agents, context files, single command, test suite).

---

## 1. High-impact findings

None.

---

## 2. Medium-impact findings

### F-M1: The new §5 rules are not in the §10 task acceptance criteria, which the issues are built from
- **Type:** gap (hidden scope). **Fixable.**
- **Where:** §10 M1.2a l.813 (only "the `ui/messages.py` skeleton"); M2.0 l.834–841; M2.2 l.850–862; M3.4 l.911–923 (l.917 still says "a placeholder on a missing file" only); M3.5a l.924–936; M3.5c l.947–952; M4.2 l.971–981. Rules they should carry: §1.1 l.56 (verbatim copy of *UI texts*), §5 l.502–503 (printer column, D12 line, one placeholder), l.520 (preview rows, **Otro precio**), l.522 (success notifications), l.530–531 (`activo` badge, **Desactivar**, empty messages).
- **Problem:** `backlog.md` is normative (M0.1 l.768, AC-DOC-10), and `scripts/create_issues.py` builds each issue body from the task's *Acceptance Criteria* and *Tests*. The new rows AC-DSH-15/16/17, AC-CAT-21/22, AC-QTE-29 and AC-ERR-06 are linked from the issues, but the tasks never mention the work. Concrete gaps:
  - D12 says "pure helper in `ui/`, unit-tested", and AC-DSH-16 is tagged `M2.0`, but M2.0's criteria and *Tests* do not list the helper.
  - No task says who copies which *UI texts* rows into `ui/messages.py`.
  - M3.4's placeholder criterion contradicts AC-DSH-17. It covers a missing file only, while the case also covers a job with no image.
  - The estimates were not changed.
- **Fix:** add one line per task:
  - **M1.2a:** "`ui/messages.py` holds the *Validation*, `ErrorCode` and *Unexpected error* rows of §5 *UI texts* verbatim."
  - **M2.0:** "`ui/formatting.py`: `failure_reason` preview helper (first 60 characters + `…`, D12)", plus its unit test in *Tests*.
  - **M2.2:** "`activo` badge + **Desactivar** on active rows; empty messages; success notifications for save/deactivate/reactivate; catalog texts of §5 *UI texts*."
  - **M3.4:** "*Impresora* column (`printer_name_snapshot`); D12 second line on `FAILED` rows; one placeholder for no image **or** a missing file; job-list headers of §5 *UI texts*."
  - **M3.5a:** "success notifications for create/edit; no notification on a no-op save."
  - **M3.5c:** "delete confirmation texts and *"Trabajo eliminado."*"
  - **M4.2a:** "preview rows with the §4.4 labels; tier buttons with prices and **Otro precio**; *"Presupuesto descargado."*"
  - Re-check the M2.0 (1.5 h) and M3.4 (2 h) estimates. The change probably adds about 0.5 h in total, which the ~1.5 h of slack in §10 l.740 can absorb.

### F-M2: The *(ui)* cases have no test vehicle, and 6 of the 10 success notifications have no case
- **Type:** not verifiable. **Fixable.**
- **Where:**
  - §7 *Formatting & parsing* l.597–601 and *UI helpers* l.603: no D12 helper test.
  - §7 *UI tests* l.642: tests (1)–(5) do not cover these screens.
  - §7 *Manual UI Checklist* l.646–657: no item for the printer column, the failure line, the catalog badges, notifications or the 1280 px target.
  - AC-ERR-06 (l.294) covers only *"Impresión registrada."* and the silent no-op. AC-CAT-22 (l.113) covers *"Impresora desactivada."*. There are no cases for *"Cambios guardados."*, *"Trabajo eliminado."*, *"Presupuesto descargado."*, *"Impresora guardada."* / *"Filamento guardado."*, the reactivation messages, or any filament message.
- **Problem:** M3.4's only test is UI test (3), and no manual item names AC-DSH-15/16/17 or AC-CAT-21/22. So a qa-engineer reviewing those PRs has no defined way to close those rows. The §8 duplicate-names edge case (l.694) says it is "covered by the named task's tests or manual run", but neither exists.
- **Fix:**
  - §7 *Formatting & parsing*: add "`failure_reason` preview helper: 20, 60 and 61 characters (the 61-character case gets `…`)".
  - §7 checklist item 7: extend it to "the job list shows the *Impresora* column, a `FAILED` row's reason line, and the placeholder for a job without image".
  - §7 checklist item 6: extend it to "`activo`/**Desactivar** on active rows, the empty message of an empty catalog, and a positive notify after each catalog action".
  - Add a case "edit / delete / PDF / catalog save / reactivate → its *UI texts* notification", split by task (M3.5a, M3.5c, M4.2, M2.2).
  - Mention the duplicate-names default in item 7, or drop "covered by tests" for that line.

### F-M3: An empty selector does not produce `missing`, so the "Elegí una opción." message is unreachable as written
- **Type:** ambiguous (message ↔ error type). **Fixable.**
- **Where:** §5 *UI texts*, *Validation* row l.546 (`missing` → *"Completá este campo."*, selectors *"Elegí una opción."*; `int_type` → *"Ingresá un número válido."*). §1.1 l.40 ("The UI builds the same schema from the form values"). §3.1 l.268 (`printer_id`/`filament_id` are `StrictInt`). AC-JOB-38 (the filament selector starts empty).
- **Problem:** if the modal passes the empty select's value (`None`) to `PrintJobCreate(printer_id=None, …)`, Pydantic raises `int_type`, not `missing`. The user then sees *"Ingresá un número válido."* under the printer selector. The table assumes `missing`, which only happens when the key is left out. No rule tells the implementer which one to do.
- **Fix:** add to §5 *New / Edit Job Modal* l.516: "Empty selectors and empty optional text fields are **omitted** from the schema input (not passed as `None`), so a required one raises `missing`." Also add to the *Validation* row: "`missing` on `printer_id`/`filament_id` → *"Elegí una opción."*". Add a case under M3.5a: "**Guardar** with the filament selector empty → *"Elegí una opción."* under the filament selector."

### F-M4: `unit_price_not_allowed` would be shown under a hidden field
- **Type:** contradiction (§1.1 *Where errors are shown* ↔ §5 quote modal). **Fixable.**
- **Where:** §1.1 l.56 (an error that names a field is shown inline below that field). §5 l.520 and *UI texts* l.541 (the custom price input exists "only for **Otro precio**"). l.546 (`unit_price_not_allowed` → *"El precio unitario solo se usa con Otro precio."*).
- **Problem:** a user picks **Otro precio**, types `1.500`, then switches back to `3x`. If the modal keeps the typed value in the `QuoteRequest`, the schema raises `unit_price_not_allowed` on `unit_price`, and the message goes inline under an input that is not rendered. **Descargar** then fails with no visible error. The new message suggests this path was expected.
- **Fix:** add to §5 l.520: "The modal sends `unit_price` only when the tier is `custom` (a typed custom price is kept in the input but not sent with another tier), so `unit_price_not_allowed` cannot come from the UI; its message stays for completeness." Add a case under M4.2: "type a custom price, switch to `3x`, **Descargar** → PDF with `price_3x`."

### F-M5: The `less_than_equal` message uses "the field's display format", which is not defined for every field
- **Type:** ambiguous. **Fixable.**
- **Where:** *UI texts* l.546 (`le` "in the field's display format, e.g. `5.000,0 g`, `$ 100.000`"). §5 l.465 (display formats). Fields with an upper bound: grams, minutes, watts, wear, price/kg, quantity, discount, custom unit price, and the string fields (string fields use `string_too_long` instead).
- **Problem:** the "display format" of `print_time_minutes` is a duration (`20160` → `336 h`), but the user types minutes. Watts, quantity and discount have no defined display format (`5.000 W`? `1.000`? `100 %`?). `ui/messages.py` also needs a field → formatter map that no section defines, and agents will build it differently in M2.2, M3.5a and M4.2.
- **Fix:** add a small table under the *Validation* row:

  | Field | Message |
  | --- | --- |
  | `grams_used` | `5.000,0 g` |
  | `print_time_minutes` | `20.160 min` |
  | `power_watts` | `5.000 W` |
  | `wear_cost_per_hour` | `$ 100.000` |
  | `price_per_kg` | `$ 2.000.000` |
  | `unit_price` | `$ 300.000.000` |
  | `quantity` | `1.000` |
  | `discount_percent` | `100` |

  Also state that the map lives in `ui/messages.py`. This follows from the input units of §5 *UI texts* (labels `(min)`, `(W)`, `($/h)`, `(%)`).

### F-M6: D11's "from 1280 px" cannot be checked, and the job list has no rule for long text at that width
- **Type:** not verifiable / technical risk (layout). **Fixable.**
- **Where:** §5 l.460 (desktop from 1280 px; narrower windows scroll horizontally). l.502 and l.539 (13 columns). l.538 (row actions as text buttons **Editar**, **Eliminar**, **Presupuesto PDF**). §3.1 (part name up to 150 characters, filament label up to 204, printer name up to 100). D12 (a second line of up to 61 characters in the status cell).
- **Problem:** this does not reopen D11; the problem is only how it is written down. Thirteen columns plus three text buttons per row may not fit in 1280 px. There is no rule for long names, so a 150-character part name with no spaces (the PDF test already uses one) either stretches the table or is cut off arbitrarily. No checklist item or case checks the page at 1280 px, so "desktop from 1280 px" is not verifiable as an acceptance target.
- **Fix:**
  - Add to §5 *Job list*: "Text cells (`Pieza`, `Impresora`, `Filamento`, the D12 line) wrap inside a maximum column width, breaking long words (`overflow-wrap: anywhere`); they are never cut, except the D12 line. At 1280 px the table fits without horizontal scroll."
  - Allow the row actions to be icon buttons with the *UI texts* labels as tooltip and `aria-label`, if they do not fit.
  - Add checklist item 7 (or a new 12th item): "at a 1280 px wide window, a job with a 150-character part name and a 204-character filament label shows every column without horizontal scroll."

### F-M7: The quote preview does not define the `Descuento` row when the discount input is invalid
- **Type:** gap. **Fixable.**
- **Where:** §5 l.520 ("`Descuento (n %)` (only when the discount is `> 0`)"; "the rows that depend on it (and the total) show `—`"). AC-QTE-24 (l.278, only the total). AC-QTE-29 (l.283, valid inputs only).
- **Problem:** with the discount `12,5` or empty, "discount > 0" cannot be evaluated. The `Descuento` row could be hidden, or shown as `Descuento (— %)` with `—`. Implementers and the UI test could pick either.
- **Fix:** add to l.520: "With an invalid or empty discount, the `Descuento` row is shown as `Descuento` with value `—`, and `Total` shows `—`." Extend AC-QTE-24 with that expected row.

---

## 3. Low-impact findings

- **L1:** the *Unexpected error* text (l.548) *"Algo salió mal y no se guardó. Probá de nuevo."* is also what a failed **Descargar**, deactivate or delete would show (§1.1 l.56, AC-ERR-03), and "no se guardó" is wrong for those. Use *"Algo salió mal. Probá de nuevo."*, or add a PDF variant *"No se pudo generar el presupuesto. Probá de nuevo."*.
- **L2:** two descriptions of the quote modal title conflict. §5 l.520 says the modal is "titled with the part name", while *UI texts* l.541 says "Title `Presupuesto PDF` with the part name below it". Reword l.520 to match the table.
- **L3:** §1.1 l.55 still says the Pydantic messages are built "plus a Spanish field label", but the *Validation* row has no `{label}` placeholder and errors are always inline. State that the labels are the form labels of *UI texts* and are not added to inline messages.
- **L4:** the *UI texts* table has no `/login` texts: field labels (`Usuario`, `Contraseña`), the submit button (e.g., **Ingresar**) and the page title. §5 l.497 does not quote them either. Add them to the table.
- **L5:** the status texts are not in the table: the filter options (**Todos**, `OK`, `FAILED`), the status options in the job modal, and the badge texts. §5 l.502/l.504 use `OK`/`FAILED` as is, but the "canonical" table should say so explicitly ("badges and options show `OK` / `FAILED` as is").
- **L6:**
  - §5 l.518–519 still name the row actions **Edit** / **Delete**, and AC-JOB-24 (l.152) says "**Delete**". The canonical labels are **Editar** / **Eliminar**.
  - §2 l.221 still describes `ui/messages.py` as "error code / Pydantic type → Spanish", but it now holds every §5 text.
  - The header l.3 still says "spec-review rounds 1–5".
  - `acceptance-cases.md` l.3–4 still cite "D1–D9", while rows now cite D11/D12.
- **L7:** the new §8 duplicate-names edge case (l.694) is listed among the accepted defaults that D10 approved "as written" (five items). This sixth item is not in `decisions.md`. Record the owner's acceptance when approving the PR, as D11/D12 were, or mention it in the PR description.
- **L8:** the preview hint (l.540) appears "with an input missing", but the preview rule (l.513) shows `—` when an input is "empty or invalid". Say "missing or invalid", or keep the hint for empty inputs only and say so.
- **L9:** **Elegir imagen** (l.538) suggests a plain button, but §1.1 l.87 and M3.5b use `ui.upload`, which renders its own uploader header. Note that the label is set through the installed version's `ui.upload` options (the M1.1c smoke check already records the upload API in `AGENTS.md`).
- **L10:** D11's "phones cannot reach it" (l.460, §8 l.668) is true for the default `HOST` only. §1.2 still allows `HOST=0.0.0.0` with a warning. Add "with the default `HOST`" to l.460, so the text does not look like it removes that option.

---

## 4. Five most likely uncovered edge cases

1. **`failure_reason` with line breaks or leading spaces in the D12 line.** `failure_reason` is a 2000-character `Text` that may contain newlines. Cutting it to 60 characters could keep a `\n` and break the row height, or split an emoji or a combining accent. Default: before cutting, the helper collapses each run of whitespace (including newlines) to one space, cuts at 60 code points, strips trailing spaces, then appends `…`. The unit test includes a two-line reason.
2. **Exactly 60 vs 61 characters.** AC-DSH-16 tests 75 and 20 only. Default: 60 characters show in full with no `…`, and 61 characters show the first 60 plus `…`. Add both lengths to the helper test (see F-M2).
3. **A no-op catalog action from a stale tab.** Tab A deactivates a printer that tab B has already deactivated. The service is idempotent (§3.2), and the UI shows *"Impresora desactivada."* anyway. Default: accept it (no error, same notify) and say so in §8 *Accepted edge cases*. The alternative is to reload the table without a notification.
4. **A short viewport height at 1280 px wide** (e.g., 1280×720 laptops with browser chrome). The job modal has 11 fields, the preview, and an image preview, so **Guardar** may fall below the fold. Default: the modal body scrolls, and the **Cancelar** / **Guardar** row stays fixed at the bottom of the dialog.
5. **A success notification after a save, followed by a failed list reload.** The save commits, the positive notify shows, and then `list_jobs()` raises (e.g., the database is locked past `timeout=30`). The user sees a success notify and then a generic error, and may save again and create a duplicate. Default: the success notify is shown only after the reload succeeds. If the reload fails, show *"Se guardó, pero no se pudo actualizar la lista. Recargá la página."* and do not reopen the modal.

---

Round: 7
High: 0 (fixable 0, owner 0)
Medium: 7
Same as last round: no
File: _docs/spec-review/round-7/spec.md
