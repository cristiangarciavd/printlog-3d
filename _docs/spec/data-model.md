## 3. Data Model & Lifecycle Rules

### 3.1. Entities & Fields

**General validation rules (implemented once in `schemas/types.py`):**
* All string inputs are trimmed; required strings must be non-empty after trimming (`422`, type `string_too_short`, via `min_length=1`) and must not exceed their column length. `notes` and `failure_reason` (`Text` columns) are limited to `2000` characters after trimming (`string_too_long`).
* **`null` in `*Update` schemas:** an explicit `null` for a non-nullable column (e.g., `part_name`, `status`, `grams_used`, `printer_id`, `power_watts`, `printed_at`) is rejected with type `missing` on that field, like an omitted required field on create. Only `notes` and `failure_reason` accept `null`. A unit test covers one field per schema.
* **Monetary inputs** (prices, wear cost, custom unit price, kWh cost) accept decimals and are rounded **up** to whole numbers (`ROUND_CEILING`). `grams_used` is rounded **up** to 1 decimal. Floats are converted per §1.1 (`Decimal(repr(v))`).
* **`discount_percent` is a whole number** (`StrictInt`, `0`–`100`); decimals are rejected with `422` instead of being rounded. (Rounding a discount up would favor the client, contradicting §4.1.)
* **Order of checks for rounded inputs:**
  1. The lower bound is checked on the **raw** value: negative values are rejected; for `grams_used` and `unit_price`, values `<= 0` are rejected.
  2. The value is rounded up.
  3. The upper bound is checked on the **rounded** value (the value that is stored).
  * Examples: `grams_used = -0.5` → `422`; `grams_used = 27.3` → `27.3` (not `27.4`); `grams_used = 27.19` → `27.2`; `grams_used = 4999.91` → `5000.0` (valid); `grams_used = 5000.01` → `5000.1` → `422`; `grams_used = 0.01` → `0.1` (valid); `unit_price = 0.3` → `1` (valid); `wear_cost_per_hour = 100000.2` → `100001` → `422`.
  * In Pydantic: a `BeforeValidator` checks the sign and rounds; `Field(le=...)` validates the maximum. Error types for each failure (`greater_than_equal`, `greater_than`, `less_than_equal`, `decimal_parsing`, `finite_number`) are defined in §1.1.
  * More examples: `grams_used = NaN` → `422` (`finite_number`); `price_per_kg = "1e999999"` → `422` (`less_than_equal`); `price_per_kg = "abc"` → `422` (`decimal_parsing`); `price_per_kg = -1` → `422` (`greater_than_equal`); `grams_used = 0` → `422` (`greater_than`).
* **Integer inputs** (`power_watts`, `print_time_minutes`, `printer_id`, `filament_id`, quote `quantity`, `discount_percent`) are strict integers (`StrictInt`): `4.0`, `"4"`, and `4.5` are rejected with `422`.
* **Number formats:** the schemas receive `int`/`Decimal` values; the UI parses es-AR text into them (see §5).

#### `users`
* `id`: `Integer` (PK)
* `username`: `String(50)` (unique, not null; lowercase, see §1.1 *Username rules*)
* `hashed_password`: `String(255)` (not null)
* `token_version`: `Integer` (default `0`, not null; incremented by `set-password`; see §1.1)
* `created_at`: `DateTime(timezone=True)` (not null, UTC)

#### `printers`
* `id`: `Integer` (PK)
* `name`: `String(100)` (not null, e.g., `"Bambu Lab A1"`; duplicates allowed)
* `power_watts`: `Integer` (not null, `1`–`10000`, e.g., `150`)
* `wear_cost_per_hour`: `Integer` (not null, ARS, `0`–`100000`)
* `is_active`: `Boolean` (default `True`, not null)
* `created_at`: `DateTime(timezone=True)` (not null, UTC)

#### `filaments`
* `id`: `Integer` (PK)
* `brand`: `String(100)` (not null)
* `material`: `String(50)` (not null, e.g., `"PLA"`, `"PETG"`)
* `color`: `String(50)` (not null; two filaments may share material, color, and brand, see §5 *Duplicate names*)
* `price_per_kg`: `Integer` (not null, ARS, `0`–`2000000`)
* `is_active`: `Boolean` (default `True`, not null)
* `created_at`: `DateTime(timezone=True)` (not null, UTC)

#### `print_jobs`
* `id`: `Integer` (PK; `sqlite_autoincrement=True`, so SQLite never reuses the id of a deleted job and a stale tab gets `not_found` instead of editing a newer job)
* `part_name`: `String(150)` (not null)
* `printer_id`: `Integer` (FK `printers.id`, not null)
* `filament_id`: `Integer` (FK `filaments.id`, not null)
* `grams_used`: `Numeric(10, 1)` (not null, `> 0` and `<= 5000`)
* `print_time_minutes`: `Integer` (not null, `1`–`20160` = 2 weeks)
* `status`: `String(20)` (not null: `"OK"` or `"FAILED"`)
* `failure_reason`: `Text` (nullable; required and non-empty after trimming whitespace when `status == "FAILED"`; whitespace-only values are invalid with `422`, code `failure_reason_required`, checked by `validate_job_state()` per §1.1; trimmed before storage; forced to `None` when `status == "OK"`)
* `image_path`: `String(255)` (nullable; relative path inside `UPLOAD_DIR`; the image is optional)
* `notes`: `Text` (nullable; trimmed; an empty or whitespace-only string is stored as `None`)
* `printed_at`: `DateTime(timezone=True)` (not null, UTC; when the print actually happened; defaults to `now()` truncated to whole minutes on create; editable; truncated to whole minutes on input; must be timezone-aware (§1.2); `null` is rejected with `422` on both create and `PATCH` (omit the field to get `now()` on create); a value later than `now()` is rejected with `422`, code `printed_at_in_future`; the UI sends only a date, as 00:00 local in `TIMEZONE` (decision D22), and rows saved before D22 may hold a time, which is kept but not shown)
* `printer_name_snapshot`: `String(100)` (not null; printer `name` at capture time)
* `filament_label_snapshot`: `String(210)` (not null; filament summary `"{material} {color} ({brand})"` at capture time; the longest possible label is 50 + 1 + 50 + 2 + 100 + 1 = 204 characters, and a unit test asserts that it fits)
* `filament_price_kg_snapshot`: `Integer` (not null)
* `printer_power_watts_snapshot`: `Integer` (not null)
* `printer_wear_per_hour_snapshot`: `Integer` (not null)
* `kwh_cost_snapshot`: `Integer` (not null)
* `production_cost`: `Integer` (not null)
* `price_2x`: `Integer` (nullable; `None` when `status == "FAILED"`)
* `price_3x`: `Integer` (nullable; `None` when `status == "FAILED"`)
* `price_4x`: `Integer` (nullable; `None` when `status == "FAILED"`)
* `created_at`: `DateTime(timezone=True)` (not null, UTC; audit only)
* `updated_at`: `DateTime(timezone=True)` (not null, UTC; set on create and on every update, including image replacement/removal)

*(Decision: `custom_sale_price` is removed from `print_jobs`; custom quote pricing is specified per quote in the quote modal/request rather than stored as a single column on the print job.)*

*(Decision: one print job = one print of one part with one filament. `quantity` belongs to the quote, not the job. Splitting a job into multiple parts/filaments is out of scope for the MVP — see §8.)*

*(Decision: the six `*_snapshot` columns are captured together and follow the same rules in §4.2. Job lists and quote PDFs display `printer_name_snapshot` and `filament_label_snapshot`, so editing a catalog item never rewrites the history of existing jobs; only the manual **Recalcular con precios actuales** does, §4.2, decision D15.)*

### 3.2. Deletion & Active Status Rules
* **Catalogs (`printers`, `filaments`):** Deactivate only (`is_active = False`); physical deletion is not supported in MVP. Inactive items can be reactivated (`is_active = True`). Deactivating an inactive item or reactivating an active one is an idempotent no-op (no error). Inactive items can be edited without reactivating them (the edit button stays available on greyed rows). Inactive items are excluded from new-job selectors and remain visible in historical jobs. When editing an existing job, an inactive printer or filament may remain selected if it is not changed; the selector displays the current item marked `(inactivo)`. Switching to a different item requires selecting an active one. Editing a catalog item (name, brand, material, color, prices) does not affect existing jobs, because they use snapshots.
* **Catalog references (job service):** A `printer_id`/`filament_id` that does not exist raises `NotFoundError`. One that exists but is inactive raises `DomainError` (codes `inactive_printer` / `inactive_filament`) on create, and on edit when it differs from the job's current one.
* **Print jobs (`print_jobs`):** Physical deletion deletes the database row and removes `image_path` from disk if present.
