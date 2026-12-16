Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F4. Catalogs: printers, filaments & supplies — §3.1, §3.2, §5

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-CAT-01 | M2.2 | `/catalogs` | Create printer `"Bambu Lab A1"`, `150` W, wear `100` | Saved active; appears in the printers table and in new-job selectors | §3.1, §5 |
| AC-CAT-02 | M2.1, M2.2 | Printer form | Name `"   "` | Rejected inline under name (`string_too_short`) | §3.1 |
| AC-CAT-03 | M2.1 | Catalog schemas | Printer name 101 chars; filament brand 101, material 51, color 51 chars | Rejected (`string_too_long`) on that field | §3.1 |
| AC-CAT-04 | M2.1 | Printer schema | `power_watts` `0`, `10001` / `1`, `10000` / `150.0`, `"150"` | `0`, `10001` rejected; `1`, `10000` valid; `150.0`, `"150"` rejected (strict int) | §3.1 |
| AC-CAT-05 | M2.1 | Printer schema | `wear_cost_per_hour` `100000.2` / `99999.1` / `0` / `-1` | `100001` → `less_than_equal`; `100000` valid; `0` valid; `-1` → `greater_than_equal` | §3.1 |
| AC-CAT-06 | M2.1 | Filament schema | `price_per_kg` `2000000` / `2000000.5` / `"abc"` / `"1e999999"` / `NaN` | valid / `less_than_equal` / `decimal_parsing` / `less_than_equal` / `finite_number`; never another exception | §1.1, §3.1 |
| AC-CAT-07 | M2.1 | Catalog schemas | Unknown field (e.g., `is_deleted`) | Rejected (`extra_forbidden`) | §1.1 |
| AC-CAT-08 | M2.0, M3.5a | Printers `"Bambu"` (#1) and `"bambú"` (#2), plus `"Prusa"` | Open the new-job printer selector | `"Bambu (#1)"`, `"bambú (#2)"`, `"Prusa"` | §5 *Duplicate names* |
| AC-CAT-09 | M2.0, M3.5a | Two filaments `PLA Negro (Grilon3)` | Open the filament selector | Both shown as `"PLA Negro (Grilon3) (#id)"` | §5 |
| AC-CAT-10 | M2.2 | Active printer | Deactivate | Moves to the bottom of `/catalogs`, greyed, `inactivo` badge, **Reactivar** button; absent from new-job selectors | §3.2, §5 |
| AC-CAT-11 | M2.2 | Inactive printer | **Reactivar** | Back in the active group (in sort order) and in new-job selectors | §3.2 |
| AC-CAT-12 | M2.1 | Printers `"zeta"`, `"Bambu"`, `"ábaco"` (all active) | List `/catalogs` | Order `ábaco`, `Bambu`, `zeta`; equal names ordered by `id` | §5 *Catalog ordering* |
| AC-CAT-13 | M2.1 | Filaments | List | Ordered by `material, color, brand, id`, case- and accent-insensitive, active first | §5 |
| AC-CAT-14 | M2.1 | Job saved with filament `PLA Negro (Grilon3)` at `20000`/kg | Edit that filament's color and price | The job's filament line keeps its `filament_label_snapshot`, material/color/brand and price snapshots, and the job its costs | §3.2, §4.2 |
| AC-CAT-15 | M2.2 | `/catalogs` | Look for a delete action | None exists (deactivate only) | §3.2 |
| AC-CAT-16 | M2.1 | Inactive printer / active printer | Deactivate it / reactivate it | No error, no change (idempotent) | §3.2 |
| AC-CAT-17 | M2.2 | Inactive printer | Edit its wear cost (without reactivating) | Saved; the printer stays inactive; the edit button is available on the greyed row | §3.2 |
| AC-CAT-18 | M2.0, M3.5a | Job whose printer `"Bambu"` (#1) is inactive, another active `"Bambu"` (#2) | Open the edit modal | Selector shows `"Bambu (#1) (inactivo)"` and `"Bambu (#2)"` | §5 *Duplicate names* |
| AC-CAT-19 | M2.1 | `PrinterUpdate` / `FilamentUpdate` | `name: null` / `price_per_kg: null` | Rejected (`missing`) on that field | §3.1 |
| AC-CAT-20 | M2.2 | `/catalogs` | View | Printers: name, power (`W`), wear (`$/h`), status, actions. Filaments: material, color, brand, price (`$/kg`), status, actions. Create and edit use one modal per catalog | §5 |
| AC-CAT-21 *(ui)* | M2.2 | No printers / no filaments | Open `/catalogs` | *"Todavía no cargaste impresoras."* / *"Todavía no cargaste filamentos."* in the table area; **Nueva impresora** / **Nuevo filamento** above the table | §5 |
| AC-CAT-22 *(ui)* | M2.2 | Active printer | View `/catalogs`, then **Desactivar** | Row shows the `activo` badge, **Editar** and **Desactivar**; after deactivating: notify *"Impresora desactivada."*, row moves to the bottom with `inactivo` and **Reactivar** | §5 |
| AC-CAT-23 *(ui)* | M2.2 | `/catalogs` | Save a new printer; save an edited filament; reactivate an inactive filament | Notify *"Impresora guardada."*; *"Filamento guardado."*; *"Filamento reactivado."* | §5 *UI texts* |
| AC-CAT-24 *(ui)* | #43 | **Nueva impresora** open, nothing typed | Outside click, Esc, or **Cancelar** | The modal closes without a question | §5 *Unsaved changes* (D17) |
| AC-CAT-25 *(ui)* | #43 | **Nuevo filamento** open, `PLA` typed in `Material` | Outside click or Esc | The modal stays open and *"¿Descartar los cambios?"* appears; **Seguir editando** -> modal open, `Material` still `PLA` | §5 *Unsaved changes* (D17) |
| AC-CAT-26 *(ui)* | #43 | Same as AC-CAT-25 | **Cancelar**, then **Descartar** | Question shown; then no modal, no filament saved, no notify; reopening **Nuevo filamento** shows empty fields with no errors | §5 *Unsaved changes* (D17) |
| AC-CAT-27 *(ui)* | #43 | **Editar** a printer | Change `Potencia (W)` and back to the exact loaded text, **Cancelar**; then change it to another value, **Cancelar** | First: closes without a question. Second: the question appears | §5 *Unsaved changes* (D17) |
| AC-CAT-28 *(ui)* | #43 | Catalog modal with changes | Successful **Guardar**; **Guardar** after a change that parses to the stored value (e.g. `"  Prusa "` for `"Prusa"`); **Guardar** that hits `not_found`; **Guardar** with inline errors | The first three close the modal with no question; the last keeps it open and the changes still count as unsaved | §5 *Unsaved changes* (D17) |
| AC-CAT-29 *(ui)* | M2.2, #58 | `/catalogs`, a printer and a filament | **Editar**: change an input, then set it back to the exact opening text; save with inline errors or a failed save; open **Nueva impresora** / **Nuevo filamento** | Edit: **Guardar** disabled on open, enabled by any text change (an added space too), disabled again when every text is back to its opening text; disabled while a save is in flight, enabled again after inline errors or a failed save; every new opening of **Editar** starts disabled. Create: **Guardar** always enabled | §5 `/catalogs` (D20) |
| AC-CAT-30 *(D27)* | #95 | `/catalogs` | Create supply `Imán 10 mm` with `150` | Listed in the `Insumos` section as `Imán 10 mm`, `$ 150`, `activo`; notify *"Insumo guardado."* | §3.1 `supplies`, §5 |
| AC-CAT-31 *(D27)* | #95 | Supply schema | `unit_cost` `1.500,4` (UI) / `1500.4` / `-1` / `1000001` / `0`; `name` `"   "` / 101 chars | `1501` / `1501` / `greater_than_equal` / `less_than_equal` / valid; `string_too_short` (*"Completá este campo."*) / `string_too_long` | §3.1 |
| AC-CAT-32 *(D27)* | #95 | Active supply | **Desactivar**; deactivate again; edit it while inactive; **Reactivar** | Moves to the bottom, greyed, `inactivo`, **Reactivar**, notify *"Insumo desactivado."*; second deactivate is a no-op with no error; the edit saves and it stays inactive; reactivated: notify *"Insumo reactivado."* | §3.2, §5 |
| AC-CAT-33 *(D27)* | #95 | Supplies `"Iman"` (#1), `"imán"` (#2), `"Caja"` | List `/catalogs`; open a job modal supply select | Order `Caja`, `Iman`, `imán` (case- and accent-insensitive, ties by `id`); the select shows `"Iman (#1)"`, `"imán (#2)"`, `"Caja"` (in catalog order), then `Otro` | §5 *Catalog ordering*, *Duplicate names* |
| AC-CAT-34 *(D27)* | #95 | No supplies | Open `/catalogs` | *"Todavía no cargaste insumos."* in the table area; **Nuevo insumo** above it still works | §5 |
| AC-CAT-35 *(D27)* | #95 | Supply modals | Esc on a dirty **Nuevo insumo**; **Editar** a supply without changes; expired session on **Guardar** | *"¿Descartar los cambios?"* (D17); **Guardar** disabled until a change (D20); redirect to `/login` | §5 *Unsaved changes*, D20 |
| AC-CAT-36 *(D27)* | #95 | No supplies, active printer and filament | Open `/` | The *No active catalog* state is not shown (supplies are optional) | §5 *States* |
