## 4. Business Rules, Calculations & PDF Specification

### 4.1. Rounding & Calculation Rules
* Intermediate math keeps full `Decimal` precision.
* All monetary results are **whole ARS**, rounded **up** with `ROUND_CEILING` to `Decimal("1")`. Rounding happens **only** on (input rounding of §3.1 and the display-only per-line cost below aside):
  1. `production_cost`
  2. Quote `total`
* Suggested tiers are `production_cost × factor + supplies_cost` (already whole numbers, no further rounding; decision D27). `discount_amount` is derived as `subtotal − total`, so any rounding difference favors the business.
* `production_cost = 0` is valid (e.g., a catalog with every cost at `0`), but quoting a job whose resolved unit price is `0` is rejected (see §4.4). With supplies, a tier can be above `0` while `production_cost` is `0` (E8).

**Production Cost Formula (decision D26: a job has filament lines `i = 1..n`, `1 <= n <= 16`):**
* Line `i`: grams `g_i` (the line's `grams_used`, rounded up to 0.1 **per line** on input) and snapshot price `p_i` (the line's `filament_price_kg_snapshot`)
* Filament cost = `Σ_i (g_i / Decimal("1000")) * p_i`
* Hours = `Decimal(print_time_minutes) / Decimal("60")`
* Energy cost = `(Decimal(printer_power_watts_snapshot) / Decimal("1000")) * Hours * kwh_cost_snapshot`
* Wear cost = `Hours * printer_wear_per_hour_snapshot`
* `production_cost` = `ceil(Filament cost + Energy cost + Wear cost)` (`quantize(Decimal("1"), rounding=ROUND_CEILING)`)
* **Implementation (M3.1, D26):** the formulas above are the definition, not the code. `Hours` is never computed as a `Decimal` (1/60 is not exact, and a whole sum would round up by 1 ARS). `pricing.py` sums everything as one integer numerator over `60000`, `N = Σ_i g_i·p_i·60 + watts·minutes·kwh + minutes·wear·1000`, and takes **one** exact ceiling over the whole sum with `divmod`: `production_cost = ceil(N / 60000)`, never a ceiling per line (`_docs/lessons.md` *Exact cost rounding*); `compute_quote` uses the same exact ceiling.
* **Per-line filament cost (display only, D26):** the job list's filament info dialog shows `ceil(g_i · p_i / 1000)` for each line (the pure helper `pricing.filament_line_cost(grams_used, price_kg) -> int`). It is not stored, and the shown line costs may add up to more than the filament part of `production_cost` (E3).

**Supplies (decision D27; a job has supply lines `j = 1..m`, `0 <= m <= 10`):**
* `supplies_cost = Σ_j quantity_j · unit_cost_snapshot_j` (whole numbers, exact, no rounding; `0` with no line)
* `total_cost = production_cost + supplies_cost`

**Suggested Prices (only when `status == "OK"`; supplies are added **after** the multiplication, D27):**
* `price_2x` = `production_cost * 2 + supplies_cost`
* `price_3x` = `production_cost * 3 + supplies_cost`
* `price_4x` = `production_cost * 4 + supplies_cost`
* `FAILED`: `production_cost`, `supplies_cost` and `total_cost` are computed over every filament line and every supply line; the tiers are `None` (owner confirmation, 2026-12-16).

**Quote:**
* `subtotal` = `unit_price * quantity`
* `total` = `ceil(subtotal * (Decimal(100) - discount_percent) / Decimal(100))` (`discount_percent` is an integer, §3.1)
* `discount_amount` = `subtotal - total`

### 4.2. Given / When / Then Scenarios
* **Snapshot groups (decisions D26, D27):**
  * **Production group:** `printer_name_snapshot`, `printer_power_watts_snapshot`, `printer_wear_per_hour_snapshot`, `kwh_cost_snapshot`, and every filament line's `filament_label_snapshot`, `filament_material_snapshot`, `filament_color_snapshot`, `filament_brand_snapshot` and `filament_price_kg_snapshot`. They move together: kept when the printer is unchanged **and** the **set** of filament ids is unchanged (grams and line order may change; each line copies the snapshots of the stored line with the same `filament_id`); otherwise every value of the group is recaptured from the current catalog rows and `DEFAULT_KWH_COST`.
  * **Catalog supply line:** keeps its stored `name_snapshot` and `unit_cost_snapshot` when the stored job already had a line with that `supply_id` (also when its quantity or position changed); otherwise it takes the current catalog name and unit cost.
  * **Otro line:** name and unit cost as typed; never recaptured.
  * The groups are independent: adding, removing or changing a supply line never recaptures the production group, and a production-group recapture never touches the supply lines.
* **Snapshot on Create:**
  * **Given** an active printer (`"Bambu Lab A1"`, `150 W`, `$ 100/h` wear), an active filament (`PLA`, `Negro`, `Grilon3`, `$ 20.000/kg`), and `DEFAULT_KWH_COST = 150`,
  * **When** a new `OK` print job is created with one filament line of `27.19` g (stored as `27.2`), `56` minutes and no supply line,
  * **Then** the snapshots store `"Bambu Lab A1"`, `150`, `100`, `150`, and on the line `"PLA Negro (Grilon3)"`, `PLA`, `Negro`, `Grilon3`, `20000`; `production_cost` is `659`, `supplies_cost` `0`, `total_cost` `659`, `price_2x` is `1318`, `price_3x` is `1977`, and `price_4x` is `2636` (E1).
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
  * **Then** the **whole** production group is recaptured (names/labels, material/color/brand, filament prices, printer power/wear from the currently selected items, plus the current `DEFAULT_KWH_COST`) and costs/prices are recalculated. The supply lines keep their own rule.
* **Single cost function:** every rule in this section is implemented once, in the pure function `pricing.compute_job_costs(job_state, existing_job | None, printer, filaments, supplies, kwh_cost) -> JobCosts`, where `filaments` and `supplies` are the catalog rows by id. `JobState` holds `filament_lines` (a tuple of `(filament_id, grams_used)`) and `supply_lines` (a tuple of `(supply_id | None, quantity, name | None, unit_cost | None)`) instead of one `filament_id` / `grams_used`. `JobCosts` returns the printer snapshots, `kwh_cost_snapshot`, one snapshot tuple per filament line, one per supply line, `production_cost`, `supplies_cost`, `total_cost`, and the three tier prices.
  * `job_state` is always the **merged final state**: on create, the validated `PrintJobCreate`; on edit, the stored job merged with the fields being changed (the same merged object `validate_job_state()` receives). It is never the partial `PATCH` body.
  * The job service's save path **and** the UI live preview (§5) both call it; neither reimplements the snapshot rule.
  * The manual snapshot refresh (decision D15, below) calls it with `existing_job=None`; that argument is the only difference (Otro lines are taken from the job as stored).
* **Manual snapshot refresh (decision D15):** snapshots keep the history, so nothing ever recalculates a saved job automatically: catalog edits and `DEFAULT_KWH_COST` changes never touch saved jobs (`AC-CAT-14`, `AC-JOB-21`). The user asks for a refresh explicitly, per job or in bulk.
  * **What is recaptured:** **Given** a saved job whose printer or filament later changed in the catalog, or a changed `DEFAULT_KWH_COST`, **when** it is refreshed, **then** the whole production group is recaptured from the job's **current** printer and filament rows and the current `DEFAULT_KWH_COST` (the value the running app loaded: a change in `.env` takes effect after a restart), every **catalog** supply line's name and unit cost are recaptured from its current `supplies` row (inactive ones too), and `production_cost`, `supplies_cost`, `total_cost` and the tiers are recalculated. **Otro** lines keep their typed name and cost. `printer_id`, the lines' `filament_id`, `grams_used`, `supply_id`, `quantity` and order, `status`, `failure_reason`, `print_time_minutes`, `part_name`, `notes`, `printed_at`, `created_at` and the image never change.
  * **Per job:** `update_job(db, job_id, data, image_intent="keep", image_data=None, *, refresh_snapshots=False)`. With `refresh_snapshots=True` the cost step gets `existing_job=None`; the check order is unchanged (`not_found`, the active checks only for an id that differs, `printed_at`, `validate_job_state()`), and the fields in `data` are applied in the same write. `PrintJobUpdate` has no such field: the flag is an action, not a job field. UI: each job list row's **Recalcular con precios actuales** action, one click with no confirmation (§5 *Row Actions*, decision D23).
  * **Bulk:** `recalculate_jobs(db, status=None) -> int` refreshes **every** job of the status filter (`None` = all, `"OK"`, `"FAILED"`), not only the 200 the list shows, and returns how many jobs changed. UI: the **Recalcular con precios actuales** button of the job list, which passes the current filter (§5).
  * **Inactive printer, filament or supply:** allowed; the ids do not change, so the active checks do not run (as in *Changed Item While Another Is Inactive*). The inactive item's current catalog values are recaptured.
  * **`FAILED` jobs:** included; `production_cost`, `supplies_cost` and `total_cost` are recalculated and `price_2x/3x/4x` stay `None`.
  * **No-op:** a job whose recaptured snapshots (job columns, every filament line and every supply line) and costs equal the stored ones is not written (`updated_at` unchanged, as in an empty `PATCH`); a changed job gets `updated_at = clock.now()`.
  * **Bulk transaction:** one transaction and one commit; any exception rolls back and no job changes. `kwh_cost` and `clock.now()` are read once per run, and each printer, filament and supply row once per run. Each run logs one `INFO` line, `Recalculated {changed} print jobs (status filter: {filter})`, where `{changed}` is the return value (the jobs whose values changed, not the jobs that matched) and `{filter}` is `OK`, `FAILED` or `all` (for `None`); no job text.
* **Failed Print Job (`FAILED`):**
  * **Given** a print job created or updated with `status == "FAILED"` and a non-empty `failure_reason`,
  * **When** saved,
  * **Then** `production_cost`, `supplies_cost` and `total_cost` are calculated over every filament and supply line and stored, while `price_2x`, `price_3x`, and `price_4x` are `None`, and quote PDF generation for that job is rejected (`422`, code `failed_job_quote`) (E6).
* **Failure Reason Whitespace:**
  * **Given** a print job with `status == "FAILED"` and a `failure_reason` containing only whitespace,
  * **When** it is created or updated,
  * **Then** the request is rejected with `422` (code `failure_reason_required`, same as an omitted reason); otherwise, leading and trailing whitespace is removed before storage.
* **Status transitions on partial `PATCH` (validated on the merged final state):** The service merges the stored job with the fields sent in the request and validates the **resulting** job with the same rules as a create.
  * **OK → FAILED without reason:** **Given** an `OK` job (its `failure_reason` is `None`), **when** it is patched with only `status = "FAILED"`, **then** the request is rejected with `422` (code `failure_reason_required`) and nothing changes.
  * **OK → FAILED with reason:** **Given** an `OK` job, **when** it is patched with `status = "FAILED"` and a non-empty `failure_reason`, **then** the reason is stored trimmed, `production_cost`, `supplies_cost` and `total_cost` are recalculated per the snapshot rules, and `price_2x/3x/4x` become `None`.
  * **FAILED → OK:** **Given** a `FAILED` job, **when** it is patched with `status = "OK"` (with or without `failure_reason` in the body), **then** `failure_reason` is set to `None` (any value sent is ignored), and `production_cost`, `supplies_cost`, `total_cost` and `price_2x/3x/4x` are recalculated per the snapshot rules.

### 4.3. Official Numerical Example (Acceptance Test)
* **Inputs:** `27.19` g PLA (stored as `27.2` g) at `$ 20.000/kg`, `56` min, printer `150 W`, electricity `$ 150/kWh`, wear `$ 100/h`.
* **Production:**
  * Filament: `27.2 / 1000 * 20000 = 544.00`
  * Hours: `56 / 60 = 0.933333...`
  * Energy: `0.150 * (56 / 60) * 150 = 21.00`
  * Wear: `(56 / 60) * 100 = 93.3333...`
  * Sum: `658.3333...` → `production_cost` = `659`
  * `price_2x` = `1318`, `price_3x` = `1977`, `price_4x` = `2636`
* **Quote:** `selected_tier = "3x"` (`1977`), `quantity = 4`, `discount_percent = 10`:
  * `subtotal` = `7908`
  * `total` = `ceil(7908 * 0.90)` = `ceil(7117.2)` = `7118` -> formatted as `"$ 7.118"` *(v1.4 said `7117`, which is a floor, not a ceiling)*
  * `discount_amount` = `7908 - 7118` = `790`
* **Quote with 100 % discount:** `total` = `0` (`"$ 0"`), `discount_amount` = `7908`.

**Worked examples with filament lines and supplies (decisions D26, D27).** Each example is an acceptance case (`AC-PRC-16` to `AC-PRC-24`, `AC-QTE-31`). `N` is the numerator over `60000` of §4.1. Supplies are in ARS per unit.

| # | Inputs | Result |
| --- | --- | --- |
| E1 | The official example above: one line (`27,2` g `PLA Negro (Grilon3)` at `$ 20.000/kg`), `56` min, `150` W, `$ 150/kWh`, wear `$ 100/h`; no supplies. A job migrated by `0002`-`0004` keeps its stored values (as E1 does for the official job) | `N = 32.640.000 + 1.260.000 + 5.600.000 = 39.500.000` -> `production_cost 659`, `supplies_cost 0`, `total_cost 659`, tiers `1318 / 1977 / 2636` |
| E2 | E1 + line 2 `PLA Glow (Grilon3)` at `$ 35.000/kg`, `10,5` g | `N = 32.640.000 + 22.050.000 + 1.260.000 + 5.600.000 = 61.550.000` -> `1025,83…` -> `production_cost 1026`; tiers `2052 / 3078 / 4104`; list `Gramos` `37,7 g`, `Filamento` `PLA`; info dialog line costs `$ 544`, `$ 368` |
| E3 | Printer `1` W, wear `0`, `DEFAULT_KWH_COST=0`, `1` min; two filaments at `$ 1.000/kg`, `0,5` g each | `N = 30.000 + 30.000 + 1·1·0 + 0 = 60.000` -> `production_cost 1` (one ceiling), not `2`; the info dialog shows `$ 1` on each line |
| E4 | E1 + catalog supply `Imán 10 mm` `$ 150` × `2` + **Otro** `Caja` `$ 500` × `1` | `supplies_cost 800`, `total_cost 1459`, tiers `2118 / 2777 / 3436`. Quote `3x`, quantity `4`, discount `10 %`: `subtotal 11108`, `total = ceil(9997,2) = 9998`, `discount_amount 1110`; PDF `Precio unitario` `$ 2.777` |
| E5 | E2 + E4's supplies | `production_cost 1026`, `supplies_cost 800`, `total_cost 1826`, tiers `2852 / 3878 / 4904` |
| E6 | E4 saved as `FAILED` | `production_cost 659`, `supplies_cost 800`, `total_cost 1459`, tiers `None` |
| E7 | E4 saved; then `AC-PRC-06`'s catalog changes (printer `"A1 mod"` `300` W, wear `200`; filament `Gris` `$ 30.000/kg`; `DEFAULT_KWH_COST=200`) and `Imán 10 mm` -> `$ 200`; refresh | `production_cost 1059`, `supplies_cost = 2·200 + 500 = 900` (**Otro** keeps `$ 500`), `total_cost 1959`, tiers `3018 / 4077 / 5136` |
| E8 | `AC-PRC-02` (every cost `0`) + **Otro** `$ 100` × `1` | `production_cost 0`, `total_cost 100`, tiers `100 / 100 / 100`; a `2x` quote is **not** `zero_unit_price` |
| E9 | Maximums: 16 lines (16 **distinct** active filaments, a filament is at most once per job) × `5000` g × `$ 2.000.000/kg`, `20160` min, `10000` W, wear `100000`, kWh `10000`; 10 supply lines × `100` × `$ 1.000.000` | `production_cost 227.200.000`, `supplies_cost 1.000.000.000`, `price_4x 1.908.800.000 < 2.147.483.647` (§1.3) |

### 4.4. Quote PDF & Custom Currency Formatting
* **Currency & Locale Independence:** Currency is `ARS` with no VAT in MVP. Format currency with a dedicated pure-Python formatter (no OS locale dependency): whole numbers, thousands separated by `.`, no decimals, prefixed with `"$ "` (e.g., `7118` -> `"$ 7.118"`).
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
  * `selected_tier`: one of `"2x"`, `"3x"`, `"4x"`, `"custom"`.
  * `unit_price`: required when `selected_tier == "custom"`, and must be omitted or `null` otherwise (a value with `"2x"`/`"3x"`/`"4x"` returns `422`, type `unit_price_not_allowed`, on field `unit_price`); `> 0` and `<= 300000000`; decimals rounded up to a whole number (order of checks per §3.1).
  * `discount_percent`: optional (default `0`); strict integer (`StrictInt`) from `0` to `100`, inclusive; `12.5`, `10.0`, and `"10"` return `422`. `100` is allowed and produces `$ 0`.
  * `unit_price` missing (or `null`) when `selected_tier == "custom"` returns `422` (Pydantic `missing` on field `unit_price`).
  * `notes` (decision D28): optional; trimmed; max `2000` characters (`string_too_long`); `""` or whitespace only is treated as `null`. *(Bounds proposed in #91, owner review.)*
  * `supply_line_ids` (decision D28): optional (default `[]`); `list[StrictInt]` with `Field(max_length=10)` (11 items -> `too_long`; `"3"` -> `int_type`); a repeated id is dropped silently, keeping the first occurrence (no error; the UI never sends one); the ids of the job's `print_job_supplies` rows to name in the PDF. The PDF service reads the job again and drops any id that is not one of the job's supply lines at that moment (the job was edited meanwhile), like the stored prices (*Tier Authority*). Supply lines keep their ids across edits that keep them (§3.1 *Writing the lines*), so only a removed line drops out. Prices never depend on it: supplies are already in the tiers (D27).
  * **Implementation of both `unit_price` rules:** a `field_validator("unit_price", mode="after")` with `Field(default=None, validate_default=True)` that reads `info.data["selected_tier"]` and raises `PydanticCustomError` (`missing` or `unit_price_not_allowed`). `selected_tier` is declared **before** `unit_price`, so it is in `info.data`; if `selected_tier` itself failed validation, the validator does nothing. A `model_validator` is not used, because its errors carry the model's `loc` instead of `unit_price`.
* **Zero unit price:** If the resolved unit price (the job's tier price, or the custom price) is `0`, the request is rejected with `422` (code `zero_unit_price`). A tier that includes supplies is above `0` even when `production_cost` is `0` (E8).
* **Quote output:** the PDF service returns the PDF bytes and the filename `cotizacion-{job_id}-{slug}-{AAAAMMDD}.pdf`, where the date is the generation date in `TIMEZONE`.
* **Slug rules:** Unicode NFKD normalization → drop non-ASCII characters → lowercase → replace each run of `[^a-z0-9]+` with `-` → strip leading/trailing `-` → truncate to 40 characters (and strip a trailing `-` again). If the result is empty, the slug is `"pieza"`. Examples: `"Engranaje ñandú"` → `engranaje-nandu`; `"🙂"` → `pieza`.
* **Tier Authority:** When generating a quote:
  * If `selected_tier` is `"2x"`, `"3x"`, or `"4x"`, the server uses the job's stored `price_2x`, `price_3x`, or `price_4x` (a client-supplied `unit_price` is rejected, see above).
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
    | `Precio unitario` | `$ 1.977` |
    | `Subtotal` | `$ 7.908` |
    | `Descuento (10 %)` | `−$ 790` (row present only if `discount_percent > 0`) |
    | `Total` | `$ 7.118` (bold) |

    Text cells wrap onto several lines (`fpdf2` `table()` or `multi_cell`); text is never truncated.
  * **`Filamentos` row (decision D28):** the `filament_material_snapshot` of every line in `position` order, without repeats, joined with `", "`; no colours or brands, also for a one-line job. Two materials are the same when they are equal under `sort_key()` (§5 *Catalog ordering*), and the first line's text is shown (proposed in #91, owner review). Pure helper `material_types(lines) -> str` in `services/`, unit-tested with: one line `PLA` -> `PLA`; `PLA` Blanco + `PLA` Negro -> `PLA`; `PLA` + `PETG` -> `PLA, PETG`; `PLA`, `PLA Silk`, `PLA Glow`, `PETG` -> `PLA, PLA Silk, PLA Glow, PETG`; `PLA` + `pla` -> `PLA`.
  * **Notes and supplies (decision D28):** below the table, only when the request has them: a `Notas` heading with the notes text (line breaks kept, wrapped, never cut); then an `Insumos utilizados` heading with one bulleted line per selected supply line, in `position` order, showing only its `name_snapshot` (no quantity, no price); two selected **Otro** lines with the same name are both listed (no deduplication). Nothing is added when `notes` is `null` and no supply line is selected. Prices, rows and the footer do not change.
  * Footer line: *"Precios en ARS. Sin IVA."* No validity date in the MVP.
  * **Single page:** with these long inputs (100-character `BUSINESS_NAME`, 150-character part name, and 100-character client name, each a single word **without spaces** so the wrap must break inside a word, a `Filamentos` row of four distinct 50-character materials (206 characters, about the old 204-character label), a 9:19.5 portrait image, discount line present) and **without** notes or selected supplies, the PDF has exactly **1 page**. With notes, selected supplies, or a longer `Filamentos` value (up to 16 distinct materials) the PDF may take a second page; text is never cut (D28, proposed in #91, owner review). A unit test asserts it with `len(pypdf.PdfReader(...).pages) == 1`.
  * No quote number in the MVP (quotes are not persisted).
