# PrintLog 3D — Technical and Functional Specification (MVP)

**Version:** 1.8 (v1.7 + sixth QA pass fixes and spec-review rounds 1–7: test isolation, app/engine lifecycle, UI texts, PDF texts, parsing, CLI, UI prototype gaps)  
**Canonical location:** `_docs/spec/` (this file is split there in M0.1 per decision D5: `index.md`, `architecture.md` (§1–§2), `data-model.md` (§3), `pricing-and-pdf.md` (§4), `ui.md` (§5–§6), `testing.md` (§7), `scope.md` (§8, added in spec-review round 2), `roadmap.md` (§9), `backlog.md` (§10), `changelog.md` (§11), plus `acceptance-cases.md`; section numbers are kept in the headings so `§` references stay valid; each topic exists in exactly one file).  
**Target Stack:** Python 3.12+, `uv`, FastAPI, NiceGUI 3.x, SQLAlchemy 2.0, Alembic, `pydantic-settings`, `python-multipart`, `fpdf2`, `argon2-cffi`, `Pillow`, `tzdata` (dev: `pytest`, `httpx`, `pytest-mock`, `pypdf`, `pytest-asyncio` (test-only, decision D9)). `uvicorn` comes with NiceGUI. This list is closed: any new dependency requires explicit approval recorded in the task (rule stated in `AGENTS.md`).  
**Version pinning:** `pyproject.toml` pins `nicegui>=3,<4`; every other runtime dependency gets a lower bound equal to the version resolved in M0.1 and an upper bound at the next major version (e.g., `pydantic>=2.x,<3`, `sqlalchemy>=2.0,<2.1`). `AGENTS.md` tells agents to check the documentation of the **installed** version (`uv pip show <pkg>`) before using an API, because NiceGUI 3 changed APIs from 2.x (e.g., `ui.upload` events).  
**Goal:**
1. **Problem:** a solo 3D-print seller has no reliable record of what each print really cost, so prices and quotes are guesses.
2. **MVP:** a local web app that logs print jobs against printer and filament catalogs, computes their production cost and suggested prices (`$ 659` → `$ 1.318 / $ 1.977 / $ 2.636`, §4.3), and turns a job into a quote PDF in ARS (`$ 7.118`).
3. **Success:** scorecard criteria 1–6 at the projected 12/12 (decision D1), the official example reproduced by the tests, and the §8 *Definition of Done* met within the ~50 h budget (decision D8).

**MVP features** (each has Given/When/Then cases in `acceptance-cases.md`; the other case groups are cross-cutting: F1 startup, F12 errors, F14 UI tests, F15 process, F16 logging, F17 data layer):
1. **Access** (§1.1 *Authentication*, §5 `/login`; cases F2, F3, F13): **Given** a user created by the CLI or the first run, **when** they log in, **then** they reach `/`, and without a valid session every page ends on `/login`.
2. **Catalogs** (§3, §5 `/catalogs`; cases F4): **Given** the catalogs page, **when** a printer or filament is created, edited, deactivated, or reactivated, **then** the list shows it in the §5 order and only active items can be chosen for new jobs.
3. **Print jobs with cost** (§3.1, §4.1–§4.3, §5 `/`; cases F5–F10): **Given** an active printer and filament, **when** a job is saved with grams, minutes, and status, **then** the list shows it with its snapshots, `production_cost`, suggested prices, and optional image (official example: `$ 659`).
4. **Quote PDF** (§4.3, §4.4, §5 *Quote PDF*; cases F11): **Given** an `OK` job, **when** a tier, quantity, and discount are chosen, **then** a single-page PDF in ARS downloads with the §4.4 filename (official example: `$ 7.118`).

**Development & Deployment Context:** Solo personal use with optional future piece sales; MVP in ~13 working days at ~4 h/day (~50 h: the ~40 h functional MVP plus ~7 h added by decisions D3–D6 and ~2–3 h added by the round-1 fixes, decision D8; including human review of agent output); portable across SQLite (local/tests) and PostgreSQL (roadmap P1 Docker/PostgreSQL CI, P4 monitoring; scorecard criteria 7–12 are post-MVP by decision D1).  
**Reading note (v1.7):** the MVP has no REST API (§6, §8). Where §1–§5 say a value "returns `422`" with a `type`/code, it means the schema raises `pydantic.ValidationError` or the service raises `DomainError` with that type/code, which the UI translates (§1.1 *Error Model*); "returns `404`" means `NotFoundError`. `PATCH` means a partial update through the service with a `*Update` schema (`model_dump(exclude_unset=True)`), and `loc: ["body", "<field>"]` means the error refers to `<field>` (`loc: ["body"]`: no specific field).

---

## 1. Architecture, Runtime & Configuration

### 1.1. System Architecture
* **Package & Environment Management:** Python 3.12+ managed exclusively with `uv` (`pyproject.toml` and `uv.lock`). The package is installed in editable mode by `uv`, so the repository root can be computed from the package location.
* **Single-Command Startup:** `uv run printlog` creates `data/` (under `PRINTLOG_HOME`, see §1.2) if it does not exist, applies Alembic migrations, and starts the application on `HOST`:`PORT`. At startup it logs the effective absolute paths of the database, the upload directory, and the `.env` file. **First run (decision D6):** if `SECRET_KEY` or `STORAGE_SECRET` is missing (unset in the environment and in `.env`), `run()` generates it with `secrets.token_urlsafe(32)`, appends it to `<PRINTLOG_HOME>/.env` (creating the file), and logs one `WARNING` naming the variable and the file (never the value). After migrations, if the `users` table is empty and both `PRINTLOG_ADMIN_USER` and `PRINTLOG_PASSWORD` are set, it creates that user with the `create-admin` rules (an invalid username or password exits `1`); if the table is empty and they are not set, it logs one `WARNING` with the command `uv run python -m printlog.cli create-admin <username>`. Both are no-ops when secrets or users already exist. Details: appending first adds a newline if the file does not end with one, keeps the file's existing line endings, and ignores a leading UTF-8 BOM when reading; after appending to `.env`, `run()` calls `get_settings.cache_clear()` before validating and importing `printlog.main`; if `.env` cannot be written, it exits `1` with one line naming the file and the variable (no traceback). `PRINTLOG_ADMIN_USER` and `PRINTLOG_PASSWORD` are read **only from the process environment** (like `PRINTLOG_HOME`), never from or into `.env`; if the `users` table is empty and only one of them is set, `run()` logs one `WARNING` naming the missing one plus the `create-admin` hint and continues. When users already exist, admin seeding (including both warnings) is skipped entirely and the two variables are ignored. `.env.example` lists both secrets **commented out** (`# SECRET_KEY=`), so copying it never produces an empty (short) secret, and lists the two admin variables as comments. Startup exits with an error naming the offending variable if `SECRET_KEY` or `STORAGE_SECRET` is **set but** shorter than 32 characters, or if `TIMEZONE` is not a valid IANA zone. Migrations live inside the package (`src/printlog/migrations/`) and are run programmatically (an Alembic `Config` built in code with an absolute `script_location`), so the command works from any working directory. The root `alembic.ini` is only for developer use of the `alembic` CLI.
* **Where migrations run:** only in the `printlog.entry:run()` entrypoint and in the CLI (§1.1 *Authentication*), never at import time and never in the FastAPI `lifespan`. Tests build their schema with `Base.metadata.create_all`; the migration test (§7) covers Alembic separately.
* **App lifecycle:** `printlog.main` builds the FastAPI `app` **once, at module level**: it includes the image route, adds the auth middleware, and then calls `ui.run_with(...)` last (NiceGUI mounts at `/` and would shadow routes registered after it). Building the app opens no database connection and runs no migrations, but `ui.run_with` reads `get_settings().storage_secret` when `printlog.main` is imported. The entrypoint therefore lives in a separate module: `printlog.entry:run()` (the `printlog` script) validates settings (`require_web_secrets()`), applies migrations, and only **then** imports `printlog.main` and starts `uvicorn` with its `app` object (no reload). A secret that is **set but shorter than 32 characters** (including an empty value) exits `1` with one line naming the variable and no traceback (tested); a missing one is generated (§1.1 *Single-Command Startup*, decision D6). Tests import the same `app`; `ui.run_with` is never called a second time in a process. `run()` is `bootstrap()` followed by importing `printlog.main` and `uvicorn.run(...)`. `bootstrap()` runs in this order, and every other mention of startup follows it: (1) `configure_logging()`, so every later record uses the §1.1 format and `INFO` lines are kept; (2) validate what is already set: a `SECRET_KEY` or `STORAGE_SECRET` that is set but shorter than 32 characters, or an invalid `TIMEZONE`, exits `1` **before anything is written** (`.env` is never modified on this path); (3) generate any missing secret into `.env` (§1.1 *Single-Command Startup*) and call `get_settings.cache_clear()`; (4) `require_web_secrets()`; (5) create the data and upload directories and log the effective paths; (6) apply migrations; (7) seed the admin or log the hint. First-run tests call `bootstrap()` (the autouse `settings` fixture calls `database.reset_engine()`, so seeding writes to the migrated database of that test), and the single `run()` test patches `uvicorn.run`. `configure_logging()` never sets `propagate = False` and adds its handler only once, so `caplog` keeps seeing records in later tests. The auth middleware is registered on **NiceGUI's own app** (`from nicegui import app as nicegui_app; nicegui_app.add_middleware(...)`), so it runs both under the parent app and under the `nicegui.testing` `User` fixture; the image route stays on the parent app (it authenticates by signature). Page functions **and** the auth middleware are registered by one idempotent `register_ui()` in `printlog/ui/pages.py` (it adds the middleware only if it is not already in `nicegui_app.user_middleware`, always **inside** NiceGUI's session middleware, at the index it has in `main.py`; if `middleware_stack` is already built it resets it to `None` first; re-registering a page is a no-op): `main.py` calls it before `ui.run_with`, and an autouse fixture in `tests/ui/conftest.py` that **requests the plugin's reset fixture** (so it runs after the reset; the fixture name is recorded in `_docs/lessons.md`) calls it before every `User` test, so a per-test reset by the `User` plugin that clears NiceGUI's routes or middleware is undone without calling `ui.run_with` again (the exact reset behavior of the installed version is recorded in `_docs/lessons.md` by the M1.1c smoke check). **Second fallback**, if the smoke check shows the middleware cannot be kept or re-added across `User` tests: `register_ui()` also wraps every page except `/login` in `@require_session_page`, which calls the same check function as the middleware; the middleware stays for production and the `client` tests, and the choice is recorded in `_docs/lessons.md`. `tests/conftest.py` sets fixed dummy `SECRET_KEY`/`STORAGE_SECRET` (≥ 32 characters) and `NICEGUI_STORAGE_PATH` at module top level, before anything imports `printlog.main` (§7).
* **NiceGUI storage path:** NiceGUI reads `NICEGUI_STORAGE_PATH` when it is imported and otherwise resolves `.nicegui/` against the current working directory. `entry.py` therefore runs `os.environ.setdefault("NICEGUI_STORAGE_PATH", str(config.nicegui_storage_path(home)))` **before** importing `printlog.main` (and with it `nicegui`), and the startup log includes this path. `config.nicegui_storage_path(home)` is a pure function returning `home / ".nicegui"` (unit-tested). `cli.py` never imports `nicegui`.
* **Settings access:** `config.get_settings()` is decorated with `@lru_cache`. There is **one** override mechanism: services, the UI, and the image route all read the same cached object, and tests change it only through a `settings` fixture in `tests/conftest.py` that sets environment variables with `monkeypatch` and calls `get_settings.cache_clear()` before and after each test. The fixture **always** sets `PRINTLOG_HOME` to a `tmp_path` directory, so the developer's `<repo>/.env` is never read by tests (a test patches the default-home function to a `tmp_path` fake repository root holding a "trap" `.env`, e.g., `DEFAULT_KWH_COST=999`, and asserts it is not read; tests never write to the real repository root, which holds the developer's generated secrets). `app.dependency_overrides` is **not** used for settings (it would not reach services or the UI). Services read `upload_dir`, `default_kwh_cost`, `business_name`, `timezone`, and `secret_key` from `get_settings()` at call time, never at import time.
* **Logging:** standard-library `logging`, one logger per module named `printlog.<module>` (e.g., `printlog.services.storage`). `run()` calls the single function `logging_setup.configure_logging()`, which configures the root `printlog` logger at `INFO` with the format `%(asctime)s %(levelname)s %(name)s %(message)s` (a later JSON formatter replaces only this function, never logger names or call sites). Every "a warning is logged" rule in this spec means one `WARNING` record on the logger of the module that detects the condition; tests verify it with `caplog` (logger name + level).
* **No customer data or credentials in logs (and later telemetry):** log records carry ids (`job_id`, `user_id`, `printer_id`, `filament_id`), codes, counts, and durations only. They never contain `client_name`, `part_name`, `notes`, `failure_reason`, usernames, passwords, secrets, `sig` values, or full signed URLs. A parametrized unit test (helper `assert_no_markers(caplog, markers)` in `tests/helpers.py`, created in `M1.2b`) runs a failed login (`M1.2b`), a job save (`M3.3a`), and a PDF generation (`M4.1`) with marker strings in those fields, including an emoji-only `part_name` for the PDF case, and asserts that no `caplog` record contains them; each task adds its case.
* **Instrumentation seam:** `@require_user` (§1.1 *Two layers of protection*) is the single wrapper around every mutating UI handler; any per-action cross-cutting concern (timing, a later trace span and `trace_id`, error counting) is added there, and context needed inside `run.io_bound` is passed with `contextvars.copy_context()`.
* **Backend & Frontend Integration:** NiceGUI runs mounted on a FastAPI process (`ui.run_with(app, storage_secret=settings.storage_secret)`). Besides the NiceGUI pages, FastAPI serves exactly one route, the signed image route (§6). There is no REST API in the MVP (§8), and FastAPI's automatic docs are disabled.
* **UI ↔ Backend Boundary:** NiceGUI pages and components call the application `services/` layer directly (never raw SQL or HTTP). UI modules import service modules as a whole (e.g., `from printlog.services import print_job as job_service`) so UI tests (§7) can patch `printlog.ui.<page>.job_service.<function>`.
* **Validation Boundary (single source of truth):**
  * Pydantic **input schemas** in `schemas/` (e.g., `PrintJobCreate`, `PrintJobUpdate`, `PrinterCreate`, `QuoteRequest`) are the only place where field validation happens: trimming, non-empty checks, lengths, bounds, and rounding.
  * Trimming and rounding are written once as reusable `Annotated` types in `schemas/types.py` (`TrimmedStr`, `Money`, `Grams`; plus `Percent`, a non-rounding `StrictInt` `0`–`100`) and reused by every schema. `DEFAULT_KWH_COST` in settings reuses the `Money` validator.
  * Services receive these schema objects, never loose keyword arguments. The UI builds the same schema from the form values and catches `pydantic.ValidationError`.
  * Input schemas use `model_config = ConfigDict(extra="forbid")`: unknown fields (e.g., `production_cost` in a `PrintJobCreate`) raise a validation error with type `extra_forbidden`.
  * **Float → Decimal:** callers (tests, a future API) may pass `float` values. Every `BeforeValidator` that produces a `Decimal` rejects `bool`, converts `float` with `Decimal(repr(v))` (never `Decimal(v)` directly, which would turn `27.3` into `27.3000000000000007…` and round it up to `27.4`), and accepts `int`, `str`, and `Decimal` as they are.
  * **Non-numeric and non-finite values:** Python's JSON parser accepts `NaN` and `Infinity`, and `Decimal` accepts `"NaN"`, `"Infinity"`, and huge exponents such as `"1e999999"`. The same `BeforeValidator`:
    * raises `PydanticCustomError("decimal_parsing", …)` for a string that `Decimal()` cannot parse (e.g., `"abc"`, `"27,2"`);
    * raises `PydanticCustomError("finite_number", …)` for `NaN` or `±Infinity` (float, string, or `Decimal`);
    * skips rounding when `abs(value) > 10**12` and returns the value as is, so `Field(le=...)` rejects it with `less_than_equal` (rounding it would raise `InvalidOperation`).
    * None of these cases may raise anything other than `pydantic.ValidationError`; a unit test covers each one.
  * **Error types of custom bounds:** the raw lower-bound check in a `BeforeValidator` (§3.1 *Order of checks*) raises `PydanticCustomError` with Pydantic's standard type and context, not a plain `ValueError` (which would produce `value_error`): `greater_than_equal` with `{"ge": 0}` for "no negatives", and `greater_than` with `{"gt": 0}` for `grams_used` and `unit_price`. This way `ui/messages.py` translates these errors with the same entries it uses for `Field(...)` errors.
  * Rules that need the database (the referenced item exists, is active) and rules on the merged final state live in the services.
  * **Cross-field job rules** (`failure_reason` required when `status == "FAILED"`, forced to `None` when `OK`) are **not** in the Pydantic schema. The schema only trims `failure_reason` (empty or whitespace-only → `None`). A single service function `validate_job_state(merged)` checks the rules and raises `DomainError(ErrorCode.FAILURE_REASON_REQUIRED, "failure_reason")`. Create uses it on an empty state merged with the input, and `PATCH` uses it on the stored job merged with the input, so both return the same `type`, `loc`, and Spanish message.
* **Error Model:**
  * `services/errors.py` defines `NotFoundError(resource, loc)` and `DomainError(code, field)`, where `code` is a stable snake_case identifier. Every code is a member of the `ErrorCode` `StrEnum` in the same module (`INACTIVE_PRINTER = "inactive_printer"`, `INACTIVE_FILAMENT`, `FAILURE_REASON_REQUIRED`, `FAILED_JOB_QUOTE`, `ZERO_UNIT_PRICE`, `PRINTED_AT_IN_FUTURE`, `INVALID_IMAGE`); `DomainError` only accepts `ErrorCode` members.
  * `DomainError` carries its `code` and `field` (`None` when the error is not about one field, e.g., `failed_job_quote`). Fixed fields per code: `inactive_printer` → `printer_id`; `inactive_filament` → `filament_id`; `failure_reason_required` → `failure_reason`; `printed_at_in_future` → `printed_at`; `invalid_image` → `image` (shown below the upload control); `failed_job_quote` → `None`; `zero_unit_price` → `None` (it can only come from a stored tier price, because a custom `unit_price` must be `> 0`). When both catalog references are invalid, the service checks `printer_id` first and raises for it alone. `NotFoundError` carries `resource` (e.g., `"print_job"`) and `loc` set by the raiser (`"job_id"` for the target resource, `"printer_id"` / `"filament_id"` for a referenced catalog item); its UI type is `not_found`.
  * The image route's HTTP error bodies are defined in §6.
  * The UI translates errors to Spanish through `ui/messages.py`: a dictionary from `ErrorCode` to message, a message for `not_found` (*"Este elemento ya no existe. Se actualizó la lista."*, after which the UI closes the modal and reloads the list), and messages from Pydantic error `type` (`greater_than`, `greater_than_equal`, `less_than_equal`, `string_too_short`, `string_too_long`, `missing`, `finite_number`, `decimal_parsing`, `timezone_aware`, `unit_price_not_allowed`, …), shown inline under the field without a field label (the field labels are the form labels of §5 *UI texts*), and a generic message for unexpected errors (e.g., a disk error while saving an image).
  * **Where errors are shown:** an error that names a field (a Pydantic `loc`, a `DomainError.field`, a `NotFoundError.loc` for a referenced item, or a UI parse error) is shown **inline below that field** (Quasar `error` / `error-message` props), and the modal stays open. An error without a field (`field=None`, the generic unexpected error) is shown with `ui.notify(type="negative")`. `not_found` for the target resource follows the rule above (notify, close the modal, reload the list). Every Spanish message and field label lives in `ui/messages.py`, with the texts of §5 *UI texts* verbatim; any message that table does not list is written by agents following the tone of the existing examples (voseo, short, says how to fix it).
  * A unit test iterates over `ErrorCode` and fails if any member has no Spanish message.
* **Database Sessions:** All database code is synchronous SQLAlchemy 2.0. Services receive a `db: Session` argument. The image route obtains it via `Depends(get_db)`; the UI uses a `with db_session() as db:` helper. Both get their sessions from `database.get_engine()` (reset only by `database.reset_engine()`, which disposes the cached engine and clears the cache; used by the test fixtures), which creates the engine **lazily** from `get_settings().database_url` on first use and caches it; nothing connects at import time. SQLite uses `connect_args={"check_same_thread": False, "timeout": 30}`. Image processing (save-order step 1) runs before the database transaction is opened, so a write transaction never waits on Pillow.
* **Event loop (UI):** NiceGUI handlers run on the asyncio event loop, so blocking work there freezes every connected page. Every **mutating** UI handler (§5) is `async` and runs its service call with `await run.io_bound(fn, ...)`, where `fn` opens its own `db_session()` inside the worker thread. This covers job saves (Pillow processing of up to 50 MP), deletes, catalog saves, and PDF generation. Non-mutating reads (lists, selectors, live previews) may run directly on the loop.
* **Clock:** All "current time" reads go through `services/clock.py` (`now() -> datetime` in UTC), so tests can patch it.
* **Language:** UI, UI error messages, and PDF content are in Spanish (es-AR). Code, docs, commit messages, exception messages, and the image route's `detail` messages are in English.
* **Authentication & Session Model (Single Role):**
  * Password hashing via `argon2-cffi`.
  * Users are managed via CLI (`uv run python -m printlog.cli <command>`); no public self-registration and no user-management UI in MVP. All users have the same (admin) role.
  * Before running any command, the CLI applies pending migrations (the same function used by `uv run printlog`), so it works on a fresh installation. The CLI does **not** require `SECRET_KEY` or `STORAGE_SECRET`: secret validation runs in `settings.require_web_secrets()`, which only the web startup calls. `TIMEZONE` and `DEFAULT_KWH_COST` are validated whenever settings load.
  * **Username rules:** trimmed, stored in lowercase, matching `^[a-z0-9._-]{3,50}$` after lowercasing; lookups (CLI and login) are case-insensitive. An invalid username exits with code `1`. On login, a username that does not match the pattern is treated like wrong credentials (generic UI error), so the response does not reveal the rules.
  * **CLI interface:** standard-library `argparse` with one subcommand per command and positional arguments: `create-admin <username>` and `set-password <username>` (the other user commands are post-MVP, §8). Success prints one English line to stdout (e.g., `User "ana" created.`) and exits `0`; every error prints one English line to stderr and exits `1`. This includes usage errors: the parser is an `ArgumentParser` subclass whose `error()` prints one line to stderr and exits `1` (instead of argparse's default multi-line usage and exit `2`).
  * Commands:
    * `create-admin` — creates a user; if the username already exists, reports an error and exits with code `1`.
    * `set-password` — exits with code `1` if the user does not exist.
    * Both commands read the password with `getpass`, asking twice for confirmation, or — for non-interactive use and tests — from the `PRINTLOG_PASSWORD` environment variable. When `PRINTLOG_PASSWORD` is set, it is used without prompting, even on a TTY; set to an empty string still counts as set (and fails the length rule). Passwords are never trimmed (CLI, `PRINTLOG_PASSWORD`, login) and must be at least `10` characters, counting every character; mismatched or too-short passwords exit with code `1`.
    * `set-password` increments the user's `token_version`, which revokes every existing UI session of that user.
  * Wrong credentials show the generic login error *"Usuario o contraseña incorrectos."*
  * **Per-request check:** On every UI page load and mutating UI event, the server verifies that the user exists, the `token_version` in the session matches the database, and the session has not expired. Any failure → redirect to `/login`.
  * **NiceGUI UI:**
    * Uses NiceGUI session storage (`app.storage.user`), which stores `user_id`, `token_version`, and `login_at` (UTC, as an ISO 8601 string with `Z`, because the storage is JSON). Logout clears `app.storage.user`. NiceGUI's storage directory (`.nicegui/`) is git-ignored.
    * Expiry is **absolute**: the session expires `SESSION_EXPIRE_MINUTES` (default `1440` = 24 hours) after `login_at`, regardless of activity. The check is the pure function `is_session_expired(login_at, now, minutes)`, which returns `True` when `now >= login_at + minutes`. **Salir** clears the storage and navigates to `/login`. *(Accepted MVP limitation: if the session expires while a modal is open, the next mutating action redirects to `/login` and the unsaved form values are lost.)*
    * **Two layers of protection:**
      1. An HTTP middleware guards page requests and redirects to `/login`. It runs the **full** per-request check (user exists, `token_version`, expiry) through `starlette.concurrency.run_in_threadpool`, so the database read never blocks the event loop; on failure it clears `app.storage.user` and redirects. Page functions rely on it and do not repeat the check. It only processes `http`-scope requests and skips any path for which `path.startswith(PUBLIC_PREFIXES)` is true, with `PUBLIC_PREFIXES = ("/login", "/api/", "/favicon.ico", "/_nicegui")` (a future path starting with `/login` would also be public; accepted, since no such page exists). The `"/_nicegui"` prefix intentionally also matches `/_nicegui_ws/…` (NiceGUI's socket.io path, whose initial long-polling requests are plain HTTP); without it, the login page itself would break. The image route under `/api/` (§6) authenticates with its signed URL and returns `401` instead of redirecting.
      2. NiceGUI events (save, delete, generate PDF, etc.) arrive over the websocket and do not pass through the HTTP middleware, so every mutating handler is wrapped with the `@require_user` decorator (`ui/auth_guard.py`). It runs the per-request check; on failure it shows `ui.notify` with *"Tu sesión expiró. Volvé a ingresar."* and navigates to `/login` without performing the action.
    * *(Accepted MVP limitations: non-mutating websocket events (pagination of the view, filter changes, opening a modal, live previews) do not re-run the per-request check, so a tab whose session expired or was revoked keeps showing data until the next page load or mutating action. NiceGUI's upload POST lives under the public `/_nicegui` prefix, and receiving the file into memory is not mutating, so it is not authenticated; the file is only stored by a guarded save. Both are acceptable because the app listens on `127.0.0.1` by default; `.env.example` and `README.md` mention them next to the `0.0.0.0` warning.)*
* **PDF Generation & Image Storage:**
  * **PDF:** `fpdf2` (pure Python, no GTK/Pango native dependencies, works reliably on Windows and Linux/Docker) with embedded images and tables. Uses the embedded **DejaVu Sans** TTF font (regular + bold, bundled with its license in `src/printlog/assets/fonts/`) so accents, `ñ`, `—`, typographic quotes, and Latin, Greek, and Cyrillic text render without sanitizing input.
    * **Missing glyphs:** the MVP relies on fpdf2's own handling of characters the font lacks (color emojis, CJK, …): they are not rendered. fpdf2's own warning names the missing characters (customer text), so `pdf_generator.py` itself sets the `fpdf` logger to `ERROR` at import (this holds in tests that do not call `configure_logging()`; `configure_logging()` repeats it) and logs its own `WARNING` with `job_id` and the **count** of missing glyphs (never the characters), only when that count is `> 0`. The count is the number of **distinct** code points in the PDF's text that the loaded DejaVu font has no glyph for, read from the loaded font's character map through fpdf2's font object (no direct `fontTools` import; the attribute used is recorded in `_docs/lessons.md`); e.g. `part_name` `"🙂🙂 中"` → `count=2`. PDF generation never fails because of a missing glyph, and the original text remains intact in the database. If the installed fpdf2 raises instead, `pdf_generator.py` removes characters missing from the font before writing them, and the decision is recorded in `_docs/lessons.md`. (The `fontTools` cmap filter with its own warning is post-MVP, §8.)
    * Scripts that need shaping or right-to-left layout (e.g., Arabic, Hebrew) may have glyphs in DejaVu Sans and are then written unshaped, left to right. This is an accepted MVP limitation (§8).
  * **Images (optional):** A print job may have zero or one image (a photo of the part, a render of the 3D model, or a screenshot). Images are stored locally under `UPLOAD_DIR` (default `data/uploads`) using UUID filenames (`<uuid>.jpg`).
    * **Input methods:** file upload only (`ui.upload` in the job modal). Clipboard paste is out of scope for the MVP (§8). If `ui.upload` rejects a file on the client for exceeding `max_file_size` (`on_rejected`), the UI shows the standard image error message below.
    * Accepted images: `JPG`, `PNG`, `WebP` (validated by inspecting actual image content via `Pillow`, not file extension alone: after `Image.open()` and before `load()`, `img.format` must be one of `{"JPEG", "MPO", "PNG", "WEBP"}`; `MPO`, the multi-picture JPEG many phones produce, is treated as JPEG and only its first frame is used; every other format Pillow can open, such as GIF, BMP, TIFF, or AVIF, is rejected with `invalid_image`), up to `10 MB` (= 10 MiB = `10 × 1024 × 1024` bytes; the NiceGUI `ui.upload` uses the same `max_file_size`). `HEIC` is rejected with the standard image error message (HEIC support is post-MVP).
    * In the UI, uploaded bytes are kept in memory in the modal state and written to disk only when the job is saved; cancelling the modal discards them, so no file is written for unsaved jobs. The modal shows a thumbnail preview of the pending image with a **Quitar imagen** action, which always means "no image after **Guardar**" (intent `remove` when the job has a saved image, otherwise no pending image; to get the saved image back the user clicks **Cancelar**); uploading another image replaces the pending one (last one wins). When the bytes arrive, the modal runs only the cheap format check (`Image.open()` + `img.format` whitelist, no `load()`, nothing written); a failure shows the `invalid_image` message below the upload control and keeps the previous intent. The full processing still runs on **Guardar**, where a failure shows the same message in the same place.
    * **Pending image state in the modal:** the modal keeps one of three intents for the image: `keep` (default when editing: leave the saved image as is), `replace` (new bytes pending), or `remove` (the user clicked **Quitar imagen** on the saved image). Nothing is written or deleted until **Guardar**; **Cancelar** discards the intent, so a saved image survives *Quitar imagen → Cancelar*. On save, the job service receives the intent together with the job schema and applies it in the same operation (save order below).
    * **Processing on save (`Pillow`):**
      * Decompression bombs: `Image.MAX_IMAGE_PIXELS` is set to `50_000_000`, and `DecompressionBombWarning` is treated as an error (`warnings.catch_warnings()` around opening).
      * Animated PNG/WebP: only the first frame is used.
      * EXIF orientation is applied.
      * Any color mode (CMYK, P, LA, I;16, …) is converted to RGBA, transparency is flattened onto white, and the result is converted to RGB. High-bit-depth grayscale modes (`I;16`, `I;16B`, `I;16L`, `I`) are first scaled to 8-bit `L` (because a direct conversion to `RGBA` is not supported for them in every Pillow version); a 16-bit grayscale PNG is part of the image tests.
      * Resized to at most `1600 px` on the longest side.
      * Re-encoded as JPEG quality `85`, which also strips all metadata, including GPS.
    * **Save order:** (1) validate and process in memory; (2) write `<new-uuid>.jpg` to `UPLOAD_DIR`; (3) commit the database change; (4) delete the previous file, if any. If step 3 fails, the new file is deleted and the error propagates. If step 4 fails, a warning is logged and the operation still succeeds.
    * Images over `10 MB`, invalid images, or images that cannot be processed are rejected with `422` (code `invalid_image`). The UI shows: *"La imagen es demasiado grande o no se pudo procesar. Probá con una más chica (JPG, PNG o WebP)."*
    * **Serving:** `GET /api/v1/jobs/{id}/image` (§6), where `v=<uuid>` is the stem of the stored filename. The response is `image/jpeg`. The route accepts **only** a valid signed URL (UI thumbnails rendered with plain `<img>` tags); it does not read the NiceGUI session or a Bearer token (both post-MVP, §8).
      * **Signed URL:** `?v=<uuid>&exp=<unix seconds>&sig=<hex HMAC-SHA256(SECRET_KEY, "<job_id>:<uuid>:<exp>")>`, built by the pure function `storage.signed_image_url(job_id, uuid, now)` and checked with `hmac.compare_digest`. `exp` is the first UTC midnight after `now + SESSION_EXPIRE_MINUTES`, so the URL stays the same for up to a day (the browser cache keeps working) and stops working at most `SESSION_EXPIRE_MINUTES` + 24 h after it was rendered. The UI renders the URL only for an authenticated page.
      * A request without a valid, unexpired `sig` for that `job_id` and `v` returns `401`. A URL is expired when `now >= exp`.
      * A valid signature whose `v` is not the stem of the job's current image (the image was replaced or removed) returns `404`, so an old URL never shows a different image.
      * *(Accepted MVP limitation: logout and `set-password` do not revoke signed URLs already rendered; they expire by `exp`.)*
      * **Caching:** a fixed `Cache-Control: private, max-age=86400`. Since every replacement produces a new UUID, the URL changes and the old cached copy is never requested again.
    * **Missing file on disk** (the job has `image_path` but the file does not exist): `GET .../image` returns `404` and logs a warning; the quote PDF is generated without an image and logs a warning; the UI thumbnail shows a placeholder (`<img>` `onerror` handler).
    * Replacing an image deletes the previous file; deleting a print job deletes its image file; the `remove` intent removes only the image. Failed creates/updates clean up any newly written file.
    * **Orphan files (accepted MVP limitation):** in normal operation no orphan files remain. Two situations can still leave one, and both are accepted and documented in `README.md`: a failed delete of an old file (e.g., a file locked on Windows while it is being served), which logs a warning; and a process crash between writing the new file and committing. An orphan-cleanup CLI command is post-MVP (§8).
    * A disk error while saving an image is logged and propagates; the UI shows the generic unexpected-error message (§1.1 *Error Model*).
    * If deleting a previous/old image file fails (on replacement, image removal, or job deletion), a warning is logged and the operation still succeeds. On job deletion, the database row is committed first, then the file is removed.

### 1.2. Environment Configuration & Timezone
Configured via `pydantic-settings` (`.env` / environment variables):
* `PRINTLOG_HOME` (default: the repository root, computed from the package location). Read **only** from the environment (not from `.env`, since it locates `.env`). Every relative path in the settings below is resolved against it. The default only works with the editable install; any non-editable install (e.g., the roadmap P1 Docker image) must set `PRINTLOG_HOME` explicitly (e.g., `/app`).
* Startup creates the parent directory of a SQLite `DATABASE_URL` and the `UPLOAD_DIR` if they do not exist (not only the default `data/`).
* `.env` is read from `<PRINTLOG_HOME>/.env` with `env_file_encoding="utf-8-sig"`, so a leading BOM is ignored by the settings loader as well as by `run()`; `run()` decides that a secret is missing through the settings object, never by parsing `.env` itself.
* `DATABASE_URL` (default `sqlite:///data/printlog.db`; a relative SQLite path is resolved against `PRINTLOG_HOME`)
* `SECRET_KEY` (required by the web app to sign image URLs; at least 32 characters)
* `STORAGE_SECRET` (required by the web app for NiceGUI `app.storage.user`; at least 32 characters)
* `HOST` (default `127.0.0.1`). `.env.example` warns that `0.0.0.0` exposes the app on the local network without login rate limiting.
* `PORT` (default `8080`; `1`–`65535`, validated whenever settings load)
* `SESSION_EXPIRE_MINUTES` (default `1440`; `1`–`43200`, validated whenever settings load)
* `UPLOAD_DIR` (default `data/uploads`, resolved against `PRINTLOG_HOME`)
* `DEFAULT_KWH_COST` (default `150`; integer ARS, decimals rounded up; `0`–`10000`, validated whenever settings load)
* `BUSINESS_NAME` (default `"3D Print Studio"`; trimmed, `1`–`100` characters, validated whenever settings load; included at its maximum length in the single-page PDF test, §4.4)
* `TIMEZONE` (default `"America/Argentina/Mendoza"`; validated whenever settings load)
* `PRINTLOG_ADMIN_USER`, `PRINTLOG_PASSWORD` (optional; first-run admin seeding and CLI password input; read **only from the process environment**, never from `.env`, so no plaintext admin password stays on disk; see §1.1)

`.env.example` documents how to generate secrets: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

**Notes on Cost & Timezone Config:**
* Printer wear per hour (`wear_cost_per_hour`) belongs exclusively to each `Printer` record (not `.env`).
* Electricity tariff (`kwh_cost`) comes from `.env` in MVP (moving to a UI-editable `settings` table is planned for *After the MVP*).
* All timestamps are persisted in **UTC** (`DateTime(timezone=True)`), generated in the application via `clock.now()` (not `server_default`), and converted to `TIMEZONE` (`America/Argentina/Mendoza`) when rendered in UI or PDF. A timestamp **read from the database** without timezone information is interpreted as UTC (§1.3 `UTCDateTime`). Visible dates use `dd/mm/aaaa HH:mm` in `TIMEZONE`. Dates entered in the UI (`printed_at`) are interpreted in `TIMEZONE` and converted to UTC. The schemas require an aware `printed_at` (Pydantic `AwareDatetime`); a naive value is a validation error (type `timezone_aware`). The UI always builds an aware value. `printed_at` is truncated to whole minutes (seconds and microseconds dropped) on input (in the schema), before the future-date check. `tzdata` is a runtime dependency so `zoneinfo` works on Windows.

### 1.3. SQLite ↔ PostgreSQL Portability Rules
* Use engine-agnostic SQLAlchemy 2.0 types (`Integer`, `String`, `Numeric(10, 1)`, `Boolean`, `DateTime(timezone=True)`, `Text`). Avoid SQLite-specific SQL functions or types.
* **`UTCDateTime` (`models/types.py`):** SQLite does not store time zones, so `DateTime(timezone=True)` returns naive datetimes there, and comparing them with `clock.now()` (aware) raises `TypeError`. Every datetime column uses the `TypeDecorator` `UTCDateTime` (`impl = DateTime(timezone=True)`, `cache_ok = True`):
  * On bind: a naive datetime raises `ValueError` (a programming error); an aware one is converted to UTC.
  * On result: a naive value gets `tzinfo=UTC`; an aware one is converted to UTC.
  * A unit test asserts that a value round-trips through SQLite as an aware UTC datetime and that `printed_at > clock.now()` does not raise.
* **Money is stored as whole ARS in `Integer` columns** (avoids SQLite's lack of native `DECIMAL` and its `Numeric` warnings). Intermediate monetary math uses `decimal.Decimal` inside `services/` (never `float`). Tests assert monetary values as integers.
* **Integer range:** `Integer` is 32-bit in PostgreSQL (max `2147483647`). The input bounds in §1.2 and §3.1 guarantee that the largest **stored** value (`price_4x` with every input at its maximum ≈ `241.600.000`) fits; a unit test asserts this. Quote values (`unit_price`, `subtotal`, `total`) are never persisted, so they are plain Python integers and are not bound by this limit.
* `grams_used` is the only `Numeric` column. SQLAlchemy's "SQLite does not support Decimal natively" warning is filtered by exact message in `pyproject.toml` (`filterwarnings`), and a test asserts that `27.2` round-trips as `Decimal("27.2")`.
* SQLite enforces foreign keys via a connection event listener (`PRAGMA foreign_keys=ON`), matching PostgreSQL behavior.
* Alembic `env.py` uses `render_as_batch=True` so future migrations work on SQLite.
* Roadmap P1 will add a CI job running `pytest` against a real PostgreSQL instance.

---

## 2. Repository Structure

```text
printlog-3d/
├── .claude/
│   └── agents/
│       ├── implementer.md
│       ├── qa-engineer.md
│       ├── spec-reviewer.md
│       ├── backlog-reviewer.md
│       └── acceptance-reviewer.md
├── .github/
│   ├── ISSUE_TEMPLATE/
│   │   └── task.md                # mirrors _docs/task-template.md
│   ├── pull_request_template.md   # 'Closes #n', tests, checklist items
│   └── workflows/
│       └── tests.yml
├── _docs/
│   ├── agents.md                  # agent roles, inputs/outputs, hand-offs
│   ├── spec-review/               # review rounds, questions.md, decisions.md
│   ├── process.md
│   ├── task-template.md
│   ├── lessons.md
│   └── spec/                      # canonical spec, one file per topic (decision D5)
├── data/                          # NOT in the repository: created at startup, git-ignored
│   └── uploads/
├── src/
│   └── printlog/
│       ├── __init__.py
│       ├── cli.py
│       ├── config.py
│       ├── database.py
│       ├── entry.py               # run(): validate, migrate, then import main and start uvicorn
│       ├── logging_setup.py       # configure_logging()
│       ├── main.py                # module-level app (no run())
│       ├── migrations/
│       │   ├── env.py
│       │   └── versions/
│       ├── models/
│       │   ├── __init__.py
│       │   ├── types.py           # UTCDateTime TypeDecorator
│       │   ├── user.py
│       │   ├── printer.py
│       │   ├── filament.py
│       │   └── print_job.py
│       ├── schemas/
│       │   ├── __init__.py
│       │   ├── types.py           # TrimmedStr, Money, Grams, Percent
│       │   ├── printer.py
│       │   ├── filament.py
│       │   ├── print_job.py
│       │   └── quote.py
│       ├── services/
│       │   ├── __init__.py
│       │   ├── errors.py          # NotFoundError, DomainError(code, field)
│       │   ├── clock.py           # now() in UTC, patchable in tests
│       │   ├── auth.py
│       │   ├── user.py
│       │   ├── printer.py
│       │   ├── filament.py
│       │   ├── pricing.py
│       │   ├── storage.py
│       │   ├── print_job.py
│       │   └── pdf_generator.py
│       ├── api/
│       │   ├── __init__.py
│       │   └── images.py          # GET /api/v1/jobs/{id}/image (signed URLs, §6)
│       ├── ui/
│       │   ├── __init__.py
│       │   ├── auth_guard.py      # middleware + @require_user
│       │   ├── messages.py        # every Spanish UI text (§5 UI texts) and error message
│       │   ├── parsing.py         # es-AR number, date and time parsing
│       │   ├── formatting.py      # money, grams, duration, date display; selector labels
│       │   ├── inflight.py        # in-flight guard
│       │   ├── layout.py          # header (Trabajos | Catálogos | Salir)
│       │   ├── pages.py           # register_ui(): page functions + auth middleware (idempotent)
│       │   ├── image_input.py     # upload component + pending-image intent
│       │   ├── login.py
│       │   ├── dashboard.py
│       │   └── catalogs.py
│       └── assets/
│           └── fonts/             # DejaVu Sans TTF + LICENSE
├── tests/
│   ├── conftest.py
│   ├── helpers.py                 # assert_no_markers() (M1.2b)
│   ├── run_all.py                 # only if the §7 UI-test fallback is applied
│   ├── unit/
│   ├── integration/               # services against the test DB + image route
│   └── ui/                        # NiceGUI User-fixture tests (decision D3)
│       └── conftest.py            # autouse fixture calling register_ui()
├── scripts/
│   └── create_issues.py           # one gh issue per §10 task (M0.1)
├── .env.example
├── .gitattributes
├── .gitignore
├── AGENTS.md
├── alembic.ini                    # developer use only; script_location = printlog:migrations
├── pyproject.toml
└── README.md
```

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
* `power_watts`: `Integer` (not null, `1`–`5000`, e.g., `150`)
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
* `printed_at`: `DateTime(timezone=True)` (not null, UTC; when the print actually happened; defaults to `now()` truncated to whole minutes on create; editable; truncated to whole minutes on input; must be timezone-aware (§1.2); `null` is rejected with `422` on both create and `PATCH` (omit the field to get `now()` on create); a value later than `now()` is rejected with `422`, code `printed_at_in_future`)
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

*(Decision: the six `*_snapshot` columns are captured together and follow the same rules in §4.2. Job lists and quote PDFs display `printer_name_snapshot` and `filament_label_snapshot`, so editing a catalog item never rewrites the history of existing jobs.)*

### 3.2. Deletion & Active Status Rules
* **Catalogs (`printers`, `filaments`):** Deactivate only (`is_active = False`); physical deletion is not supported in MVP. Inactive items can be reactivated (`is_active = True`). Deactivating an inactive item or reactivating an active one is an idempotent no-op (no error). Inactive items can be edited without reactivating them (the edit button stays available on greyed rows). Inactive items are excluded from new-job selectors and remain visible in historical jobs. When editing an existing job, an inactive printer or filament may remain selected if it is not changed; the selector displays the current item marked `(inactivo)`. Switching to a different item requires selecting an active one. Editing a catalog item (name, brand, material, color, prices) does not affect existing jobs, because they use snapshots.
* **Catalog references (job service):** A `printer_id`/`filament_id` that does not exist raises `NotFoundError`. One that exists but is inactive raises `DomainError` (codes `inactive_printer` / `inactive_filament`) on create, and on edit when it differs from the job's current one.
* **Print jobs (`print_jobs`):** Physical deletion deletes the database row and removes `image_path` from disk if present.

---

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
  * Recapturing snapshots without changing printer or filament (`refresh_snapshots`) is post-MVP (§8).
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
  * `unit_price`: required when `selected_tier == "custom"`, and must be omitted or `null` otherwise (a value with `"2x"`/`"3x"`/`"4x"` returns `422`, type `unit_price_not_allowed`, on field `unit_price`); `> 0` and `<= 300000000` (above the maximum possible `price_4x`); decimals rounded up to a whole number (order of checks per §3.1).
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

---

## 5. Screens (NiceGUI)

All visible text is in Spanish (es-AR); the canonical texts are in *UI texts* at the end of this section.

**Target screen (decision D11):** desktop browsers only, from 1280 px wide (with the default `HOST` the app listens on `127.0.0.1`, §1.2). Narrow-screen and mobile layouts are post-MVP (§8); on a narrower window, wide tables scroll horizontally inside their container.

**Layout & display formats:**
* Header on every authenticated page: **Trabajos** (`/`) | **Catálogos** (`/catalogs`) | **Salir** (logout).
* Filament summary: `"{material} {color} ({brand})"`, e.g., `"PLA Negro (Grilon3)"`. Job rows show `filament_label_snapshot`.
* Grams: one decimal with comma and `.` thousands, e.g., `"27,2 g"`, `"1.500,0 g"` (same formatter in lists and in the input helper). Duration: `"45 min"` under one hour, `"2 h"` for exact hours, `"2 h 15 min"` otherwise; no days (`20160` → `"336 h"`). Money: `"$ 1.318"`.
* **Catalog ordering:** active items first, then inactive ones. Printers are ordered by `name, id`; filaments by `material, color, brand, id`. Comparison ignores case and accents. Sorting happens **in Python** in the catalog service (catalogs are small), with the key `sort_key(s) = NFKD(s)` with combining marks removed, then `casefold()`, so SQLite and PostgreSQL return the same order. Job-modal selectors use the same order.
* **Duplicate names** are allowed for printers and filaments. A selector shows `"{name} (#{id})"` for printers, and `"{material} {color} ({brand}) (#{id})"` for filaments, when two or more items **in that selector** have the same label, compared with the catalog `sort_key()` (case- and accent-insensitive). When an item is also inactive, the suffixes combine as `"{label} (#{id}) (inactivo)"`. The label builder is a pure function in `ui/` with a unit test.
* **Numeric input (es-AR, strict):** in the UI, `,` is the decimal separator and `.` is the thousands separator, consistent with how values are displayed. Parsing is a pure function in `ui/parsing.py` (`parse_decimal()` and `parse_int()`) that checks **format only**; ranges are checked by the schemas.
  * Leading/trailing spaces are trimmed; an optional leading `-` is accepted (so the schema reports the range error).
  * Integer part: `^[0-9]+$` (no separators) **or** `^[0-9]{1,3}(\.[0-9]{3})+$` (groups of exactly 3 digits). Patterns use `[0-9]`, never `\d`, because Python's `\d` also matches non-ASCII digits (e.g., fullwidth `２７`).
  * `parse_decimal()`: integer part, optionally followed by `,[0-9]+`.
  * `parse_int()` (minutes, watts, quantity, discount): integer part only; any `,` is invalid. Returns `int`.
  * Any other `.` is invalid with the message *"Usá coma para los decimales (ej.: 27,32)."* (never silently read as thousands). Any other character is invalid with *"Ingresá un número válido."*, which wins when both apply (the dot hint is shown only when the text contains nothing but `[0-9]`, `.`, `,`, and an optional leading `-`; e.g., `27.3x` → *"Ingresá un número válido."*).
  * Reference table (also the unit test):

    | Input | `parse_decimal()` | `parse_int()` |
    | --- | --- | --- |
    | `20000` | `20000` | `20000` |
    | `20.000` | `20000` | `20000` |
    | `1.500,5` | `1500.5` | invalid (`,`) |
    | `27,2` | `27.2` | invalid (`,`) |
    | ` 27,32 ` | `27.32` | invalid (`,`) |
    | `0,01` | `0.01` | invalid (`,`) |
    | `-5` | `-5` | `-5` |
    | `27.32` | invalid (dot hint) | invalid (dot hint) |
    | `27.3` | invalid (dot hint) | invalid (dot hint) |
    | `1.5` | invalid (dot hint) | invalid (dot hint) |
    | `20.00` | invalid (dot hint) | invalid (dot hint) |
    | `1.5000` | invalid (dot hint) | invalid (dot hint) |
    | `1,2,3` | invalid | invalid |
    | `,5` | invalid | invalid |
    | `$ 100`, `abc`, empty | invalid | invalid |
    | `２７` (fullwidth digits) | invalid | invalid |
* Below every numeric input, a helper shows the interpreted value (e.g., `"= $ 20.000"`, `"= 1.500,0 g"`), so a misread separator is visible before saving. The print-time input (minutes) shows the converted duration (e.g., `135` → `"= 2 h 15 min"`).
* **Grams warning:** in the grams input only, text that is a single `.` group of exactly three digits (`^[0-9]{1,3}\.[0-9]{3}$`, e.g., `0.850`, `1.234`) is still read as thousands, but the helper adds *"¿Quisiste decir 1,234?"* (with the same digits and a comma), because slicers show grams with a dot as the decimal separator. Saving is not blocked. The check is a pure function in `ui/parsing.py` with a unit test.

1. **`/login`:** Username and password login form; redirects to `/` on success. Expired or revoked sessions redirect here. A user with a valid session who opens `/login` is redirected to `/`. Wrong credentials show *"Usuario o contraseña incorrectos."*
2. **`/` (Print Jobs Dashboard):**
   * **Job list:**
     * Ordered by print date, newest first (`printed_at DESC, id DESC`).
     * **List limit (no pagination in the MVP, §8):** the list shows the `200` most recent jobs matching the filter. When more exist, a note below the list says *"Mostrando los 200 trabajos más recientes."* After a save or delete (or a `not_found` reload), the list reloads keeping the current status filter. The job service provides `list_jobs(db, status, limit=200)` and `count_jobs(db, status)`.
     * Columns: thumbnail (the same placeholder when the job has no image or its file is missing), print date, part name, printer name (`printer_name_snapshot`), filament summary (snapshot), grams, duration, status (`OK`/`FAILED`), `production_cost`, and `2x/3x/4x` prices (or `—` when `FAILED`).
     * **Failure reason in the list (decision D12):** for a `FAILED` job, the status cell shows `failure_reason` as a second line below the badge, cut to its first 60 characters with `…` appended when longer (pure helper in `ui/`, unit-tested); the full text is in the edit modal. `notes` are not shown in the list. Before cutting, the helper collapses each run of whitespace (newlines included) to one space; 60 characters show in full, 61 or more show the first 60 plus `…`.
     * **Text in the job list:** text cells (`Pieza`, `Impresora`, `Filamento`, the D12 line) wrap inside a maximum column width and break long words (`overflow-wrap: anywhere`); they are never cut, except the D12 line. At 1280 px the table fits without horizontal scroll; if the three row actions do not fit as text buttons, they are icon buttons with the *UI texts* label as tooltip and `aria-label`.
     * Filter by status: **Todos**, `OK`, `FAILED`. Every page load starts on **Todos**; the filter is kept only across in-page reloads (save, delete, `not_found`), not across a browser reload.
     * Thumbnails use `<img loading="lazy">` with the signed image URL (§1.1 *Serving*); they are the stored 1600 px JPEGs (separate thumbnail files are post-MVP).
     * **States (in priority order):**
       1. **No active catalog:** if there is no active printer **or** no active filament, the dashboard shows *"Necesitás al menos una impresora y un filamento activos."* with a **Ir a Catálogos** button, and every **Nueva impresión** button is disabled. The job list (if any) is still shown below the message.
       2. **Empty state:** otherwise, when there are no matching jobs, show a message and a **Nueva impresión** button. The message is *"Todavía no registraste impresiones."* when there are no jobs at all, and *"No hay trabajos con este filtro."* when only the status filter leaves the list empty.
   * **New / Edit Job Modal:**
     * Fields: part name, printer select, filament select, grams used, print time in minutes, print date and time (`printed_at`, defaults to now, in `TIMEZONE`), status (`OK`/`FAILED`), conditional `failure_reason` (required when `FAILED`), and notes.
     * **Empty inputs:** empty selectors and empty optional text fields are **omitted** from the schema input (never passed as `None`), so an empty required selector raises `missing` and shows *"Elegí una opción."*.
     * The modal body scrolls; the **Cancelar** / **Guardar** row stays visible at the bottom of the dialog (also on a 1280 × 720 screen).
     * **Printed date and time:** a `ui.input` with a date picker plus a `ui.input` with a time picker (`HH:mm`, 24 h), both in `TIMEZONE`; minute precision. The date input shows and accepts `dd/mm/aaaa` (the picker uses the matching Quasar mask `DD/MM/YYYY`). Any `printed_at` error (parse, `timezone_aware`, `printed_at_in_future`) is shown below the **date** input, and the time input only gets the error state. Typed text that is not a valid date or time shows *"Ingresá una fecha válida (dd/mm/aaaa)."* / *"Ingresá una hora válida (HH:mm)."* next to the field and does not save. These are UI parse messages in `ui/messages.py`, not `ErrorCode` members. Parsing is a pure function in `ui/parsing.py` with a unit test.
     * **Optional image:** file upload only (`JPG/PNG/WebP`, `<= 10 MB`). A thumbnail preview of the pending or saved image is shown with **Quitar imagen**. Image changes follow the `keep`/`replace`/`remove` intent of §1.1 and are applied only on **Guardar**; **Cancelar** leaves the saved image untouched.
     * **Live preview** of `production_cost` and the `2x/3x/4x` tiers. The preview calls `pricing.compute_job_costs()` (§4.2), the same function the save path uses (existing snapshots when printer and filament are unchanged; current catalog values otherwise), so the previewed values match what is saved. While any input needed for the cost is empty or invalid, the preview shows `—` in every value instead of a number. With status `FAILED`, it shows `production_cost` and `—` for the three tiers (as the list does).
     * **Defaults:** on create, printer and filament are empty unless exactly one active item exists, which is then preselected; status `OK`.
     * **Edit sends only changes:** on edit, the modal builds `PrintJobUpdate` only with fields whose parsed value differs from the loaded job (pure helper `diff_job_form()`, unit-tested), plus the image intent; **Guardar** with no changes and intent `keep` is a no-op (`updated_at` unchanged).
     * Saving builds the input schema, calls the job service (which creates/updates the job and stores the pending image in one operation), and shows validation errors in Spanish via `ui/messages.py`.
   * **Row Actions:**
     * **Editar.**
     * **Eliminar:** deletes the job and its image; requires confirmation.
     * **Quote PDF:** enabled for `OK` jobs. Opens a modal (title and part name per *UI texts*) with client name, quantity (integer `1`–`1000`), tier `2x/3x/4x/custom` (each tier button shows its price; `custom` is labelled **Otro precio**) plus a custom price input when `custom`, discount (integer `0`–`100`), a live preview, and `.pdf` download. The live preview shows the rows of the PDF table (§4.4) with the current values: `Pieza`, `Filamento`, `Cantidad`, `Precio unitario`, `Subtotal`, `Descuento (n %)` (only when the discount is `> 0`; with an empty or invalid discount the row shows as `Descuento` with value `—`), and `Total` (bold). The modal sends `unit_price` only when the tier is `custom` (a typed custom price stays in its input but is not sent with another tier), so `unit_price_not_allowed` cannot come from the UI. Defaults: client name empty, quantity `1`, tier `3x`, discount `0`. While quantity, discount, or (for `custom`) the custom price is empty or invalid, the rows that depend on it (and the total) show `—`. The live total calls the same pure quote function (`pricing.compute_quote()`) that the PDF service uses. On **Descargar**, the PDF service reads the job again: the PDF always uses the stored values at that moment (if the job changed to `FAILED` meanwhile, `failed_job_quote` is shown as a notify; if it was deleted, `not_found`). The UI generates the PDF by calling the PDF service and delivers the bytes with NiceGUI's download API (e.g., `ui.download.content(...)`; check the installed version), using the filename of §4.4.
   * **Mutating handlers** are the ones that write to the database or disk or produce a file: save (including any image change), delete, generate PDF (also in `/catalogs`: save, deactivate, reactivate). They are wrapped with `@require_user` (§1.1) and run their service call in `run.io_bound` (§1.1 *Event loop*). Opening a modal, changing a filter, the live previews, clicking **Quitar imagen**, and receiving an uploaded image into memory are not mutating.
   * **Success notifications:** every successful mutating handler shows `ui.notify(type="positive")` with its *UI texts* message; a **Guardar** that is a no-op (no changes) closes the modal without a notification. After a save or delete, the notification is shown once the list reload succeeds; if the reload fails, the UI shows the unexpected-error notify instead.
   * **No double submit:** disabling a button on the server does not stop click events the browser already sent, so every mutating handler is protected by an **in-flight guard**:
     * On entry, if the guard flag of that modal or row action is already set, the handler returns immediately without doing anything. Otherwise it sets the flag and disables its button.
     * On success, a save closes the modal **before** the flag is cleared, so a queued second click finds no modal to act on.
     * The flag is cleared and the button re-enabled in a `finally`.
     * The guard is a small reusable helper in `ui/`. Its unit test starts two calls **concurrently** (`asyncio.gather`) on a fake async action that awaits before finishing, and asserts the action ran once. (Two sequential calls would legitimately run twice.)
3. **`/catalogs` (Printers & Filaments):**
   * Manage **Printers** (create, edit, deactivate, reactivate) and **Filaments** (create, edit, deactivate, reactivate). Create and edit use a modal dialog (one per catalog, same form for both), like the job modal.
   * One table per catalog: active items first, with an `activo` badge and a **Desactivar** button; inactive items at the bottom, greyed out, with an `inactivo` badge and a **Reactivar** button (ordering per *Catalog ordering* above). Every row also has **Editar**. Columns — printers: name, power (`W`), wear (`$/h`), status, actions; filaments: material, color, brand, price (`$/kg`), status, actions.
   * A catalog with no items shows its *UI texts* empty message inside the table area, with its **Nueva impresora** / **Nuevo filamento** button above the table as usual.

**UI texts (canonical):** `ui/messages.py` holds these strings verbatim. Texts already quoted earlier in this section (parse messages, states, dashboard note) and in §1.1 (login, session expired, `not_found`, image error) are not repeated.

| Where | Text |
| --- | --- |
| Section titles | `Trabajos`, `Catálogos`; on `/catalogs`: `Impresoras`, `Filamentos`, and the hint *"Editar o desactivar un ítem no cambia los trabajos ya registrados."* |
| Buttons | **Nueva impresión**, **Nueva impresora**, **Nuevo filamento**, **Editar**, **Eliminar**, **Presupuesto PDF**, **Guardar**, **Cancelar**, **Descargar**, **Desactivar**, **Reactivar**, **Elegir imagen** (the `ui.upload` label, set through the installed version's options), **Quitar imagen**, **Ir a Catálogos** |
| Job list headers | (thumbnail: no visible header, screen-reader text `Imagen`), `Fecha`, `Pieza`, `Impresora`, `Filamento`, `Gramos`, `Duración`, `Estado`, `Costo`, `2x`, `3x`, `4x`, `Acciones` |
| Job modal | Titles `Nueva impresión` / `Editar impresión`. Labels `Pieza`, `Impresora`, `Filamento`, `Gramos usados`, `Tiempo de impresión (min)`, `Fecha de impresión`, `Hora (24 h)`, `Estado`, `Motivo de la falla`, `Notas (opcional)`, `Imagen (opcional)`. Selector placeholders `Elegí una impresora` / `Elegí un filamento`. Image hint `JPG, PNG o WebP, hasta 10 MB.`; a pending image shows `Se aplica al guardar.` Preview labels `Costo de producción`, `2x`, `3x`, `4x`; with an input missing or invalid, the hint `Completá impresora, filamento, gramos y minutos para ver el costo.` |
| Quote modal | Title `Presupuesto PDF` with the part name below it. Labels `Cliente (opcional)`, `Precio` (tier buttons `2x`, `3x`, `4x`, `Otro precio`), `Precio unitario ($)` (only for `Otro precio`), `Cantidad`, `Descuento (%)`; preview rows use the §4.4 table labels |
| Delete confirmation | Title *"¿Eliminar «{part_name}»?"*, text *"Se borra el trabajo y su imagen. No se puede deshacer."*, buttons **Cancelar** / **Eliminar** |
| Catalog modals | Titles `Nueva impresora` / `Editar impresora` / `Nuevo filamento` / `Editar filamento`. Printer labels `Nombre`, `Potencia (W)`, `Desgaste ($/h)`; filament labels `Material`, `Color`, `Marca`, `Precio ($/kg)` |
| Catalog tables | Headers as in the column lists above (`Nombre`, `Potencia`, `Desgaste`, `Material`, `Color`, `Marca`, `Precio`, `Estado`, `Acciones`); badges `activo` / `inactivo`; empty *"Todavía no cargaste impresoras."* / *"Todavía no cargaste filamentos."* |
| Success notifications | Job created *"Impresión registrada."*; job edited *"Cambios guardados."*; job deleted *"Trabajo eliminado."*; PDF *"Presupuesto descargado."*; printer/filament saved *"Impresora guardada."* / *"Filamento guardado."*; deactivated *"Impresora desactivada."* / *"Filamento desactivado."*; reactivated *"Impresora reactivada."* / *"Filamento reactivado."* |
| Validation (by Pydantic `type`, shown under the field) | `missing`, `string_too_short`: *"Completá este campo."* (`printer_id` / `filament_id`: *"Elegí una opción."*); `string_too_long`: *"Máximo {max_length} caracteres."*; `greater_than` (`gt 0`): *"Tiene que ser mayor que 0."*; `greater_than_equal`: *"No puede ser negativo."* when `ge` is `0`, else *"Tiene que ser al menos {ge}."*; `less_than_equal`: *"El máximo es {le}."* (`le` per field, below); `int_type`, `finite_number`, `decimal_parsing`: *"Ingresá un número válido."*; `timezone_aware`: *"Ingresá una fecha válida (dd/mm/aaaa)."*; `unit_price_not_allowed`: *"El precio unitario solo se usa con Otro precio."* |
| `ErrorCode` messages | `inactive_printer`: *"Esa impresora está inactiva. Elegí una activa."*; `inactive_filament`: *"Ese filamento está inactivo. Elegí uno activo."*; `failure_reason_required`: *"Contá qué falló para guardar una impresión fallida."*; `printed_at_in_future`: *"La fecha y hora no pueden ser posteriores a ahora."*; `failed_job_quote`: *"No se puede cotizar una impresión fallida."*; `zero_unit_price`: *"El precio unitario es $ 0. Elegí otro precio para cotizar."*; `invalid_image`: the §1.1 text |
| Unexpected error (notify) | *"Algo salió mal. Probá de nuevo."* |
| `/login` | Title `PrintLog 3D`; labels `Usuario`, `Contraseña`; button **Ingresar** |
| Status texts | Filter **Todos**, `OK`, `FAILED`; status badges and the job-modal status options show `OK` / `FAILED` as is |

`{le}` in *"El máximo es {le}."*, by field (the map lives in `ui/messages.py`): `grams_used` `5.000,0 g`; `print_time_minutes` `20.160 min`; `power_watts` `5.000 W`; `wear_cost_per_hour` `$ 100.000`; `price_per_kg` `$ 2.000.000`; `unit_price` `$ 300.000.000`; `quantity` `1.000`; `discount_percent` `100`.

---

## 6. HTTP Routes (non-UI)

The MVP has **no REST API** (moved to §8, cut on day 0 in v1.7). FastAPI hosts the NiceGUI pages and exactly one non-UI route, used by `<img>` tags:

| Method & Path | Purpose | Errors |
| --- | --- | --- |
| `GET /api/v1/jobs/{id}/image?v=<uuid>&exp=<unix seconds>&sig=<hex>` | Serve the job's stored image (`image/jpeg`) through a signed URL (§1.1 *Serving*) | `401` missing, invalid, or expired signature; `404` job not found, job without image, `v` not equal to the current image, or file missing on disk |

* **Response headers:** `Cache-Control: private, max-age=86400`. Every replacement gets a new UUID, so a changed image always gets a new URL.
* **Error bodies:** `401` → `{"detail": "Not authenticated"}`; `404` → `{"detail": "Not found"}`; unexpected errors → `500` with `{"detail": "Internal server error"}`.
* **Parameter parsing (never FastAPI's `422`):** `id` is declared as `str` and `v`, `exp`, `sig` as `str | None = None`. Checks run in this order: (1) an `id` that does not match `^[0-9]+$` (ASCII digits only; parsed with `int()`, and the signature is verified against that integer, so `007` is job 7) → `404`; (2) a missing or malformed `v`, `exp`, or `sig`, or a bad or expired signature → `401`; (3) a job that does not exist (including one deleted after the URL was rendered), no image, a non-current `v`, or a missing file → `404`. Integration tests cover a missing `sig` (`401`) and `/api/v1/jobs/abc/image` with no signature (`404`).
* FastAPI's automatic docs are disabled (`docs_url=None`, `redoc_url=None`, `openapi_url=None`).
* Datetimes are never serialized over HTTP in the MVP; the UI renders them per §1.2.

---

## 7. Testing Strategy (`uv run pytest`)

* **No External Services:** Runs offline with `uv run pytest`.
* **CI:** `.github/workflows/tests.yml` runs on every `pull_request` and on `push` to `main`, with `uv sync --locked` and the `uv` cache, and runs the suite on `ubuntu-latest` (Python 3.12). Branch protection on `main` requires this check. Windows CI is post-MVP (§8). Windows is verified by a **manual** `uv run pytest` run **on the M1.1c PR branch, before merge** (to surface path, file-locking, and `tzdata` issues early) and again before closing the MVP; both runs are recorded in the run log of `_docs/process.md`.
* **Test Database & Uploads Isolation (`tests/conftest.py`):**
  * Uses a per-test SQLite database (in-memory with `StaticPool` or a temporary file) with `Base.metadata.create_all` / `drop_all`, exposed as a `db` fixture (a `Session`). Services are tested by passing that session directly.
  * An `engine` fixture builds the test engine and replaces the one cached by `database.get_engine()` (`monkeypatch`), so `get_db`, `db_session()`, and services all use the test database; `app.dependency_overrides` is not needed. The `TestClient` uses the module-level `app` (§1.1 *App lifecycle*) through **one session-scoped** `client` fixture (`with TestClient(app)` entered once), so NiceGUI's startup hooks run once per test session.
  * Async tests use `@pytest.mark.anyio` (the `anyio` pytest plugin ships with `anyio`, already installed through Starlette). `pytest-asyncio` is a **test-only** dependency (dev dependency group, decision D9), present only because NiceGUI's `User` plugin needs it, with `asyncio_mode = "strict"` so it never picks up tests that did not opt in, and `asyncio_default_fixture_loop_scope = "function"`. Every module in `tests/ui/` sets `pytestmark = pytest.mark.asyncio` (the plugin's `user` fixture is a pytest-asyncio fixture); every other async test keeps `@pytest.mark.anyio`.
  * Points `UPLOAD_DIR` to `tmp_path`, so test uploads never touch `data/uploads`.
  * Settings are overridable per test only through the `settings` fixture (environment variables + `get_settings.cache_clear()`, with `PRINTLOG_HOME` always in `tmp_path`, §1.1 *Settings access*), including the "trap `.env`" test. The fixture also calls `database.reset_engine()` before and after each test, so no file-backed engine (from `bootstrap()` or the CLI) outlives its test or keeps a SQLite file in `tmp_path` locked on Windows; the `engine` fixture still replaces the cached engine for service tests.
  * At module top level (test modules import `printlog.main`, and therefore `nicegui`, at collection time, before any `tmp_path` exists), sets `PRINTLOG_HOME` and `NICEGUI_STORAGE_PATH` to `tempfile.mkdtemp()` directories and the dummy web secrets, so the developer's `.env` is never read even at import; the `settings` fixture is **autouse**, so tests never write to the developer's `.nicegui/`.
* **Time:** tests that depend on the current time patch `services/clock.now()`; no sleeping and no real-clock waits.
* **Migration Test:** One test runs `alembic upgrade head` on a temporary SQLite file and asserts there are no differences between the migrated schema and the models (`alembic.autogenerate.compare_metadata`).
* **Unit Tests (`tests/unit/`):**
  * **Pricing & snapshots:**
    * Cost and snapshot rules, including the official numerical example and the six-snapshot capture/preservation/recapture rules.
    * Status transitions on the merged state (§4.2), including `failure_reason_required` with the same `type`/`loc` on create and on update.
    * Maximum-bounds test (`price_4x` fits in a 32-bit `Integer`).
    * **Preview = saved:** parametrized over the three snapshot scenarios of §4.2 (create, edit with the same printer and filament, edit with a changed printer or filament), the output of `compute_job_costs()` equals the values persisted by the job service.
    * The quote live total (`compute_quote()`) equals the total printed in the PDF.
  * **Validation, rounding & quotes (on the Pydantic schemas):**
    * Rounding-up rules and the order of checks (every §3.1 example, including float inputs `27.3` → `27.3`, `27.19` → `27.2`, `0.3` → `1` for money, and `5000.01` → error).
    * Strict integers (`4.0`, `"4"` rejected), including `discount_percent = 12.5`.
    * Unknown fields → `extra_forbidden`.
    * Non-numeric and non-finite values (`NaN`, `Infinity`, `"NaN"`, `"1e999999"`, `"abc"`) → `ValidationError` with the types of §3.1, never another exception.
    * Raw lower-bound errors use `greater_than_equal` / `greater_than` (not `value_error`).
    * Quote input bounds and discount math (`10%` -> `$ 7.118` and `100%` -> `$ 0`); `custom` without `unit_price` → `missing`; `unit_price` with `"3x"` → `unit_price_not_allowed`.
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
  * **Database:** `Decimal` round-trip of `grams_used`; SQLite foreign-key enforcement; `UTCDateTime` round-trip returns aware UTC (§1.3); the longest possible `filament_label_snapshot` (204 characters) fits its column.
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
    * `fpdf2` generation with an embedded image and the DejaVu font (PDF text extracted with `pypdf` and checked for the part name and `$ 7.118`).
    * Maximum-length inputs with a portrait image produce exactly 1 page (§4.4).
    * Generation **without** an image (no failure, part name and total present).
    * Generation with a missing image file (warning logged, no failure).
    * Generation with an emoji and a CJK character in the part name does not fail (§1.1 *PDF*).
    * `fit_image()` with portrait, landscape, and small (not upscaled) images.
* **Service Integration Tests (`tests/integration/`):** services against the test database, plus the image route through `TestClient`:
  * **Catalogs:** create, update, deactivate, reactivate; catalog ordering; editing a catalog item does not change existing jobs' snapshots.
  * **Jobs:**
    * Create and partial update (`exclude_unset`), including status transitions; an empty update is a no-op (`updated_at` unchanged).
    * `NotFoundError` for a missing job and for a missing referenced `printer_id`/`filament_id` (with its `loc`); `DomainError` for inactive catalog items.
    * `printed_at` ordering, the 200-job list limit, and rejection of future dates.
    * Trimmed `failure_reason` validation.
    * Delete removes the image file.
  * **Quotes:** `failed_job_quote` on a `FAILED` job; `zero_unit_price`; filename with slug and date.
  * **Image route:** valid signed URL → `200` `image/jpeg` with `Cache-Control: private, max-age=86400`; invalid or expired `sig` → `401`; `v` not equal to the current image → `404`; missing file on disk → `404` (warning logged).
* **UI tests (`tests/ui/`, decision D3):** a small automated suite with NiceGUI's `User` fixture (`nicegui.testing`, plugin `nicegui.testing.user_plugin`; the only added dependency is the test-only `pytest-asyncio`, decision D9), run by the same `uv run pytest` against the test database: (1) `/` without a session ends on `/login`; (2) logging in with a user created through `services/user.py` ends on `/` with the header visible; (2b) after that login, `set_password` through the service (or `clock.now()` patched past `login_at + SESSION_EXPIRE_MINUTES`) makes the next open of `/` end on `/login`; (3) with no active printer, the *"Necesitás al menos…"* message is shown and **Nueva impresión** is disabled; (4) creating a job through the modal (typing es-AR values) shows it in the list with its `production_cost`; (5) the quote modal of an `OK` job triggers a download whose filename matches §4.4. UI tests create their user through `services/user.py` (not by running the CLI). Test support modules are imported as `tests.helpers` through `pythonpath = ["."]` and `addopts = "--import-mode=importlib"` in `[tool.pytest.ini_options]` (no `tests/__init__.py`; importlib mode lets test files in `unit/`, `integration/` and `ui/` share a name), set in `M0.1`; `uv run python -m tests.run_all` is run from the repository root, like every `uv run` command in the README. **Fallback** if the M1.1c smoke check shows that the `User` tests and the `client` tests cannot share one pytest process: `tests/ui/` runs in a second pytest process, both chained by the single command `uv run python -m tests.run_all` (runs `pytest --ignore=tests/ui` then `pytest tests/ui`, exits non-zero if either fails), which CI, `AGENTS.md`, and `README.md` then use; the decision is recorded in `_docs/lessons.md`. UI logic that can be wrong (parsing, formatting, messages, the in-flight guard, `@require_user` check logic, signed URLs, pending-image intents) still lives in pure functions or services covered by unit tests. The rest is covered by the manual checklist below.
* **Manual UI Checklist (minimum content of `_docs/process.md`):** one verifiable item per line below, each with its expected result.
  * **Run log:** `_docs/process.md` has a table with one row per checklist run: date, commit SHA, OS, browser, **full or partial** (a partial run lists the item numbers it covered), the number of each failed item (if any), and who ran it. The manual Windows `uv run pytest` runs (see *CI*) are logged in the same table.
  * **Re-runs:** at least one **full** run with no failed items is required during M4.2. A fix made after that run only requires a **partial** run of the items whose area the fix touched, on the commit with the fix. The DoD is met when every item's most recent run passed and the final MVP commit has a run (full or partial) covering every fix made after the last full run.
  * Items:
  1. Login, logout, and redirect to `/login` after the session expires (temporarily set a short `SESSION_EXPIRE_MINUTES`).
  2. Running `set-password` while a page with a mutating action is open: the next save redirects to `/login`.
  3. Typing `20.000` in a price field shows `= $ 20.000` and saves `20000`; typing `27.32` in grams shows *"Usá coma para los decimales (ej.: 27,32)."* and does not save.
  4. Images: upload one; a file over 10 MB shows the image error message; **Quitar imagen** → **Cancelar** keeps the saved image, **Quitar imagen** → **Guardar** removes it; cancelling the modal leaves no new file in `data/uploads`.
  5. Replacing an image updates the thumbnail without a manual refresh.
  6. Inactive catalog items appear at the bottom of `/catalogs`, and an unchanged inactive item stays selected as `(inactivo)` when editing a job. Active rows show `activo` and **Desactivar**; an empty catalog shows its empty message; each catalog action shows its positive notify.
  7. With no active printer or filament, the dashboard shows the *"Necesitás al menos…"* message, the **Ir a Catálogos** button, and a disabled **Nueva impresión**; with catalogs but no jobs, the empty state. The list shows the *Impresora* column, a `FAILED` row's reason line, and the placeholder for a job without image; two printers with the same name show the same name (accepted, §8). In a 1280 px wide window, a job with a 150-character part name and a 204-character filament label shows every column without horizontal scroll.
  8. Double-clicking **Guardar** quickly creates a single job; saving a job with a large photo (≥ 20 MP) does not freeze a second open tab.
  9. Quote PDF download with discount; a job without an image produces a PDF with no empty image space.
  10. Delete confirmation; deleting a job in one tab and then trying to edit it in another shows the "ya no existe" message and refreshes the list.
  11. Starting the app from a different working directory keeps the same session store (`<PRINTLOG_HOME>/.nicegui`) and the same database.
* **Spikes:** one: the M1.1c NiceGUI 3 smoke check (its fallback is defined in *UI tests* above). The M1.2 PDF spike was removed together with the `fontTools` glyph filter (§1.1 *PDF*).

---

## 8. Out of Scope (MVP) & Definition of Done

### Out of Scope (Planned After MVP)
* Multi-user roles and self-registration; user-management UI (users are managed via CLI in the MVP).
* Splitting a print job into multiple parts (e.g., box, board, pieces) and/or multiple filaments, with grams and time summed per job (`job_parts`).
* Multiple images per job; HEIC support (`pillow-heif`); drag-and-drop image input.
* Narrow-screen and mobile layouts, and phone access over the local network (the MVP is desktop only, decision D11).
* **Cut on day 0 (v1.6):**
  * Clipboard image paste (Ctrl+V, the **Pegar imagen** button, the websocket transport, and the `/ui/paste-image` fallback). If added later, it should send the blob with `fetch` POST instead of over the websocket.
  * Reading the NiceGUI session from the image route (the MVP uses signed URLs).
  * `refresh_snapshots` and the **Recalcular con precios actuales** checkbox.
  * Windows CI (the MVP has one manual Windows run).
  * ~~Automated UI tests with `nicegui.testing`~~ (restored as a small suite by decision D3, §7).
* **Cut on day 0 (v1.7):**
  * The REST API: `/api/v1` CRUD for printers, filaments, and jobs, `PUT`/`DELETE /jobs/{id}/image`, `POST /jobs/{id}/quote-pdf`, JWT login (`PyJWT`, `JWT_EXPIRE_MINUTES`), Bearer auth on the image route, OpenAPI docs, the HTTP error mapping, and API tests. The services already have the shape a future API needs.
  * CLI commands `rename-user`, `activate-user`, `deactivate-user`, and `delete-user`, `users.is_active`, and the last-active-user guard.
  * Dashboard pagination (the MVP shows the 200 most recent jobs).
  * The `immutable`/`no-cache` caching variants of the image route.
  * The `fontTools` missing-glyph filter with its own warning (the MVP relies on fpdf2).
  * The full 18-item manual checklist (reduced to 11 items with partial re-runs, §7).
* Orphan-file cleanup command for `UPLOAD_DIR`.
* Full built-in calculator replicating every formula/factor from the external Excel spreadsheet.
* UI-editable electricity rate (`settings` table) and rolling `FAILED` print costs into `OK` parts.
* Text search, filament stock tracking (`remaining_grams`), and failure analytics.
* Persisted/numbered quotes and separate thumbnail files.
* PDF text shaping and right-to-left layout for complex scripts (e.g., Arabic, Hebrew) and CJK fonts.
* Playwright end-to-end browser tests.
* **Accepted edge cases (MVP defaults; no extra UI, each covered by the named task's tests or manual run):**
  * *Catalog changed while the job modal is open:* the saved job uses the catalog values read at save time (the snapshots, §4.2); the preview may have shown older values; no warning (`M3.5a`).
  * *Two tabs edit the same job:* last write wins on the fields each save changes (`diff_job_form()`), with no conflict detection; a tab acting on a deleted job gets `not_found` (§1.1) (`M3.5c`).
  * *Port in use or a second instance:* `uvicorn` fails to bind and the process exits non-zero with its own error; two instances on one database are unsupported (`M1.1c`).
  * *DST gaps and overlaps in `TIMEZONE`:* the default zone has no DST; for a zone that has it, a local `printed_at` is converted with `zoneinfo` and `fold=0` (a time in a gap moves forward, an ambiguous time is the first occurrence); no error (`M3.5a`).
  * *Two printers (or filaments) with the same name in the job list:* rows show only the snapshot name (`printer_name_snapshot`, `filament_label_snapshot`), without the selectors' `(#id)` suffix, so their jobs look the same; the owner avoids duplicate names if that matters (`M3.4`, manual item 7).
  * *Catalog action already done in another tab:* deactivating an inactive item (or reactivating an active one) is an idempotent no-op (§3.2), and the UI still shows the action's positive notify (`M2.2`).
  * *Relative, missing, or unwritable `PRINTLOG_HOME`:* a relative value is resolved against the current working directory once at startup; a directory that does not exist or cannot be written exits `1` with one line naming `PRINTLOG_HOME`, no traceback (`M1.1a`).
* `Dockerfile`, `docker-compose.yml` with PostgreSQL, CI/CD beyond the basic MVP test workflow, public deployment, observability, alerting, and on-call response: scorecard criteria 7–12, later course modules (decisions D1, D2; see *Production roadmap (after the MVP)*).

### Definition of Done (MVP)
- [ ] `uv run printlog` creates `data/` if needed, applies Alembic migrations from an empty database (from any working directory, with paths resolved against `PRINTLOG_HOME` and logged at startup), and starts the application on `HOST`:`PORT` (default `127.0.0.1:8080`); a set-but-short `SECRET_KEY`/`STORAGE_SECRET` and an invalid `TIMEZONE` produce an error naming the variable (missing secrets are generated, decision D6).
- [ ] Users can be created and re-passworded via CLI (`create-admin`, `set-password`, `argon2-cffi`), which applies migrations itself and does not require web secrets. Duplicate usernames exit with code `1`. `set-password` revokes existing UI sessions. Login/logout and the absolute 24 h session expiry work in NiceGUI (including on websocket events via `@require_user`).
- [ ] Printers and filaments can be created, edited, deactivated, and reactivated via the UI (no physical delete); inactive items appear at the bottom of `/catalogs`; editing a catalog item does not change existing jobs.
- [ ] Print jobs can be created, edited (partial update with the defined status transitions), filtered (`OK`/`FAILED`), and deleted (removing the disk image) from the UI. Their optional image can be uploaded, replaced, and removed (applied on **Guardar** only). Thumbnails load through signed URLs. All of this follows the six-snapshot, trimmed `failure_reason`, inactive catalog selection, image processing, missing-file, `printed_at` ordering, 200-job list limit, empty-state, and delete-confirmation rules.
- [ ] The UI parses numbers in es-AR format per the §5 reference table (`,` decimal, `.` thousands in groups of 3, a dot hint otherwise), shows the interpreted value below each numeric input, shows every validation error in Spanish, blocks job creation with a clear message when no active printer or filament exists, prevents double submits with the in-flight guard, and runs mutating work off the event loop (`run.io_bound`).
- [ ] Quote PDFs generate in `ARS` whole numbers (`$ 7.118` format) with the DejaVu font (unsupported glyphs never make generation fail), the image only when the job has one (no empty space otherwise, `80 × 90 mm` box), a single page at maximum input lengths, `2x/3x/4x/custom` tier handling, quantity bounds (`1`–`1000`), integer discount support (`0`–`100`), zero-price rejection, and the slug fallback.
- [ ] On first run, `uv run printlog` generates missing secrets into `.env` and seeds the admin from the environment, or logs the `create-admin` command (decision D6).
- [ ] `uv run pytest` passes 100% across unit, integration, UI (`tests/ui/`), and migration suites on `ubuntu-latest` in CI, and in the two manual Windows runs (M1.1c PR branch and closeout); the manual UI checklist meets the run and re-run rules of §7.
- [ ] Visible dates use `dd/mm/aaaa HH:mm` in `TIMEZONE`; naive timestamps read from the database are interpreted as UTC. No test-coverage percentage threshold is required.
- [ ] Repository includes `README.md` (minimum content of `M0.1`, with screenshots), `AGENTS.md` (with the closed-dependency rule and links to the modular docs), `_docs/agents.md` and the agent files of §2, `_docs/process.md` (with the manual checklist, its run log, and the DoD evidence table), `_docs/task-template.md`, `_docs/lessons.md`, `_docs/spec/` (one file per topic, linked from `AGENTS.md`), GitHub issue and PR templates, one public GitHub issue per §10 task on a GitHub Project board with merged PRs referencing them (decision D4), `.env.example`, `.gitignore`, `.gitattributes`, CI workflow, and English documentation.

---

## 9. Production roadmap (after the MVP)

* *P1–P6 are scorecard criteria 7–12 and belong to later course modules (decisions D1, D2); hosting, the telemetry stack, and the on-call trigger are decided then (decision D7 applies on exposure). Already in the MVP and reused by them: CI on every PR (§7), the first-run bootstrap (§1.1), the logging seam and the no-customer-data rule (§1.1).*
* **P1 — Containerization & PostgreSQL CI:** Provide `docker-compose` for the application and PostgreSQL, started with one command; the image sets `PRINTLOG_HOME` explicitly (§1.2). CI runs the test suite against PostgreSQL.
* **P2 — CI/CD & Rollback:** CI runs on every pull request. On every merge, CD automatically deploys to dev using an image tagged with the commit SHA. Production deployment is manual and requires approval. Rollback redeploys the previously deployed image tag.
* **P3 — Public Deployment:** Deploy the application publicly over HTTPS and provide a `/health` health check. Add login rate limiting (and on the API login, if the REST API exists by then) before exposing the app publicly.
* **P4 — OpenTelemetry:** Instrument the `login → create job → generate PDF` journey with metrics, traces, and JSON logs sharing a `trace_id`. Do not send customer data or credentials to telemetry; make the signals viewable in a UI.
* **P5 — User-Impact Alert:** Alert on the journey's error rate or PDF p95 latency. Provide a development-only flag to deliberately trigger the failure for validation.
* **P6 — On-Call Agent:** The agent receives the alert, investigates, and opens a PR containing the cause, fix, and a test. It must not deploy to production.

---

## 10. Vertical Task Backlog (M0 -> M4)

**Schedule & tracking:** ~50 h budget over ~13 working days at ~4 h/day (decision D8): ~40 h for the functional MVP plus ~7 h from decisions D3 (UI tests, ~4 h), D4–D5 (tracker and spec split, ~2 h), and D6 (first run, ~1 h), plus ~2–3 h from the round-1 fixes (M2.0, `_docs/agents.md`, issue script, log-privacy test, and others). Tracking happens on the public GitHub Project (decision D4); this section is the source the issues are created from.
* **Day-0 cuts (applied, not contingent):**
  * v1.6: clipboard paste, session auth on the image route (replaced by signed URLs), `refresh_snapshots`, Windows CI (replaced by manual Windows runs), and ~~automated `nicegui.testing` UI tests~~ (restored as a small suite by decision D3, §7). After the D5 split, only `scope.md` (§8) lists cut and out-of-scope items; other files link to it instead of restating them.
  * v1.7 (sixth QA pass, which estimated the v1.6 scope at ~50–65 h): the REST API and JWT auth, the CLI commands other than `create-admin`/`set-password` (with `users.is_active` and the last-active-user guard), dashboard pagination (replaced by a 200-job limit), the `immutable`/`no-cache` caching matrix, the `fontTools` glyph filter and its PDF spike, and the full 18-item checklist (reduced to 11 items with partial re-runs).
  * All are listed in §8. The sixth QA pass estimates the remaining scope at ~40–45 h.
* **Rule for contingency cuts:** a cut may only remove work from a milestone that **has not started** at the checkpoint where it is applied. Cutting finished work saves nothing.
* **Checkpoint 1 (end of day 6):** `M3.1` is done, and the official example yields `$ 659` and `$ 1.318 / $ 1.977 / $ 2.636`.
  * If not met → apply **cut A** (in M3.2, if it has not started).
* **Checkpoint 2 (end of day 11):** `M3.5` is done (the job modal works end to end).
  * If not met → apply **cut B**; if still at risk, also **cut C** (both in M4.1/M4.2, not started yet).
* **Contingency cut list (in order):**
  - **A. Image edge cases beyond the core (saves ~1.5–2 h):** MPO, animated images, and 16-bit grayscale are rejected with `invalid_image` instead of being converted (JPEG/PNG/WebP in standard modes, EXIF orientation, resize, and the decompression-bomb guard stay).
  - **B. Quote modal live total (saves ~1 h):** the modal validates the inputs and the total appears only in the PDF.
  - **C. `custom` tier (saves ~0.5 h):** quotes support only `2x`/`3x`/`4x`.
* **Miss larger than the cuts:** the calendar has ~1.5 h of slack (13 days × 4 h = 52 h vs ~50.5 h estimated). If checkpoint 1 is missed by more than cut A saves, cut A is applied and the overrun is taken from that slack; if checkpoint 2 is missed by more than cuts B + C save, `M4.2`'s manual items slide past day 13 and the slip is recorded in `_docs/lessons.md` (no further scope is cut without the owner).
* Every applied cut is recorded in `_docs/lessons.md` (date, checkpoint, reason); its items move to §8 *Out of Scope*, and the related DoD, test, and checklist items are struck through, not silently dropped.
* Actual hours per milestone are recorded in `_docs/lessons.md` to recalibrate future estimates.

* **Estimates (h):** M0.1 4 · M1.1a 3 · M1.1b 2.5 · M1.1c 4 (the walking skeleton, first-run secrets and smoke check; a further overrun is absorbed by cut A at checkpoint 1) · M1.2a 3 · M1.2b 3 · M2.1 2.5 · M3.1 2 (checkpoint 1: ~24 h) · M3.2 3.5 · M2.0 1.5 · M2.2 2.5 · M3.3a 2.5 · M3.3b 1.5 · M3.4 2 · M3.5a 3.5 (the longest task) · M3.5b 2 · M3.5c 1 (checkpoint 2: ~44 h) · M4.1 3 · M4.2 3.5 (a 1.5 · b 2) — **total ~50.5 h** against the ~50 h budget (decision D8); checkpoint 1 ≈ day 6, checkpoint 2 ≈ day 11.
* **Execution order (solo, one task at a time):** `M0.1` → `M1.1a` → `M1.1b` → `M1.1c` → `M1.2a` → `M1.2b` → `M2.1` → `M3.1` → *checkpoint 1* → `M3.2` → `M2.0` → `M2.2` → `M3.3a` → `M3.3b` → `M3.4` → `M3.5a` → `M3.5b` → `M3.5c` → *checkpoint 2* → `M4.1` → `M4.2`. This order keeps every contingency-cut target (cut A → `M3.2`; cuts B/C → `M4.1`/`M4.2`) unstarted at its checkpoint. A task ID without a letter (e.g., "`M1.1` done") means all its lettered parts are merged.
* **Every task** follows `_docs/task-template.md`: *Read first* (spec sections), *Context*, *Depends on*, *Acceptance Criteria*, and *Tests* (the tests the PR adds; a task is not done while CI is red). Manual checks name their `_docs/process.md` checklist item numbers and add a run-log row.

### M0 — Repo & Agent Process
* **M0.1 — Repository, Agent Process & CI Setup:**
  * *Read first:* header, §2, §7 *CI*, §8 *DoD*, §10.
  * *Context:* Establish project conventions, agent instructions, templates, and CI before feature work. Process docs are short stubs (except the manual checklist, whose minimum content is defined in §7).
  * *Depends on:* None.
  * *Acceptance Criteria:*
    * In place:
      * `pyproject.toml` (with `uv` and the closed dependency list, including the test-only `pytest-asyncio` of decision D9; `uv lock` run, so the *Version pinning* bounds are set here) and its `[tool.pytest.ini_options]`: `pythonpath = ["."]`, `addopts = "--import-mode=importlib"`, `asyncio_mode = "strict"`, `asyncio_default_fixture_loop_scope = "function"` (§7); the `filterwarnings` entry of §1.3 is added by `M1.1b`.
      * `.gitignore` (including `.env`, `data/`, `.nicegui/`) and `.gitattributes`.
      * `.env.example`: secret-generation command, `HOST`/`PORT` with the `0.0.0.0` warning, a note that `PRINTLOG_HOME` is read only from the environment, and the two accepted limitations of §1.1 (non-mutating websocket events, upload POST).
      * `README.md` (in English) with at least: the problem (cost tracking and quotes for a solo 3D-print seller), the features, the expected behavior with the official example (§4.3: `$ 659` → quote `$ 7.118`), a one-line architecture note (browser ↔ NiceGUI websocket ↔ `services/` ↔ SQLite; no REST API), quick start as bash and PowerShell one-liners (`uv run printlog`: secrets are generated on the first run; the admin comes from `PRINTLOG_ADMIN_USER`/`PRINTLOG_PASSWORD` or the logged `create-admin` command; decision D6 — updated in `M1.2a` when D6 ships), test command, configuration table (§1.2), accepted limitations (127.0.0.1 binding, orphan files, signed URLs not revoked on logout, non-mutating websocket events not re-checking the session, the unauthenticated upload POST), and a link to the roadmap (§9). Updated with screenshots in `M4.2`.
      * `.github/workflows/tests.yml` per §7 *CI* (on every `pull_request` and on `push` to `main`), plus one placeholder test so the first run is green (pytest exits `5` with no tests).
    * Docs with their minimum content:
      * `AGENTS.md`: a 3–5 line project description, setup/run/test commands, coding conventions, the closed-dependency rule, the "check the installed version's docs" rule, a map of `src/printlog/`, and links to `_docs/spec/index.md`, `_docs/agents.md`, `_docs/process.md`, `_docs/task-template.md`, and `_docs/lessons.md`.
      * `_docs/agents.md`: one entry per agent with role, inputs, outputs, tools/permissions, and the hand-off sequence: **orchestrator** (the owner with Claude Code: picks the next task, launches agents, merges) → **implementer** (`.claude/agents/implementer.md`: one task → one branch and PR with tests) → **qa-engineer** (reviews the PR against the task's acceptance criteria and the spec; comments, never pushes) → owner merges. Spec changes go through **spec-reviewer**, **backlog-reviewer**, and **acceptance-reviewer** rounds in `_docs/spec-review/` (owner answers in `decisions.md`).
      * `_docs/process.md`: task flow (pick task → implement → test → review → merge, as in `_docs/agents.md`), the manual UI checklist (§7), and its empty run-log table.
      * `_docs/task-template.md`: the task template (read first, context, depends on, acceptance criteria, tests).
      * `_docs/lessons.md`: empty, with the format of one entry (including actual hours).
      * `_docs/spec/`: this specification split per the header's *Canonical location* (decision D5), with `index.md` listing the files and what each covers; `_docs/spec/acceptance-cases.md` kept. The root `spec-v*.md` files are removed.
    * The repository is public (issues readable without login), and branch protection on `main` requires the CI check (§7 *CI*).
    * **Public tracker (decision D4):** one GitHub issue per §10 task (title `M<x.y> — <name>`, body = the task's *Read first*, *Context*, *Depends on*, *Acceptance Criteria*, *Tests*, plus a link to its `backlog.md` anchor and to its cases in `acceptance-cases.md`), created by a small `gh issue create` script committed as `scripts/create_issues.py` (it fails if a task ID has no row in `acceptance-cases.md`, matching the exact ID, so `M3.3a` never picks up `M3.3b`); `backlog.md` is normative, and any PR that changes a task's acceptance criteria also updates its issue (checked by the qa-engineer); `gh` is listed in `_docs/agents.md` as a tool of the implementer and the qa-engineer; a milestone label per `M<x>`, all on one GitHub Project board (Todo / In progress / In review / Done); `.github/ISSUE_TEMPLATE/task.md` and `.github/pull_request_template.md` (`Closes #n`). `_docs/process.md` and `_docs/agents.md` state that the implementer comments on the issue when starting, the PR closes it, and the qa-engineer posts its review on the PR.
      * `.claude/agents/implementer.md` and `.claude/agents/qa-engineer.md`: short prompts matching `_docs/agents.md`; the three reviewer agents already in the repository are kept.
  * *Tests:* the placeholder test; the CI check is green on the M0.1 PR, which references its own issue (the issue script runs from the M0.1 branch before the PR is opened).

### M1 — Walking Skeleton
* **M1.1a — Config, Logging, Clock & Database Layer:**
  * *Read first:* §1.1 (*Settings access*, *Logging*, *No customer data*, *Database Sessions*, *Clock*), §1.2, §1.3.
  * *Context:* The foundations every later task uses, testable without NiceGUI.
  * *Depends on:* `M0.1`.
  * *Acceptance Criteria:*
    * `config.py`: `PRINTLOG_HOME` path resolution, `HOST`/`PORT`, `require_web_secrets()`, `TIMEZONE`/`PORT`/`SESSION_EXPIRE_MINUTES`/`DEFAULT_KWH_COST`/`BUSINESS_NAME` validation, `get_settings()` with `@lru_cache`, and `nicegui_storage_path(home)`.
    * `logging_setup.configure_logging()` per §1.1.
    * `services/clock.py`.
    * `database.py`: lazy `get_engine()` (SQLite `timeout=30`), `reset_engine()` (dispose the cached engine, then clear the cache), `PRAGMA foreign_keys=ON` listener, sync sessions, `get_db`, `db_session()`.
    * `models/types.py` (`UTCDateTime`).
    * First version of `schemas/types.py`: `TrimmedStr` and `Money` (with the Decimal `BeforeValidator` and the standard error types of §3.1/§1.1), so `DEFAULT_KWH_COST` reuses `Money`; `M2.1` adds the rest.
    * `tests/conftest.py` top-level environment (§7) and the `settings` and `engine` fixtures.
  * *Tests:* trap `.env`; relative paths against `PRINTLOG_HOME`; settings bounds; `Money`/`TrimmedStr` unit tests; `nicegui_storage_path()`; `UTCDateTime` round-trip; FK enforcement.
* **M1.1b — Models, Initial Migration & Migration Test:**
  * *Read first:* §3.1, §1.3, §7 *Migration Test*.
  * *Context:* The full schema, so feature tasks never need a migration.
  * *Depends on:* `M1.1a`.
  * *Acceptance Criteria:*
    * All four SQLAlchemy models (`User` with `token_version`; `Printer`; `Filament`; `PrintJob` with `printed_at`, `updated_at`, the six snapshots, and `filament_label_snapshot` as `String(210)`) with integer money columns.
    * Initial Alembic migration inside `src/printlog/migrations/`, run programmatically by a `migrate()` function; root `alembic.ini` for developers.
  * The `filterwarnings` entry of §1.3 in `pyproject.toml`.
  * *Tests:* migration test (upgrade head + `compare_metadata`); `grams_used` `Decimal` round-trip; longest `filament_label_snapshot` fits.
* **M1.1c — App Lifecycle, `uv run printlog` & Walking-Skeleton Page:**
  * *Read first:* §1.1 (*Single-Command Startup*, *Where migrations run*, *App lifecycle*, *NiceGUI storage path*, *Backend & Frontend Integration*), §7 *Test Database*.
  * *Context:* Validate FastAPI + NiceGUI + SQLAlchemy + Alembic end to end (UI → service → DB), on Linux and Windows.
  * *Depends on:* `M1.1b`.
  * *Acceptance Criteria:*
    * `main.py` (module-level `app`, the image-route placeholder and a pass-through middleware stub registered before `ui.run_with`, to prove the order; the real middleware replaces the stub in `M1.2b`) and `entry.py` (`run()`: validate, migrate, import `main`, start `uvicorn`), per §1.1 *App lifecycle*; the session-scoped `client` fixture of §7.
    * `uv run printlog` creates `data/` (and any non-default DB parent / `UPLOAD_DIR`) if needed, applies migrations (only in `run()`), logs the effective paths, and starts the app; invalid configuration prints one line naming the variable and exits `1`.
    * A minimal NiceGUI page **at `/`** listing printers through a `services/printer.py` read function (checked manually in the browser), registered by `register_ui()` in `ui/pages.py` (§1.1 *App lifecycle*), with the autouse fixture of `tests/ui/conftest.py`.
    * **NiceGUI 3 smoke check** (manual, recorded in `_docs/lessons.md` with the installed version): the throwaway page uploads a file with `ui.upload` and receives its bytes, downloads generated bytes with the download API; `TestClient` requests through the `client` fixture work twice in one session; **two** `User`-fixture tests (`nicegui.testing`) open the page at `/` against the module-level `app` and the stub middleware registered by `register_ui()` runs for **both** and reads `app.storage.user` (each test asserts a counter the stub increments in `app.storage.user`), proving the autouse re-registration fixture works across the plugin's per-test reset, `user.download` (or the installed version's equivalent) captures a download, and the `User` tests and `client` tests pass in one `uv run pytest` run in both file orders — or the §7 *UI tests* fallback is applied (decision D3); the exact API names used are written into `AGENTS.md`, and `_docs/lessons.md` records the installed NiceGUI version, the plugin's reset fixture name and reset behavior, and which path applies (middleware kept / re-added by `register_ui()` / second fallback `@require_session_page`, §1.1 *App lifecycle*).
    * Manual: checklist item 11, with a run-log row.
    * A manual `uv run pytest` run on Windows passes on the M1.1c **PR branch, before merge**, and its run-log row (§7 *CI*) is part of the same PR, which then closes the issue with `Closes #n`; `M1.2a` does not start before that merge.
    * **First run, secrets part (decision D6):** `run()` generates missing secrets into `.env` per §1.1; the `README.md` quick start notes that secrets are generated on first run (the admin part is added in `M1.2a`).
  * *Tests:* one service test for the printer list; `bootstrap()` (§1.1 *App lifecycle*) exits `1` naming a 31-character `STORAGE_SECRET` and leaves `.env` unchanged even when `SECRET_KEY` is missing; missing secrets are generated into `.env` (first-run tests of §7, secrets part); the startup `INFO` path lines are emitted after `configure_logging()`; the single `run()` test with `uvicorn.run` patched; `reset_engine()` leaves no cached engine.
* **M1.2a — Error Model & Auth CLI:**
  * *Read first:* §1.1 (*Error Model*, *Authentication & Session Model*: username rules, CLI interface, commands).
  * *Context:* Lock in user management and the error model before building features.
  * *Depends on:* `M1.1`.
  * *Acceptance Criteria:*
    * `services/errors.py` (`ErrorCode`, `NotFoundError`, `DomainError` with the fixed code → field table) and the `ui/messages.py` skeleton.
    * `ui/messages.py` holds the *Validation*, `ErrorCode`, *Unexpected error* and `/login` rows of §5 *UI texts* verbatim, with the `{le}` field map.
    * **CLI:**
      * `create-admin` and `set-password` work with `argon2-cffi`, with the `argparse` interface, output, and exit codes of §1.1 *CLI interface*. They apply migrations first and do not require web secrets.
      * Passwords are read via `getpass` (with confirmation) or `PRINTLOG_PASSWORD` (min. 10 characters; empty counts as set).
      * An existing username on `create-admin`, a missing user on `set-password`, and invalid usernames exit with code `1`; usernames are stored in lowercase and looked up case-insensitively.
      * `set-password` increments `token_version`.
    * **First run, admin part (decision D6):** `run()` seeds the admin from `PRINTLOG_ADMIN_USER`/`PRINTLOG_PASSWORD` (§1.1 *Single-Command Startup*), reusing the `create-admin` service; `README.md` quick start updated.
  * *Tests:* the CLI tests of §7; the first-run tests of §7 (admin part); the `ErrorCode` message-completeness test; password hashing; `services/auth.py` (verify password, build the session values) and `services/user.py` (create user, used by the CLI and the UI tests).
* **M1.2b — Login, Logout, Middleware & `@require_user`:**
  * *Read first:* §1.1 (*Per-request check*, *NiceGUI UI*, *Two layers of protection*, *Instrumentation seam*), §5 `/login`.
  * *Context:* UI authentication on page loads and websocket events.
  * *Depends on:* `M1.2a`.
  * *Acceptance Criteria:*
    * `/login` (redirects to `/` with a valid session; generic error on wrong credentials), the NiceGUI middleware with its `PUBLIC_PREFIXES` and full check in a threadpool, the per-request check (user exists, `token_version`, expiry) in `@require_user`, the absolute expiry (`is_session_expired()`, `now >= login_at + minutes`), `login_at` stored as ISO 8601 with `Z`, and logout (**Salir** → `/login`).
    * The auth middleware is registered on NiceGUI's app (§1.1 *App lifecycle*) and the M1.1c storage-reading stub is replaced by the real check.
    * `ui/layout.py`: the header (**Trabajos** | **Catálogos** | **Salir**) on every authenticated page (moved here from `M2.0`, so UI test (2) can see it); the M1.1c skeleton page at `/` uses it, and UI test (2) asserts the three header texts. `M3.4` replaces the body of the `/` page, not its registration.
    * The real auth middleware replaces the stub inside `register_ui()` (the stub is added only by `register_ui()`, which `main.py` calls before `ui.run_with`). If `_docs/lessons.md` records the second fallback, `register_ui()` also wraps every page except `/login` with `@require_session_page`, which calls the same check function, and UI tests (1), (2), (2b) pass through it.
    * Manual: checklist item 1, with a run-log row.
  * *Tests:* `is_session_expired()`; `@require_user` check logic (token mismatch, deleted user); the middleware tests of §7; UI tests (1), (2) and (2b) of §7; the no-customer-data log test (failed-login case, creating the shared helper).

### M2 — Catalogs (Printers & Filaments)
* **M2.0 — UI Foundation (Formatting, In-Flight Guard)** (runs after `M3.2`; see *Execution order*):
  * *Read first:* §5 *Layout & display formats*, *No double submit*; §4.4 *Currency*.
  * *Context:* Shared UI pieces that `M2.2`, `M3.4`, `M3.5`, and `M4.2` use, built once.
  * *Depends on:* `M3.1`.
  * *Acceptance Criteria:*
    * `ui/formatting.py`: grams (`27,2 g`), duration (`45 min`, `2 h`, `2 h 15 min`, `336 h`), dates (`dd/mm/aaaa HH:mm` in `TIMEZONE`), and the selector label builder (`(#id)`, `(inactivo)`); money display re-exports the `M3.1` currency formatter (no second implementation).
    * `ui/inflight.py`: the in-flight guard of §5.
    * `ui/formatting.py`: the `failure_reason` preview helper of §5 (D12).
  * *Tests:* the formatter and label unit tests of §7, including the `failure_reason` preview helper; the concurrent in-flight-guard test.
* **M2.1 — Printer & Filament Schemas & Services:**
  * *Read first:* §1.1 *Validation Boundary*, §3.1, §3.2, §5 *Catalog ordering*.
  * *Context:* Implement validation and business logic for printers and filaments (models already exist from `M1.1b`).
  * *Depends on:* `M1.2a`.
  * *Acceptance Criteria:*
    * `schemas/types.py` completed (`TrimmedStr` and `Money` exist from `M1.1a`; adds `Grams` with the order of checks, the float → Decimal conversion, the non-finite/unparsable handling, and the standard error types in §3.1/§1.1; `Percent` as `StrictInt` `0`–`100`).
    * Catalog schemas (`*Create`, `*Update`, with `extra="forbid"` and the `null` rule of §3.1) and services (create, partial update, idempotent deactivate/reactivate; no physical deletion), with the §5 catalog ordering (sorted in Python, accent- and case-insensitive).
  * *Tests:* the validation/rounding unit tests of §7; catalog integration tests.
* **M2.2 — Catalogs UI (`/catalogs`):**
  * *Read first:* §5 *Numeric input*, `/catalogs`, *Mutating handlers*; §1.1 *Where errors are shown*.
  * *Context:* Build NiceGUI UI for managing printers and filaments.
  * *Depends on:* `M2.0`, `M2.1`.
  * *Acceptance Criteria:*
    * `/catalogs` supports creating, editing (also inactive items), deactivating, and reactivating printers and filaments, with the columns of §5.
    * Inactive items are at the bottom (greyed, `inactivo` badge, **Reactivar** button) and hidden from new-job selectors.
    * Active items show the `activo` badge and **Desactivar**; every row has **Editar**; an empty catalog shows its empty message; the catalog texts and success notifications of §5 *UI texts*.
    * Numeric inputs use the es-AR parser (`parse_decimal()` / `parse_int()`, with the message precedence of §5) with the interpreted-value helper (`ui/parsing.py`).
    * Validation errors are shown in Spanish (`ui/messages.py`), inline or as notify per §1.1.
    * Create/edit in a modal dialog.
    * Mutating handlers use `@require_user`, the in-flight guard, and `run.io_bound` (§5).
    * Manual: checklist items 2 (first mutating handler), 3, and 6 (catalog part), with a run-log row.
  * *Tests:* every row of the §5 parsing table, for both functions.

### M3 — Print Jobs (Vertical Slices)
* **M3.1 — Pricing & Snapshot Service (`pricing.py` + Currency Formatter):**
  * *Read first:* §4.1, §4.2, §4.3, §4.4 *Currency*.
  * *Context:* Implement pure `Decimal` cost calculation with round-up-to-integer rules, snapshot rules (in the single function `compute_job_costs()`, §4.2), and locale-independent `es-AR` ARS formatting.
  * *Depends on:* `M2.1`.
  * *Acceptance Criteria:* Unit tests verify:
    * The official numerical example (`$ 659`, `$ 1.318 / $ 1.977 / $ 2.636`) and the quote total `$ 7.118` / discount `790`.
    * Preservation of all six snapshots on edit, and recapture of all six on printer/filament change, with `compute_job_costs()` always receiving the merged state.
    * The pure quote function `compute_quote()` (used later by the PDF service and the quote modal).
    * The maximum-bounds `Integer` test.
    * `compute_job_costs()` returns `None` tier prices for a `FAILED` state.
    * `7118` -> `"$ 7.118"`.
  * The quote example uses the official job (tier `3x` = `1977`), quantity `4`, discount `10` → subtotal `7908`, discount `790`, total `7118` (§4.3). `job_state` is a `JobState` frozen dataclass defined in `services/pricing.py` with no Pydantic dependency (`grams_used: Decimal`, `print_time_minutes: int`, `status: Literal["OK", "FAILED"]`, `printer_id: int`, `filament_id: int`); `M3.3a` builds it from the validated `PrintJobCreate` or from the stored job merged with the update (§4.2). It depends on `M2.1` for the schema bounds used by the maximum-bounds test.
  * *Tests:* the pricing, snapshot, quote and currency-formatter unit tests listed above.
* **M3.2 — Image Storage Service (`storage.py`):**
  * *Read first:* §1.1 *PDF Generation & Image Storage* (images, save order, serving, missing file, orphans).
  * *Context:* Handle local image validation, processing, replacement, removal, and deletion.
  * *Depends on:* `M1.1`, `M1.2a`.
  * *Acceptance Criteria:*
    * Accepts `JPG/PNG/WebP` (Pillow formats `JPEG`, `MPO`, `PNG`, `WEBP`) up to `10 MB`, and rejects HEIC, GIF, BMP, TIFF, and any other format; a separate cheap format check for the modal (§1.1).
    * Follows the §1.1 save order (process outside the transaction → write → commit → delete old; a failed commit deletes the new file).
    * Treats decompression-bomb warnings as errors (`MAX_IMAGE_PIXELS = 50_000_000`) and uses the first frame of animated images.
    * Normalizes color modes (including 16-bit grayscale), applies EXIF orientation, resizes to `1600 px` max, and stores JPEG q85 without metadata.
    * `signed_image_url()` and its verification (§1.1 *Serving*, expired when `now >= exp`).
    * Applies the `keep` / `replace` / `remove` intents.
    * Rejects invalid/unprocessable files with `DomainError` `invalid_image` (field `image`).
    * Deletes old/unused files on replace/remove/delete/error.
    * Logs disk-write errors and lets them propagate; logs a warning but succeeds if deleting an old image file fails.
  * *Tests:* the image unit tests of §7, using `tmp_path`.
* **M3.3a — Print Job Schemas & Service:**
  * *Read first:* §1.1 *Validation Boundary*, *Error Model*; §3.1, §3.2, §4.2.
  * *Context:* Implement the job schemas and the job orchestration service.
  * *Depends on:* `M2.1`, `M3.1`, `M3.2`.
  * *Acceptance Criteria:*
    * `schemas/print_job.py`: `PrintJobCreate` and `PrintJobUpdate` (`extra="forbid"`, the `null` rule of §3.1, aware `printed_at` truncated to minutes).
    * Jobs:
      * Creates and partially updates jobs (status transitions on the merged state; an empty update is a no-op; the `null` rule of §3.1) and deletes jobs + disk images, through a single create/update call that also applies the modal's image intent.
      * `list_jobs(db, status, limit=200)` and `count_jobs(db, status)`, ordered `printed_at DESC, id DESC`.
      * Rejects a future `printed_at`, requires an aware value, and truncates it to minutes.
    * Validation: inactive catalog references raise `DomainError` per §3.2 (printer checked first); `failure_reason` is trimmed and whitespace-only values are rejected on `FAILED` by `validate_job_state()` (same `type`/`loc` on create and update); unknown fields → `extra_forbidden`.
  * *Tests:* the job integration tests of §7; the no-customer-data log test (job-save case).
* **M3.3b — Signed Image Route:**
  * *Read first:* §1.1 *Serving*; §6.
  * *Context:* The only non-UI route, used by thumbnails.
  * *Depends on:* `M3.3a`.
  * *Acceptance Criteria:* `GET /api/v1/jobs/{id}/image` with signed-URL auth, the fixed `Cache-Control`, `404` on a non-current `v`, a missing file, or a deleted job, and the parameter-parsing rules of §6; an unexpected error returns `500` with `{"detail": "Internal server error"}` (§6) through an exception handler on the parent app.
  * *Tests:* the image-route integration tests of §7, including one `500` case.
* **M3.4 — Print Jobs Dashboard List (`/`):**
  * *Read first:* §5 `/` *Job list*, *States*; §1.1 *Serving*.
  * *Context:* Display print jobs, thumbnails, costs/prices, and status filter in NiceGUI.
  * *Depends on:* `M2.2`, `M3.3`.
  * *Acceptance Criteria:*
    * `/` renders jobs by `printed_at DESC, id DESC` from the job service, up to 200, with the *"Mostrando los 200 trabajos más recientes."* note when more exist (§5).
    * Shows snapshot names/labels and thumbnails loaded via signed image URLs, with one placeholder for a job without image or with a missing file, using the `M2.0` formatters.
    * The columns of §5, including *Impresora* (`printer_name_snapshot`) and the D12 failure line on `FAILED` rows; long text wraps per §5 *Text in the job list*; headers and labels from §5 *UI texts*.
    * Filters by **Todos**/`OK`/`FAILED`; reloads keep the filter.
    * Shows the states of §5 in priority order: *"Necesitás al menos…"* when no active printer or filament exists, otherwise the empty state with a **Nueva impresión** button when no jobs match.
    * Thumbnails use `loading="lazy"`.
    * Renders the **Nueva impresión** button and the row actions (**Editar**, **Eliminar**, **Presupuesto PDF** enabled only for `OK`), wired later by `M3.5a`, `M3.5c`, and `M4.2` (disabled until then).
    * Manual: checklist item 7, with a run-log row.
  * *Tests:* UI test (3) of §7.
* **M3.5a — Job Create/Edit Modal & Live Preview (no image):**
  * *Read first:* §5 *New / Edit Job Modal*, *Mutating handlers*, *No double submit*; §4.2; §1.1 *Where errors are shown*.
  * *Context:* Job creation and editing in the dashboard.
  * *Depends on:* `M3.4`.
  * *Acceptance Criteria:*
    * **Live preview:** computes cost and tiers via `pricing.compute_job_costs()` (the same function as the save path), shows `—` while inputs are incomplete or invalid, and `—` for the tiers on `FAILED`.
    * **Inputs:** es-AR numeric parsing with interpreted-value helpers, the duration helper, the grams "¿Quisiste decir…?" hint, the `printed_at` date and time inputs with their parse messages (§5), the defaults of §5, and the selectors with the `M2.0` label builder (duplicates as `(#id)`, unchanged inactive item as `(inactivo)`).
    * Validates and trims the `FAILED` reason.
    * Edit sends only changed fields (`diff_job_form()`); empty selectors and empty optional fields are omitted from the schema input (§5).
    * Success notifications *"Impresión registrada."* (create) and *"Cambios guardados."* (edit); a no-op save shows none.
    * **Snapshots and errors:** preserves or updates snapshots according to the spec, and shows errors in Spanish per §1.1, including the `not_found` message with a list refresh.
    * Mutating handlers use `@require_user`, the in-flight guard (the modal closes before the guard is released), and `run.io_bound` (§5).
    * Manual: checklist items 3 (grams part), 6 (job part), and 8 (double-click part), with a run-log row.
  * *Tests:* the "preview = saved" test; date/time parsing; grams hint; `diff_job_form()`; UI test (4) of §7; UI test (3) extended to assert **Nueva impresión** is enabled once an active printer and filament exist.
* **M3.5b — Job Image Input:**
  * *Read first:* §1.1 *Images* (input methods, pending image state, processing on save); §5 *Optional image*.
  * *Context:* The optional image in the job modal (`ui/image_input.py`).
  * *Depends on:* `M3.5a`.
  * *Acceptance Criteria:*
    * Accepts upload only (including the `on_rejected` message for oversized files and the cheap format check on receipt).
    * Keeps uploaded bytes in memory until save, shows a pending-image preview with **Quitar imagen**, and applies the `keep`/`replace`/`remove` intent only on **Guardar** (**Cancelar** keeps the saved image).
    * Shows the image error message below the upload control.
    * Manual: checklist items 4, 5, and 8 (large-photo part), with a run-log row.
  * *Tests:* intent-to-service mapping (`keep`/`replace`/`remove`, cancel, and **Quitar imagen** on a pending image over a saved one → `remove`) as a unit test of the pure intent helper.
* **M3.5c — Job Delete:**
  * *Read first:* §5 *Row Actions*; §3.2 *Print jobs*.
  * *Context:* Delete with confirmation.
  * *Depends on:* `M3.5a`.
  * *Acceptance Criteria:* deleting requires confirmation (texts of §5 *UI texts*), removes the job and its image, reloads the list, and shows *"Trabajo eliminado."*; a job already deleted in another tab shows the `not_found` message. Manual: checklist item 10, with a run-log row.
  * *Tests:* covered by the job-service delete integration test (`M3.3a`); the UI part (confirmation, stale-tab `not_found`) is checked only by manual item 10.

### M4 — Quote PDF & MVP Closeout
* **M4.1 — Quote PDF Service:**
  * *Read first:* §1.1 *PDF*; §4.1, §4.3, §4.4.
  * *Context:* Generate quote PDFs in ARS (`es-AR`) with `fpdf2`, DejaVu font, the optional part image, tier rules, and discount calculation.
  * *Depends on:* `M3.1`, `M3.3`.
  * *Acceptance Criteria:*
    * **Font asset:** DejaVu Sans regular and bold TTFs and their license are committed under `src/printlog/assets/fonts/` and declared as package data in `pyproject.toml`.
    * **Input:** the `QuoteRequest` schema of §4.4 (strict integer `quantity` `1`–`1000`, strict integer `discount_percent` `0`–`100`, `unit_price` rounded up, capped at `300000000`, required for `custom` and rejected with `unit_price_not_allowed` otherwise).
    * **Rules:**
      * Enforces stored tier prices for `2x/3x/4x` and uses `unit_price` only for `custom`; totals come from `compute_quote()`.
      * Characters without a glyph never make generation fail (§1.1 *PDF*); `fit_image()` sizes the image.
      * Rejects `FAILED` jobs (`failed_job_quote`) and zero unit prices (`zero_unit_price`).
    * **Output:**
      * Returns the PDF bytes and the filename with the slug rules and the `pieza` fallback.
      * Follows the §4.4 layout (image in an `80 × 90 mm` box, wrapping cells, `Cantidad` with `.` thousands, a single page at maximum input lengths), omitting the image block (no empty space) when there is no image or the file is missing.
    * The PDF service takes a `job_id` and re-reads the stored job (§1.1); the missing-glyph `WARNING` follows §1.1 *Missing glyphs* (`fpdf` logger silenced in `pdf_generator.py`, `count=2` for `part_name` `"🙂🙂 中"`, after the test first checks that the bundled DejaVu font lacks both code points; the font attribute used recorded in `_docs/lessons.md`).
  * *Tests:* the no-customer-data log test (PDF case, with the emoji-only marker); the missing-glyph count test; the PDF unit tests and quote integration tests of §7, including the `$ 7.118` example, the no-image case, the emoji/CJK case, and the single-page test.
* **M4.2 — Quote Modal in UI & Definition of Done Verification** (one issue in two parts and two PRs: *M4.2a* modal + UI test (5) ~1.5 h, whose PR uses `Refs #n`; *M4.2b* closeout ~2 h, whose PR uses `Closes #n`; the closeout is the first thing to slide past day 13 under the *Miss larger than the cuts* rule):
  * *Read first:* §5 *Quote PDF*; §7 *Manual UI Checklist*; §8 *Definition of Done*.
  * *Context:* Trigger and download quote PDFs from the dashboard and verify all MVP completion criteria.
  * *Depends on:* `M2.0`, `M3.4`, `M3.5`, `M4.1`.
  * *Acceptance Criteria:*
    * The quote modal (defaults of §5) validates quantity and integer discount bounds, shows the live preview rows with the §4.4 labels via `compute_quote()` (`—` per §5), shows the tier buttons with their prices and **Otro precio**, sends `unit_price` only for `custom`, shows *"Presupuesto descargado."*, and downloads the `.pdf` with NiceGUI's download API (in-flight guard, `run.io_bound`).
    * The manual checklist meets the run and re-run rules of §7 (item 9 included), and the closeout Windows `uv run pytest` run is recorded.
    * `README.md` gets screenshots of the dashboard, the job modal, and a quote PDF.
    * UI test (5) of §7 passes.
    * Tracker evidence (decision D4): checked before the closeout PR for every §10 issue except `M4.2` (evidenced by the closeout PR itself): is closed by a merged PR that references it, and each has an implementer comment; the DoD table links the board.
    * `_docs/process.md` contains a DoD table: one row per *Definition of Done* item with its evidence (CI run link, run-log row, or file path); every row is filled.

---

## 11. Changelog

*Historical, not normative: entries describe each version as it was (e.g., "four snapshots", `created_at DESC`, `5 MB`, `$ 7.117`). If an entry contradicts the body of this spec, the body wins.*

* **v1.0:** Initial MVP specification and task list covering stack (`uv`, FastAPI, NiceGUI, SQLAlchemy 2.0, Alembic), single-user auth, data model (`users`, `printers`, `filaments`, `print_jobs`), modular cost/quote rules, screens, testing strategy, out-of-scope items, and initial tasks.
* **v1.1:** Incorporated QA review findings: switched PDF library to `fpdf2` (avoiding Windows GTK/Pango friction), locked `argon2-cffi`, CLI admin creation, NiceGUI session (`app.storage.user`) + Bearer JWT, explicit `Decimal` rounding rules, Given/When/Then snapshot scenarios, `FAILED` job behavior, `5 MB` `JPG/PNG/WebP` upload rules with `Pillow` validation and cleanup, service-first UI boundary, and vertical backlog (`M0`–`M4`) with `nicegui.testing`.
* **v1.1 (Current Unified Document):** Combined full v1 and v1.1 sections (including repository tree, screens, and testing); marked `price_2x`, `price_3x`, and `price_4x` as nullable (`None` on `FAILED`) with a Given/When/Then scenario; removed `custom_sale_price` from `print_jobs`; added REST API endpoint & error code table; added locale-independent `es-AR` currency formatter (`7107.80` -> `"$ 7.107,80"`); set `TIMEZONE=America/Argentina/Mendoza`; expanded `M0.1` with process/agent/CI/git files; moved all model definitions and initial migration to `M1.1`; updated `M3.3` to cover both the jobs service and API; named `PyJWT`; and isolated test uploads via `tmp_path`.
* **v1.1 (Production & Edge Rules):** Specified the `uv run printlog` startup command and missing-secret errors; added auth, image I/O, inactive catalog, failure reason, quote input, list/empty-state, delete confirmation, and date/time edge rules; clarified that MVP tests have no coverage threshold; and added the post-MVP production roadmap for Docker/PostgreSQL CI, CI/CD and rollback, public HTTPS deployment, OpenTelemetry, user-impact alerting, and an on-call agent.
* **v1.2 (QA review decisions):**
  * **Money & rounding:** All money is whole ARS stored in `Integer` columns; `production_cost` and quote `total` round up (`ROUND_CEILING`); tiers are `production_cost × 2/3/4`; `discount_amount = subtotal − total`; monetary inputs and `discount_percent` round up to integers; `grams_used` is `Numeric(10, 1)` rounded up to 1 decimal. Official example re-baselined: `$ 659`, `$ 1.318 / $ 1.977 / $ 2.636`, quote total `$ 7.117` (was `$ 7.107,80`). Currency formatter drops decimals.
  * **Validation bounds:** grams `≤ 5000`, minutes `1–20160`, watts `1–5000`, prices `≤ 2.000.000`; strings trimmed and non-empty; duplicate printer names allowed.
  * **Snapshots:** Changing printer **or** filament recaptures all four snapshots. The job modal's live preview uses the server's snapshot rule.
  * **API contract:** Partial `PATCH` (no `PUT`); `notes=""` clears notes; new `DELETE /jobs/{id}/image`; `404` for missing resources vs `422` for any invalid input (including inactive catalog items); JSON quote schema, `Content-Disposition` filename, and `{"detail": ...}` error shape defined; `status` filter and `active_only` defaults defined; JSON login; JWT `sub = str(user.id)`.
  * **Images:** Limit raised to `10 MB`; resize to `1600 px` and store as metadata-free JPEG q85 with EXIF orientation applied; `422` with a Spanish UI message when processing fails; image endpoint accepts Bearer JWT or NiceGUI session; delete-file failures on job deletion log a warning.
  * **Auth & users:** CLI commands to rename, re-password, activate, deactivate, and delete users, with a last-active-user guard; `is_active` re-checked per request; 24 h UI session expiry (`SESSION_EXPIRE_MINUTES`); secrets must be ≥ 32 characters.
  * **Catalogs:** Reactivation supported; inactive items listed at the bottom of `/catalogs` with a **Reactivar** button.
  * **PDF:** Embedded DejaVu Sans font (no text sanitizing); A4 layout defined; text verified in tests with `pypdf`.
  * **Runtime:** `tzdata` dependency and `TIMEZONE` validation; migrations moved into the package with `render_as_batch=True`; sync SQLAlchemy sessions for UI (`db_session()`) and API (`get_db`); PDF generation via `run.io_bound` in the UI; UI/PDF in Spanish, code/docs in English.
  * **Testing:** Added migration-vs-models test; UI tests reduced to a smoke suite plus a manual checklist; 2 h NiceGUI harness spike with fallbacks at the start of M1.1.
  * **Scope & docs:** Multi-part/multi-filament jobs and user-management UI moved to post-MVP; `M0.1` docs reduced to stubs with defined content (`_docs/team/` and `token-budget.md` removed; spec consolidated into `_docs/spec.md`); repository tree fixed (closed code block, `AGENTS.md`, `migrations/`, `assets/fonts/`, `services/user.py`); "Module 3/4" references replaced by roadmap P1/P4; time budget set to ~28 h.
* **v1.3 (second QA pass):**
  * **Integer overflow fix:** `wear_cost_per_hour` max lowered from `2.000.000` to `100.000` and `DEFAULT_KWH_COST` bounded to `0–10000`, so `price_4x` with every input at its maximum (≈ `241.600.000`) fits in PostgreSQL's 32-bit `Integer`; added a maximum-bounds unit test.
  * **Snapshots:** New `refresh_snapshots=true` option on `PATCH /jobs/{id}` (UI checkbox **Recalcular con precios actuales**) to recapture all four snapshots without changing printer or filament; the live preview honors it.
  * **Auth & CLI:** Password input defined (`getpass` with confirmation or `PRINTLOG_PASSWORD`; min. 10 characters); OpenAPI security scheme set to `HTTPBearer` so `/docs` **Authorize** works with the JSON login; `.nicegui/` git-ignored.
  * **Images:** `10 MB` defined as 10 MiB, with the same limit in `ui.upload`; UI keeps uploaded bytes in memory until save, so cancelling the modal leaves no orphan files.
  * **Portability:** SQLite foreign keys enforced (`PRAGMA foreign_keys=ON`); the `Numeric` Decimal warning for `grams_used` filtered by exact message, with a round-trip test.
  * **UI:** Header navigation (**Trabajos | Catálogos | Salir**), display formats (filament summary, grams, duration, money), `,`/`.` accepted as decimal separator, and a duration helper on the minutes input.
  * **API:** Job lists ordered `created_at DESC, id DESC`; API decimals use `.`.
  * **Testing & CI:** CI matrix on `ubuntu-latest` + `windows-latest`; new unit tests listed in §7.
  * **Roadmap:** Login rate limiting added to P3.
  * **Files:** `spec-v1.1.md` removed (superseded; its history remains in this changelog); spec renamed to `spec-v1.3.md`.
* **v1.4 (third QA pass decisions):**
  * **Schedule:** ~40 h over at most 2 weeks at ~4 h/day, no scope cuts; mid-point checkpoint at the end of day 5 (`M3.1` done); actual hours recorded in `_docs/lessons.md`.
  * **UI number input:** strict es-AR parsing (`,` decimal, `.` thousands; replaces v1.3's "both `,` and `.` as decimal separator", which turned `20.000` into `20`), with an interpreted-value helper below every numeric input.
  * **Paths & runtime:** new `PRINTLOG_HOME` (repository root by default) against which `DATABASE_URL`, `UPLOAD_DIR`, and `.env` are resolved, so the app really works from any working directory; effective paths logged at startup; new `HOST` (default `127.0.0.1`) and `PORT` (default `8080`); migrations run programmatically, with `alembic.ini` for developers only.
  * **Architecture:** Pydantic input schemas are the single source of validation for both API and UI (shared `Annotated` types in `schemas/types.py`); `services/errors.py` (`NotFoundError`, `DomainError(code, field)`) mapped to `404`/`422` in the API and to Spanish messages in `ui/messages.py`, with a completeness test; `services/clock.py` for patchable time; closed dependency list (`pydantic-settings`, `python-multipart`, `httpx`, `pytest-mock`, optional `pytest-asyncio`).
  * **API contract:** jobs are now JSON for `POST`/`PATCH`; the image moved to `PUT /jobs/{id}/image` (multipart), removing the ambiguity of partial multipart updates; response schemas defined with examples (login, printers, filaments, jobs); `grams_used` as a JSON number; datetimes ISO 8601 UTC with `Z`.
  * **Status transitions:** `PATCH` validates the merged final state; OK↔FAILED rules defined with Given/When/Then scenarios.
  * **Validation:** order of checks for rounded inputs (raw lower bound → round up → rounded upper bound) with examples; `power_watts`, `print_time_minutes`, and `quantity` are strict integers.
  * **Data model:** new `printed_at` (editable; not in the future; lists ordered `printed_at DESC, id DESC`), `updated_at`, `printer_name_snapshot`, and `filament_label_snapshot` (six snapshots in total, so catalog edits no longer rewrite history), and `users.token_version`.
  * **Auth:** absolute session expiry via `is_session_expired()`; `@require_user` on every mutating NiceGUI handler (websocket events bypass the HTTP middleware); middleware exclusion list; `token_version` in the JWT (`ver`) and session, incremented by `set-password` to revoke tokens/sessions; JWT claims `sub`, `ver`, `iat`, `exp`; the CLI applies migrations and no longer requires web secrets.
  * **Images:** images are explicitly optional; new clipboard paste in the job modal (Ctrl+V and a **Pegar imagen** button with a secure-context fallback message; text pastes are not intercepted; same in-memory handling and processing; base64 size checked before decoding; websocket size verified in the M1.1 spike with a `fetch` fallback); pending-image preview; cache-busting `?v=<uuid>` URLs with immutable `Cache-Control`; missing-file behavior defined (`404`, PDF without image, UI placeholder); Pillow rules for decompression bombs (`MAX_IMAGE_PIXELS = 50_000_000`, warning treated as error), animated images (first frame), color modes, and HEIC rejection.
  * **Quote PDF:** the image block is omitted with no empty space when there is no image; custom `unit_price` cap raised to `300.000.000`; quotes with a resolved unit price of `0` rejected; slug rules with a `pieza` fallback; missing glyphs (emoji, CJK) omitted with a warning and never fail the PDF; supported scripts narrowed to Latin, Greek, and Cyrillic.
  * **Testing:** new unit/API tests for all of the above; minimum manual UI checklist defined in §7.
  * **Files:** canonical location set to `_docs/spec.md` (moved in `M0.1`; root `spec-v*.md` files removed then); this version saved as `spec-v1.4.md`.
* **v1.5 (fourth QA pass decisions):**
  * **Official example fix:** `ceil(7117.2)` is `7118`, not `7117`; quote total is now `$ 7.118` and `discount_amount` is `790` (§4.3, §7, M3.1, M4.1, DoD).
  * **Rounding & validation:** float JSON inputs converted with `Decimal(repr(v))` so `27.3` stays `27.3`; `discount_percent` is a strict integer `0`–`100` (rounding it up favored the client); `printer_id`/`filament_id` are strict integers; input schemas use `extra="forbid"`; new §3.1 examples.
  * **Job rules:** `failure_reason_required` lives in a single service function `validate_job_state()` used by create and `PATCH` (same `type`/`loc`); `DomainError` without a field uses `loc: ["body"]`; all snapshot/cost rules implemented once in `pricing.compute_job_costs()`, shared by the save path and the UI preview, with a "preview = saved" test.
  * **UI number input:** full es-AR grammar for `parse_decimal()` / `parse_int()` with a reference table; a dot that is not a 3-digit thousands group is rejected with a hint (`27.32` from a slicer no longer becomes `2732`).
  * **UI behavior:** "no active catalog" state; no double submit (buttons disabled while handlers run); definition of mutating handlers; catalog ordering; duration and grams display formats; lazy thumbnails; accepted limitation for session expiry with an open modal.
  * **Auth & runtime:** middleware exclusions as `PUBLIC_PREFIXES` with `startswith` (covers `/_nicegui_ws`, `/redoc`, `/favicon.ico`, `/ui/paste-image`) plus middleware tests; `NICEGUI_STORAGE_PATH` pinned to `<PRINTLOG_HOME>/.nicegui`; migrations only in `run()` and the CLI; `get_settings()` with `@lru_cache`; logging conventions with `caplog` assertions; startup creates non-default DB parent and `UPLOAD_DIR`; username rules (lowercase, case-insensitive, regex) and `rename-user` collision → exit `1`.
  * **Data model:** `UTCDateTime` `TypeDecorator` (SQLite returns naive datetimes); `filament_label_snapshot` widened to `String(210)` (max label is 204 characters).
  * **Images:** Pillow format whitelist `{JPEG, MPO, PNG, WEBP}` (phone MPO accepted; GIF/BMP/TIFF/AVIF rejected); explicit save order (write → commit → delete old); mixed clipboard (image + text) pasted into a text field pastes text; `immutable` caching only when `v` matches the current image; M1.1 spike also verifies session auth from a plain FastAPI route, with signed `sig` URLs as fallback.
  * **Quote PDF:** image fitted into an `80 × 90 mm` box; wrapping cells; single page at maximum input lengths (tested); `custom` without `unit_price` → `422`.
  * **Schedule:** "no scope cuts" replaced by an agreed cut list with two checkpoints (day 5 → cuts 1–2; day 8 → cuts 3–5, then 6); QA estimate ~50 h vs ~40 h budget; applied cuts recorded in `_docs/lessons.md`.
  * **Roadmap:** P1 Docker image sets `PRINTLOG_HOME` explicitly.
  * **Files:** this version saved as `spec-v1.5.md` (moved to `_docs/spec.md` in M0.1).
* **v1.6 (fifth QA pass decisions):**
  * **Day-0 scope cuts:** clipboard paste, session auth on the image route, `refresh_snapshots`, Windows CI, and `nicegui.testing` UI tests moved to §8; their spikes removed. Kept: full CLI, `token_version`, and `PUT`/`DELETE /jobs/{id}/image`. Contingency cuts replaced (A–D), with the rule that a cut may only target a milestone that has not started.
  * **Images:** thumbnails served with signed URLs (`v` + `exp` + HMAC `sig`, `exp` stable per UTC day); modal image intent `keep`/`replace`/`remove` applied only on **Guardar** (**Quitar imagen → Cancelar** keeps the image); 16-bit grayscale handled; orphan files documented as an accepted limitation.
  * **UI runtime:** mutating handlers run in `run.io_bound`; in-flight guard against double submit; dashboard pagination (50 jobs per page); single "no active catalog" message with priority over the empty state; date and time inputs defined; preview shows `—` on invalid input; `not_found` message with list refresh; catalog create/edit in a modal; duplicate printer names shown with `#id`.
  * **Validation & errors:** `ErrorCode` enum; exact `401`/`404`/`500` bodies; `HTTPBearer(auto_error=False)` so a missing header is `401`; custom bounds raise Pydantic's standard error types; `NaN`/`Infinity`/unparsable/huge values → `422`; `unit_price` with a non-`custom` tier → `422` (`unit_price_not_allowed`); `printed_at` requires an offset, is truncated to minutes, and rejects `null`; login with an invalid-pattern username → `401`.
  * **API contract:** success status codes defined; `PATCH {}` is a no-op; datetimes serialized without microseconds; `compute_job_costs()` always receives the merged state; new pure `compute_quote()` shared by the PDF and the modal.
  * **PDF:** missing glyphs removed by a `fontTools` cmap filter with one warning per PDF (`fontTools` declared explicitly); RTL/shaping limitation stated; `fit_image()` pure function; `BUSINESS_NAME` limited to 100 characters and included in the single-page test.
  * **Runtime & tooling:** NiceGUI pinned to 3.x and version-bound rule for other dependencies; single settings-override mechanism (`settings` fixture); test `NICEGUI_STORAGE_PATH` in `tmp_path`; CLI interface defined (`argparse`, positional arguments, output, exit codes); catalog ordering done in Python, ignoring case and accents.
  * **Process:** manual checklist updated (paste items removed; image-cancel, responsiveness, and stale-tab items added) with a run log in `_docs/process.md`.
  * **Files:** edited in place in `spec-v1.5.md` (moved to `_docs/spec.md` in M0.1).
* **v1.7 (sixth QA pass, day-0 cuts):**
  * **Scope:** the sixth QA pass estimated v1.6 at ~50–65 h against the ~40 h budget. Cut on day 0 (§8): the REST API (CRUD, image `PUT`/`DELETE`, `quote-pdf` endpoint, JWT/`PyJWT`, Bearer auth, OpenAPI docs, HTTP error mapping, API tests); the CLI commands other than `create-admin`/`set-password`, with `users.is_active` and the last-active-user guard; dashboard pagination (replaced by a 200-job limit with a note); the `immutable`/`no-cache` caching matrix (fixed `private, max-age=86400`); the `fontTools` glyph filter and the M1.2 PDF spike (fpdf2's own handling); `fontTools` and `PyJWT` removed from the dependencies.
  * **Image route:** the only non-UI route; signed URLs only; a valid signature with a non-current `v` returns `404` (fixes the v1.6 claim that a stale `v` never matches a `sig`).
  * **Errors:** `DomainError`/`NotFoundError` are consumed only by the UI; a reading note maps "`422`/`404`/`PATCH`/`loc`" wording in §1–§5 to schema/service errors and partial updates; new generic unexpected-error message.
  * **Testing & process:** `tests/api/` replaced by `tests/integration/` (services + image route); manual Windows `pytest` moved to the end of M1.1 (plus closeout); checklist reduced from 18 to 11 items with full/partial runs and a re-run rule.
  * **Backlog:** M1.2, M2.1, M3.2 (orphan cleanup removed from its context), M3.3, M3.4, and M4.1 rewritten without the API; contingency cuts replaced (A: image edge cases, B: quote live total, C: `custom` tier).
* **v1.8 (sixth QA pass fixes):**
  * **Test isolation & lifecycle:** the `settings` fixture always sets `PRINTLOG_HOME` to `tmp_path` (the developer's `.env` never leaks into tests; "trap `.env`" test); module-level `app` built once with `ui.run_with` last; lazy `database.get_engine()` replaced by an `engine` fixture; async tests with `anyio` (no `pytest-asyncio`); NiceGUI 3 smoke check in M1.1.
  * **Validation:** `QuoteRequest` `unit_price` rules moved from a `model_validator` to a `field_validator` with `validate_default=True` (errors land on `unit_price`); es-AR parsing uses `[0-9]` instead of `\d`; grams "¿Quisiste decir…?" helper for `0.850`-style input; date input `dd/mm/aaaa` with UI parse messages; default `printed_at` truncated to minutes.
  * **Snapshots:** new scenario: changing one item while the other is inactive recaptures all six snapshots, including the inactive item's current values.
  * **UI texts:** login error, session-expired notify, two empty-state messages, logged-in `/login` redirects to `/`; duplicate-label `(#id)` rule extended to filaments.
  * **PDF:** title, labels, label/value table, discount row format (`−$ 790`), and footer defined; single-page test uses space-free maximum-length words.
  * **CLI:** usage errors exit `1` with one line; `PRINTLOG_PASSWORD` wins over the TTY.
  * **Accepted limitations:** non-mutating websocket events don't re-check the session; the NiceGUI upload POST is under the public `/_nicegui` prefix.
  * **Files:** renamed to `spec-v1.8.md` (moved to `_docs/spec.md` in M0.1).
* **Spec-review rounds (`_docs/spec-review/`):**
  * r1: app entrypoint split into `entry.py` (`run()` validates secrets before `printlog.main` is imported; conftest sets dummy secrets and `NICEGUI_STORAGE_PATH` at top level); `config.nicegui_storage_path()`.
  * r1: `configure_logging()` single seam; rule that logs never contain customer data or credentials (with a marker-string test); `@require_user` named the instrumentation seam.
  * r1: middleware runs the full session check in a threadpool; `DomainError` code → field table; printer checked before filament.
  * r1: missing rules for unresolvable cases: expiry boundaries (`>=`), `null` in `*Update` schemas, `string_too_short`, 2000-char `notes`/`failure_reason`, `PORT`/`SESSION_EXPIRE_MINUTES` bounds, empty `PRINTLOG_PASSWORD`, idempotent (de)activation, editing inactive items, label `(#id) (inactivo)`, parse-message precedence, `FAILED` preview, **Salir** → `/login`, quote modal defaults and `—`, `Cantidad` thousands format, image format check on receipt.
  * r1: image route never returns FastAPI `422` (parameter parsing rules); SQLite `timeout=30` with image processing outside the transaction; edit modal sends only changed fields; catalog table columns; filter kept on reload.
  * r1: CI trigger (`pull_request` + `push` to `main`, branch protection); session-scoped `client` fixture; middleware tests moved to integration.
  * r1: backlog: M1.1 split into a/b/c, M1.2 into a/b, M3.5 into a/b/c; new M2.0 (layout, formatters, in-flight guard); execution order aligned with contingency cuts; *Read first* and *Tests* per task; dependencies fixed (M3.2, M3.4, M4.1); placeholder test for green CI in M0.1; README, `AGENTS.md`, and `_docs/agents.md` minimum content; DejaVu font asset owner; checklist items named per task; M4.2 DoD evidence table.
  * r1 (owner decisions D1–D7, `_docs/spec-review/decisions.md`): scorecard criteria 7–12 stay post-MVP (later course modules), MVP scored on criteria 1–6, target 12/12; small `nicegui.testing` UI suite restored (`tests/ui/`); public GitHub Issues + Project tracker and issue/PR templates in M0.1; spec split into `_docs/spec/` in M0.1; first run generates missing secrets and seeds the admin from the environment; budget ~47 h over ~12 days, checkpoints moved to days 6 and 10.
  * r2: missing secrets generated / only set-but-short exits, made consistent everywhere; first-run details (cache clear, unwritable `.env`, admin variables from the environment only, commented `.env.example`); auth middleware on NiceGUI's app, idempotent `register_pages()`, defined fallback for the `User` fixture; UI tests no longer listed as cut; fpdf logger silenced with a counted warning; no-customer-data test parametrized with an owner per case; `sqlite_autoincrement` on `print_jobs`; quote PDF reads the stored job at download; README quick start per D6.
  * r2: backlog: header moved to M1.2b; middleware stub in M1.1c; M3.3 split into a/b with the job schemas named; UI test (3) and the row/new-job buttons in M3.4; checklist items 2, 8, 11 re-assigned; M0.1 public repo, branch protection, issue script and sync rule; M4.2 tracker evidence and dependencies; per-task estimates.
  * r2: rules for the round-2 unresolvable cases: admin variables only from the environment (listed in §1.2), passwords never trimmed, `printed_at` error under the date input, filter starts on **Todos** per page load, **Quitar imagen** on a pending image means no image; README architecture line and one-liners.
  * r2 (owner decision D8): budget ~50 h over ~13 days; checkpoint 2 moved to day 11; cut A stays contingent.
  * r3: one idempotent `register_ui()` (`ui/pages.py`) registers pages and the auth middleware, called by `main.py` and an autouse `tests/ui` fixture; the smoke check runs two `User` tests; the stale-`token_version`/expired-session middleware case moved to UI test (2b); missing-glyph count defined (distinct code points, logged only when > 0, `fpdf` logger silenced in `pdf_generator.py`); Windows run on the M1.1c PR branch before merge; `tests/helpers.py`, `tests/run_all.py`, `tests/ui/conftest.py`, `scripts/create_issues.py` in §2 and `pythonpath = ["."]`; image-route check order; admin seeding only on an empty `users` table
  * r3: backlog: `TrimmedStr`/`Money` moved to M1.1a (estimates M1.1a 3 h, M2.1 2.5 h); skeleton page at `/` via `register_ui()` in M1.1c, header asserted in M1.2b; hours saved per contingency cut and a rule for a larger miss; the issue script matches exact task IDs and fails on a task with no cases
  * r4 (owner decision D9): `pytest-asyncio` allowed as a test-only dependency (`asyncio_mode = "strict"`).
  * r4: `register_ui()` inserts the middleware inside NiceGUI's session middleware and resets a built stack; the autouse fixture requests the plugin's reset fixture; the smoke-check stub reads `app.storage.user`; second fallback `@require_session_page`; `PRINTLOG_HOME` set at conftest top level and the `settings` fixture autouse; `.env` append rules (newline, line endings, BOM); `--import-mode=importlib`; M4.1 glyph-count AC; M3.1 example inputs, `job_state` type and *Tests*; M4.2 parts a/b; M1.1b acceptance cases added
  * r4: image-route `id` is numeric only if it matches `^[0-9]+$`; the glyph-count test first checks the bundled font lacks the sample code points.
  * r5: D9 carried through (header dev list, §7 UI tests, `pytestmark = pytest.mark.asyncio` in `tests/ui/`, fixture loop scope); pytest config owned by M0.1, `filterwarnings` by M1.1b; trap-`.env` test uses a fake root; `run()` = `bootstrap()` + `uvicorn.run`, `configure_logging()` keeps `caplog` working; `.env` read as `utf-8-sig`; image-route signature verified against the parsed integer; `ErrorCode` in the failure-reason example; `PUBLIC_PREFIXES` `/login` prefix accepted
  * r5: backlog: `JobState` dataclass in M3.1; M1.1c records the reset fixture and the chosen path, M1.2b covers the second fallback; M4.2 a/b PRs (`Refs`/`Closes`) at 1.5 + 2 h, tracker evidence excludes M4.2; M1.1c 4 h; total ~50.5 h; M2.0 depends only on M3.1; M3.3b `500` body; M3.5c test owner; `services/auth.py` and `services/user.py` in M1.2a
  * r6 (post-review fixes): one explicit `bootstrap()` order (logging first; a short secret exits before `.env` is written; then generation, validation, directories, migrations, admin seeding); `database.reset_engine()` called by the autouse `settings` fixture before and after each test.
  * Definition of Ready fixes: 3-line *Goal* and the four *MVP features* with Given/When/Then in the header; *Accepted edge cases* list in §8 with a default for each of the five edge cases the review rounds left open.
  * Job list: §5 columns now include the printer name (`printer_name_snapshot`), matching the §3.1 snapshot note; found while building the clickable prototype.
  * UI prototype gaps (owner decisions D11, D12): desktop-only target from 1280 px (mobile layouts and LAN access moved to §8); `FAILED` rows show the first 60 characters of `failure_reason` below the badge; one placeholder for a job without image or with a missing file; the quote preview shows the §4.4 table rows and `custom` is labelled **Otro precio**; success notifications; `activo` badge, **Desactivar** button and empty messages on `/catalogs`; new §5 *UI texts* table (labels, titles, notifications, validation and `ErrorCode` messages, unexpected error) that `ui/messages.py` copies verbatim; accepted edge case for duplicate names in the job list.
  * Spec-review round 7 fixes: the UI rules wired into §10 tasks (M1.2a, M2.0, M2.2, M3.4, M3.5a, M3.5c, M4.2), §7 tests and checklist items 6–7; empty selectors omitted from schema input (`missing` → *"Elegí una opción."*); `unit_price` sent only for `custom`; `{le}` per-field map; job-list text wrapping and the 1280 px check; `Descuento` row with an invalid discount; shorter unexpected-error text; `/login` and status texts; scrolling job modal with a fixed action row; success notify after the list reload; accepted edge case for a catalog action already done in another tab; **Editar** / **Eliminar** names.
