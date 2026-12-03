Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F11. Quotes & PDF — §4.3, §4.4, §5

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-QTE-01 | M3.1, M4.1 | OK job from AC-PRC-01 | Quote `3x`, quantity `4`, discount `10` | Subtotal `7908`, total `7118`, discount `790`; PDF rows `Precio unitario $ 1.977`, `Subtotal $ 7.908`, `Descuento (10 %) −$ 790`, `Total $ 7.118` (bold) | §4.3, §4.4 |
| AC-QTE-02 | M3.1, M4.1 | Same job | Discount `100` | Total `$ 0`, discount `7908`; generation succeeds | §4.3 |
| AC-QTE-03 | M4.1 | Same job | Discount `0` (or omitted) | No `Descuento` row | §4.4 |
| AC-QTE-04 | M4.1 | Quote schema | `quantity` `0`, `1001` / `1`, `1000` / `4.0`, `"4"`, `4.5` | rejected / valid / rejected | §4.4 |
| AC-QTE-05 | M4.1 | Quote schema | `discount_percent` `12.5`, `10.0`, `"10"`, `101`, `-1` | All rejected | §4.4 |
| AC-QTE-06 | M4.1 | Quote schema | `custom` without `unit_price` (or `null`) | `missing` on `unit_price` | §4.4 |
| AC-QTE-07 | M4.1 | Quote schema | `3x` with `unit_price 5000` | `unit_price_not_allowed` on `unit_price` | §4.4 |
| AC-QTE-08 | M4.1 | Quote schema, `custom` | `unit_price` `0.3` / `300000001` / `0` | `1` / `less_than_equal` / `greater_than` | §3.1, §4.4 |
| AC-QTE-09 | M4.1 | OK job, catalog prices changed after saving | Quote `3x` | Uses stored `price_3x` | §4.4 |
| AC-QTE-10 | M4.1, M3.4 | FAILED job | Generate a quote (service) | `failed_job_quote` (no field → notify); in the UI the **Presupuesto PDF** action is enabled only for OK jobs | §4.2, §5 |
| AC-QTE-11 | M4.1 | OK job with `production_cost 0` | Quote `2x` | `zero_unit_price` | §4.4 |
| AC-QTE-12 | M4.1 | Quote | `client_name` `""` or `"   "` / 100 chars / 101 chars | No `Cliente:` line / valid / `string_too_long` | §4.4 |
| AC-QTE-13 | M4.1 | Job 12 `"Engranaje ñandú"`, clock `2026-12-03T01:30Z` (22:30 on 02/12 in Mendoza) | Generate | Filename `cotizacion-12-engranaje-nandu-20261202.pdf`; `Fecha: 02/12/2026` | §4.4 |
| AC-QTE-14 | M4.1 | Part name `"🙂"` / a 60-char name | Generate | Slug `pieza` / slug truncated to 40 chars with no trailing `-` | §4.4 |
| AC-QTE-15 | M4.1 | Job without image / with image file missing | Generate | No image block and no empty space; missing file also logs one WARNING | §4.4 |
| AC-QTE-16 | M4.1 | 100-char `BUSINESS_NAME`, 150-char part name, 100-char client name (no spaces), 204-char filament label, 9:19.5 portrait image, discount > 0 | Generate | Exactly 1 page; no text truncated | §4.4 |
| AC-QTE-17 | M4.1 | Part name with an emoji and a CJK character | Generate | No failure; DB text unchanged | §1.1 |
| AC-QTE-18 | M4.1 | Any quote | Generate | Header `BUSINESS_NAME`, title `Presupuesto`, `Fecha: dd/mm/aaaa`, label/value table in the §4.4 order, footer *"Precios en ARS. Sin IVA."* | §4.4 |
| AC-QTE-19 | M3.1, M4.2 | Quote modal with valid inputs | Compare live total with the PDF total | Equal (`compute_quote()` shared) | §5, §7 |
| AC-QTE-20 | M4.1 | `fit_image()` at 150 dpi, box 80×90 mm | 900×1950 px / 3000×2000 px / 300×200 px | ≈ 41.5×90 mm / 80×53.3 mm / 50.8×33.9 mm (not upscaled) | §4.4 |
| AC-QTE-21 | M4.2 | Quote modal | Double-click download | One PDF generated (in-flight guard) | §5 |
| AC-QTE-22 | M4.1 | Quote with `quantity = 1000` | Generate | `Cantidad` row shows `1.000` | §4.4 |
| AC-QTE-23 | M4.2 | OK job from AC-PRC-01 | Open the quote modal | Client empty, quantity `1`, tier `3x`, discount `0`; live total `$ 1.977` | §5 |
| AC-QTE-24 | M4.2 | Quote modal | Quantity empty, discount `12,5`, or `custom` with an empty price | Live total shows `—`; with the discount `12,5` (or empty) the `Descuento` row shows `Descuento` with `—` | §5 |
| AC-QTE-25 | M4.2 | OK job with `production_cost 0` | Download a `2x` quote | `zero_unit_price` message as a notify (no field); no file downloaded | §1.1, §4.4 |
| AC-QTE-26 | M4.2 | Quote modal, `custom`, price `1.500,5` | View live total, quantity 1 | Unit price rounded up to `1501`; live total `$ 1.501` | §3.1, §5 |
| AC-QTE-27 *(r3)* | M4.2 | Quote modal open for an OK job | In another tab the job is (a) changed to `FAILED`, or (b) deleted; then **Descargar** | (a) `failed_job_quote` notify, no download; (b) *"Este elemento ya no existe. Se actualizó la lista."*, the modal closes and the list reloads; no download | §5 *Quote PDF*, §1.1 |
| AC-QTE-28 *(r3)* | M4.2 | Quote modal open for the AC-PRC-01 job (`3x` = `1977`) | In another tab the job's grams are edited so `price_3x` becomes `2100`; then **Descargar** | The PDF uses the stored value at download time: `Precio unitario $ 2.100` | §5 *Quote PDF* |
| AC-QTE-29 *(ui)* | M4.2 | OK job of §4.3 (`price_3x 1977`) | Open the quote modal; set quantity `4`, discount `10`; then discount `0` | Tier buttons `2x` `$ 1.318`, `3x` `$ 1.977`, `4x` `$ 2.636`, `Otro precio`; preview rows `Cantidad 4`, `Precio unitario $ 1.977`, `Subtotal $ 7.908`, `Descuento (10 %) −$ 790`, `Total $ 7.118`; with discount `0` the `Descuento` row disappears | §4.3, §5 |
| AC-QTE-30 *(ui)* | M4.2 | OK job, quote modal | Choose **Otro precio**, type `1.500`, switch back to `3x`, **Descargar** | PDF with `price_3x` as unit price; no `unit_price_not_allowed` error; notify *"Presupuesto descargado."* | §5 *Quote PDF* |
