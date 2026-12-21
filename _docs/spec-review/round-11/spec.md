# Spec review, round 11 (D31: paging, filters, sorting, tabs, migration 0008)

Scope: the changes of PR #135 (branch `task-134-d31-spec`) only: `decisions.md` D31 and its 16 defaults, `ui.md` §5 (job list, `/catalogs`), `data-model.md` §3.1 (`part_name_key`, indexes, `0008`), `pricing-and-pdf.md` §4.2 *Bulk*, `scope.md`, `testing.md`, `ui-texts-and-routes.md`, `acceptance-cases.md`, and the new or changed cases in `f04`, `f05`, `f07`, `f17`. D1-D30 are not re-raised. The owner decisions inside D31 (page sizes `10 / 5 / 15 / 15`, three tabs) are taken as given.

## High

### H1. The DoD still has the 200-job list limit (contradiction, fixable)
`scope.md` *Definition of Done*, the print-jobs line, now says "paged (`10` per page by default)" and, at its end, still lists "`printed_at` ordering, **200-job list limit**, empty-state …" among the rules that must hold. D31 removes the cap (`ui.md` §5 *Paging, filters and sort*; AC-DSH-02 / 03 superseded). An MVP criterion that demands a removed rule cannot be checked.
**Fix:** replace "200-job list limit" with "paging, filter and sort" (or drop it, since the line already lists paging earlier).

### H2. Migration `0008` does not say it keeps AUTOINCREMENT, and its test does not check the batch recreate (gap / technical risk, fixable)
`data-model.md` §3.1 `0008` says the `NOT NULL` step runs in batch mode and "under the *Foreign keys during migrations* rule", but:
- it does not say the batch block keeps `sqlite_autoincrement` (batch `table_kwargs`) and restores the `sqlite_sequence` value, as `0002` and `0007` do. Without it a recreated `print_jobs` resets the counter and a deleted job's id can be reused (AC-JOB-42 breaks after an upgrade);
- the list of batch-recreating migrations in *Foreign keys during migrations* (`0002, 0006, 0007`) and the sentence "both batch blocks of `0007` keep `sqlite_autoincrement`…" were not extended to `0008`;
- `downgrade()` drops a column, which is a second batch recreate of `print_jobs` with the same two hazards (cascade delete of every filament / supply line with foreign keys on, counter reset). The spec only says the developer `alembic` command "turns the pragma off before **upgrading**";
- AC-DB-20 checks the key values, the indexes and `updated_at`, but not that the filament and supply lines survive, that `PRAGMA foreign_key_check` is empty, that `sqlite_sequence` keeps its value (a new job after the upgrade gets an id above a deleted one), or that no `server_default` remains (AC-DB-01's `compare_metadata` does not see it).
**Fix:** in §3.1 `0008`, add "the batch block keeps `sqlite_autoincrement` and restores the `sqlite_sequence` value like `0002` / `0007`; `downgrade()` does the same and runs with foreign keys off"; add `0008` to the list in *Foreign keys during migrations* and say the pragma is turned off for downgrades too; extend AC-DB-20 with: line counts unchanged after upgrade and downgrade, `foreign_key_check` empty, a job created after deleting the highest id gets a new id, no `server_default` on `part_name_key`.

### H3. AC-PRC-15 calls the old `recalculate_jobs` signature (contradiction, fixable)
§4.2 *Bulk* changes the signature to `recalculate_jobs(db, filters: JobFilter | None = None)`, and AC-PRC-13 was updated, but AC-PRC-15 still says `recalculate_jobs(db, "FAILED")`. With the new signature a string is not a `JobFilter`, so the case cannot run as written, and an engineer has to guess whether a string is still accepted.
**Fix:** AC-PRC-15 When: `recalculate_jobs(db, JobFilter(status="FAILED"))`, `recalculate_jobs(db)`; mark it *(updated by D31)*. State in §4.2 that only `JobFilter | None` is accepted.

### H4. The bulk scope can differ from what the user sees in the filters (gap, owner decision)
Default 5 makes **Recalcular con precios actuales** act on the jobs matching the **applied** filters. Two cases make the applied set differ from the toolbar:
- a `Desde` / `Hasta` text that is not a valid date shows an error and "that bound is not applied" (`ui.md` §5 *Filters*). The toolbar shows a date, the list is not date-filtered, and the confirmation's `n` and the recalculation cover every date. The user believes they are refreshing one month and refreshes the whole log;
- `Buscar pieza` is debounced 300 ms: a click on the button within that time counts and recalculates with the previous text.
Recalculation is the one bulk write in the app and it cannot be undone (old snapshots are lost), so this matters more than for the read-only list.
**Owner decision. Proposed fix:** the bulk button is disabled while a date input holds invalid text (tooltip *"Corregí la fecha para recalcular."*), and the confirmation lists the applied filters under its title (for example *"Filtros: FAILED · Impresora P1 · pieza «soporte»"*), so the scope is visible before **Recalcular**. Add an AC: invalid `Desde` -> bulk button disabled.

## Medium

### M1. `?tab=` wins over the stored tab, but the URL is not rewritten (ambiguous, fixable)
`ui.md` §5 *Which tab opens*: the URL parameter wins and is stored; a tab change is stored but "the URL is not rewritten". After **Ir a Catálogos** (`/catalogs?tab=variables`) the user clicks `Insumos`, then reloads: the page opens `Variables e Impresoras` again and overwrites the stored `supplies`. This contradicts "the next visit opens the last tab used" (D31 default 14).
**Fix:** after reading `?tab=`, replace the URL with `/catalogs` (NiceGUI `ui.navigate.history.replace('/catalogs')`; check the installed 3.19 API), or rewrite it to `?tab=<key>` on every tab change. Add the reload step to AC-CAT-48 or AC-CAT-51.

### M2. **Ir a Catálogos** always opens the printers tab, even when the filament is missing (gap, fixable)
The *No active catalog* state fires when there is no active printer **or** no active filament (`ui.md` §5 *States* 1). Default 14 sends both to `?tab=variables`. With printers but no active filament the user lands on the wrong tab.
**Fix:** open `?tab=variables` when no printer is active, else `?tab=filaments`. Extend AC-CAT-51 with the filament-only case.

### M3. `part_name_key` is `NOT NULL` but only the job service writes it (technical risk, fixable)
Any `PrintJob(...)` built outside `create_job()` fails on insert: existing tests build jobs directly (`tests/unit/test_models.py`, `tests/integration/test_print_job_refresh.py`, `tests/ui/test_dashboard.py` and others), and so would a demo-data script. The engineer either patches every caller or invents a hook.
**Fix:** state where the key is derived: a SQLAlchemy `@validates("part_name")` (or a `before_insert` / `before_update` listener) on the model sets `part_name_key = sort_key(part_name)`, so every path agrees; keep "never by the UI". AC-DB-21 then also covers a direct ORM insert.

### M4. "SQLite and PostgreSQL agree" on `ORDER BY part_name_key` is not true by default (technical risk, fixable)
SQLite sorts `Text` by bytes (`BINARY`), which matches Python's code-point order used by the catalogs. PostgreSQL sorts by the database collation (often `en_US.UTF-8`, which ignores spaces and punctuation at the first level), so `Pieza` order and the `LIKE` behaviour could differ after the PostgreSQL move.
**Fix:** say the order is code-point order of `part_name_key`, and add a PostgreSQL note for the roadmap (`COLLATE "C"` on the column or in the `ORDER BY`). No MVP code change.

### M5. A created job "goes to page 1", where it may not be (gap, owner decision on default 4)
With the default sort a job whose date is in the past lands on a later page; with sort `Pieza` or `Costo` it can be anywhere; with remembered filters (default 6) it may match none. The user gets *"Trabajo guardado."* and does not see the job. The catalogs (default 10) open the page that shows the saved item; the job list does not.
**Owner decision. Proposed fix:** a created job opens the page that shows it when the filters show it (one extra query for its position under the current sort), else page 1, and the notify adds *"No se ve con los filtros actuales."* when the filters hide it. Same rule for an edit that moves the job off the page is optional.

### M6. Stored catalog prefs: validity rules are incomplete (gap, fixable)
`ui.md` §5 `/catalogs` *Remembered per user* says an invalid value falls back "as in the job list" but does not say what is invalid for `text` (string, `maxlength` 100?) or for the filaments `material_key` (must it be among the current catalog `Material` options, like the job list's?). AC-CAT-52 only covers `status` and `tab`.
**Fix:** list them: `text` a string of at most 100 characters; `status` one of `all` / `active` / `inactive`; `material_key` among the current options; `tab` one of the three keys. Add `{"filaments": {"material_key": "nylon", "text": 5}}` to AC-CAT-52.

### M7. `Buscar filamento` matches each field separately (ambiguous, fixable default)
"Substring of `material`, `color` or `brand`" means `pla rojo` (the way a filament is labelled everywhere) matches nothing.
**Fix (sensible default):** match the folded text against each field **or** the folded label `"{material} {color} {brand}"`; add `pla rojo` -> `PLA Rojo` to AC-CAT-44.

### M8. When the date filters validate is not stated (gap, fixable)
"A date text that is not a valid date shows *Ingresá una fecha válida…*". If that runs on every keystroke, `0`, `01`, `01/1` all flash the error while typing; neither debounce nor blur is specified for `Desde` / `Hasta`.
**Fix:** validate and apply on blur, Enter or a picker choice (or once the text has 10 characters); empty text clears the bound at once.

### M9. `JobFilter` as written is not a valid dataclass (gap, fixable)
`ui.md` §5 *Service* lists `status: JobStatus | None, part_name: str = "", printer_id: int | None, …`: fields without defaults after one with a default raise `TypeError`, and `JobFilter()` (used for "no jobs at all" and in §4.2) needs every field to default.
**Fix:** every field defaults (`None`, `part_name=""`); `JobFilter()` means no filter.

### M10. Filter options are not refreshed after a save (gap, fixable)
`Material` comes from `list_job_materials()` and `Impresora` from the catalog, both read at page load. After creating a job with a new material, or a printer added in another tab, is the select refreshed on the list reload? And if the selected material's last job is deleted, does the current selection stay?
**Fix:** the post-action list reload also reloads the `Material` options; a selected key that is no longer an option stays selected until the user changes it (the next page load drops it, as `scope.md` says).

### M11. Programmatic page changes re-enter the pager handler (technical risk, fixable)
When the service clamps the page (delete, filter change to page 1) the UI sets `ui.pagination.value` and `max`; in NiceGUI that fires `on_change` again, which runs a second `list_jobs()` (or, if the handler resets other state, a loop). Not specified, easy to get wrong in both the job list and the catalogs.
**Fix:** say the UI updates the pager without triggering its handler (a guard flag or `set_value` with the handler suspended), and that one action runs one list query. AC-DSH-82 can assert one `list_jobs` call.

### M12. No task split for #134 (hidden scope, fixable)
D31 adds a migration, two services, about twelve job-list controls, header sorting, three tabs, three paged and filtered catalog tables and two prefs entries, with 24 new cases pointed at `#134`. D30 had an explicit default (14) for the PM to split the work into tasks with estimates; D31 has none, and the *Task* column of every new case is the spec issue.
**Fix:** add a default: after approval the PM splits D31 (for example `0008` + `part_name_key`; `list_jobs` / `count_jobs` / bulk scope; job list UI; catalog helpers and tabs) and re-points the *Task* column.

### M13. Rules with no acceptance case (not verifiable, fixable)
- **Limpiar filtros** disabled while no filter is set (job list and each catalog table);
- the catalog "else keep the current page" branch after a create or edit that the filters hide;
- `Impresora` lists inactive printers with the *Duplicate names* suffix;
- hiding a column or resizing keeps `filters` / `sort` / `page_size` (AC-DSH-86 covers only **Restablecer columnas**);
- a `not_found` reload and a row recalculation keep the page;
- the pager shows at most 7 page buttons with `50` per page and many pages.
**Fix:** one line each in `f07` / `f04`, or fold them into AC-DSH-82 / 86 and AC-CAT-46 / 47.

## Low
- L1. Tab label `Variables e Impresoras` capitalises `Impresoras` mid-label, while the page uses sentence case (`Catálogos y variables`, `Mano de obra`). Suggest `Variables e impresoras` when the owner reviews default 13.
- L2. `ui.md` §5 *Row Actions*, the row recalculation still says "reloads the list keeping the filter"; say "keeping the filters, the sort and the page" like the other reloads.
- L3. AC-DSH-81 reads as if page 2 exists after the `P1` filter only implicitly; say "go to page 2, then click **Recalcular…**".
- L4. Prefs are written to `app.storage.general` on every debounced keystroke and every tab click; fine for one user, but worth a note that the write is the NiceGUI persisted dict (one file for every user).
- L5. `backlog-m3.md` still describes `list_jobs(db, status, limit=200)`; it is history, but a pointer "(superseded by D31)" would stop an engineer reading it as current.

## Defaults review (D31)
- Default 6 (remembered filters hide jobs) and default 9 (catalogs filtered in Python): already flagged by the orchestrator; agreed. For 6, M5 adds the created-job case, which makes the risk sharper.
- Default 4: risky, see M5.
- Default 5: risky as written, see H4.
- Default 11: sound; see H2 for the migration details and M4 for the collation claim.
- Default 14: risky in two ways, see M1 and M2.
- Defaults 1, 2, 3, 7, 8, 10, 12, 13, 15, 16: consistent across `ui.md`, `ui-texts-and-routes.md`, `pricing-and-pdf.md` and the cases. The SQL tie-breaks (`printed_at, id` in the chosen direction; `total_cost` / `part_name_key` then `printed_at DESC, id DESC`) are total orders, and AC-DSH-75 checks all six directions correctly. The accent / case fold, the escaped `LIKE` and the trimmed empty search are covered by AC-DSH-76. D24 merge ("writing any key keeps the others", **Restablecer columnas** resets `hidden` and `widths` only) is stated and tested (AC-DSH-86, 87). Tabs vs D17 / D20 are consistent: modals block the tabs (AC-CAT-50), the **Variables** section keeps its text and its enabled **Guardar variables** across tab changes (AC-CAT-49).

## Spanish texts
Consistent: *"{desde}–{hasta} de {total}"* with en dash and es-AR integers, `Por página`, `Ordenar por`, *"Orden descendente"* / *"Orden ascendente"*, `Impresora` / `Todas`, `Material` / `Todos`, printers `Todas / Activas / Inactivas` vs filaments and supplies `Todos / Activos / Inactivos` (gender correct), the three *"Ningún… / Ninguna… coincide con los filtros."*, and the date message reused from the job modal. Only L1.

## Five edge cases the spec does not cover
1. A job created or edited while filters are remembered that the filters hide: success notify, nothing visible (M5).
2. Bulk recalculation with an invalid date text in `Desde` / `Hasta`, or clicked inside the 300 ms search debounce (H4).
3. Reloading `/catalogs?tab=variables` after changing tabs, which overwrites the stored tab (M1).
4. A database upgraded to `0008`, then a job deleted and a new one created: id reuse if `sqlite_sequence` is not restored; and a `0008` downgrade with foreign keys on deleting every filament line (H2).
5. Two browser tabs of the same user changing filters at once: each writes the whole `job_list_prefs` entry; whether a stale tab overwrites the other's `hidden` / `widths` depends on read-modify-write order (state: re-read the entry before each write).
