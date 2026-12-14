Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F7. Dashboard list — §5

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-DSH-01 | M3.3a, M3.4 | Jobs with different `printed_at`, two with the same | Open `/` | Ordered `printed_at DESC`, ties by `id DESC` | §5 |
| AC-DSH-02 | M3.3a, M3.4 | 201 jobs / exactly 200 jobs | Open `/` (Todos) | 201: 200 rows + *"Mostrando los 200 trabajos más recientes."*; 200: 200 rows, no note | §5 |
| AC-DSH-03 | M3.3a, M3.4 | 250 FAILED and 10 OK jobs | Filter `FAILED` / `OK` | `FAILED`: 200 rows + note; `OK`: 10 rows, no note | §5 |
| AC-DSH-04 | M3.4 | Jobs exist, no active printer (or no active filament) | Open `/` | *"Necesitás al menos una impresora y un filamento activos."*, **Ir a Catálogos** button, every **Nueva impresión** disabled, job list still shown | §5 |
| AC-DSH-05 | M3.4 | Active catalogs, no jobs | Open `/` | *"Todavía no registraste impresiones."* + **Nueva impresión**; the toolbar **Nueva impresión** is hidden, so exactly one is visible (also with *"No hay trabajos con este filtro."*; in the other states only the toolbar one) | §5 |
| AC-DSH-06 | M3.4 | Only OK jobs | Filter `FAILED` | *"No hay trabajos con este filtro."* | §5 |
| AC-DSH-07 | M3.4 | FAILED job in the list | View row | `production_cost` shown; `2x/3x/4x` show `—` | §5 |
| AC-DSH-08 | M2.0, M3.4 | Job `printed_at` `2026-03-01T02:30Z`, grams `1500.0`, 135 min, `price_2x 1318` | View row | `28/02/2026` (date only, D22), `1.500,0 g`, `2 h 15 min`, `$ 1.318`; filament from `filament_label_snapshot` | §1.2, §5 |
| AC-DSH-09 | M2.0 | Durations 45 / 120 / 20160 min | Format | `45 min` / `2 h` / `336 h` | §5 |
| AC-DSH-10 | M3.4 | Job whose image file is missing on disk | View row | Placeholder thumbnail (`onerror`); thumbnails use `loading="lazy"` | §1.1, §5 |
| AC-DSH-11 | M1.2b | Authenticated page | View header | **Trabajos** (`/`) \| **Catálogos** (`/catalogs`) \| **Salir** | §5, M1.2b |
| AC-DSH-12 | M3.4 | No active printer and no jobs | Open `/` | Only the *"Necesitás al menos…"* state (priority 1); the empty-state message is not shown | §5 *States* |
| AC-DSH-13 | M3.4, M3.5a | Filter `FAILED` selected | Create an `OK` job | The list reloads keeping `FAILED`; the new job is not listed | §5 |
| AC-DSH-14 *(r3)* | M3.4 | Filter `FAILED` selected | Open `/` in a new tab, or reload the browser | The filter is **Todos** (every page load starts on Todos) | §5 *Filter by status* |
| AC-DSH-15 *(ui)* | M3.4 | OK job printed on `"Bambu Lab A1"`, printer later renamed | View row | `Impresora` column (between `Pieza` and `Filamento`) shows `printer_name_snapshot` `"Bambu Lab A1"` | §3.1, §5 |
| AC-DSH-16 *(ui)* | M2.0, M3.4 | `FAILED` jobs with a 75-character and a 20-character `failure_reason`; an `OK` job | View rows | Second line below the badge: first 60 characters + `…` / the full 20 characters; the `OK` row has no second line | §5, D12 |
| AC-DSH-17 *(ui)* | M3.4 | Job without image | View row | The same placeholder thumbnail as a missing file | §5 |
| AC-DSH-18 *(ui)* | M3.6c | No jobs; then only `OK` jobs with filter `FAILED`; then jobs matching the filter | View `/` | **Recalcular con precios actuales** disabled while the filter has no jobs, enabled otherwise | §5 *Job list* (D15) |
| AC-DSH-19 *(ui)* | M3.6c | 3 `FAILED` and 2 `OK` jobs, filter `FAILED`; then one `OK` job, filter `OK` | Click **Recalcular con precios actuales**; **Cancelar** | Title *"¿Recalcular 3 trabajos con los precios actuales?"* / *"¿Recalcular 1 trabajo con los precios actuales?"*, the *UI texts* text, **Cancelar** / **Recalcular**; **Cancelar** changes nothing | §5 (D15) |
| AC-DSH-20 *(ui)* | M3.6c | AC-DSH-19's 3 `FAILED` jobs after a filament price change, filter `FAILED` | **Recalcular**; then run it again; then with one changed job | The list reloads keeping `FAILED` with the new costs; *"Se recalcularon 3 trabajos."*; again: *"Los trabajos ya tenían los precios actuales."*; one job: *"Se recalculó 1 trabajo."*; the `OK` jobs are unchanged | §5 (D15) |
| AC-DSH-21 *(ui)* | M3.6c | 201 jobs, filter **Todos**, a price change | Click the button, **Recalcular** | Title says `201`; *"Se recalcularon 201 trabajos."*; with 1234 jobs the title is *"¿Recalcular 1.234 trabajos con los precios actuales?"* (es-AR integer format) | §5 (D15) |
| AC-DSH-22 *(ui)* | M3.6c | Confirmation open | Double-click **Recalcular**; separately, with an expired session | Double-click: the handler uses the shared in-flight guard (proven by its unit test) and manual item 8 shows one run and one notify; expired session (`User` test): redirect to `/login`, nothing recalculated | §5 *Mutating handlers*, *No double submit* |
| AC-DSH-23 *(ui)* | M3.6c | Confirmation open; `recalculate_jobs` patched to raise | **Recalcular** | The confirmation closes; *"Algo salió mal. Probá de nuevo."* (negative); the list is not reloaded; the jobs are unchanged | §5 *Job list* (D15), §1.1 *Where errors are shown* |
| AC-DSH-24 *(ui)* | #68 | A job in the list | Open `/` | The header line has 13 cells that all take a grid cell (none `sr-only`, `absolute`, `fixed` or `position: absolute\|fixed`); the first (thumbnail) cell shows no visible text and holds a visually hidden `Imagen` | §5 *Text in the job list*, *UI texts* *Job list headers* |
| AC-DSH-25 *(ui)* | #68 | Two jobs | Open `/` | Each `job-row job-{id}` wrapper has 13 cells in the header's order; its first cell is `job-{id}-thumb`; the second job's thumbnail is in the second wrapper; the list sits in a container that scrolls horizontally (`overflow-x: auto`) | §5 *Text in the job list* (D11) |
| AC-DSH-26 *(ui)* | #68 | An `OK` and a `FAILED` job (with a reason) | Open `/` | `Gramos`, `Duración`, `Costo`, `2x`, `3x`, `4x` headers and values (also `—`) are right-aligned; `Fecha`, `Pieza`, `Impresora`, `Filamento`, `Estado` headers and values left-aligned; `Pieza`, `Impresora`, `Filamento` and the D12 line use `overflow-wrap: break-word`, none `anywhere` / `break-all` | §5 *Text in the job list* |
