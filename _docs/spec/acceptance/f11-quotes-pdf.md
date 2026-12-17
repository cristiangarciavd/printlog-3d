Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F11. Quotes & PDF — §4.3, §4.4, §5

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-QTE-01 | M3.1, M4.1 | The official OK job (§4.3, AC-PRC-31: `price_3x 2300`) | Quote `3x`, quantity `4`, discount `10` | Subtotal `9200`, total `8280`, discount `920`; PDF rows `Precio unitario $ 2.300`, `Subtotal $ 9.200`, `Descuento (10 %) −$ 920`, `Total $ 8.280` (bold) (D29, D30) | §4.3, §4.4 |
| AC-QTE-02 | M3.1, M4.1 | Same job | Discount `100` | Total `$ 0`, discount `9200`; generation succeeds | §4.3 |
| AC-QTE-03 | M4.1 | Same job | Discount `0` (or omitted) | No `Descuento` row | §4.4 |
| AC-QTE-04 | M4.1 | Quote schema | `quantity` `0`, `1001` / `1`, `1000` / `4.0`, `"4"`, `4.5` | rejected / valid / rejected | §4.4 |
| AC-QTE-05 | M4.1 | Quote schema | `discount_percent` `12.5`, `10.0`, `"10"`, `101`, `-1` | All rejected | §4.4 |
| AC-QTE-06 | M4.1 | Quote schema | `custom` without `unit_price` (or `null`) | `missing` on `unit_price` | §4.4 |
| AC-QTE-07 | M4.1 | Quote schema | `3x` with `unit_price 5000` | `unit_price_not_allowed` on `unit_price` | §4.4 |
| AC-QTE-08 | M4.1 | Quote schema, `custom` | `unit_price` `0.3` / `300000001` / `0` | `1` / `less_than_equal` / `greater_than` | §3.1, §4.4 |
| AC-QTE-09 | M4.1 | OK job, catalog prices changed after saving | Quote `3x` | Uses stored `price_3x` | §4.4 |
| AC-QTE-10 | M4.1, M3.4 | FAILED job | Generate a quote (service) | `failed_job_quote` (no field → notify); in the UI the **Presupuesto PDF** action is enabled only for OK jobs | §4.2, §5 |
| AC-QTE-11 | M4.1 | OK job with `production_cost 0` and no supply line | Quote `2x` | `zero_unit_price` | §4.4 |
| AC-QTE-12 | M4.1 | Quote | `client_name` `""` or `"   "` / 100 chars / 101 chars | No `Cliente:` line / valid / `string_too_long` | §4.4 |
| AC-QTE-13 | M4.1 | Job 12 `"Engranaje ñandú"`, clock `2026-12-03T01:30Z` (22:30 on 02/12 in Mendoza) | Generate | Filename `cotizacion-12-engranaje-nandu-20261202.pdf`; `Fecha: 02/12/2026` | §4.4 |
| AC-QTE-14 | M4.1 | Part name `"🙂"` / a 60-char name | Generate | Slug `pieza` / slug truncated to 40 chars with no trailing `-` | §4.4 |
| AC-QTE-15 | M4.1 | Job without image / with image file missing | Generate | No image block and no empty space; missing file also logs one WARNING | §4.4 |
| AC-QTE-16 | M4.1, #99 | 100-char `BUSINESS_NAME`, 150-char part name, 100-char client name (no spaces), a `Filamentos` value of four distinct 50-char materials (206 chars), 9:19.5 portrait image, discount > 0, no notes, no selected supplies | Generate | Exactly 1 page; no text truncated | §4.4 *Single page* |
| AC-QTE-17 | M4.1 | Part name with an emoji and a CJK character | Generate | No failure; DB text unchanged | §1.1 |
| AC-QTE-18 | M4.1 | Any quote | Generate | Header `BUSINESS_NAME`, title `Presupuesto`, `Fecha: dd/mm/aaaa`, label/value table in the §4.4 order, footer *"Precios en ARS. Sin IVA."* | §4.4 |
| AC-QTE-19 | M3.1, M4.2 | Quote modal with valid inputs | Compare live total with the PDF total | Equal (`compute_quote()` shared) | §5, §7 |
| AC-QTE-20 | M4.1 | `fit_image()` at 150 dpi, box 80×90 mm | 900×1950 px / 3000×2000 px / 300×200 px | ≈ 41.5×90 mm / 80×53.3 mm / 50.8×33.9 mm (not upscaled) | §4.4 |
| AC-QTE-21 | M4.2 | Quote modal | Double-click download | One PDF generated (in-flight guard) | §5 |
| AC-QTE-22 | M4.1 | Quote with `quantity = 1000` | Generate | `Cantidad` row shows `1.000` | §4.4 |
| AC-QTE-23 | M4.2 | The official OK job (AC-PRC-31) | Open the quote modal | Client empty, quantity `1`, tier `3x`, discount `0`; live total `$ 2.300` | §5 |
| AC-QTE-24 | M4.2 | Quote modal | Quantity empty, discount `12,5`, or `custom` with an empty price | Live total shows `—`; with the discount `12,5` (or empty) the `Descuento` row shows `Descuento` with `—` | §5 |
| AC-QTE-25 | M4.2 | OK job with `production_cost 0` and no supply line | Download a `2x` quote | `zero_unit_price` message as a notify (no field); no file downloaded | §1.1, §4.4 |
| AC-QTE-26 | M4.2 | Quote modal, `custom`, price `1.500,5` | View live total, quantity 1 | Unit price rounded up to `1501`; live total `$ 1.501` | §3.1, §5 |
| AC-QTE-27 *(r3)* | M4.2 | Quote modal open for an OK job | In another tab the job is (a) changed to `FAILED`, or (b) deleted; then **Descargar** | (a) `failed_job_quote` notify, no download; (b) *"Este elemento ya no existe. Se actualizó la lista."*, the modal closes and the list reloads; no download | §5 *Quote PDF*, §1.1 |
| AC-QTE-28 *(r3)* | M4.2 | Quote modal open for the official job (AC-PRC-31, `3x` = `2300`) | In another tab the job's grams are edited so `price_3x` becomes `2400`; then **Descargar** | The PDF uses the stored value at download time: `Precio unitario $ 2.400` | §5 *Quote PDF* |
| AC-QTE-29 *(ui)* | M4.2 | OK job of §4.3 (`price_3x 2300`) | Open the quote modal; set quantity `4`, discount `10`; then discount `0` | Tier buttons `2x` `$ 1.600`, `3x` `$ 2.300`, `4x` `$ 3.100`, `5x` `$ 3.800`, `Otro precio`; preview rows `Cantidad 4`, `Precio unitario $ 2.300`, `Subtotal $ 9.200`, `Descuento (10 %) −$ 920`, `Total $ 8.280`; with discount `0` the `Descuento` row disappears | §4.3, §5 |
| AC-QTE-30 *(ui)* | M4.2 | OK job, quote modal | Choose **Otro precio**, type `1.500`, switch back to `3x`, **Descargar** | PDF with `price_3x` as unit price; no `unit_price_not_allowed` error; notify *"Presupuesto descargado."* | §5 *Quote PDF* |
| AC-QTE-31 *(D27)* | #96 | E4's `OK` job (tiers `2200 / 2800 / 3500 / 4100`) | Quote `3x`, quantity `4`, discount `10` | `subtotal 11200`, `total 10080`, `discount_amount 1120`; PDF rows `Precio unitario $ 2.800`, `Subtotal $ 11.200`, `Descuento (10 %) −$ 1.120`, `Total $ 10.080` | §4.3 E4, §4.4 |
| AC-QTE-32 *(D27)* | #96 | E8's job (`production_cost 0`, **Otro** `100`) | Quote `2x` | Succeeds with `Precio unitario $ 100` (no `zero_unit_price`) | §4.3 E8, §4.4 *Zero unit price* |
| AC-QTE-33 *(D28)* | #99 | Jobs with lines: `PLA`; `PLA` Blanco + `PLA` Negro; `PLA` + `PETG`; `PLA`, `PLA Silk`, `PLA Glow`, `PETG`; `PLA` + `pla` | Generate each PDF; open each quote modal | Row `Filamentos` (label) with `PLA` / `PLA` / `PLA, PETG` / `PLA, PLA Silk, PLA Glow, PETG` / `PLA`; the modal preview shows the same row | §4.4 *Filamentos row* (D28) |
| AC-QTE-34 *(D28)* | #99 | Job `printed_at` `01/03/2026`; clock `16/12/2026` | Generate | `Fecha: 16/12/2026` (generation date, not `printed_at`) | §4.4 (D28) |
| AC-QTE-35 *(D28, ui)* | #99 | E4's job; a job without supply lines | Open the quote modal | E4: `Notas (opcional)` empty and **Incluir insumos** unchecked with no supply checkbox; checking it shows `Imán 10 mm` and `Caja`, both checked. The other job: no **Incluir insumos** | §5 *Quote PDF* (D28) |
| AC-QTE-36 *(D28)* | #99 | E4's job | AC-QTE-31's quote with notes `"Entrega en 5 días"` and only `Caja` checked; then with neither | First PDF: a `Notas` section with the text and an `Insumos utilizados` list with only `Caja` (no quantity or price); prices as AC-QTE-31. Second: neither section | §4.4 *Notes and supplies* (D28) |
| AC-QTE-37 *(D28)* | #99 | Quote schema | `notes` `"   "` / 2000 chars / 2001 chars; `supply_line_ids` with 11 ids / `[5, 5, 7]` / `["3"]` | `None` / valid / `string_too_long`; `too_long` / accepted as `[5, 7]` (repeat dropped, first kept) / `int_type` | §4.4 `QuoteRequest` |
| AC-QTE-38 *(D28)* | #99 | Quote modal open for E4 with `Imán 10 mm` checked | In another tab the `Imán 10 mm` line is removed from the job; **Descargar** | The PDF lists no removed line (the id is dropped); no error; prices are the stored tiers at that moment | §4.4 `supply_line_ids` |
| AC-QTE-39 *(D28, ui, round 9 S6)* | #99 | E4's quote modal | Type notes; check **Incluir insumos** and uncheck `Imán 10 mm`; uncheck **Incluir insumos** and check it again; type 2001 characters in `Notas (opcional)` | Preview rows `Notas` (the text) and `Insumos utilizados` `Caja`; unchecking sends `supply_line_ids = []` and hides both supply checkboxes and the row; checking again shows both lines checked; 2001 characters: *"Máximo 2000 caracteres."* under `Notas (opcional)`, no download | §5 *Quote PDF* (D28) |
| AC-QTE-40 *(D28, round 9 S6)* | #99 | A job with 16 distinct 50-character materials and 10 supply lines | Download with 2000 characters of notes (one word with no spaces, plus line breaks) and every supply selected | One or more pages; `pypdf` extracts every material, the whole notes text and every supply name (nothing cut) | §4.4 *Single page*, *Notes and supplies* |
| AC-QTE-41 *(D28, ui, proposed S8)* | #99 | Quote modal open | Outside click / Esc with empty `Notas (opcional)`; then with notes typed | Empty: closes at once. With notes: stays open and *"¿Descartar los cambios?"* appears; **Descartar** closes it, **Seguir editando** keeps the notes | §5 *Quote PDF* (D28, D17) |
| AC-QTE-42 *(D29)* | #101, #102 | E1's job (`price_5x 3300`) | Quote `5x`, quantity `2`; schema `5x` with `unit_price 5000` | `Precio unitario $ 3.300`, `Total $ 6.600`; `unit_price_not_allowed` | §4.4 *Tier Authority* |
| AC-QTE-43 *(D29, ui)* | #101, #102 | E1's job | Open the quote modal; click `5x` | Buttons `2x`, `3x`, `4x`, `5x` `$ 3.300`, `Otro precio`; default tier `3x`; with `5x` the preview `Precio unitario $ 3.300` | §5 *Quote PDF* |
| AC-QTE-44 *(D29)* | #101, #102 | A job whose stored `price_5x` is `1.683.608.000.000` (E9); custom `unit_price` `300000001` | Quote `5x`, quantity `1000`; separately the custom price | The tier quote succeeds (no cap on stored tiers; `Total $ 1.683.608.000.000.000`); the custom price is `less_than_equal` (cap unchanged) | §4.4 |
