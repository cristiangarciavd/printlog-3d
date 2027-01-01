# Process

## Roles

- PM - grooms a task before anyone implements it, follows `_docs/team/pm.md`
- Engineer - implements one groomed task, follows `_docs/team/software-engineer.md`
- QA - checks the result against the acceptance criteria, follows `_docs/team/qa-engineer.md`
- Researcher - finds and checks facts and sources for docs and design, follows
  `_docs/team/researcher.md`

## Tasks

- Tasks are GitHub issues, one at a time
- Milestones follow the backlog (`_docs/spec/backlog.md`); work through them in order
- Milestones M0 to M4 are the MVP. Milestone "After the MVP" (`_docs/spec/roadmap.md`)
  is lower priority: start its issues only once M0 to M4 are closed, unless the
  user asks for one by number
- A new idea outside the MVP goes into an issue in "After the MVP"
- Check an issue's "Depends on" list before starting it
- Read the acceptance criteria before starting and before closing

## Doing a task, end to end

"Do task N" means the whole cycle below, without further prompting:

1. Update `main` and create the branch `task-<issue>-<slug>` (e.g. `task-2-catalog-models`)
2. Implement the task with its tests; commit regularly on the branch
3. Review the work: check every acceptance criterion and run `uv run pytest`
   (the whole suite, so earlier tasks are not broken)
4. Push the branch and open a PR whose body includes `Closes #<issue>`;
   give the PR the issue's milestone
5. Wait for CI (the `Tests` workflow) to finish on the PR. Merge only when
   every job is green; if one fails, fix it on the branch first. Then merge on
   GitHub with a merge commit, delete the branch, and update `main`
6. Review the documentation (`README.md`, `AGENTS.md`, `_docs/`) against what
   the task changed or decided. If something needs updating, do it as a
   separate change: its own `docs-<slug>` branch, commit, PR, and merge

## Manual checks

The manual UI checklist (spec §7).

1. Log in, log out, then log in again with a short `SESSION_EXPIRE_MINUTES`
   set temporarily and wait for the session to expire. Expected: login and
   logout work, and after the session expires the app redirects to `/login`.
2. Open a page with a mutating action, run `set-password`, then save on that
   page. Expected: the next save redirects to `/login`.
3. Type `20.000` in a price field and save; then type `27.32` in grams and
   save. Expected: the price field shows `= $ 20.000` and saves `20000`; the
   grams field shows "Usá coma para los decimales (ej.: 27,32)." and does
   not save.
4. Images: choose one with **Elegir imagen**; choose a file over 10 MB; click **Quitar imagen** then
   **Cancelar**; click **Quitar imagen** then **Guardar**; cancel the modal
   after choosing an image. Expected: the choice works; the file over 10 MB
   shows the image error message; **Quitar imagen** → **Cancelar** keeps the
   saved image; **Quitar imagen** → **Guardar** removes it; cancelling the
   modal leaves no new file in `data/uploads`.
5. Replace an image. Expected: the thumbnail updates without a manual
   refresh.
6. Deactivate catalog items, edit a job that uses an inactive item without
   changing it, empty a catalog, and run each catalog action. Expected:
   inactive items appear at the bottom of `/catalogs`; the unchanged inactive
   item stays selected as `(inactivo)` when editing the job; active rows show
   `activo` and **Desactivar**; an empty catalog shows its empty message;
   each catalog action shows its positive notify.
7. Open the dashboard with no active printer or filament, then with catalogs
   but no jobs, then with jobs (including a `FAILED` job, a job without
   image, and two printers with the same name); in a 1280 px wide window,
   add a job with a 150-character part name and a 204-character filament
   label. Expected: with no active printer or filament, the dashboard shows
   the "Necesitás al menos…" message, the **Ir a Catálogos** button, and a
   disabled **Nueva impresión**; with catalogs but no jobs, the empty state.
   The list shows the `Impresora` column, the `FAILED` row's reason line,
   and the placeholder for the job without image; the two printers show the
   same name (accepted, spec §8). In the 1280 px window, the long job shows
   every column without horizontal scroll.
8. Double-click **Guardar** quickly on a new job; double-click **Recalcular**
   in the bulk confirmation; then save a job with a large photo (≥ 20 MP)
   while a second tab is open. Expected: a single job is created; the
   recalculation runs once and shows one notify; the second open tab does
   not freeze.
9. Download a quote PDF with a discount; then download one for a job without
   an image. Expected: the PDF downloads with the discount; the PDF of the
   job without an image has no empty image space.
10. Delete a job and confirm; then delete a job in one tab and try to edit it
    in another tab. Expected: the delete asks for confirmation; the other
    tab shows the "ya no existe" message and refreshes the list.
11. Start the app from the repository root (`uv run printlog`), add a
    printer row, then stop it and start it from another working directory
    (`uv run --project <repo> printlog`). Expected: the log shows the same
    database, upload directory, `.env` and `<PRINTLOG_HOME>/.nicegui` paths,
    no secret is generated again, the printer is still listed at `/`, and
    the same browser session is still valid (it keeps its `app.storage.user`
    data and stays logged in).
12. In a 1280 x 720 window, open the job modal and add 16 filament lines and
    10 supply lines (#93, #97). Expected: the modal body scrolls and
    **Cancelar** / **Guardar** stay visible at the bottom of the dialog.
13. In a 1280 px wide window with every column shown, add a job with a
    150-character part name, a 204-character filament label and a supply line
    with a long name (#98). Expected: the `Insumos` column and its info icon
    are fully visible, and the long job shows every column without
    horizontal scroll (AC-DSH-68).
14. Open the quote modal of a job with supply lines: type notes, check
    **Incluir insumos** and uncheck one line, type more than 2000 characters,
    then clear the notes and press Esc, and type notes and press Esc (#99).
    Expected: the preview shows `Notas` and `Insumos utilizados`; over 2000
    characters shows *"Máximo 2000 caracteres."* and **Descargar** does
    nothing; with empty notes Esc closes at once, with notes it asks
    *"¿Descartar los cambios?"*.
15. Download a quote PDF that needs two pages (many distinct materials, 10
    supply lines, long notes) and open it in a PDF viewer (#99). Expected:
    it opens, the table, `Notas` and `Insumos utilizados` are complete and
    nothing is cut.
16. Open **Catálogos y variables** (#121): change `Precio del kWh ($)` and
    `Margen de error (%)`, press **Guardar variables**, reload; then open an
    existing job and press **Recalcular con precios actuales**. Expected:
    **Variables** is the first section; the button is disabled until a text
    changes; *"Variables guardadas."* shows and the values persist; a new job
    uses the new kWh and margin, and an existing job keeps its snapshots
    until it is recalculated.
17. Open the printer modal (#120): fill `Repuestos ($)` and `Vida útil (h)`.
    Expected: the **Desgaste** hint shows the wear per hour, the table shows
    the Repuestos, Vida útil and Desgaste columns, and a job on that printer
    uses the derived wear.
18. Open the job modal and use **Mano de obra** (#122): `Diseño` on
    `Monto fijo` and `Posprocesado` on `Por hora` (first switch pre-fills the
    labour rate). Expected: the preview shows `Mano de obra`, `5x` and the
    *"Incluye {f} % de margen de error."* line, and the saved job shows the
    same values.
19. In a 1280 px wide window (Chrome or Edge) with every column shown
    (AC-DSH-73, #123), add jobs with tiers above `$ 1.000.000`. Expected:
    the `5x` column is fully visible and the list shows every column without
    horizontal scroll.
20. Download a quote PDF at `5x` (#123). Expected: the tier button `5x`
    exists, the PDF shows the `5x` price, and a `FAILED` job has no tier.
21. Job list (#137, D31): set `Buscar pieza`, `Impresora`, `Material`,
    `Desde` / `Hasta` and the status, change `Ordenar por` and the direction
    arrow (or click the `Fecha`, `Pieza` and `Costo` headers), and move
    through the pager (10, 25, 50 per page). Expected: the list narrows,
    the order and the range *"{desde}–{hasta} de {total}"* follow, the
    badge *"Filtros activos"* shows while a filter is set (also after a
    reload, because filters are remembered), and **Limpiar filtros** clears
    it. An invalid date shows *"Ingresá una fecha válida (dd/mm/aaaa)."*.
22. With filters set, press **Recalcular con precios actuales** (#137).
    Expected: the confirmation lists the active filters and recalculates
    only the matching jobs.
23. Open **Catálogos y variables** (#138). Expected: three tabs (`Variables
    e Impresoras`, `Filamentos`, `Insumos`), printers 5 per page, filaments
    and supplies 15 per page, each with its search and `Estado` filter (and
    `Material` on filaments); the last tab and the filters are remembered.
    From `/` with no printer or filament, **Ir a Catálogos** opens the tab
    of the missing item.
24. Open **Calculadora** in a 1280 x 720 window (#149, #150, D32): enter
    E18's inputs (`27,2` g at `20.000`, `56` min, `150` W, `500.000`,
    `5.000` h, kWh `150`, margin `15`), **Diseño** **Monto fijo** `3.000`,
    **Posprocesado** **Por hora** `30` min and commission `13`; scroll the
    inputs; then press **Limpiar**. Expected: `Tarifa ($/h)` is pre-filled
    `5.000`; `Mano de obra $ 5.500`, `Costo total $ 6.258`, `Precio`
    `$ 7.100 / $ 7.800 / $ 8.600 / $ 9.300`, `Con comisión`
    `$ 8.200 / $ 9.000 / $ 9.900 / $ 10.700`; the **Resultado** card stays
    visible while the inputs scroll; **Limpiar** removes the supplies, sets
    both labour items to `No`, empties the commission and shows `—`.
25. Print time (#160, D33): in a 1280 x 720 window open **Nueva impresión**,
    an existing job's **Editar**, and **Calculadora**, each with
    `Cargar solo minutos` off and then on; type `2` / `15`, then `135`.
    Expected: in both modes nothing overflows (the switch sits at the right
    of `Tiempo de impresión`, `Horas` and `Minutos` side by side), every field
    shows its visible label (`Horas`, `Minutos`, `Tiempo de impresión (min)`),
    the helper reads `= 2 h 15 min`, and the mode chosen is the one the next
    screen opens with, also after logging out and in.

### Run log

One row per checklist run, plus every manual Windows `uv run pytest` run.

| Date | Commit | OS | Browser | Full or partial (items) | Failed items | Who ran it |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-03 | 9ecde13 | Windows 11 (10.0.26200) | none | `uv run pytest` on the M1.1c branch: 147 passed, 1 skipped (POSIX-only test) | none | software-engineer agent |
| 2026-12-03 | 9ecde13 | Windows 11 (10.0.26200) | none (HTTP with `curl`, same cookie jar) | partial: 11 | none | software-engineer agent |
| 2026-12-03 | 715af31 | Windows 11 (10.0.26200) | none (HTTP with `curl`) | partial: 1 (fresh home with the README admin one-liner: admin seeded, `/` and `/catalogs` redirect to `/login`, `/login` shows the form; login, **Salir**, expiry and `set-password` need a browser) | none | software-engineer agent |
| 2026-12-05 | 4307ec9 | Windows 11 | owner's browser | partial: 1 (fresh home with the README admin one-liner: admin login OK, wrong-password notify OK, `set-password` then next navigation lands on `/login` OK, `SESSION_EXPIRE_MINUTES=1` expiry OK; **Salir** not checked separately) | none | owner |
| 2026-12-05 | 203aacf | Windows 11 | owner's browser | partial: 3 (PR #42: items 2, 3 price part, 6 catalog part; empty-catalog messages, price `20.000` shown as `= $ 20.000`, negative values rejected, create/edit/deactivate/reactivate, 100-character name, expired-session save redirects to `/login`) | none | owner |
| 2026-12-05 | e51172d | Windows 11 | owner's browser | partial: #43 steps 1-4 (D17 discard guard on a dirty catalog modal: outside click and Esc shake and show *¿Descartar los cambios?*; **Seguir editando** keeps the data; **Cancelar** then **Descartar** saves nothing; a clean modal closes without asking) | none | owner |
| 2026-12-09 | d192ff0 | Windows 11 (10.0.26300) | none | `uv run pytest` on the #58 branch (D20 disabled Guardar): 1136 passed, 1 skipped (POSIX-only test); the browser check is the owner's | none | software-engineer agent |
| 2026-12-09 | e08ec10 + #50 branch | Windows 11 (10.0.26300) | none | `uv run pytest` on the #50 branch (per-job recalculation): 1158 passed, 1 skipped (POSIX-only test); the browser check of per-job recalculation is the owner's | none | software-engineer agent |
| 2026-12-14 | b9f08dd | Windows 11 | owner's browser | full: 1-11, first full pass after the M4.2a merge (catalogs, new job + preview, `27.32` comma message, D17 discard guard, FAILED/OK badges and filters, image upload/replace/remove, bulk and per-job recalculation, quote modal with discount and download, delete, sessions, startup); the 204-character filament label check was not possible as written (each part max 50) | 7 (job list layout: #68), plus owner changes filed as #69, #70, #71 | owner |
| 2026-12-16 | f986f37 + #92 branch | Windows 11 (10.0.26300) | none | `uv run pytest` on the #92 branch (filament lines, migration 0002): 1567 passed, 1 skipped (POSIX-only test); the manual job-modal check is the owner's | none | software-engineer agent |
| 2026-12-16 | task-95 branch (after merging #92) | Windows 11 (10.0.26300) | none | `uv run pytest` on the #95 branch (supplies catalog, migration 0003): 1631 passed, 1 skipped (POSIX-only test) | none | software-engineer agent |
| 2026-12-16 | task-93 branch | Windows 11 | none | `uv run pytest` on the #93 branch (job modal filament lines): 1598 passed, 1 skipped (POSIX-only test); the 16-line 1280 x 720 layout (AC-JOB-57) is the owner's check | none | software-engineer agent |
| 2026-12-16 | task-94 branch | Windows 11 | none | `uv run pytest` on the #94 branch (list filament info dialog): 1646 passed, 1 skipped (POSIX-only test); the 1280 px icon check (AC-DSH-62) is the owner's | none | software-engineer agent |
| 2026-12-16 | task-98 branch | Windows 11 (10.0.26300) | none | `uv run pytest` on the #98 branch (job list `Insumos` column and supplies dialog): 1751 passed, 1 skipped (POSIX-only test); the 1280 px check (AC-DSH-68) is the owner's | none | software-engineer agent |
| 2026-12-16 | task-97 branch | Windows 11 (10.0.26300) | none | `uv run pytest` on the #97 branch (job modal supply lines with **Otro**): 1813 passed, 1 skipped (POSIX-only test); the 16 + 10 line layout at 1280 x 720 (AC-JOB-66) is the owner's check | none | software-engineer agent |
| 2026-12-16 | task-99 branch | Windows 11 (10.0.26300) | none | `uv run pytest` on the #99 branch (quote notes, selected supplies, `Filamentos` row): 1788 passed, 1 skipped (POSIX-only test); the browser check of the quote modal (notes, **Incluir insumos**, discard guard) and a 2-page PDF is the owner's | none | software-engineer agent |
| 2026-12-16 | 2d16aba (main after #87) | Windows 11 | owner's browser | full: 1-11 in parts A-G (A: sign-up, password rules, **Mi cuenta**, other session logged out, `ALLOW_SIGNUP=false`; B: catalogs, new/edit job, date only, preview, comma message, D17/D20, duplicate names, inactive, FAILED; C: **Elegir imagen**, replace/remove, errors, placeholder; D: layout, column picker, widths; E: row and bulk recalculation; F: quote PDF, delete; G: start from another folder); not run: the 204-character label / 150-character part name step of item 7 | none | owner |
| 2026-12-17 | 16a1e5b (#119) | Windows 11 (10.0.26300) | none | `uv run pytest` on the #119 branch (cost variables, migration 0005): 1885 passed, 1 skipped (POSIX-only test) | none | software-engineer agent |
| 2026-12-17 | 4cd04fe (#118) | Windows 11 (10.0.26300) | none | `uv run pytest` on the #118 branch (client fixture scope): 1859 passed, 1 skipped (POSIX-only test) | none | software-engineer agent |
| 2026-12-17 | 637ddc7 (#127) | Windows 11 (10.0.26300) | none | `uv run pytest` on the #127 branch (logging restored after each test): 1885 passed, 1 skipped (POSIX-only test) | none | software-engineer agent |
| 2026-12-17 | 4033889 (#120) | Windows 11 (10.0.26300) | none | `uv run pytest` on the #120 branch (printer R/L, margin, labour, 5x, migrations 0006 and 0007): 2026 passed, 1 skipped (POSIX-only test); the printer modal check (item 17) is the owner's | none | software-engineer agent |
| 2026-12-17 | 5425299 (#122) | Windows 11 (10.0.26300) | none | `uv run pytest -q` on the #122 branch (job modal **Mano de obra**): 2057 passed, 1 skipped (POSIX-only test); the browser check (item 18) is the owner's | none | software-engineer agent |
| 2026-12-17 | e797cfb (#123) | Windows 11 (10.0.26300) | none | `uv run pytest` on the #123 branch (`5x` in list, picker, quote modal and PDF): see PR #131; AC-DSH-73 at 1280 px (item 19) and the `5x` PDF (item 20) are the owner's | none | software-engineer agent |
| 2026-12-17 | 76f9983 (#121) | Windows 11 (10.0.26300) | none | `uv run pytest -q` on the #121 branch (Variables section): 2071 passed, 1 skipped (POSIX-only test) after the section-order fix; the browser check (item 16) is the owner's | none | software-engineer agent |
| 2026-12-21 | 211aa61 (#136) | Windows 11 (10.0.26300) | none | `uv run pytest` on the #136 branch (D31 data layer, migration 0008): see PR #139 | none | software-engineer agent |
| 2026-12-21 | 6e40005 (#137) | Windows 11 (10.0.26300) | none | `uv run pytest` on the #137 branch (job list filters, sort, pager): see PR #141; the browser checks (items 21 and 22) are the owner's | none | software-engineer agent |
| 2026-12-21 | 2f89e6c (#138) | Windows 11 (10.0.26300) | none | `uv run pytest` on the #138 branch (catalog tabs, paging, filters): see PR #140; the browser check (item 23) is the owner's | none | software-engineer agent |
| 2026-12-21 | 06096df (closeout branch, docs only) | Windows 11 (10.0.26300) | none | closeout `uv run pytest -q`: 2146 passed, 1 skipped (POSIX-only test), 776 s | none | software-engineer agent |
| 2026-12-21 | 694c0b4 (after D30) | Windows 11, browser | none | owner pass of items 12-20 (D26-D30: filament lines, supplies, quote notes and supplies, variables, labour, 5x and rounded tiers) | none | owner |
| 2026-12-23 | 06096df | Windows 11, browser, 1280 px, demo data (45 jobs, 7 printers, 30 filaments, 20 supplies) | none | owner pass of items 21-23 (D31) and the item 7 long-text step; README screenshots taken | none | owner |
| 2026-12-28 | f928ad4 (#148) | Windows 11 | none | `uv run pytest -q` on the #148 branch (`compute_piece_costs()`): 2161 passed, 1 skipped (POSIX-only test) | none | software-engineer agent |
| 2026-12-28 | a9ff566 (#149) | Windows 11 (10.0.26300) | none | `uv run pytest -q` on the #149 branch (`/calculator` page part 1): 2204 passed, 1 skipped (POSIX-only test); the browser check is the owner's (PR steps) | none | software-engineer agent |
| 2026-12-28 | task-150 branch (#150) | Windows 11 (10.0.26300) | none | `uv run pytest -q` on the #150 branch (`/calculator` supplies, labour, commission): 2221 passed, 1 skipped (POSIX-only test); the browser check (item 24) is the owner's | none | software-engineer agent |
| 2027-01-01 | task-160 branch (#160) | Windows 11 (10.0.26300) | none | `uv run pytest -q` on the #160 branch (print time as `Horas` + `Minutos`, D33): see PR; the browser check (item 25) is the owner's | none | software-engineer agent |

## MVP closeout (M4.2b, #63)

Status on 2026-12-23: **done**. The owner ran every pending browser check
with no failed item and supplied the README screenshots.

### Closeout Windows run

`uv run pytest -q` on `main` at 06096df (branch `task-63-mvp-closeout`,
docs only), Windows 11 (10.0.26300), 2026-12-21: 2146 passed, 1 skipped (POSIX-only test), 1 warning, in 776 s (12 min 56 s). Logged in the
run log above. The M1.1c Windows run is its first row (147 passed, 1
skipped).

### Owner browser checks

| Check | Status | Evidence |
| --- | --- | --- |
| Pending steps collected on #35 (from #34, #35, #36, #37, #51, #58), #50's steps, M4.2a item 9 steps | done | run-log rows 2026-12-14 and 2026-12-16; #63 comments |
| First full pass, items 1-11 (after the M4.2a merge) | done, item 7 failed; fixes #68-#71 merged | run-log row 2026-12-14 (b9f08dd) |
| Second full pass, items 1-11, parts A-G | done, no failed item | run-log row 2026-12-16 (2d16aba) |
| Item 7 long-text step (150-character part name, 204-character label = material 50 + color 50 + brand 100) and item 13 | done, no failed item | run-log row 2026-12-23 |
| Items 12-20 (D26-D30 work after the second full pass) | done, no failed item | run-log row 2026-12-21 (owner) |
| D31: items 21-23 (job list filters, sort, pager; scoped bulk recalculation; catalog tabs) | done, no failed item | run-log row 2026-12-23 |

### Definition of Done

One row per item of `_docs/spec/scope.md` §8 *Definition of Done (MVP)*.

| # | DoD item (short) | Status | Evidence |
| --- | --- | --- | --- |
| 1 | `uv run printlog`: `data/`, migrations from empty, any working directory, `PRINTLOG_HOME` paths logged, `HOST`:`PORT`, config errors name the variable | met | #7 / PR #12, #8 / PR #14, #9 / PR #15; run-log rows 2026-12-03 (item 11) and 2026-12-16 (part G) |
| 2 | Users via CLI, duplicate exit `1`, `set-password` revokes sessions, `/account` (D25), sign-up behind `ALLOW_SIGNUP`, login/logout, 24 h expiry, `@require_user` | met | #10 / PR #17, #11 / PR #21, #74 / PR #82, #77 / PR #85; run-log rows 2026-12-05 (items 1, 2) and 2026-12-16 (part A) |
| 3 | **Variables** section: kWh price, error margin, labour rate (D30), first-run seed from `DEFAULT_KWH_COST` | met | #119 / PR #125, #121 / PR #132 |
| 4 | Printers, filaments, supplies: create, edit, deactivate, reactivate; inactive at the bottom; paged and filtered on three tabs (D31); edits do not change jobs | met | #24 / PR #29, #26 / PR #42, #28 / PR #49, #95 / PR #103, #120 / PR #126, #138 / PR #140; run-log rows 2026-12-05 and 2026-12-16 (part B) |
| 5 | Print jobs: create, edit, filter, sort, page, delete; per-row and bulk recalculation (D23, D15); image; signed thumbnails; filament lines (D26), supply lines (D27), labour (D30), cost model and rounded tiers (D29) | met | #32 / PR #49, #33 / PR #52, #34 / PR #55, #35 / PR #56, #36 / PR #57, #37 / PR #59, #18 / PR #53, #51 / PR #61, #70 / PR #80, #92-#98 / PRs #106-#112, #122 / PR #130, #123 / PR #131, #136 / PR #139, #137 / PR #141; run-log row 2026-12-16 (parts B-E) |
| 6 | es-AR number parsing and hints, Spanish validation errors, no-catalog block, in-flight guard, `run.io_bound` | met | #25 / PR #41, #43 / PR #47, #58 / PR #60; run-log rows 2026-12-05 (item 3) and 2026-12-16 (part B) |
| 7 | Quote PDF: ARS, DejaVu, image box only with an image, single page for the §4.4 inputs, `2x`-`5x`/custom, quantity and discount bounds, zero-price rejection, slug fallback, `Filamentos` row, notes and supplies (D28) | met | #62 / PR #66, M4.2a / PR #67, #99 / PR #114, #123 / PR #131; run-log rows 2026-12-14 and 2026-12-16 (part F) |
| 8 | First run generates missing secrets into `.env`, seeds the admin or logs `create-admin` (D6) | met | #9 / PR #15; run-log rows 2026-12-03 and 2026-12-05 (item 1) |
| 9 | `uv run pytest` 100% in CI and in the two manual Windows runs; checklist meets the §7 run and re-run rules | met | CI on `main` 06096df: <https://github.com/cristiangarciavd/printlog-3d/actions/runs/50904256591>; Windows runs: run-log rows 2026-12-03 (M1.1c) and 2026-12-21 (closeout); full run with no failed item: run-log row 2026-12-16 |
| 10 | Dates `dd/mm/aaaa` in `TIMEZONE` (D22); naive timestamps read as UTC; no coverage threshold | met | #69 / PR #81; run-log row 2026-12-16 (part B, date only) |
| 11 | Repository files, English docs, one issue per §10 task on a Project board with merged PRs (D4) | met, except the tracker gaps below | `README.md` (configuration table added in the closeout PR; screenshots in `docs/screenshots/`), `AGENTS.md`, `_docs/agents.md`, `.claude/agents/`, this file, `_docs/task-template.md`, `_docs/lessons.md`, `_docs/spec/`, `.github/ISSUE_TEMPLATE/task.md`, `.github/pull_request_template.md`, `.env.example`, `.gitignore`, `.gitattributes`, `.github/workflows/tests.yml`; board <https://github.com/users/cristiangarciavd/projects/1>; M0.1 / PR #4 |

### Known gaps

| Gap | Owner decision or status |
| --- | --- |
| M0.1 has no issue; its work is PR #4 | Owner decision (2026-12-13, #63): PR #4 is the evidence |
| #7 and #9 have no Engineer start comment | Owner decision (2026-12-13, #63): recorded as a gap; an after-the-fact note on each issue points to PR #12 and PR #15 |
| The GitHub Project board was created in M4 (2026-12-13), not in M0.1 | Recorded (#63); board: <https://github.com/users/cristiangarciavd/projects/1> |
| Issues were created by hand with `gh` by the orchestrator, not by a committed `scripts/create_issues.py` (AC-DOC-05) | Recorded (#63) |
| No GitHub issue or PR templates in `.github/` (DoD item 11) | Done in the closeout PR: `.github/ISSUE_TEMPLATE/task.md`, `.github/pull_request_template.md` |
| README had no configuration table (AC-DOC-01) | Done in the closeout PR: *Configuration* in `README.md` |
| README screenshots (dashboard, job modal, quote PDF page) | Done: owner screenshots of 2026-12-23 in `docs/screenshots/` |
| Umbrella issues #89 (D26) and #90 (D27) stayed open after their sub-issues (#92-#99) closed | Closed by the orchestrator on 2026-12-21 |
| #102 (D30) and #134 (D31) were closed without a closing PR (split into #119-#122 and #136-#138; PR #135 is the D31 spec) | Recorded |
| Browser checks for items 12-23 and the item 7 long-text step | Done (table above) |

## Git rules

- Never commit straight to `main`; every change goes through a pull request
- A pull request is merged only when CI is green
- Documentation changes not tied to the task go on their own branch and PR
  (step 6), never mixed into the task's PR

## Orchestrator

The main session is the orchestrator. It launches the PM, the engineer
and QA as subagents. It does not groom, implement or test itself.

## When to spawn an agent

Spawn one only for:

- A role with its own file in `_docs/team/`, for a task that role owns
- Output that would flood the orchestrator's context (logs, searches)
- An independent check, where a fresh context matters (QA)

Do it inline instead for an edit under about 20 lines, a docs typo, or
reading one file. Never run two engineers at once on overlapping code.

## Delegation prompt

Every agent prompt has these parts, in a few lines each:

- Role: "You're the <role>. Follow `_docs/team/<role>.md` and `AGENTS.md`"
  (an agent starts without the conversation, so rules do not carry over)
- Objective: one sentence, with the issue or PR link
- Inputs: the files or outputs to read, by path
- Boundaries: what not to touch, and where to write long output
- Output: the handoff block at the end of the role file

The orchestrator reads only the handoff block, and opens a file the block
names only when a decision needs it.

## Lifecycle

1. Pick the next open issue from the backlog
2. PM grooms it
3. Engineer implements it
4. QA verifies it
5. On FAIL, back to step 3 with the QA comment as input
6. On PASS, close the issue
7. Repeat until the backlog is empty

## Rules

- Do not skip step 2
- The engineer does not close the issue
- QA does not fix the code, only outputs PASS or FAIL
- The orchestrator closes the issue only after QA outputs PASS

## Keeping the PM fast

- The PM grooms in one pass: it rewrites the issue and files follow-ups,
  with no back-and-forth unless a decision is genuinely the owner's
- The PM runs on a lighter, faster model than the engineer, with a short
  prompt that points at the issue and the documents it needs
- The orchestrator grooms the next issue while the current one is being
  implemented, and may groom several issues in one PM run
- A research task follows the same lifecycle with the Researcher in place
  of the engineer
