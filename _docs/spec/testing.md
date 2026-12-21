## 7. Testing Strategy (`uv run pytest`)

* **No External Services:** Runs offline with `uv run pytest`.
* **CI:** `.github/workflows/tests.yml` runs on every `pull_request` and on `push` to `main`, with `uv sync --locked` and the `uv` cache, and runs the suite on `ubuntu-latest` (Python 3.12). Branch protection on `main` requires this check. Windows CI is post-MVP (§8). Windows is verified by a **manual** `uv run pytest` run **on the M1.1c PR branch, before merge** (to surface path, file-locking, and `tzdata` issues early) and again before closing the MVP; both runs are recorded in the run log of `_docs/process.md`.
* **Test Database & Uploads Isolation (`tests/conftest.py`):**
  * Uses a per-test SQLite database (in-memory with `StaticPool` or a temporary file) with `Base.metadata.create_all` / `drop_all`, exposed as a `db` fixture (a `Session`). Services are tested by passing that session directly.
  * An `engine` fixture builds the test engine and replaces the one cached by `database.get_engine()` (`monkeypatch`), so `get_db`, `db_session()`, and services all use the test database; `app.dependency_overrides` is not needed. The `TestClient` uses the module-level `app` (§1.1 *App lifecycle*) through **one** `client` fixture (`with TestClient(app)` entered once), so NiceGUI's startup hooks run once per test session. It is package-scoped in `tests/integration/conftest.py` (the only users), so the `TestClient` and the NiceGUI loop it runs in a portal thread close before `tests/ui`; left open, that loop's `Slot.prune_stacks` timer empties the `User` tests' slot stacks (#118).
  * Async tests use `@pytest.mark.anyio` (the `anyio` pytest plugin ships with `anyio`, already installed through Starlette). `pytest-asyncio` is a **test-only** dependency (dev dependency group, decision D9), present only because NiceGUI's `User` plugin needs it, with `asyncio_mode = "strict"` so it never picks up tests that did not opt in, and `asyncio_default_fixture_loop_scope = "function"`. Every module in `tests/ui/` sets `pytestmark = pytest.mark.asyncio` (the plugin's `user` fixture is a pytest-asyncio fixture); every other async test keeps `@pytest.mark.anyio`.
  * Points `UPLOAD_DIR` to `tmp_path`, so test uploads never touch `data/uploads`.
  * Settings are overridable per test only through the `settings` fixture (environment variables + `get_settings.cache_clear()`, with `PRINTLOG_HOME` always in `tmp_path`, §1.1 *Settings access*), including the "trap `.env`" test. The fixture also calls `database.reset_engine()` before and after each test, so no file-backed engine (from `bootstrap()` or the CLI) outlives its test or keeps a SQLite file in `tmp_path` locked on Windows; the `engine` fixture still replaces the cached engine for service tests.
  * At module top level (test modules import `printlog.main`, and therefore `nicegui`, at collection time, before any `tmp_path` exists), sets `PRINTLOG_HOME` and `NICEGUI_STORAGE_PATH` to `tempfile.mkdtemp()` directories and the dummy web secrets, so the developer's `.env` is never read even at import; the `settings` fixture is **autouse**, so tests never write to the developer's `.nicegui/`.
* **Time:** tests that depend on the current time patch `services/clock.now()`; no sleeping and no real-clock waits.
* **Migration Test:** One test runs `alembic upgrade head` on a temporary SQLite file and asserts there are no differences between the migrated schema and the models (`alembic.autogenerate.compare_metadata`). Data migration tests (decisions D26, D27): a database at `0001` with an `OK` and a `FAILED` job (one whose filament was edited after the job) upgraded to head gives each job one filament line with its old filament id, grams, label and price snapshot, material/color/brand from the current catalog row, `supplies_cost 0`, `total_cost = production_cost`, and unchanged ids, `production_cost`, tiers and `updated_at`. For `0005`-`0007` (decisions D29, D30): a database at `0004` with an `OK` job (E4) and a `FAILED` job (E6) and a printer with wear `100` upgraded to head gives the printer spare parts `500000` and useful life `5000`, the jobs the matching snapshots, margin `0`, no labour and `labour_cost 0`, unchanged `production_cost`, `supplies_cost`, `total_cost` and `updated_at`, the `OK` tiers `2200 / 2800 / 3500 / 4100` and the `FAILED` tiers `NULL`, an empty `cost_variables` table, and `compute_job_costs()` on the migrated snapshots equal to the stored values (E15); `ensure_variables()` then seeds `DEFAULT_KWH_COST`, `15` and `5000`, and no `server_default` is left on `printers` or `print_jobs` (`compare_metadata` does not check defaults). These tests run the real `migrate()` with the engine's `PRAGMA foreign_keys=ON` listener active and assert exactly one filament line per job after head and an empty `PRAGMA foreign_key_check` (§3.1 *Foreign keys during migrations*).
* **Unit Tests (`tests/unit/`):**
  * **Pricing & snapshots:**
    * Cost and snapshot rules, including the official numerical example, the worked examples E1-E16 (§4.3), `round_up_100()` (§4.1), and the capture/preservation/recapture rules of the production group, the supply lines, the error margin and the labour items (§4.2).
    * **Exact arithmetic (decisions D26, D27, D29, D30):** random jobs with 1-16 filament lines, 0-10 supply lines, random `R`, `L`, margin and labour items within the bounds are compared with a reference computed with `fractions.Fraction` (`production_cost = ceil(M + E + R/L·h + F)`, `labour_cost = ceil(design + post-processing)`, `supplies_cost`, `total_cost` and the four rounded tiers as exact integers), with zero mismatches; the single-line minute sweep still passes (`_docs/lessons.md` *Exact cost rounding*).
    * The display-only per-line filament cost helper (§4.1) with E2 (`544`, `368`) and E3 (`1`, `1`); `filament_summary()` (§5) and the PDF `material_types()` (§4.4) with their examples.
    * Status transitions on the merged state (§4.2), including `failure_reason_required` with the same `type`/`loc` on create and on update.
    * Maximum-bounds test (E9: `price_5x` `1.683.608.000.000`, below `2^63 − 1`; the computed columns are `BigInteger`, §1.3).
    * **Preview = saved:** parametrized over the snapshot paths of §4.2 (create; edit grams only; reorder lines; add or remove a filament line, change a line's filament, or change the printer; add a catalog supply line, change only a catalog line's quantity, add or edit an **Otro** line; set, change or remove a labour item; edit a job whose margin snapshot differs from the variable, keeping and changing the printer; edit with `refresh_snapshots=True`), the output of `compute_job_costs()` equals the values persisted by the job service, line snapshots included.
    * The quote live total (`compute_quote()`) equals the total printed in the PDF.
  * **Validation, rounding & quotes (on the Pydantic schemas):**
    * Rounding-up rules and the order of checks (every §3.1 example, including float inputs `27.3` → `27.3`, `27.19` → `27.2`, `0.3` → `1` for money, and `5000.01` → error).
    * Strict integers (`4.0`, `"4"` rejected), including `discount_percent = 12.5`.
    * Unknown fields → `extra_forbidden`.
    * Non-numeric and non-finite values (`NaN`, `Infinity`, `"NaN"`, `"1e999999"`, `"abc"`) → `ValidationError` with the types of §3.1, never another exception.
    * Raw lower-bound errors use `greater_than_equal` / `greater_than` (not `value_error`).
    * Quote input bounds and discount math (official example: `10%` -> `$ 8.280` and `100%` -> `$ 0`); `selected_tier = "5x"` uses `price_5x`; `custom` without `unit_price` → `missing`; `unit_price` with `"3x"` → `unit_price_not_allowed`.
    * `printed_at`: naive value → `timezone_aware`; seconds truncated; `null` rejected.
    * Slug rules (`"Engranaje ñandú"`, `"🙂"` → `pieza`).
  * **Formatting & parsing:**
    * es-AR currency formatting without OS locale dependency.
    * es-AR input parsing: every row of the §5 reference table, for both `parse_decimal()` and `parse_int()`.
    * Duration (`45`, `120`, `135`, `20160`) and grams (`27.2`, `1500.0`) display formats.
    * Catalog sort key: case and accents ignored (`"ábaco"` < `"Bambu"` < `"zeta"`).
    * `failure_reason` preview helper (D12): 20, 60 and 61 characters (only 61 gets `…`) and a two-line reason (collapsed to one line).
  * **Errors:** every `ErrorCode` member, plus `not_found` and the generic unexpected-error message, has a Spanish message in `ui/messages.py`.
  * **UI helpers:** the in-flight guard runs the wrapped action once when two calls run concurrently (§5); date/time parsing; the grams "¿Quisiste decir…?" check.
  * **Database:** `Decimal` round-trip of a filament line's `grams_used`; deleting a job deletes its filament and supply lines (FK cascade); SQLite foreign-key enforcement; `UTCDateTime` round-trip returns aware UTC (§1.3); the longest possible `filament_label_snapshot` (204 characters) fits its column.
  * **Middleware** (through the `client` fixture, so they live in `tests/integration/`): `GET /login` → `200` without a session; `GET /_nicegui_ws/socket.io/?EIO=4&transport=polling` is not redirected; `GET /` without a session → redirect to `/login`. (A stale `token_version` or an expired session cannot be built through `TestClient`, since login runs over the websocket; they are UI test (2b).)
  * **No customer data in logs:** the marker-string test of §1.1.
  * **First run (D6; in `tests/integration/`, since it writes files and runs migrations):** missing secrets are generated into `<PRINTLOG_HOME>/.env` (value not logged) and reused on the next run, including into an existing `.env` with no trailing newline, with CRLF line endings, or with a leading BOM; an empty `users` table with `PRINTLOG_ADMIN_USER`/`PRINTLOG_PASSWORD` creates the admin, and without them the `create-admin` command is logged; only one of the two set → `WARNING` naming the missing one; a short secret that is set still exits `1`; an unwritable `.env` exits `1` naming the file.
  * **Logging:** each "a warning is logged" rule is asserted with `caplog` (logger name + `WARNING`).
  * **Auth:**
    * Password hashing and verification.
    * `is_session_expired()`.
    * The `@require_user` check logic, including a `token_version` mismatch after `set-password` and a deleted user row.
  * **CLI:**
    * `create-admin` and `set-password`, including password input via `PRINTLOG_PASSWORD`, too-short and mismatched passwords (exit `1`), an existing username on `create-admin` (exit `1`), a missing user on `set-password` (exit `1`), and `set-password` incrementing `token_version`.
    * Username rules: lowercase storage, case-insensitive lookup, invalid usernames.
    * Running on an empty database (the CLI applies migrations) without `SECRET_KEY`/`STORAGE_SECRET`.
  * **Configuration:** relative paths resolve against `PRINTLOG_HOME` when the working directory is a different `tmp_path`; `config.nicegui_storage_path(home)` returns `<home>/.nicegui`; `PORT` and `SESSION_EXPIRE_MINUTES` bounds; `run()` with a 31-character `STORAGE_SECRET` exits `1` naming it (no traceback).
  * **Images:**
    * Validation, resize, and cleanup, including the save order (a failed commit deletes the new file).
    * Animated image (first frame), CMYK, palette/transparent, and 16-bit grayscale PNG images, MPO accepted as JPEG.
    * Decompression-bomb rejection.
    * HEIC, GIF, BMP, and TIFF rejection.
    * Save with each modal intent (`keep`, `replace`, `remove`); cancelling leaves the saved image untouched.
    * `signed_image_url()`: valid signature accepted; wrong `job_id`, wrong `v`, tampered `sig`, and expired `exp` rejected; `exp` is stable within the same UTC day.
  * **PDF:**
    * `fpdf2` generation with an embedded image and the DejaVu font (PDF text extracted with `pypdf` and checked for the part name and `$ 8.280`).
    * Maximum-length inputs with a portrait image produce exactly 1 page (§4.4).
    * Generation **without** an image (no failure, part name and total present).
    * Generation with a missing image file (warning logged, no failure).
    * Generation with an emoji and a CJK character in the part name does not fail (§1.1 *PDF*).
    * `fit_image()` with portrait, landscape, and small (not upscaled) images.
* **Service Integration Tests (`tests/integration/`):** services against the test database, plus the image route through `TestClient`:
  * **Catalogs:** create, update, deactivate, reactivate (printers, filaments and supplies); catalog ordering; editing a catalog item does not change existing jobs' snapshots. The D31 pure helpers (catalog filters, `paginate()`, the stored-prefs loaders) are unit tests; the tabs, filters and pagers of `/catalogs` and `/` are `User` tests (AC-CAT-43 onwards, AC-DSH-75 onwards); `0008` has a data migration test (AC-DB-20).
  * **Jobs:**
    * Create and partial update (`exclude_unset`), including status transitions; an edit that only swaps two filament lines or two supply lines saves without `IntegrityError`, and supply lines keep their ids (§3.1 *Writing the lines*); an empty update is a no-op (`updated_at` unchanged).
    * `NotFoundError` for a missing job and for a missing referenced `printer_id` / line `filament_id` / line `supply_id` (with its `loc` and line index); `DomainError` for inactive catalog items and for a filament or catalog supply repeated on a job (`duplicate_filament`, `duplicate_supply`), on the right line.
    * `printed_at` ordering and rejection of future dates; the D31 list queries: each filter alone and combined, each sort key and direction with its tie-break, `LIMIT` / `OFFSET` with the total count, page clamping, `count_jobs()` and `recalculate_jobs()` sharing the filter (AC-DSH-75 onwards), `part_name_key` written on create and rename.
    * Trimmed `failure_reason` validation.
    * Delete removes the image file.
    * Manual snapshot refresh (decision D15, §4.2): `update_job(..., refresh_snapshots=True)` recaptures the production group from the current printer, filaments (inactive too) and kWh, and every catalog supply line from its current row (inactive too) while **Otro** lines keep their values, also combined with a field change and on `FAILED` jobs; a refresh with nothing to change writes nothing; `recalculate_jobs()` by status filter, with no list limit, all-or-nothing on an error, and its one log line.
  * **Quotes:** `failed_job_quote` on a `FAILED` job; `zero_unit_price` (and not with E8's supplies); filename with slug and date; the PDF `Fecha` is the generation date, not `printed_at`; the `Filamentos` row; `Notas` and `Insumos utilizados` only when requested, and a selected supply line removed from the job meanwhile is dropped (D28).
  * **Image route:** valid signed URL → `200` `image/jpeg` with `Cache-Control: private, max-age=86400`; invalid or expired `sig` → `401`; `v` not equal to the current image → `404`; missing file on disk → `404` (warning logged).
