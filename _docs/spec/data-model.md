## 3. Data Model & Lifecycle Rules

### 3.1. Entities & Fields

**General validation rules (implemented once in `schemas/types.py`):**
* All string inputs are trimmed; required strings must be non-empty after trimming (`422`, type `string_too_short`, via `min_length=1`) and must not exceed their column length. `notes` and `failure_reason` (`Text` columns) are limited to `2000` characters after trimming (`string_too_long`).
* **`null` in `*Update` schemas:** an explicit `null` for a non-nullable column (e.g., `part_name`, `status`, `filaments`, `supplies`, `printer_id`, `power_watts`, `printed_at`) is rejected with type `missing` on that field, like an omitted required field on create. Only `notes` and `failure_reason` accept `null`. A unit test covers one field per schema.
* **Monetary inputs** (prices, wear cost, custom unit price, kWh cost, supply `unit_cost`) accept decimals and are rounded **up** to whole numbers (`ROUND_CEILING`). `grams_used` is rounded **up** to 1 decimal. Floats are converted per §1.1 (`Decimal(repr(v))`).
* **`discount_percent` is a whole number** (`StrictInt`, `0`–`100`); decimals are rejected with `422` instead of being rounded. (Rounding a discount up would favor the client, contradicting §4.1.)
* **Order of checks for rounded inputs:**
  1. The lower bound is checked on the **raw** value: negative values are rejected; for `grams_used` and `unit_price`, values `<= 0` are rejected.
  2. The value is rounded up.
  3. The upper bound is checked on the **rounded** value (the value that is stored).
  * Examples: `grams_used = -0.5` → `422`; `grams_used = 27.3` → `27.3` (not `27.4`); `grams_used = 27.19` → `27.2`; `grams_used = 4999.91` → `5000.0` (valid); `grams_used = 5000.01` → `5000.1` → `422`; `grams_used = 0.01` → `0.1` (valid); `unit_price = 0.3` → `1` (valid); `wear_cost_per_hour = 100000.2` → `100001` → `422`.
  * In Pydantic: a `BeforeValidator` checks the sign and rounds; `Field(le=...)` validates the maximum. Error types for each failure (`greater_than_equal`, `greater_than`, `less_than_equal`, `decimal_parsing`, `finite_number`) are defined in §1.1.
  * More examples: `grams_used = NaN` → `422` (`finite_number`); `price_per_kg = "1e999999"` → `422` (`less_than_equal`); `price_per_kg = "abc"` → `422` (`decimal_parsing`); `price_per_kg = -1` → `422` (`greater_than_equal`); `grams_used = 0` → `422` (`greater_than`).
* **Integer inputs** (`power_watts`, `print_time_minutes`, `printer_id`, a filament line's `filament_id`, a supply line's `supply_id` and `quantity`, quote `quantity`, `discount_percent`) are strict integers (`StrictInt`): `4.0`, `"4"`, and `4.5` are rejected with `422`.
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
* `print_time_minutes`: `Integer` (not null, `1`–`20160` = 2 weeks)
* `status`: `String(20)` (not null: `"OK"` or `"FAILED"`)
* `failure_reason`: `Text` (nullable; required and non-empty after trimming whitespace when `status == "FAILED"`; whitespace-only values are invalid with `422`, code `failure_reason_required`, checked by `validate_job_state()` per §1.1; trimmed before storage; forced to `None` when `status == "OK"`)
* `image_path`: `String(255)` (nullable; relative path inside `UPLOAD_DIR`; the image is optional)
* `notes`: `Text` (nullable; trimmed; an empty or whitespace-only string is stored as `None`)
* `printed_at`: `DateTime(timezone=True)` (not null, UTC; when the print actually happened; defaults to `now()` truncated to whole minutes on create; editable; truncated to whole minutes on input; must be timezone-aware (§1.2); `null` is rejected with `422` on both create and `PATCH` (omit the field to get `now()` on create); a value later than `now()` is rejected with `422`, code `printed_at_in_future`; the UI sends only a date, as 00:00 local in `TIMEZONE` (decision D22), and rows saved before D22 may hold a time, which is kept but not shown)
* `printer_name_snapshot`: `String(100)` (not null; printer `name` at capture time)
* `printer_power_watts_snapshot`: `Integer` (not null)
* `printer_wear_per_hour_snapshot`: `Integer` (not null)
* `kwh_cost_snapshot`: `Integer` (not null)
* `production_cost`: `Integer` (not null; filament lines, energy and wear, §4.1)
* `supplies_cost`: `Integer` (not null; `Σ quantity × unit_cost_snapshot` of the supply lines, `0` with none; decision D27)
* `total_cost`: `Integer` (not null; `production_cost + supplies_cost`; the job list `Costo`)
* `price_2x`: `Integer` (nullable; `production_cost × 2 + supplies_cost`; `None` when `status == "FAILED"`)
* `price_3x`: `Integer` (nullable; `production_cost × 3 + supplies_cost`; `None` when `status == "FAILED"`)
* `price_4x`: `Integer` (nullable; `production_cost × 4 + supplies_cost`; `None` when `status == "FAILED"`)
* `created_at`: `DateTime(timezone=True)` (not null, UTC; audit only)
* `updated_at`: `DateTime(timezone=True)` (not null, UTC; set on create and on every update, including image replacement/removal)

*(Decision: `custom_sale_price` is removed from `print_jobs`; custom quote pricing is specified per quote in the quote modal/request rather than stored as a single column on the print job.)*

*(Decision D26: one print job = one print of one part, with one print time and **1 to 16 filament lines** (`print_job_filaments`). `quantity` belongs to the quote, not the job. Splitting a job into multiple parts, or a print time per line, is out of scope for the MVP — see §8. The columns `filament_id`, `grams_used`, `filament_label_snapshot` and `filament_price_kg_snapshot` of the first schema moved to the filament lines in migration `0002`.)*

*(Decision D27: a job has **0 to 10 supply lines** (`print_job_supplies`); their total is `supplies_cost`, added after the tier multiplication, §4.1.)*

*(Decision: the printer snapshots, `kwh_cost_snapshot` and every filament line's snapshots form the **production group**: they are captured together and follow the same rules in §4.2; each catalog supply line has its own snapshot rule (§4.2). Job lists and quote PDFs display `printer_name_snapshot` and the line snapshots, so editing a catalog item never rewrites the history of existing jobs; only the manual **Recalcular con precios actuales** does, §4.2, decisions D15 and D23.)*

#### `print_job_filaments` (decision D26)
* `id`: `Integer` (PK)
* `print_job_id`: `Integer` (FK `print_jobs.id` `ON DELETE CASCADE`, not null)
* `position`: `Integer` (not null; 0-based line order as entered)
* `filament_id`: `Integer` (FK `filaments.id`, not null)
* `grams_used`: `Numeric(10, 1)` (not null, `> 0` and `<= 5000`, rounded up to 1 decimal per line on input)
* `filament_label_snapshot`: `String(210)` (not null; filament summary `"{material} {color} ({brand})"` at capture time; the longest possible label is 50 + 1 + 50 + 2 + 100 + 1 = 204 characters, and a unit test asserts that it fits)
* `filament_material_snapshot`: `String(50)` (not null)
* `filament_color_snapshot`: `String(50)` (not null)
* `filament_brand_snapshot`: `String(100)` (not null)
* `filament_price_kg_snapshot`: `Integer` (not null)
* Named unique constraints on `(print_job_id, position)` and `(print_job_id, filament_id)`: a filament appears at most once per job.
* ORM: `PrintJob.filament_lines`, ordered by `position`, `cascade="all, delete-orphan"`, loaded eagerly (`selectinload`) by `get_job` / `list_jobs`, so rendering after the session closes never lazy-loads.
* **Writing the lines (#92, #96):** filament lines are replaced by **delete, then flush, then insert** (the old rows are deleted and flushed before the new ones are added, so the named unique constraints never see two rows with the same `position` or `filament_id`; the new rows get new ids, and the stored snapshots are read before the delete). Supply lines are **updated in place** so their ids survive an edit (D28 selects them by id): a sent catalog line matches the stored line with the same `supply_id`, and the k-th sent **Otro** line matches the k-th stored **Otro** line; matched rows keep their id and get the new quantity, name, unit cost and position; unmatched stored rows are deleted and unmatched sent lines are inserted. To avoid a mid-flush clash on `(print_job_id, position)` (e.g. two lines swapped), the service first deletes the unmatched rows and moves every kept row to `position + 100`, flushes, then sets the final positions and inserts the new rows, and flushes again. A test swaps two filament lines and two supply lines.
* Input (`PrintJobCreate.filaments`, required, `1`–`16` items; `PrintJobUpdate.filaments`, optional, `null` rejected, a **full replacement** when sent): `FilamentLine = {filament_id: StrictInt, grams_used: Grams <= 5000}`. A list that is too short or too long is rejected with Pydantic `too_short` / `too_long` on `filaments`.

#### `supplies` (decision D27)
* `id`: `Integer` (PK)
* `name`: `String(100)` (not null; trimmed, `1`–`100` characters; duplicates allowed)
* `unit_cost`: `Integer` (not null, ARS, `0`–`1000000`; `Money`, rounded up)
* `is_active`: `Boolean` (default `True`, not null)
* `created_at`: `DateTime(timezone=True)` (not null, UTC)
* Ordered like the other catalogs (§5 *Catalog ordering*): active first, then by `name, id`.

#### `print_job_supplies` (decision D27)
* `id`: `Integer` (PK)
* `print_job_id`: `Integer` (FK `print_jobs.id` `ON DELETE CASCADE`, not null)
* `position`: `Integer` (not null; 0-based line order; named unique constraint on `(print_job_id, position)`)
* `supply_id`: `Integer` (FK `supplies.id`, **nullable**: `NULL` means an **Otro** line)
* `name_snapshot`: `String(100)` (not null; the catalog name at capture time, or the typed **Otro** name)
* `quantity`: `Integer` (not null, `1`–`100`)
* `unit_cost_snapshot`: `Integer` (not null, ARS, `0`–`1000000`; the catalog unit cost at capture time, or the typed **Otro** cost)
* A catalog supply appears at most once per job (checked by the service, `duplicate_supply`); **Otro** lines may repeat, also with the same name.
* ORM: `PrintJob.supply_lines`, ordered by `position`, `cascade="all, delete-orphan"`, loaded eagerly with the job.
* Input (`PrintJobCreate.supplies`, default `[]`, `0`–`10` items; `PrintJobUpdate.supplies`, optional, `null` rejected, a **full replacement** when sent; omitted, the stored lines are kept): `SupplyLine = {supply_id: StrictInt | None, quantity: StrictInt 1-100, name: TrimmedStr 1-100 | None, unit_cost: Money <= 1000000 | None}`. A catalog line (`supply_id` set) must omit `name` and `unit_cost` (or send `null`), else `422` with the custom type `otro_field_not_allowed` on that field; an **Otro** line (`supply_id` `null`) requires both (`missing`). 11 lines -> `too_long`.

**Migrations (decisions D26, D27):** the chain is `0001` -> `0002` (filament lines: create `print_job_filaments`, copy one line per existing job at `position 0` with its `filament_id`, `grams_used`, label and price snapshots, take material, color and brand from the filament's **current** catalog row, because the first schema has no separate snapshot for them; then drop the four `print_jobs` columns) -> `0003` (`supplies`) -> `0004` (`print_job_supplies`; `supplies_cost = 0` and `total_cost = production_cost` for existing jobs). The label and price snapshots are copied unchanged, so no `production_cost`, tier or `updated_at` changes. `0002` and `0004` are **one-way** (`downgrade()` raises `NotImplementedError`); `0003`'s `downgrade()` drops the table. The migrations use plain SQL (not the ORM models). The README tells the user to copy the database file before updating.
* **Foreign keys during migrations (SQLite):** dropping `print_jobs` columns (`0002`) and making `supplies_cost` / `total_cost` `NOT NULL` (`0004`, added nullable with `server_default="0"`, then `UPDATE … SET total_cost = production_cost`, then altered to `NOT NULL`) make Alembic batch mode recreate `print_jobs` (`DROP TABLE` + rename). With `PRAGMA foreign_keys=ON` that `DROP TABLE` would fire `ON DELETE CASCADE` and delete every filament line. So `migrate()` runs the upgrade on a connection where `PRAGMA foreign_keys=OFF` is set **before** the transaction begins (SQLite ignores the pragma inside a transaction); after the upgrade it runs `PRAGMA foreign_key_check`, which must return no rows (otherwise `migrate()` raises `ForeignKeyCheckError` and the app does not start), and turns the pragma back on. Every other connection keeps the `PRAGMA foreign_keys=ON` listener (§1.3). The developer `alembic` command goes through the same `env.py` and also turns the pragma off before upgrading. Because the batch recreate would reset the AUTOINCREMENT counter of `print_jobs`, `0002` keeps `sqlite_autoincrement` (batch `table_kwargs`) and its `sqlite_sequence` value, so a deleted job's id is still never reused (AC-JOB-42). On PostgreSQL (after the MVP) no table is recreated, so the pragma steps are SQLite only.

### 3.2. Deletion & Active Status Rules
* **Catalogs (`printers`, `filaments`, `supplies`):** Deactivate only (`is_active = False`); physical deletion is not supported in MVP. Inactive items can be reactivated (`is_active = True`). Deactivating an inactive item or reactivating an active one is an idempotent no-op (no error). Inactive items can be edited without reactivating them (the edit button stays available on greyed rows). Inactive items are excluded from new-job selectors and remain visible in historical jobs. When editing an existing job, an inactive printer, filament or supply may remain selected if it is not changed (for a line: if that job already had a line with that `filament_id` / `supply_id`); the selector displays the current item marked `(inactivo)`. Switching to a different item requires selecting an active one. Editing a catalog item (name, brand, material, color, prices, unit cost) does not affect existing jobs, because they use snapshots. Deactivating a supply never changes a job.
* **Catalog references (job service):** A `printer_id`, a line's `filament_id` or a line's `supply_id` that does not exist raises `NotFoundError` (`loc` `printer_id` / `filament_id` / `supply_id`, plus the line index for a line). One that exists but is inactive raises `DomainError` (codes `inactive_printer` / `inactive_filament` / `inactive_supply`) on create, and on edit when it is not already on the stored job (for the printer: when it differs from the job's current one). A filament or catalog supply repeated in a later line raises `duplicate_filament` / `duplicate_supply` on that line.
* **Check order (first failure wins):** (1) printer exists, (2) printer active (if changed), (3) each filament line in order: exists, active unless already on the stored job, not repeated in an earlier line, (4) each supply line in order: catalog supply exists, active unless already on the stored job, not repeated in an earlier line, (5) `printed_at`, (6) `validate_job_state()`. Line errors carry the line index (`DomainError(code, field, index=i)`, `NotFoundError(resource, loc, index=i)`), so the UI shows them under that line.
* **Print jobs (`print_jobs`):** Physical deletion deletes the database row, its filament and supply lines (FK `ON DELETE CASCADE`, with `PRAGMA foreign_keys=ON` on SQLite), and removes `image_path` from disk if present.
