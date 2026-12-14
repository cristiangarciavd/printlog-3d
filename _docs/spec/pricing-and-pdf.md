## 4. Business Rules, Calculations & PDF Specification

### 4.1. Rounding & Calculation Rules
* Intermediate math keeps full `Decimal` precision.
* All monetary results are **whole ARS**, rounded **up** with `ROUND_CEILING` to `Decimal("1")`. Rounding happens **only** on:
  1. `production_cost`
  2. Quote `total`
* Suggested tiers are `production_cost × factor` (already whole numbers, no further rounding). `discount_amount` is derived as `subtotal − total`, so any rounding difference favors the business.
* `production_cost = 0` is valid (e.g., a catalog with every cost at `0`), but quoting a job whose resolved unit price is `0` is rejected (see §4.4).

**Production Cost Formula:**
* Filament cost = `(grams_used / Decimal("1000")) * filament_price_kg_snapshot`
* Hours = `Decimal(print_time_minutes) / Decimal("60")`
* Energy cost = `(Decimal(printer_power_watts_snapshot) / Decimal("1000")) * Hours * kwh_cost_snapshot`
* Wear cost = `Hours * printer_wear_per_hour_snapshot`
* `production_cost` = `ceil(Filament cost + Energy cost + Wear cost)` (`quantize(Decimal("1"), rounding=ROUND_CEILING)`)
* **Implementation (M3.1):** the formulas above are the definition, not the code. `Hours` is never computed as a `Decimal` (1/60 is not exact, and a whole sum would round up by 1 ARS). `pricing.py` sums everything as one integer numerator over `60000` (`grams*price*60 + watts*minutes*kwh + minutes*wear*1000`) and takes a single exact ceiling with `divmod`; `compute_quote` uses the same exact ceiling.

**Suggested Prices (only when `status == "OK"`):**
* `price_2x` = `production_cost * 2`
* `price_3x` = `production_cost * 3`
* `price_4x` = `production_cost * 4`

**Quote:**
* `subtotal` = `unit_price * quantity`
* `total` = `ceil(subtotal * (Decimal(100) - discount_percent) / Decimal(100))` (`discount_percent` is an integer, §3.1)
* `discount_amount` = `subtotal - total`

### 4.2. Given / When / Then Scenarios
* **Snapshot on Create:**
  * **Given** an active printer (`"Bambu Lab A1"`, `150 W`, `$ 100/h` wear), an active filament (`PLA`, `Negro`, `Grilon3`, `$ 20.000/kg`), and `DEFAULT_KWH_COST = 150`,
  * **When** a new `OK` print job is created with `27.19` g (stored as `27.2`) and `56` minutes,
  * **Then** snapshots store `"Bambu Lab A1"`, `"PLA Negro (Grilon3)"`, `20000`, `150`, `100`, and `150`, `production_cost` is `659`, `price_2x` is `1318`, `price_3x` is `1977`, and `price_4x` is `2636`.
* **Snapshot on Edit (Same Printer & Filament):**
  * **Given** an existing print job whose filament later changes price or name in the catalog,
  * **When** the job is edited changing only `grams_used` or `print_time_minutes` (keeping `printer_id` and `filament_id`),
  * **Then** all existing snapshots (`printer_name_snapshot`, `filament_label_snapshot`, `filament_price_kg_snapshot`, `printer_power_watts_snapshot`, `printer_wear_per_hour_snapshot`, `kwh_cost_snapshot`) are preserved and used to recalculate `production_cost` and suggested prices.
* **Snapshot on Edit (Changed Item While the Other Is Inactive):**
  * **Given** an existing print job whose printer has since been deactivated (and possibly edited in the catalog),
  * **When** the job is edited changing only `filament_id` to an active filament (keeping the inactive printer),
  * **Then** the edit is allowed (the unchanged printer may stay inactive, §3.2) and **all six** snapshots are recaptured, including the inactive printer's **current** catalog values; the same applies with printer and filament swapped.
* **Snapshot on Edit (Changed Printer or Filament):**
  * **Given** an existing print job,
  * **When** it is edited with a different `filament_id` **or** a different `printer_id`,
  * **Then** **all six** snapshots are recaptured (name/label, filament price, and printer power/wear from the currently selected items, plus the current `DEFAULT_KWH_COST`) and costs/prices are recalculated.
* **Single cost function:** every rule in this section is implemented once, in the pure function `pricing.compute_job_costs(job_state, existing_job | None, printer, filament, kwh_cost) -> JobCosts` (the six snapshots, `production_cost`, and the three tier prices).
  * `job_state` is always the **merged final state**: on create, the validated `PrintJobCreate`; on edit, the stored job merged with the fields being changed (the same merged object `validate_job_state()` receives). It is never the partial `PATCH` body.
  * The job service's save path **and** the UI live preview (§5) both call it; neither reimplements the snapshot rule.
  * The manual snapshot refresh (decision D15, below) calls it with `existing_job=None`; that argument is the only difference.
* **Manual snapshot refresh (decision D15):** snapshots keep the history, so nothing ever recalculates a saved job automatically: catalog edits and `DEFAULT_KWH_COST` changes never touch saved jobs (`AC-CAT-14`, `AC-JOB-21`). The user asks for a refresh explicitly, per job or in bulk.
  * **What is recaptured:** **Given** a saved job whose printer or filament later changed in the catalog, or a changed `DEFAULT_KWH_COST`, **when** it is refreshed, **then** all six snapshots are recaptured from the job's **current** printer and filament rows and the current `DEFAULT_KWH_COST` (the value the running app loaded: a change in `.env` takes effect after a restart), and `production_cost` and the tiers are recalculated. `printer_id`, `filament_id`, `status`, `failure_reason`, `grams_used`, `print_time_minutes`, `part_name`, `notes`, `printed_at`, `created_at` and the image never change.
  * **Per job:** `update_job(db, job_id, data, image_intent="keep", image_data=None, *, refresh_snapshots=False)`. With `refresh_snapshots=True` the cost step gets `existing_job=None`; the check order is unchanged (`not_found`, the active checks only for an id that differs, `printed_at`, `validate_job_state()`), and the fields in `data` are applied in the same write. `PrintJobUpdate` has no such field: the flag is an action, not a job field. UI: each job list row's **Recalcular con precios actuales** action, one click with no confirmation (§5 *Row Actions*, decision D23).
  * **Bulk:** `recalculate_jobs(db, status=None) -> int` refreshes **every** job of the status filter (`None` = all, `"OK"`, `"FAILED"`), not only the 200 the list shows, and returns how many jobs changed. UI: the **Recalcular con precios actuales** button of the job list, which passes the current filter (§5).
  * **Inactive printer or filament:** allowed; the ids do not change, so the active checks do not run (as in *Changed Item While the Other Is Inactive*). The inactive item's current catalog values are recaptured.
  * **`FAILED` jobs:** included; `production_cost` is recalculated and `price_2x/3x/4x` stay `None`.
  * **No-op:** a job whose recaptured snapshots and costs equal the stored ones is not written (`updated_at` unchanged, as in an empty `PATCH`); a changed job gets `updated_at = clock.now()`.
  * **Bulk transaction:** one transaction and one commit; any exception rolls back and no job changes. `kwh_cost` and `clock.now()` are read once per run, and each printer and filament row once per run. Each run logs one `INFO` line, `Recalculated {changed} print jobs (status filter: {filter})`, where `{changed}` is the return value (the jobs whose values changed, not the jobs that matched) and `{filter}` is `OK`, `FAILED` or `all` (for `None`); no job text.
* **Failed Print Job (`FAILED`):**
  * **Given** a print job created or updated with `status == "FAILED"` and a non-empty `failure_reason`,
  * **When** saved,
  * **Then** `production_cost` is calculated and stored, while `price_2x`, `price_3x`, and `price_4x` are `None`, and quote PDF generation for that job is rejected (`422`, code `failed_job_quote`).
* **Failure Reason Whitespace:**
  * **Given** a print job with `status == "FAILED"` and a `failure_reason` containing only whitespace,
  * **When** it is created or updated,
  * **Then** the request is rejected with `422` (code `failure_reason_required`, same as an omitted reason); otherwise, leading and trailing whitespace is removed before storage.
* **Status transitions on partial `PATCH` (validated on the merged final state):** The service merges the stored job with the fields sent in the request and validates the **resulting** job with the same rules as a create.
  * **OK → FAILED without reason:** **Given** an `OK` job (its `failure_reason` is `None`), **when** it is patched with only `status = "FAILED"`, **then** the request is rejected with `422` (code `failure_reason_required`) and nothing changes.
  * **OK → FAILED with reason:** **Given** an `OK` job, **when** it is patched with `status = "FAILED"` and a non-empty `failure_reason`, **then** the reason is stored trimmed, `production_cost` is recalculated per the snapshot rules, and `price_2x/3x/4x` become `None`.
  * **FAILED → OK:** **Given** a `FAILED` job, **when** it is patched with `status = "OK"` (with or without `failure_reason` in the body), **then** `failure_reason` is set to `None` (any value sent is ignored), and `production_cost` and `price_2x/3x/4x` are recalculated per the snapshot rules.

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

### 4.4. Quote PDF & Custom Currency Formatting
* **Currency & Locale Independence:** Currency is `ARS` with no VAT in MVP. Format currency with a dedicated pure-Python formatter (no OS locale dependency): whole numbers, thousands separated by `.`, no decimals, prefixed with `"$ "` (e.g., `7118` -> `"$ 7.118"`).
* **`QuoteRequest` schema (built by the quote modal; shown as JSON for readability):**
  ```json
  {
    "client_name": "string | null",
    "quantity": 4,
    "selected_tier": "3x",
    "unit_price": null,
    "discount_percent": 10
  }
  ```
  * `client_name`: optional; trimmed; max `100` characters; `""` is treated as `null`.
  * `quantity`: strict integer (`StrictInt`) from `1` to `1000`, inclusive. `4.5`, `4.0`, and `"4"` all return `422`.
  * `selected_tier`: one of `"2x"`, `"3x"`, `"4x"`, `"custom"`.
  * `unit_price`: required when `selected_tier == "custom"`, and must be omitted or `null` otherwise (a value with `"2x"`/`"3x"`/`"4x"` returns `422`, type `unit_price_not_allowed`, on field `unit_price`); `> 0` and `<= 300000000`; decimals rounded up to a whole number (order of checks per §3.1).
  * `discount_percent`: optional (default `0`); strict integer (`StrictInt`) from `0` to `100`, inclusive; `12.5`, `10.0`, and `"10"` return `422`. `100` is allowed and produces `$ 0`.
  * `unit_price` missing (or `null`) when `selected_tier == "custom"` returns `422` (Pydantic `missing` on field `unit_price`).
  * **Implementation of both `unit_price` rules:** a `field_validator("unit_price", mode="after")` with `Field(default=None, validate_default=True)` that reads `info.data["selected_tier"]` and raises `PydanticCustomError` (`missing` or `unit_price_not_allowed`). `selected_tier` is declared **before** `unit_price`, so it is in `info.data`; if `selected_tier` itself failed validation, the validator does nothing. A `model_validator` is not used, because its errors carry the model's `loc` instead of `unit_price`.
* **Zero unit price:** If the resolved unit price (the job's tier price, or the custom price) is `0`, the request is rejected with `422` (code `zero_unit_price`).
* **Quote output:** the PDF service returns the PDF bytes and the filename `cotizacion-{job_id}-{slug}-{AAAAMMDD}.pdf`, where the date is the generation date in `TIMEZONE`.
* **Slug rules:** Unicode NFKD normalization → drop non-ASCII characters → lowercase → replace each run of `[^a-z0-9]+` with `-` → strip leading/trailing `-` → truncate to 40 characters (and strip a trailing `-` again). If the result is empty, the slug is `"pieza"`. Examples: `"Engranaje ñandú"` → `engranaje-nandu`; `"🙂"` → `pieza`.
* **Tier Authority:** When generating a quote:
  * If `selected_tier` is `"2x"`, `"3x"`, or `"4x"`, the server uses the job's stored `price_2x`, `price_3x`, or `price_4x` (a client-supplied `unit_price` is rejected, see above).
  * Only when `selected_tier == "custom"` does the server use the supplied `unit_price`.
* **PDF Layout & Contents:** A4 portrait, DejaVu Sans font.
  * Top: `BUSINESS_NAME` header, then the title **"Presupuesto"**, then `Fecha: dd/mm/aaaa` (generation date, `TIMEZONE`) and `Cliente: <client_name>` (only if present).
  * Then the part image, **only if the job has one**, scaled to fit a box of **`80 mm` wide × `90 mm` tall**, aspect ratio preserved and never upscaled beyond its natural size at 150 dpi. The size is computed by the pure function `pdf_generator.fit_image(px_w, px_h, box_w_mm=80, box_h_mm=90, dpi=150) -> (w_mm, h_mm)`, unit-tested with a portrait, a landscape, and a small image (not upscaled). If the job has no image, or its file is missing on disk (see §1.1), the image block is omitted entirely, with no placeholder and no empty space, and the table moves up.
  * Then a two-column **label / value** table, one row per item, in this order (official example values):

    | Label | Value |
    | --- | --- |
    | `Pieza` | part name |
    | `Filamento` | `filament_label_snapshot` |
    | `Cantidad` | `4` (es-AR integer with `.` thousands: `1000` → `1.000`) |
    | `Precio unitario` | `$ 1.977` |
    | `Subtotal` | `$ 7.908` |
    | `Descuento (10 %)` | `−$ 790` (row present only if `discount_percent > 0`) |
    | `Total` | `$ 7.118` (bold) |

    Text cells wrap onto several lines (`fpdf2` `table()` or `multi_cell`); text is never truncated.
  * Footer line: *"Precios en ARS. Sin IVA."* No validity date in the MVP.
  * **Single page:** with every input at its maximum (100-character `BUSINESS_NAME`, 150-character part name, and 100-character client name, each a single word **without spaces** so the wrap must break inside a word, 204-character filament label, a 9:19.5 portrait image, discount line present), the PDF has exactly **1 page**. A unit test asserts it with `len(pypdf.PdfReader(...).pages) == 1`.
  * No quote number in the MVP (quotes are not persisted).
