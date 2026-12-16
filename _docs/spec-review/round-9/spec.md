# Spec review, round 9 (PR #100, issue #91: D26, D27, D28)

Scope: only the changes for D26 (filament lines), D27 (supplies) and D28 (quote notes, selected supplies, PDF `Filamentos` row). The owner decisions and the "PM defaults for D26 / D27" in `decisions.md` are not re-raised.

Files read: `_docs/spec-review/decisions.md` (D26-D28), `_docs/spec/pricing-and-pdf.md`, `data-model.md`, `ui.md`, `ui-texts-and-routes.md`, `architecture-validation.md`, `architecture-config-repo.md` (§1.3), `architecture-auth-images.md` (*Missing glyphs*), `scope.md`, `index.md`, `testing.md`, and the acceptance files `f04`, `f05`, `f06`, `f07`, `f11`, `f17` (the D26-D28 rows).

## Arithmetic check of §4.3 E1-E9

`N = Σ g_i·p_i·60 + W·min·kWh + min·wear·1000`, `production_cost = ceil(N / 60000)`.

| # | Recomputed | Spec | OK |
| --- | --- | --- | --- |
| E1 | 32.640.000 + 1.260.000 + 5.600.000 = 39.500.000 -> 658,33 -> 659; 1318 / 1977 / 2636 | same | yes |
| E2 | + 10,5·35.000·60 = 22.050.000 -> 61.550.000 -> 1025,83 -> 1026; 2052 / 3078 / 4104; 37,7 g; ceil(544) = 544, ceil(367,5) = 368 | same | yes |
| E3 | 0,5·1000·60 = 30.000 twice -> 60.000 -> 1; ceil(0,5) = 1 per line | same | arithmetic yes, **inputs invalid** (B2) |
| E4 | 2·150 + 500 = 800; 1459; 1318+800 = 2118, 2777, 3436; 2777·4 = 11.108; ·0,9 = 9997,2 -> 9998; 1110 | same | yes |
| E5 | 1026 + 800 = 1826; 2852 / 3878 / 4904 | same | yes |
| E6 | 659 / 800 / 1459, tiers `None` | same | yes |
| E7 | 27,2·30.000·60 = 48.960.000; 300·56·200 = 3.360.000; 56·200·1000 = 11.200.000 -> 63.520.000 -> 1058,67 -> 1059; 2·200 + 500 = 900; 1959; 2118+900 = 3018, 3177+900 = 4077, 4236+900 = 5136 | same | yes |
| E8 | 0 + 100; tiers 100 | same | yes |
| E9 | 16·5·2.000.000 = 160.000.000; 10 kW·336 h·10.000 = 33.600.000; 336·100.000 = 33.600.000 -> 227.200.000; 10·100·1.000.000 = 1.000.000.000; 4·227.200.000 + 1e9 = 1.908.800.000 < 2.147.483.647 | same | yes |

AC-PRC-27 (`3·150 + 500 = 950`) and AC-QTE-31 are also right. Supplies are added after the multiplication everywhere (§4.1, `data-model.md` tier columns, E4-E9). `FAILED` jobs get `total_cost` over every line and tiers `None` in §4.1, §4.2, E6, AC-PRC-21 and AC-DSH-63.

## Blocking (high)

### B1. Migrations `0002` / `0004` can delete every filament line through `ON DELETE CASCADE` (technical risk, fixable)
*File:* `data-model.md` §3.1 *Migrations*; `architecture-config-repo.md` §1.3 (`render_as_batch=True`, `PRAGMA foreign_keys=ON` listener).

`0002` creates `print_job_filaments` (FK `print_jobs.id ON DELETE CASCADE`), copies the lines, and **then** drops four `print_jobs` columns. On SQLite, `DROP COLUMN` is refused for a column in a foreign key (`filament_id`), so Alembic batch mode recreates the table: it creates `_alembic_tmp_print_jobs`, copies the rows, runs `DROP TABLE print_jobs` and renames. With `PRAGMA foreign_keys=ON`, which the engine listener sets on every connection, `DROP TABLE` runs an implicit `DELETE FROM print_jobs` that **fires the cascade**, so every line copied a moment earlier is deleted. `0004` has the same risk: it adds `supplies_cost` / `total_cost` as `NOT NULL` with values computed from existing rows, which on SQLite means add nullable, `UPDATE`, then a batch alter to `NOT NULL`, i.e. another table recreate that wipes `print_job_filaments` again. The spec's promise that "existing jobs keep their costs" holds for the `print_jobs` columns, but a job with no filament line breaks every reader (`filament_summary`, the PDF, the edit modal).

*Fix:* state the migration procedure in §3.1 *Migrations*. Either (a) `migrate()` runs with `PRAGMA foreign_keys=OFF`, set on the connection **before** the transaction begins because SQLite ignores the pragma inside a transaction, then runs `PRAGMA foreign_key_check` (which must return no rows) and turns the pragma back on; or (b) order `0002` so the `print_jobs` recreate runs before the child table exists: read the four columns into the new table's rows first, then recreate `print_jobs`, then create `print_job_filaments` from a temporary table. Also say how `0004` adds `total_cost` (`server_default="0"` + `UPDATE`, with no recreate after child tables exist, or under (a)). Extend AC-DB-10 / AC-DB-11 so they run through the real `migrate()` with the FK listener active and assert the **line count** after head (one line per job), not only the job columns.

### B2. E3 / AC-PRC-18 uses a printer of `0` W, which is invalid (contradiction, fixable)
*File:* `pricing-and-pdf.md` §4.3 E3; `acceptance/f05-pricing-snapshots.md` AC-PRC-18; `acceptance/f07-dashboard-list.md` AC-DSH-59.

`printers.power_watts` is `1`-`10000` (§3.1), so the E3 printer cannot be created, and AC-PRC-18's "Create" cannot run. E3 also does not give `DEFAULT_KWH_COST`, which matters once the power is above 0.

*Fix:* E3 = printer `1` W, wear `0`, `DEFAULT_KWH_COST=0`, `1` min, two filaments at `$ 1.000/kg`, `0,5` g each. Then `N = 30.000 + 30.000 + 1·1·0 + 0 = 60.000` -> `production_cost 1` (unchanged result). Update AC-PRC-18 and AC-DSH-59 the same way.

### B3. AC-CAT-33 contradicts itself on the supply select order (contradiction, fixable)
*File:* `acceptance/f04-catalogs.md` AC-CAT-33.

The case says the catalog order is `Caja`, `Iman`, `imán`, then says the job modal select shows `"Iman (#1)"`, `"imán (#2)"`, `"Caja"` "(in catalog order)". `ui.md` §5 *Insumos section* says the options are "the active supplies in catalog order", so the expected select is `"Caja"`, `"Iman (#1)"`, `"imán (#2)"`, `Otro`.

*Fix:* change the expected select to `"Caja"`, `"Iman (#1)"`, `"imán (#2)"`, then `Otro`.

### B4. "Single page at maximum input lengths" now contradicts §4.4 (contradiction, fixable)
*File:* `scope.md` *Definition of Done* (quote PDF item: "a single page at maximum input lengths"); `index.md` MVP criterion 4 ("on a single page without notes or supplies"); `pricing-and-pdf.md` §4.4 *Single page*.

§4.4 now allows a second page for notes, selected supplies **or** a `Filamentos` value of up to 16 distinct materials (16 × 50 + 15 × 2 = 830 characters). With 16 materials and no notes or supplies, the maximum inputs can still take two pages, so the DoD ("at maximum input lengths") and index criterion 4 ("without notes or supplies") both promise one page where §4.4 does not. A tester cannot tell which rule to check.

*Fix:* use §4.4's wording in both places: "a single page with the §4.4 *Single page* inputs (four distinct materials, no notes, no selected supplies); longer content may take more pages and is never cut". Add one AC (see S6) with 16 distinct 50-character materials plus 2000-character notes: the PDF has ≥ 1 page and the full text is extractable with `pypdf`.

## Should-fix (medium)

### S1. Full replacement of lines: SQLAlchemy flush order against the unique constraints, and supply-line id stability (technical risk, fixable)
*File:* `data-model.md` §3.1 `print_job_filaments` / `print_job_supplies` *Input* ("a full replacement when sent"); `pricing-and-pdf.md` §4.4 `supply_line_ids`.

If the service replaces the collection (new ORM objects plus `delete-orphan`), the SQLAlchemy unit of work emits the INSERTs before the DELETEs. Re-inserting `(print_job_id, position)`, or the same `(print_job_id, filament_id)`, then hits the named unique constraints with an `IntegrityError` on a plain grams edit. If the service updates rows in place instead, swapping two lines' order (allowed, AC-PRC-25) breaks `(print_job_id, position)` mid-flush. The choice also decides whether supply-line ids survive an edit: D28 selects by id, so with delete-and-insert any supplies edit in another tab (even a quantity change) silently drops **every** selected supply from an open quote, while AC-QTE-38 only covers removing a line.

*Fix:* specify the write: e.g. "delete the job's old lines and `flush()`, then insert the new ones (new ids)", or "update in place matched by `filament_id` / `supply_id` (Otro by position), after first moving positions to a temporary offset". State the resulting id rule for D28 ("a supplies edit gives new line ids, so an open quote modal drops its selection; accepted edge case") and add a test for an edit that only swaps two lines' order.

### S2. Migrated jobs take material, color and brand from the current catalog, so the PDF `Filamentos` row can rewrite history (gap, fixable)
*File:* `data-model.md` §3.1 *Migrations*; `pricing-and-pdf.md` §4.4 *Filamentos row*; `scope.md` *Accepted edge cases*.

For a job migrated by `0002`, `filament_material_snapshot` comes from the filament's **current** row, while `filament_label_snapshot` is historical. If a filament's material was edited after the job (e.g. `PLA` -> `PLA+`), the list still shows `PLA Negro (Grilon3)` but the quote PDF, which before D28 showed the label snapshot, now shows `PLA+`. That breaks "editing a catalog item never rewrites the history of existing jobs" (§3.1). It is unavoidable without parsing the label, but it is not stated.

*Fix:* add an accepted edge case to `scope.md` ("jobs migrated by `0002` take material, color and brand from the catalog row at migration time; the PDF `Filamentos` row and the filament info dialog show those values"), and name it in AC-DB-10.

### S3. `supply_line_ids` error types are not specified, so AC-QTE-37 is not verifiable (not verifiable, fixable)
*File:* `pricing-and-pdf.md` §4.4 `QuoteRequest` `supply_line_ids`; `acceptance/f11-quotes-pdf.md` AC-QTE-37.

"Strict integers, at most `10`, no repeats" is specified, but AC-QTE-37 only says "rejected". Pydantic gives `too_long` and `int_type` for the first two. "No repeats" needs a custom validator with no type named.

*Fix:* `list[StrictInt]` with `Field(max_length=10)` -> `too_long`; `"3"` -> `int_type`; a repeat -> `PydanticCustomError("duplicate_supply_line", ...)` on `supply_line_ids` (or dedupe silently, keeping the first occurrence; pick one). Put the types in AC-QTE-37. The UI never sends them, so no Spanish text is needed beyond the generic fallback.

### S4. The `{le}` map has two values for `quantity` (ambiguous, fixable)
*File:* `ui-texts-and-routes.md`, the paragraph after the *UI texts* table ("`quantity` `1.000` (quote) and `100` (supply line)").

The map is described as keyed by field name, and both fields are named `quantity`. An engineer has to invent the lookup.

*Fix:* key the map by the error `loc` tail: `("supplies", i, "quantity")` -> `100`, plain `quantity` -> `1.000` (or key it by `(form, field)`). Say so in the text and in AC-JOB-68.

### S5. The job-modal preview hint does not mention supplies (gap, fixable)
*File:* `ui-texts-and-routes.md` *Job modal* ("`Completá impresora, filamento, gramos y minutos para ver el costo.`"); `ui.md` §5 *Live preview*.

An empty supply quantity, or an `Otro` line without a name or cost, now also turns the preview to `—`, but the hint names only the printer, filament, grams and minutes, so it points the user at the wrong inputs.

*Fix (Spanish, matching the existing voseo):* *"Completá impresora, filamentos, gramos, minutos e insumos para ver el costo."*, or keep the current text and show it only when a production input is missing, with a second hint for supplies: *"Completá los datos de los insumos para ver el costo."*

### S6. Rules without an acceptance case (not verifiable, fixable)
*File:* `acceptance/f11-quotes-pdf.md`, `acceptance/f16-logging-privacy.md`.

- Quote modal preview rows `Notas` and `Insumos utilizados` (shown only when they will be in the PDF; supplies comma-separated), *"Máximo 2000 caracteres."* under `Notas (opcional)` at 2001 characters, and unchecking **Incluir insumos** sending `supply_line_ids = []`: `ui.md` §5 *Quote PDF* has no AC for any of them (AC-QTE-35 covers only the defaults).
- A PDF with 2000-character notes (one word with no spaces, plus line breaks) and 16 materials: never cut, may span two pages (§4.4).
- Privacy: AC-LOG-01's markers do not include the quote `notes` or the supply names (`supplies.name`, the `Otro` name), which are customer text now written into the PDF and the job.
- The `too_short` / `too_long` messages under the section title (`architecture-validation.md` *Line-indexed errors*) and check-order step (4) (a supply error after a filament error) have no case.

*Fix:* add one AC per bullet (AC-QTE-39 to AC-QTE-41, an AC-LOG-01 marker extension, one AC-JOB row).

### S7. Accepted edge cases for D26-D28 are missing from `scope.md` (gap, fixable)
*File:* `scope.md` *Accepted edge cases*.

The list has no entry for: a quote modal left open while another tab edits the job's supplies (S1); two `Otro` lines with the same name, which look the same in the quote checkboxes, the PDF list and the supplies dialog; migrated materials (S2); and an inactive supply on a stored line that the user switches away from in the modal, which then is no longer an option for that line (see edge case 5 below).

*Fix:* add one short bullet each, with the task number (#93, #97, #99).

### S8. The quote modal now holds up to 2000 characters of notes but is not guarded by D17 (owner decision)
*File:* `ui.md` §5 *Unsaved changes* ("not the quote modal ... which keep closing on outside click / Esc").

Before D28 the quote modal held a few short fields; now an outside click or Esc throws away typed notes with no confirmation. D17 itself is not re-raised: it lists the catalog and job modals, and the quote modal's exclusion was a §5 choice made before D28.

*Fix (owner):* keep it as is (add it to the accepted edge cases), or apply `guard_unsaved_changes()` to the quote modal when `Notas` is not empty.

## Nits (low)

- `pricing-and-pdf.md` §4.2 *FAILED → OK*: says "`production_cost` and `price_2x/3x/4x` are recalculated"; add `supplies_cost` and `total_cost`, as in *OK → FAILED with reason*.
- `pricing-and-pdf.md` §4.1: "Rounding happens **only** on `production_cost` and quote `total`" sits next to the per-line display ceiling and the supply `unit_cost` input rounding. Add "(display-only and input rounding aside)".
- `pricing-and-pdf.md` §4.3 E1: "Also every job migrated by `0002`-`0004`" reads as if every migrated job costs `659`. Write "a migrated job keeps its stored values (as E1 for the official job)".
- `acceptance/f05` AC-PRC-22: "`recalculate_jobs` returns the changed count". Write `1`.
- `ui.md` §5 *Unsaved changes* / *Edit sends only changes*: after `Otro` -> catalog supply, the hidden `Nombre` / `Costo unitario` text is kept. Say whether it still counts for `is_dirty()` (it should not, since it is not sent).
- `ui.md` §5 *Quote PDF*: re-checking **Incluir insumos** after unchecking some lines. D28 says "checking it shows every line checked", so each check resets to all checked. Say it explicitly.
- `pricing-and-pdf.md` §4.3 E9 / AC-PRC-03: 16 lines need 16 **distinct** active filaments (unique `(print_job_id, filament_id)`). Mention it so the fixture builds 16 catalog rows.
- `ui.md` §5 *Quote PDF*: the preview shows `Insumos utilizados` comma-separated while the PDF uses bullets. This is intentional and fine; a one-word note ("preview only") avoids a "fix".
- Spanish texts are consistent with the existing ones (voseo, *"Ese … ya está en otra línea."* mirrors the inactive messages, `Costo unitario ($)` mirrors `Precio unitario ($)`); only the preview hint (S5) is out of step.

## Checks that passed

- Snapshot rules (D15, D23): the production group is kept only while the printer and the **set** of filament ids are unchanged; catalog supply lines are keyed by `supply_id`; `Otro` lines are never recaptured; the groups are independent; refresh = `existing_job=None` with `Otro` lines taken from the stored job; the no-op compare covers job columns and every line; the bulk run reads each supply row once. All of this is consistent across `pricing-and-pdf.md` §4.2, `data-model.md`, `ui.md` *Live preview* and AC-PRC-22 / 25-28 / AC-DSH-69.
- D28 PDF: `Fecha` is the generation date (§4.4, AC-QTE-34); `Filamentos` holds distinct materials under `sort_key()`, first text kept, `", "`-joined, in line order (§4.4, `material_types()`, AC-QTE-33); optional `Notas`; `Insumos utilizados` shows names only, in `position` order; stale ids are dropped (AC-QTE-38); prices are unchanged (AC-QTE-31/32/36).
- Migrations keep pricing: label and price snapshots are copied, the job columns (`production_cost`, tiers, `updated_at`) are untouched, and `0004` sets `supplies_cost = 0`, `total_cost = production_cost` (AC-DB-10/11). This holds only if B1 is solved.
- §1.3 integer range: `price_4x` 1.908.800.000 fits.

## Five likely edge cases the spec does not cover

1. **Quote modal open while the job's supplies are edited elsewhere:** depending on S1, a quantity-only edit may give every line a new id, and the PDF then silently drops all selected supplies with no notice to the user.
2. **Migrated job whose filament material was edited after the job:** the list label shows the old material and the PDF `Filamentos` row shows the current one (S2).
3. **Two `Otro` lines with the same name (allowed):** the quote checkboxes are indistinguishable, and the PDF `Insumos utilizados` list prints the name twice. Is it deduplicated like `Filamentos`?
4. **Notes made of line breaks only, `\r\n` from the browser, or a long run of blank lines:** trimming removes the outer ones, but the inner blank lines are kept and can push a heading to the foot of a page with its text on the next page (no keep-together rule). Notes with emoji go into the missing-glyph count with no case for it.
5. **Inactive stored supply or filament switched away from and back within one edit:** each line's select lists "that line's own current item". Once the line changes to another option (or `Otro`), it is unspecified whether the inactive original stays in the options, so the user may be unable to undo the change without **Cancelar**. The same applies when lines are removed and re-added, since the stored item is not "that line's" any more.

Round: 9
High: 4 (fixable 4, owner 0)
Medium: 8
Same as last round: no
File: _docs/spec-review/round-9/spec.md
