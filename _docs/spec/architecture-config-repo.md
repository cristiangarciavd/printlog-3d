## 1. Architecture, Runtime & Configuration (continued)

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
* `DEFAULT_KWH_COST` (default `150`; integer ARS, decimals rounded up; `0`–`10000`, validated whenever settings load). Since decision D30 it only **seeds** the kWh variable on the first run (§3.1 `cost_variables`); after that the price is edited on `/catalogs` and this setting is not read. `.env.example` says so.
* `BUSINESS_NAME` (default `"3D Print Studio"`; trimmed, `1`–`100` characters, validated whenever settings load; included at its maximum length in the single-page PDF test, §4.4)
* `TIMEZONE` (default `"America/Argentina/Mendoza"`; validated whenever settings load)
* `ALLOW_SIGNUP` (default `true`; pydantic bool: `true`/`false`, `1`/`0`, `yes`/`no`, `on`/`off`, case-insensitive; validated whenever settings load). Shows **Crear usuario** on `/login` and enables `/signup` (decision D25, §1.1 *Self-registration*). `.env.example` warns that with `HOST=0.0.0.0` anyone on the network could create a user, so it must be set to `false` before exposing the app (D7).
* `PRINTLOG_ADMIN_USER`, `PRINTLOG_PASSWORD` (optional; first-run admin seeding and CLI password input; read **only from the process environment**, never from `.env`, so no plaintext admin password stays on disk; see §1.1)

`.env.example` documents how to generate secrets: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

**Notes on Cost & Timezone Config:**
* Printer wear per hour is derived from each `Printer` record's spare-parts price and useful life (`R / L`, decision D30; not `.env`).
* The electricity tariff (`kwh_cost`), the error margin and the default labour rate are the **variables** of the `cost_variables` table, edited on `/catalogs` (decision D30; this replaces the old plan of a `settings` table after the MVP).
* All timestamps are persisted in **UTC** (`DateTime(timezone=True)`), generated in the application via `clock.now()` (not `server_default`), and converted to `TIMEZONE` (`America/Argentina/Mendoza`) when rendered in UI or PDF. A timestamp **read from the database** without timezone information is interpreted as UTC (§1.3 `UTCDateTime`). Visible dates use `dd/mm/aaaa` in `TIMEZONE` (decision D22). Dates entered in the UI (`printed_at`) are interpreted as 00:00 local in `TIMEZONE` and converted to UTC. The schemas require an aware `printed_at` (Pydantic `AwareDatetime`); a naive value is a validation error (type `timezone_aware`). The UI always builds an aware value. `printed_at` is truncated to whole minutes (seconds and microseconds dropped) on input (in the schema), before the future-date check. `tzdata` is a runtime dependency so `zoneinfo` works on Windows.

### 1.3. SQLite ↔ PostgreSQL Portability Rules
* Use engine-agnostic SQLAlchemy 2.0 types (`Integer`, `String`, `Numeric(10, 1)`, `Boolean`, `DateTime(timezone=True)`, `Text`). Avoid SQLite-specific SQL functions or types.
* **`UTCDateTime` (`models/types.py`):** SQLite does not store time zones, so `DateTime(timezone=True)` returns naive datetimes there, and comparing them with `clock.now()` (aware) raises `TypeError`. Every datetime column uses the `TypeDecorator` `UTCDateTime` (`impl = DateTime(timezone=True)`, `cache_ok = True`):
  * On bind: a naive datetime raises `ValueError` (a programming error); an aware one is converted to UTC.
  * On result: a naive value gets `tzinfo=UTC`; an aware one is converted to UTC.
  * A unit test asserts that a value round-trips through SQLite as an aware UTC datetime and that `printed_at > clock.now()` does not raise.
* **Money is stored as whole ARS in `Integer` columns** (`BigInteger` for the computed job columns, below) (avoids SQLite's lack of native `DECIMAL` and its `Numeric` warnings). Intermediate monetary math uses `decimal.Decimal` inside `services/` (never `float`). Tests assert monetary values as integers.
* **Integer range:** `Integer` is 32-bit in PostgreSQL (max `2147483647`). Every input and snapshot column fits it by its §1.2 / §3.1 bound (the largest is `spare_parts_cost`, `500.000.000`). The **computed** job columns (`production_cost`, `supplies_cost`, `labour_cost`, `total_cost`, `price_2x`-`price_5x`) are `BigInteger` (64-bit; decisions D29, D30): with every input at its maximum `price_5x` is `1.683.608.000.000` (§4.3 E9), which no longer fits 32 bits; a unit test asserts E9 and that it is below `2^63 − 1`. SQLite stores both types the same way. Quote values (`unit_price`, `subtotal`, `total`) are never persisted, so they are plain Python integers and are not bound by this limit.
* `grams_used` (on `print_job_filaments`, decision D26) is the only `Numeric` column. SQLAlchemy's "SQLite does not support Decimal natively" warning is filtered by exact message in `pyproject.toml` (`filterwarnings`), and a test asserts that `27.2` round-trips as `Decimal("27.2")`.
* SQLite enforces foreign keys via a connection event listener (`PRAGMA foreign_keys=ON`), matching PostgreSQL behavior. Exception: `migrate()` turns them off on its own connection while it upgrades, then runs `PRAGMA foreign_key_check` (§3.1 *Foreign keys during migrations*).
* Alembic `env.py` uses `render_as_batch=True` so future migrations work on SQLite.
* Roadmap P1 will add a CI job running `pytest` against a real PostgreSQL instance.

---

## 2. Repository Structure

```text
printlog-3d/
├── .claude/
│   └── agents/
│       ├── pm.md
│       ├── software-engineer.md
│       ├── qa-engineer.md
│       ├── researcher.md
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
│   ├── agents.md                  # pointer to team/
│   ├── team/                      # one file per agent role (PM, Engineer, QA, Researcher)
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
│       │   ├── parsing.py         # es-AR number and date parsing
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
