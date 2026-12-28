## 4. Business Rules, Calculations & PDF Specification

### 4.1. Rounding & Calculation Rules
* Intermediate math is exact (`Decimal` inputs, exact fractions or integer numerators; never `float`).
* All monetary results are **whole ARS**. Rounding happens **only** on (input rounding of §3.1 and the display-only values below aside):
  1. `production_cost`: one ceiling (`ROUND_CEILING` to `Decimal("1")`)
  2. `labour_cost`: one ceiling (decision D30)
  3. the suggested tiers: rounded **up** to the hundred (decision D29)
  4. Quote `total`: one ceiling
  5. The calculator's price with commission (decision D32): one ceiling, then `round_up_100`; never stored
* **`round_up_100(x)`** (decision D29) = the smallest multiple of `100` that is `>= x`, for a whole `x >= 0`: `1977` -> `2000`, `2000` -> `2000`, `1` -> `100`, `0` -> `0`. Pure helper `pricing.round_up_100(x: int) -> int` with integer arithmetic only (`-(-x // 100) * 100`), unit-tested with those four values.
* `discount_amount` is derived as `subtotal − total`, so any rounding difference favors the business.
* `production_cost = 0` is valid (e.g., a catalog with every cost at `0`), but quoting a job whose resolved unit price is `0` is rejected (see §4.4). With supplies or labour, a tier can be above `0` while `production_cost` is `0` (E8).

**Production Cost Formula (decisions D26, D30; a job has filament lines `i = 1..n`, `1 <= n <= 16`):**
* Line `i`: grams `g_i` (the line's `grams_used`, rounded up to 0.1 **per line** on input) and snapshot price `p_i` (the line's `filament_price_kg_snapshot`)
* Hours `h = print_time_minutes / 60`
* Material `M = Σ_i g_i · p_i / 1000`
* Electricity `E = printer_power_watts_snapshot / 1000 · h · kwh_cost_snapshot`
* Wear `Wr = R / L · h`, with `R = printer_spare_parts_cost_snapshot` and `L = printer_useful_life_hours_snapshot` (exact; `R / L` is never rounded)
* Error margin `F = (M + E + Wr) · f / 100`, with `f = error_margin_percent_snapshot` (decision D30)
* `production_cost = ceil(M + E + Wr + F)`
* **Implementation (M3.1, D26, D30):** the formulas above are the definition, not the code. `h` and `R / L` are never computed as a `Decimal` (1/60 is not exact, and a whole sum would round up by 1 ARS). `pricing.py` builds one integer numerator over the common denominator `6.000.000 · L`: `N = (L · (Σ_i 10g_i·p_i·6 + watts·minutes·kwh) + R·minutes·1000) · (100 + f)`, where `10g_i` is the line's grams in tenths (a whole number, because grams have one decimal), and takes **one** exact ceiling with `divmod`: `production_cost = ceil(N / (6.000.000 · L))`, never a ceiling per line or per term (`_docs/lessons.md` *Exact cost rounding*). `compute_quote` uses the same exact ceiling. A `fractions.Fraction` computation of the formulas above is the test reference (§7).
* **Per-line filament cost (display only, D26):** the job list's filament info dialog shows `ceil(g_i · p_i / 1000)` for each line (the pure helper `pricing.filament_line_cost(grams_used, price_kg) -> int`), without the error margin. It is not stored, and the shown line costs need not add up to the filament part of `production_cost` (E3).
* **Wear per hour (display only, D30):** the printers table shows `ceil(R / L)` per hour (pure helper `pricing.wear_per_hour_display(R, L) -> int`); the cost always uses the exact `R / L`.

**Supplies (decision D27; a job has supply lines `j = 1..m`, `0 <= m <= 10`):**
* `supplies_cost = Σ_j quantity_j · unit_cost_snapshot_j` (whole numbers, exact, no rounding; `0` with no line)

**Labour (decision D30; two optional items, Diseño and Posprocesado):**
* An item is `0` with mode **No**, `amount` with **Monto fijo**, and `rate · minutes / 60` with **Por hora**.
* `labour_cost = ceil(design + post-processing)`: one ceiling over both items, computed exactly as `ceil((60 · Σ amounts + Σ rate · minutes) / 60)` (E14).
* Labour gets neither the error margin nor the multiplier.

**Totals:**
* `total_cost = production_cost + supplies_cost + labour_cost`

**Suggested Prices (only when `status == "OK"`; decision D29; supplies and labour are added **after** the multiplication, D27, D30):**
* `price_k = round_up_100(production_cost · k + supplies_cost + labour_cost)` for `k = 2, 3, 4, 5` (`price_2x`, `price_3x`, `price_4x`, `price_5x`)
* `FAILED`: `production_cost`, `supplies_cost`, `labour_cost` and `total_cost` are computed over every filament line, supply line and labour item; the four tiers are `None` (owner confirmation for supplies, 2026-12-16; D30 decision 5 for labour).
* The profit (`price_k − total_cost`) is never stored; only the **Calculadora** shows it (decision D32, below). Because of the rounding it can be up to `99` above `production_cost · (k − 1)`.

**Calculator (decision D32; the `/calculator` page, §5):**
* **One formula:** the pure function `pricing.compute_piece_costs(inputs: PieceInputs) -> PieceCosts` computes a piece from raw values; it reads nothing (no ORM rows, no ids, no variables) and uses the *Implementation* rule above (one integer numerator, one exact ceiling for `production_cost`, one for `labour_cost`; never `float`). `compute_job_costs()` (§4.2) builds a `PieceInputs` from the values it resolved (snapshots or current catalog rows, and the margin) with `commission_percent = 0`, and takes `production_cost`, `supplies_cost`, `labour_cost`, `total_cost` and the four tiers from the result; its signature, its snapshot rules and the `FAILED` rule (tiers `None`) do not change. So a job and the calculator with the same inputs give the same numbers (E17, E18, E20).
* **`PieceInputs`** (frozen dataclass in `services/pricing.py`; the values are already validated, §5 `/calculator` *Bounds*): `filament_lines: tuple[tuple[Decimal, int], ...]` (`(grams, price_kg)`, grams already rounded up to `0.1`, 1-16 lines), `minutes: int`, `watts: int`, `spare_parts_cost: int` (`R`), `useful_life_hours: int` (`L`), `kwh_cost: int`, `error_margin_percent: int` (`f`), `supply_lines: tuple[tuple[int, int], ...]` (`(quantity, unit_cost)`, 0-10 lines), `design: LabourState | None`, `postprocess: LabourState | None`, `commission_percent: int = 0` (`c`). A `commission_percent` outside `0..99` raises `ValueError` (the UI never sends one). The caller guarantees the other bounds, and grams already rounded up to `0.1` (`CalculatorInput` does both, §5), so `10g_i` is a whole number; the function does not re-check them.
* **`PieceCosts`** (frozen dataclass): the display terms `material`, `electricity`, `wear`, `error_margin`; `production_cost`, `supplies_cost`, `labour_cost`, `total_cost`; and `tiers`, a tuple of four `TierCosts(factor, price, profit, price_with_commission)` for `k = 2, 3, 4, 5`.
* **Display terms (display only, like the per-line filament cost):** `material = ceil(M)`, `electricity = ceil(E)`, `wear = ceil(Wr)`, `error_margin = ceil(F)`, each one exact ceiling of its own term (`M`, `E`, `Wr`, `F` as defined above, with integer numerators, never through a rounded `h` or `R / L`). They are not used in any other value and need not add up to `production_cost` (E21).
* **Profit:** `profit_k = price_k − total_cost` (never negative, since `price_k >= production_cost · k + supplies_cost + labour_cost >= total_cost`; `0` is possible, E22).
* **Commission:** `price_with_commission_k = round_up_100(ceil(price_k · 100 / (100 − c)))`, with `c` a whole percent `0..99`, computed with integers (`-(-price_k · 100 // (100 − c))`, then `round_up_100`), in the public helper `pricing.price_with_commission(price, commission_percent)`, which raises `ValueError` for a `c` outside `0..99` and is what `compute_piece_costs()` uses for every tier. It is the listed price that leaves `price_k` after the sales channel keeps `c %` (gross-up, `_docs/research/cost-calculators.md` §3.5), not `price_k · (1 + c / 100)`, which leaves less. With `c = 0` it equals `price_k` (E17, E18). The profit does not change with `c` (the commission is paid by the buyer's price, E19, E20). There is no upper bound on the result: `c = 99` multiplies by `100` (E23); values stay plain Python integers and are never stored.
* The calculator has no status: it always shows the four tiers.

**Quote:**
* `subtotal` = `unit_price * quantity`
* `total` = `ceil(subtotal * (Decimal(100) - discount_percent) / Decimal(100))` (`discount_percent` is an integer, §3.1)
* `discount_amount` = `subtotal - total`

### 4.2. Given / When / Then Scenarios
* **Snapshot groups (decisions D26, D27, D30):**
  * **Production group:** `printer_name_snapshot`, `printer_power_watts_snapshot`, `printer_spare_parts_cost_snapshot`, `printer_useful_life_hours_snapshot`, `kwh_cost_snapshot`, `error_margin_percent_snapshot` (decision D30, default 8), and every filament line's `filament_label_snapshot`, `filament_material_snapshot`, `filament_color_snapshot`, `filament_brand_snapshot` and `filament_price_kg_snapshot`. They move together: kept when the printer is unchanged **and** the **set** of filament ids is unchanged (grams and line order may change; each line copies the snapshots of the stored line with the same `filament_id`); otherwise every value of the group is recaptured from the current catalog rows and the current kWh and margin variables (`cost_variables`, §3.1).
  * **Catalog supply line:** keeps its stored `name_snapshot` and `unit_cost_snapshot` when the stored job already had a line with that `supply_id` (also when its quantity or position changed); otherwise it takes the current catalog name and unit cost.
  * **Otro line:** name and unit cost as typed; never recaptured.
  * **Error margin (decision D30, default 8, owner approval 2026-12-17):** `error_margin_percent_snapshot` belongs to the production group: it takes the margin variable on create, is kept by an edit that keeps the group (a plain edit never applies a new margin), and is recaptured with `R`, `L`, kWh and the filament prices by an edit that changes the printer or the set of filaments, and by the manual refresh (below).
  * **Labour (decision D30):** the job's labour items are inputs, not snapshots: an edit changes them only when it sends them, and nothing recaptures them. The labour rate variable only pre-fills the job modal (§5). `labour_cost` is computed from the stored items on every save and refresh.
  * The groups are independent: adding, removing or changing a supply line or a labour item never recaptures the production group, and a production-group recapture never touches the supply lines, the margin or the labour.
* **Snapshot on Create:**
  * **Given** an active printer (`"Bambu Lab A1"`, `150 W`, spare parts `$ 500.000`, useful life `5.000 h`, so `$ 100/h` of wear), an active filament (`PLA`, `Negro`, `Grilon3`, `$ 20.000/kg`), and the variables kWh `150` and error margin `0 %`,
  * **When** a new `OK` print job is created with one filament line of `27.19` g (stored as `27.2`), `56` minutes, no supply line and no labour,
  * **Then** the snapshots store `"Bambu Lab A1"`, `150`, `500000`, `5000`, `150`, margin `0`, and on the line `"PLA Negro (Grilon3)"`, `PLA`, `Negro`, `Grilon3`, `20000`; `production_cost` is `659`, `supplies_cost` `0`, `labour_cost` `0`, `total_cost` `659`, and the tiers are `1400`, `2000`, `2700` and `3300` (E1). With the default margin `15 %` the same job is the official example (§4.3): `758`.
* **Snapshot on Edit (Same Printer & Filaments):**
  * **Given** an existing print job whose filaments later change price or name in the catalog,
  * **When** the job is edited changing only grams, the order of the lines or `print_time_minutes` (keeping `printer_id` and the set of filament ids),
  * **Then** the whole production group is preserved and used to recalculate `production_cost` and suggested prices.
* **Snapshot on Edit (Changed Item While Another Is Inactive):**
  * **Given** an existing print job whose printer has since been deactivated (and possibly edited in the catalog),
  * **When** the job is edited changing only one line's filament to an active filament, or adding or removing a line (keeping the inactive printer),
  * **Then** the edit is allowed (the unchanged printer may stay inactive, §3.2) and the **whole** production group is recaptured, including the inactive printer's **current** catalog values and the current values of every other line's filament (inactive ones too); the same applies with a stored inactive filament kept on its line while the printer changes.
* **Snapshot on Edit (Changed Printer or Filament Set):**
  * **Given** an existing print job,
  * **When** it is edited with a different `printer_id`, or a different set of filament ids (a line added, removed, or its filament changed),
  * **Then** the **whole** production group is recaptured (names/labels, material/color/brand, filament prices, printer power, spare-parts price and useful life from the currently selected items, plus the current kWh and margin variables) and costs/prices are recalculated. The supply lines and the labour keep their own rules (E16).
* **Single cost function:** every rule in this section is implemented once, in the pure function `pricing.compute_job_costs(job_state, existing_job | None, printer, filaments, supplies, variables) -> JobCosts`, where `filaments` and `supplies` are the catalog rows by id and `variables` is the `CostVariables` of §3.1 (D30; it replaces the old `kwh_cost` argument). `JobState` holds `filament_lines` (a tuple of `(filament_id, grams_used)`), `supply_lines` (a tuple of `(supply_id | None, quantity, name | None, unit_cost | None)`) and `design` / `postprocess` (each `LabourState(mode, amount, rate, minutes)` or `None`, D30; both default to `None`, so a `JobState` built without them, as in AC-PRC-05, has no labour). `JobCosts` returns the printer snapshots (name, power, `R`, `L`), `kwh_cost_snapshot`, `error_margin_percent_snapshot`, one snapshot tuple per filament line, one per supply line, `production_cost`, `supplies_cost`, `labour_cost`, `total_cost`, and the four tier prices.
  * `job_state` is always the **merged final state**: on create, the validated `PrintJobCreate`; on edit, the stored job merged with the fields being changed (the same merged object `validate_job_state()` receives). It is never the partial `PATCH` body.
  * The job service's save path **and** the UI live preview (§5) both call it; neither reimplements the snapshot rule.
  * For the numbers it calls `compute_piece_costs()` (§4.1 *Calculator*, decision D32) with the resolved values; the snapshot rule stays here, the arithmetic there.
  * The manual snapshot refresh (decision D15, below) calls it with `existing_job=None`; that argument is the only difference (Otro lines and the labour items are taken from the job as stored). The margin follows the production group: with `existing_job=None`, or when the group is recaptured, it comes from `variables`; when the group is kept it is the job's `error_margin_percent_snapshot`.
* **Manual snapshot refresh (decision D15):** snapshots keep the history, so nothing ever recalculates a saved job automatically: catalog edits and changes to the variables (kWh price, error margin, labour rate; D30) never touch saved jobs (`AC-CAT-14`, `AC-JOB-21`). The user asks for a refresh explicitly, per job or in bulk.
  * **What is recaptured:** **Given** a saved job whose printer or filament later changed in the catalog, or changed variables, **when** it is refreshed, **then** the whole production group is recaptured from the job's **current** printer and filament rows and the current kWh variable, the error margin snapshot from the current margin variable (D30; a job migrated with `0` gets the margin here or on an edit that recaptures the group, E16), every **catalog** supply line's name and unit cost are recaptured from its current `supplies` row (inactive ones too), and `production_cost`, `supplies_cost`, `labour_cost`, `total_cost` and the tiers are recalculated. The variables are read from the database when the refresh runs, so a change saved on `/catalogs` applies at once (no restart). **Otro** lines keep their typed name and cost, and the labour items keep their stored mode, amount, rate and minutes (the labour rate variable is not used). `printer_id`, the lines' `filament_id`, `grams_used`, `supply_id`, `quantity` and order, `status`, `failure_reason`, `print_time_minutes`, the labour items, `part_name`, `notes`, `printed_at`, `created_at` and the image never change.
  * **Per job:** `update_job(db, job_id, data, image_intent="keep", image_data=None, *, refresh_snapshots=False)`. With `refresh_snapshots=True` the cost step gets `existing_job=None`; the check order is unchanged (`not_found`, the active checks only for an id that differs, `printed_at`, `validate_job_state()`), and the fields in `data` are applied in the same write. `PrintJobUpdate` has no such field: the flag is an action, not a job field. UI: each job list row's **Recalcular con precios actuales** action, one click with no confirmation (§5 *Row Actions*, decision D23).
  * **Bulk:** `recalculate_jobs(db, filters: JobFilter | None = None) -> int` refreshes **every** job matching the filters (decision D31: status, part name, printer, material, date range, §5 *Paging, filters and sort*; `None` or an empty `JobFilter` = all jobs), on every page, not only the page the list shows, and returns how many jobs changed. It uses the same where clause as `list_jobs()` / `count_jobs()` (one shared helper), ordered by `id`. Only a `JobFilter` or `None` is accepted (a bare status string is not). UI: the **Recalcular con precios actuales** button of the job list, which passes the current filters (§5). *(Before D31: `recalculate_jobs(db, status=None)`; a test may still pass a status through `JobFilter(status=…)`.)*
  * **Inactive printer, filament or supply:** allowed; the ids do not change, so the active checks do not run (as in *Changed Item While Another Is Inactive*). The inactive item's current catalog values are recaptured.
  * **`FAILED` jobs:** included; `production_cost`, `supplies_cost`, `labour_cost` and `total_cost` are recalculated and `price_2x` to `price_5x` stay `None`.
  * **No-op:** a job whose recaptured snapshots (job columns, the margin included, every filament line and every supply line) and costs equal the stored ones is not written (`updated_at` unchanged, as in an empty `PATCH`); a changed job gets `updated_at = clock.now()`.
  * **Bulk transaction:** one transaction and one commit; any exception rolls back and no job changes. The variables row and `clock.now()` are read once per run, and each printer, filament and supply row once per run. Each run logs one `INFO` line, `Recalculated {changed} print jobs (status filter: {filter})`, where `{changed}` is the return value (the jobs whose values changed, not the jobs that matched) and `{filter}` is the status filter, `OK`, `FAILED` or `all` (for no status); no job text, and none of the other D31 filter values (search text, printer, material, dates) is logged.
* **Failed Print Job (`FAILED`):**
  * **Given** a print job created or updated with `status == "FAILED"` and a non-empty `failure_reason`,
  * **When** saved,
  * **Then** `production_cost`, `supplies_cost`, `labour_cost` and `total_cost` are calculated over every filament line, supply line and labour item and stored, while `price_2x` to `price_5x` are `None`, and quote PDF generation for that job is rejected (`422`, code `failed_job_quote`) (E6).
* **Failure Reason Whitespace:**
  * **Given** a print job with `status == "FAILED"` and a `failure_reason` containing only whitespace,
  * **When** it is created or updated,
  * **Then** the request is rejected with `422` (code `failure_reason_required`, same as an omitted reason); otherwise, leading and trailing whitespace is removed before storage.
* **Status transitions on partial `PATCH` (validated on the merged final state):** The service merges the stored job with the fields sent in the request and validates the **resulting** job with the same rules as a create.
  * **OK → FAILED without reason:** **Given** an `OK` job (its `failure_reason` is `None`), **when** it is patched with only `status = "FAILED"`, **then** the request is rejected with `422` (code `failure_reason_required`) and nothing changes.
  * **OK → FAILED with reason:** **Given** an `OK` job, **when** it is patched with `status = "FAILED"` and a non-empty `failure_reason`, **then** the reason is stored trimmed, `production_cost`, `supplies_cost`, `labour_cost` and `total_cost` are recalculated per the snapshot rules, and `price_2x` to `price_5x` become `None`.
  * **FAILED → OK:** **Given** a `FAILED` job, **when** it is patched with `status = "OK"` (with or without `failure_reason` in the body), **then** `failure_reason` is set to `None` (any value sent is ignored), and `production_cost`, `supplies_cost`, `labour_cost`, `total_cost` and `price_2x` to `price_5x` are recalculated per the snapshot rules.

### 4.3. Official Numerical Example (Acceptance Test)
* **Inputs:** `27.19` g PLA (stored as `27.2` g) at `$ 20.000/kg`, `56` min, printer `150 W` with spare parts `$ 500.000` and useful life `5.000 h` (wear `$ 100/h`), electricity `$ 150/kWh`, the default error margin `15 %`, no supplies, no labour (decision D30, default 12, owner approval 2026-12-17: a fresh install gives these numbers). *(The same inputs at margin `0 %`, the pre-D30 official example, are E1: `$ 659`, quote `$ 7.200`.)*
* **Production:**
  * Filament: `27.2 / 1000 * 20000 = 544.00`
  * Hours: `56 / 60 = 0.933333...`
  * Energy: `0.150 * (56 / 60) * 150 = 21.00`
  * Wear: `500000 / 5000 * (56 / 60) = 93.3333...`
  * Base: `544 + 21 + 93.3333... = 658.3333...`
  * Error margin: `658.3333... * 15 / 100 = 98.75`
  * Sum: `757.0833...` → `production_cost` = `758`
  * Tiers before rounding `1516 / 2274 / 3032 / 3790` → `price_2x` = `1600`, `price_3x` = `2300`, `price_4x` = `3100`, `price_5x` = `3800` (D29)
* **Quote:** `selected_tier = "3x"` (`2300`), `quantity = 4`, `discount_percent = 10`:
  * `subtotal` = `9200`
  * `total` = `ceil(9200 * 0.90)` = `8280` -> formatted as `"$ 8.280"` *(before D29 / D30 the tier was `1977` and the total `ceil(7117.2) = 7118`; v1.4 said `7117`, which is a floor)*
  * `discount_amount` = `9200 - 8280` = `920`
* **Quote with 100 % discount:** `total` = `0` (`"$ 0"`), `discount_amount` = `9200`.

**Worked examples (decisions D26, D27, D29, D30, D32).** Each example is an acceptance case (`AC-PRC-16` to `AC-PRC-24`, `AC-PRC-31` to `AC-PRC-37`, `AC-QTE-31`; E17 to E23, the calculator of decision D32, are `AC-CALC-01` to `AC-CALC-07`). Unless a row says otherwise: the variables are kWh `$ 150` and error margin `0 %`; a printer "wear `$ w/h`" has spare parts `w × 5000` and useful life `5.000 h`; there is no labour. Supplies are in ARS per unit. "Raw" is `production_cost · k + supplies_cost + labour_cost` before `round_up_100`.

| # | Inputs | Result |
| --- | --- | --- |
| E1 | The official inputs at margin `0 %` (the pre-D30 official example): one line (`27,2` g `PLA Negro (Grilon3)` at `$ 20.000/kg`), `56` min, `150` W, wear `$ 100/h`; no supplies | `M 544 + E 21 + Wr 93,33… = 658,33…` -> `production_cost 659`, `supplies_cost 0`, `labour_cost 0`, `total_cost 659`; raw `1318 / 1977 / 2636 / 3295` -> tiers `1400 / 2000 / 2700 / 3300` |
| E2 | E1 + line 2 `PLA Glow (Grilon3)` at `$ 35.000/kg`, `10,5` g | `544 + 367,5 + 21 + 93,33… = 1025,83…` -> `production_cost 1026`; raw `2052 / 3078 / 4104 / 5130` -> tiers `2100 / 3100 / 4200 / 5200`; list `Gramos` `37,7 g`, `Filamento` `PLA`; info dialog line costs `$ 544`, `$ 368` |
| E3 | Printer `1` W, spare parts `0` (wear `0`), kWh `0`, `1` min; two filaments at `$ 1.000/kg`, `0,5` g each | `0,5 + 0,5 = 1` -> `production_cost 1` (one ceiling), not `2`; the info dialog shows `$ 1` on each line; tiers `100 / 100 / 100 / 100` |
| E4 | E1 + catalog supply `Imán 10 mm` `$ 150` × `2` + **Otro** `Caja` `$ 500` × `1` | `supplies_cost 800`, `total_cost 1459`; raw `2118 / 2777 / 3436 / 4095` -> tiers `2200 / 2800 / 3500 / 4100`. Quote `3x`, quantity `4`, discount `10 %`: `subtotal 11200`, `total 10080`, `discount_amount 1120`; PDF `Precio unitario` `$ 2.800` |
| E5 | E2 + E4's supplies | `production_cost 1026`, `supplies_cost 800`, `total_cost 1826`; raw `2852 / 3878 / 4904 / 5930` -> tiers `2900 / 3900 / 5000 / 6000` |
| E6 | E4 saved as `FAILED` | `production_cost 659`, `supplies_cost 800`, `total_cost 1459`, tiers `None` |
| E7 | E4 saved; then `AC-PRC-06`'s catalog changes (printer `"A1 mod"` `300` W, wear `$ 200/h`, i.e. spare parts `$ 1.000.000`; filament `Gris` `$ 30.000/kg`; kWh variable `200`; margin still `0 %`) and `Imán 10 mm` -> `$ 200`; refresh | `816 + 56 + 186,67… = 1058,67…` -> `production_cost 1059`, `supplies_cost = 2·200 + 500 = 900` (**Otro** keeps `$ 500`), `total_cost 1959`; raw `3018 / 4077 / 5136 / 6195` -> tiers `3100 / 4100 / 5200 / 6200` |
| E8 | `AC-PRC-02` (every cost `0`) + **Otro** `$ 100` × `1` | `production_cost 0`, `total_cost 100`, tiers `100 / 100 / 100 / 100`; a `2x` quote is **not** `zero_unit_price` |
| E9 | Maximums: 16 lines (16 **distinct** active filaments) × `5000` g × `$ 2.000.000/kg`, `20160` min, `10000` W, kWh `10000`, spare parts `500.000.000`, useful life `1` h, margin `100 %`; 10 supply lines × `100` × `$ 1.000.000`; both labour items **Por hora** `$ 1.000.000/h` × `20160` min | `M 160.000.000`, `E 33.600.000`, `Wr 168.000.000.000`, `F 168.193.600.000` -> `production_cost 336.387.200.000`; `supplies_cost 1.000.000.000`; `labour_cost 672.000.000`; `total_cost 338.059.200.000`; `price_5x 1.683.608.000.000`, above `2.147.483.647`, so the computed columns are `BigInteger` (§1.3) |
| E10 | The official example (§4.3): E1 with the default margin variable `15 %` | `F = 658,33… · 0,15 = 98,75`; `757,08…` -> `production_cost 758`, margin snapshot `15`; raw `1516 / 2274 / 3032 / 3790` -> tiers `1600 / 2300 / 3100 / 3800` |
| E11 | E10 + **Diseño** **Monto fijo** `$ 3.000` + **Posprocesado** **Por hora** `$ 5.000/h` × `30` min | `labour_cost = 3000 + 2500 = 5500`; `total_cost 6258`; raw `7016 / 7774 / 8532 / 9290` -> tiers `7100 / 7800 / 8600 / 9300` (labour is not multiplied) |
| E12 | E11 + E4's supplies, saved as `FAILED` | `production_cost 758`, `supplies_cost 800`, `labour_cost 5500`, `total_cost 7058`; tiers `None` |
| E13 | The reference calculator's defaults: one line `50` g at `$ 32.000/kg`, `150` min, `120` W, kWh `460`, spare parts `$ 300.000`, useful life `5.000 h`, margin `15 %` | `M 1600 + E 138 + Wr 150 = 1888`, `F 283,2` -> `production_cost 2172`; raw `4344 / 6516 / 8688 / 10860` -> tiers `4400 / 6600 / 8700 / 10900`; printers table `Desgaste` `$ 60/h` |
| E14 | E1 + **Diseño** **Por hora** `$ 1.000/h` × `1` min + **Posprocesado** **Por hora** `$ 1.000/h` × `2` min | `16,67… + 33,33… = 50` -> `labour_cost 50` (one ceiling), not `17 + 34 = 51`; `total_cost 709`; raw `1368 / 2027 / 2686 / 3345` -> tiers `1400 / 2100 / 2700 / 3400` |
| E15 | Migration: a job stored at `0004` as E4 (wear snapshot `100`, tiers `2118 / 2777 / 3436`), and E6's `FAILED` job; `0005`-`0007` run | Snapshots spare parts `500000`, useful life `5000`, margin `0`; no labour; `production_cost 659`, `supplies_cost 800`, `total_cost 1459` and `updated_at` unchanged; the `OK` job's tiers become `2200 / 2800 / 3500` and `price_5x 4100`; the `FAILED` job's four tiers stay `NULL`; `compute_job_costs()` on the migrated snapshots gives the same values |
| E16 | E15's `OK` job; catalog unchanged; variables kWh `150` and margin `15 %` | Edit only `part_name` (printer and filaments kept): margin stays `0`, no cost change. Edit to another printer with the same values: the production group is recaptured with the margin, margin snapshot `15`, `production_cost 758`. Refresh (row or bulk): the same, `production_cost 758`; in both, `total_cost 1558`, raw `2316 / 3074 / 3832 / 4590` -> tiers `2400 / 3100 / 3900 / 4600` |
| E17 | Calculator (D32) with E13's inputs: one line `50` g at `$ 32.000/kg`, `150` min, `120` W, spare parts `$ 300.000`, useful life `5.000 h`, kWh `460`, margin `15 %`; no supplies, no labour; commission `0` | Display `Material 1600`, `Electricidad 138`, `Desgaste 150`, `Margen de error 284` (`ceil(283,2)`); `production_cost 2172`, `total_cost 2172` and tiers `4400 / 6600 / 8700 / 10900`, as E13 through `compute_job_costs()`; `Ganancia 2228 / 4428 / 6528 / 8728`; `Con comisión` = the tiers |
| E18 | Calculator with the official inputs (E10): `27,2` g at `$ 20.000/kg`, `56` min, `150` W, spare parts `$ 500.000`, useful life `5.000 h`, kWh `150`, margin `15 %`; commission `0` | Display `544 / 21 / 94 / 99` (`ceil(93,33…)`, `ceil(98,75)`); `production_cost 758`, `total_cost 758`, tiers `1600 / 2300 / 3100 / 3800`, as E10; `Ganancia 842 / 1542 / 2342 / 3042`; `Con comisión 1600 / 2300 / 3100 / 3800` (`c = 0` changes nothing) |
| E19 | E18 with commission `10 %` | Tiers and `Ganancia` as E18; `Con comisión`: `1600 · 100 / 90 = 1777,77…` -> `1778` -> `1800`; `2555,55…` -> `2556` -> `2600`; `3444,44…` -> `3445` -> `3500`; `4222,22…` -> `4223` -> `4300` |
| E20 | Calculator with E11's inputs (E18 + **Diseño** **Monto fijo** `$ 3.000` + **Posprocesado** **Por hora** `$ 5.000/h` × `30` min), commission `13 %` | `labour_cost 5500`, `total_cost 6258`, tiers `7100 / 7800 / 8600 / 9300`, as E11; `Ganancia 842 / 1542 / 2342 / 3042`; `Con comisión`: `7100 · 100 / 87 = 8160,91…` -> `8161` -> `8200`; `8965,51…` -> `8966` -> `9000`; `9885,05…` -> `9886` -> `9900`; `10689,65…` -> `10690` -> `10700` |
| E21 | Calculator with E2's inputs (margin `0 %`, commission `0`) | Display `Material 912` (`ceil(911,5)`), `Electricidad 21`, `Desgaste 94`, `Margen de error 0`: they add up to `1027`, while `Costo de producción` is `1026` (one ceiling of `1025,83…`); tiers `2100 / 3100 / 4200 / 5200`, as E2 |
| E22 | Calculator: one line `0,1` g at `$ 0/kg`, `1` min, `1` W, spare parts `0`, useful life `1` h, kWh `0`, margin `0 %`; **Otro** supply `$ 100` × `1`; commission `50 %` | `production_cost 0`, `supplies_cost 100`, `total_cost 100`; tiers `100 / 100 / 100 / 100`; `Ganancia 0` on every tier; `Con comisión 200` on every tier |
| E23 | E18 with commission `99 %` | `Con comisión 160000 / 230000 / 310000 / 380000` (exact: `price_k · 100`); commission `100` is rejected by the input (*"El máximo es 99."*), never reaches the function |

### 4.4. Quote PDF & Custom Currency Formatting
* **Currency & Locale Independence:** Currency is `ARS` with no VAT in MVP. Format currency with a dedicated pure-Python formatter (no OS locale dependency): whole numbers, thousands separated by `.`, no decimals, prefixed with `"$ "` (e.g., `8280` -> `"$ 8.280"`, `1683608000000` -> `"$ 1.683.608.000.000"`).
* **`QuoteRequest` schema (built by the quote modal; shown as JSON for readability):**
  ```json
  {
    "client_name": "string | null",
    "quantity": 4,
    "selected_tier": "3x",
    "unit_price": null,
    "discount_percent": 10,
    "notes": "string | null",
    "supply_line_ids": []
  }
  ```
  * `client_name`: optional; trimmed; max `100` characters; `""` is treated as `null`.
  * `quantity`: strict integer (`StrictInt`) from `1` to `1000`, inclusive. `4.5`, `4.0`, and `"4"` all return `422`.
  * `selected_tier`: one of `"2x"`, `"3x"`, `"4x"`, `"5x"` (decision D29), `"custom"`.
  * `unit_price`: required when `selected_tier == "custom"`, and must be omitted or `null` otherwise (a value with `"2x"`/`"3x"`/`"4x"`/`"5x"` returns `422`, type `unit_price_not_allowed`, on field `unit_price`); `> 0` and `<= 300000000`; decimals rounded up to a whole number (order of checks per §3.1). *(D29 / D30 check: the cap stays `300.000.000`. It bounds only a typed custom price; a tier quote uses the stored tier, which can be far higher (E9: `price_5x` up to `1.683.608.000.000`), as it already could since D27 (`1.908.800.000`). Quote values are plain Python integers, never stored, so `quantity 1000` times the largest tier needs no bound.)*
  * `discount_percent`: optional (default `0`); strict integer (`StrictInt`) from `0` to `100`, inclusive; `12.5`, `10.0`, and `"10"` return `422`. `100` is allowed and produces `$ 0`.
  * `unit_price` missing (or `null`) when `selected_tier == "custom"` returns `422` (Pydantic `missing` on field `unit_price`).
  * `notes` (decision D28): optional; trimmed; max `2000` characters (`string_too_long`); `""` or whitespace only is treated as `null`. *(Bounds proposed in #91, owner review.)*
  * `supply_line_ids` (decision D28): optional (default `[]`); `list[StrictInt]` with `Field(max_length=10)` (11 items -> `too_long`; `"3"` -> `int_type`); a repeated id is dropped silently, keeping the first occurrence (no error; the UI never sends one); the ids of the job's `print_job_supplies` rows to name in the PDF. The PDF service reads the job again and drops any id that is not one of the job's supply lines at that moment (the job was edited meanwhile), like the stored prices (*Tier Authority*). Supply lines keep their ids across edits that keep them (§3.1 *Writing the lines*), so only a removed line drops out. Prices never depend on it: supplies are already in the tiers (D27).
  * **Implementation of both `unit_price` rules:** a `field_validator("unit_price", mode="after")` with `Field(default=None, validate_default=True)` that reads `info.data["selected_tier"]` and raises `PydanticCustomError` (`missing` or `unit_price_not_allowed`). `selected_tier` is declared **before** `unit_price`, so it is in `info.data`; if `selected_tier` itself failed validation, the validator does nothing. A `model_validator` is not used, because its errors carry the model's `loc` instead of `unit_price`.
* **Zero unit price:** If the resolved unit price (the job's tier price, or the custom price) is `0`, the request is rejected with `422` (code `zero_unit_price`). A tier that includes supplies is above `0` even when `production_cost` is `0` (E8).
* **Quote output:** the PDF service returns the PDF bytes and the filename `cotizacion-{job_id}-{slug}-{AAAAMMDD}.pdf`, where the date is the generation date in `TIMEZONE`.
* **Slug rules:** Unicode NFKD normalization → drop non-ASCII characters → lowercase → replace each run of `[^a-z0-9]+` with `-` → strip leading/trailing `-` → truncate to 40 characters (and strip a trailing `-` again). If the result is empty, the slug is `"pieza"`. Examples: `"Engranaje ñandú"` → `engranaje-nandu`; `"🙂"` → `pieza`.
* **Tier Authority:** When generating a quote:
  * If `selected_tier` is `"2x"`, `"3x"`, `"4x"` or `"5x"`, the server uses the job's stored `price_2x`, `price_3x`, `price_4x` or `price_5x` (a client-supplied `unit_price` is rejected, see above).
  * Only when `selected_tier == "custom"` does the server use the supplied `unit_price`.
* **PDF Layout & Contents:** A4 portrait, DejaVu Sans font.
  * Top: `BUSINESS_NAME` header, then the title **"Presupuesto"**, then `Fecha: dd/mm/aaaa` (the date the quote is generated, `clock.now()` in `TIMEZONE`, never the job's `printed_at`; decision D28) and `Cliente: <client_name>` (only if present).
  * Then the part image, **only if the job has one**, scaled to fit a box of **`80 mm` wide × `90 mm` tall**, aspect ratio preserved and never upscaled beyond its natural size at 150 dpi. The size is computed by the pure function `pdf_generator.fit_image(px_w, px_h, box_w_mm=80, box_h_mm=90, dpi=150) -> (w_mm, h_mm)`, unit-tested with a portrait, a landscape, and a small image (not upscaled). If the job has no image, or its file is missing on disk (see §1.1), the image block is omitted entirely, with no placeholder and no empty space, and the table moves up.
  * Then a two-column **label / value** table, one row per item, in this order (official example values):

    | Label | Value |
    | --- | --- |
    | `Pieza` | part name |
    | `Filamentos` | the distinct material types of the job's filament lines (decision D28), e.g. `PLA` or `PLA, PETG` |
    | `Cantidad` | `4` (es-AR integer with `.` thousands: `1000` → `1.000`) |
    | `Precio unitario` | `$ 2.300` |
    | `Subtotal` | `$ 9.200` |
    | `Descuento (10 %)` | `−$ 920` (row present only if `discount_percent > 0`) |
    | `Total` | `$ 8.280` (bold) |

    Text cells wrap onto several lines (`fpdf2` `table()` or `multi_cell`); text is never truncated.
  * **`Filamentos` row (decision D28):** the `filament_material_snapshot` of every line in `position` order, without repeats, joined with `", "`; no colours or brands, also for a one-line job. Two materials are the same when they are equal under `sort_key()` (§5 *Catalog ordering*), and the first line's text is shown (proposed in #91, owner review). Pure helper `material_types(lines) -> str` in `services/`, unit-tested with: one line `PLA` -> `PLA`; `PLA` Blanco + `PLA` Negro -> `PLA`; `PLA` + `PETG` -> `PLA, PETG`; `PLA`, `PLA Silk`, `PLA Glow`, `PETG` -> `PLA, PLA Silk, PLA Glow, PETG`; `PLA` + `pla` -> `PLA`.
  * **Notes and supplies (decision D28):** below the table, only when the request has them: a `Notas` heading with the notes text (line breaks kept, wrapped, never cut); then an `Insumos utilizados` heading with one bulleted line per selected supply line, in `position` order, showing only its `name_snapshot` (no quantity, no price); two selected **Otro** lines with the same name are both listed (no deduplication). Nothing is added when `notes` is `null` and no supply line is selected. Prices, rows and the footer do not change.
  * Footer line: *"Precios en ARS. Sin IVA."* No validity date in the MVP.
  * **Single page:** with these long inputs (100-character `BUSINESS_NAME`, 150-character part name, and 100-character client name, each a single word **without spaces** so the wrap must break inside a word, a `Filamentos` row of four distinct 50-character materials (206 characters, about the old 204-character label), a 9:19.5 portrait image, discount line present) and **without** notes or selected supplies, the PDF has exactly **1 page**. With notes, selected supplies, or a longer `Filamentos` value (up to 16 distinct materials) the PDF may take a second page; text is never cut (D28, proposed in #91, owner review). A unit test asserts it with `len(pypdf.PdfReader(...).pages) == 1`.
  * No quote number in the MVP (quotes are not persisted).
