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
| AC-DSH-08 | M2.0, M3.4 | Job `printed_at` `2026-03-01T02:30Z`, grams `1500.0`, 135 min, `price_2x 1318` | View row | `28/02/2026 23:30`, `1.500,0 g`, `2 h 15 min`, `$ 1.318`; filament from `filament_label_snapshot` | §1.2, §5 |
| AC-DSH-09 | M2.0 | Durations 45 / 120 / 20160 min | Format | `45 min` / `2 h` / `336 h` | §5 |
| AC-DSH-10 | M3.4 | Job whose image file is missing on disk | View row | Placeholder thumbnail (`onerror`); thumbnails use `loading="lazy"` | §1.1, §5 |
| AC-DSH-11 | M1.2b | Authenticated page | View header | **Trabajos** (`/`) \| **Catálogos** (`/catalogs`) \| **Salir** | §5, M1.2b |
| AC-DSH-12 | M3.4 | No active printer and no jobs | Open `/` | Only the *"Necesitás al menos…"* state (priority 1); the empty-state message is not shown | §5 *States* |
| AC-DSH-13 | M3.4, M3.5a | Filter `FAILED` selected | Create an `OK` job | The list reloads keeping `FAILED`; the new job is not listed | §5 |
| AC-DSH-14 *(r3)* | M3.4 | Filter `FAILED` selected | Open `/` in a new tab, or reload the browser | The filter is **Todos** (every page load starts on Todos) | §5 *Filter by status* |
| AC-DSH-15 *(ui)* | M3.4 | OK job printed on `"Bambu Lab A1"`, printer later renamed | View row | `Impresora` column (between `Pieza` and `Filamento`) shows `printer_name_snapshot` `"Bambu Lab A1"` | §3.1, §5 |
| AC-DSH-16 *(ui)* | M2.0, M3.4 | `FAILED` jobs with a 75-character and a 20-character `failure_reason`; an `OK` job | View rows | Second line below the badge: first 60 characters + `…` / the full 20 characters; the `OK` row has no second line | §5, D12 |
| AC-DSH-17 *(ui)* | M3.4 | Job without image | View row | The same placeholder thumbnail as a missing file | §5 |
