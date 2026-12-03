# Spec Review — Round 5

**Reviewed:** `spec-v1.8.md` (repo root, 1044 lines, with the round-4 fixes in the §11 `r4` changelog lines), plus `_docs/spec/acceptance-cases.md` where it restates or extends spec rules
**Owner decisions consulted:** `_docs/spec-review/decisions.md` (D1–D9)
**External criteria:** `_docs/scorecard.md`. The MVP is scored on criteria 1–6 only, with a target of 12/12 (D1). Criteria 7–12, hosting, the telemetry stack, the on-call trigger, Docker/PostgreSQL and `psycopg` are out of scope (D1, D2) and are not findings. `pytest-asyncio` as a test-only dependency is allowed (D9) and is not questioned here; only its consistency inside the spec is.
**Not raised:** the `_docs/spec/` split (planned for M0.1, D5); the budget (D8); anything else D1–D9 already answers.
**Previous rounds:** `round-1` (5 high, 15 medium), `round-2` (3 high, 7 medium), `round-3` (1 high, 5 medium), `round-4` (2 high, 4 medium)

---

## 0. Round-4 status and scorecard reachability

### Round-4 findings

| Finding | Status | Evidence |
|---|---|---|
| F-H1 re-registered middleware outside the session middleware; stub not reading storage | **Fixed** | l.18: `register_ui()` inserts the middleware inside NiceGUI's session middleware at its `main.py` index and resets a built `middleware_stack`; the autouse fixture requests the plugin's reset fixture. l.761: the stub increments a counter in `app.storage.user` in both `User` tests. l.785: M1.2b now replaces "the M1.1c storage-reading stub". |
| F-H2 `pytest-asyncio` (owner) | **Answered by D9, applied only partly** | §7 l.542 allows it as test-only with `asyncio_mode = "strict"`. The header's closed dependency list (l.5) and §7 *UI tests* ("no new dependency", l.609) were not updated, and the marker the UI tests use is not defined. See F-H1 below. |
| F-M1 developer `.env` leaking into tests | **Fixed** | l.20, l.545: `PRINTLOG_HOME` set to `tempfile.mkdtemp()` at conftest top level; the `settings` fixture is autouse. A related new risk in the trap test itself: F-M1 below. |
| F-M2 `.env` append rules only in an acceptance case | **Fixed in the body; test list not updated** | l.16 now states the newline, line-ending and BOM rules. §7 *First run* (l.574) still does not list the no-trailing-newline or CRLF case (L13). The BOM rule covers only `run()`'s own reading, not the settings loader (F-M3). |
| F-M3 duplicate test basenames | **Fixed** | l.609: `addopts = "--import-mode=importlib"` with `pythonpath = ["."]`. |
| F-M4 no path if the middleware cannot survive the reset | **Fixed** | l.18: second fallback `@require_session_page`, recorded in `_docs/lessons.md`. |
| L1–L12 | **All repeat** (low) | None of the twelve low items changed (see §3). L1–L3 are now repeated for the fourth or fifth time. |

Round-4 edge cases: none of the five is covered yet; all are listed again in §4.

### Scorecard (criteria 1–6, spec as written)

| # | Criterion (max) | Reachable | Why |
|---|---|---|---|
| 1 | Problem description (2) | 2 | M0.1 defines the README content (problem, features, official example, D6 quick start); screenshots in M4.2. |
| 2 | Spec + public tracker (2) | 2 | D4 covered in M0.1 (issues, board, templates, script), DoD and M4.2 (issue closed by PR + implementer comment). |
| 3 | Agent team (2) | 2 | `_docs/agents.md` with roles and hand-offs; agent files in §2. |
| 4 | Context management (2) | 2 | `AGENTS.md` links `_docs/spec/index.md` and the other modular docs. |
| 5 | Application (2) | 2 | One command (`uv run printlog`) with the D6 first run; UI → services → SQLite. |
| 6 | Testing (2) | 2 (minor risk) | Unit, integration and `User` UI suites under one command. Remaining risks are mechanical: UI-test marker/loop under strict `pytest-asyncio` (F-H1) and the untestable `run()` shape (F-M2). |
| | **Total** | **12/12 reachable** | One high, fixable without the owner. |

---

## 1. High-impact findings

### F-H1 — D9 is applied in §7 *Test Database* only: the closed dependency list, §7 *UI tests* and the async-test marker still contradict it
- **Type:** contradiction / technical risk
- **Impact:** high (two sections contradict, on a rule the header calls closed). **Fixable** (follows from D9).
- **Where:**
  - Header l.5: "dev: `pytest`, `httpx`, `pytest-mock`, `pypdf` … This list is closed: any new dependency requires explicit approval recorded in the task". `pytest-asyncio` is not listed.
  - §7 l.542: "`pytest-asyncio` is a **test-only** dependency (dev dependency group, decision D9) … `asyncio_mode = "strict"`"; and "Async tests use `@pytest.mark.anyio`".
  - §7 l.609 (*UI tests*): "`nicegui.testing`, plugin `nicegui.testing.user_plugin`; **no new dependency**".
  - M0.1 l.714 creates `pyproject.toml` "with the closed dependency list"; its *Read first* is the header, not §7 *Test Database*.
- **Problem:**
  1. M0.1 builds `pyproject.toml` from the header list, so `pytest-asyncio` is missing until an agent in M1.1c hits the closed-list rule and must decide whether l.542 or the header wins.
  2. §7 says async tests use `@pytest.mark.anyio`. The `User` tests are async tests whose `user` fixture is a `pytest_asyncio` fixture. Under `asyncio_mode = "strict"`, such a test must be marked `@pytest.mark.asyncio`; under `anyio` it runs in anyio's loop while the plugin's fixture runs in pytest-asyncio's loop, which fails or hangs. An agent following l.542 literally writes the wrong marker for all five UI tests.
  3. Recent `pytest-asyncio` versions also warn (or fail with `-W error`) when `asyncio_default_fixture_loop_scope` is unset; NiceGUI's own docs set it to `function`. The spec does not say.
- **Fix:**
  - Header l.5: add "`pytest-asyncio` (test-only, decision D9)" to the dev list.
  - §7 l.609: replace "no new dependency" with "plus `pytest-asyncio` (D9)".
  - §7 l.542: "The project's own async tests (e.g., the in-flight guard) use `@pytest.mark.anyio`. Tests in `tests/ui/` use `@pytest.mark.asyncio` (required in strict mode for the plugin's `user` fixture), applied by a module-level `pytestmark` or by a `pytest_collection_modifyitems` hook in `tests/ui/conftest.py`. `[tool.pytest.ini_options]` sets `asyncio_mode = "strict"` and `asyncio_default_fixture_loop_scope = "function"`."
  - M1.1c smoke check: record the marker and loop-scope setting that worked in `_docs/lessons.md` and `AGENTS.md`.

---

## 2. Medium-impact findings

### F-M1 — The "trap `.env`" test writes into the real repository root, where the developer's real `.env` (with generated secrets) lives
- **Type:** technical risk (test side effect). **Fixable.**
- **Where:** §1.1 *Settings access* l.20 ("a test with a 'trap' `.env` in the repository root"); AC-CFG-09 ("A 'trap' `<repo>/.env` with `DEFAULT_KWH_COST=999`"); D6 (the first `uv run printlog` writes `SECRET_KEY`/`STORAGE_SECRET` into `<repo>/.env`).
- **Problem:** after the first run, `<repo>/.env` holds the developer's real secrets. A test that creates a trap file there must overwrite or edit it. A crash or a parallel run between write and restore loses the secrets (every session and signed URL becomes invalid) or leaves `DEFAULT_KWH_COST=999` in the developer's config. In CI there is no `.env`, so the risk only appears locally, which is where nobody looks.
- **Fix:** the default home comes from one function (`config.default_home()`, the repository root computed from the package location). The trap test monkeypatches it to return a `tmp_path` "fake repository root" containing the trap `.env`, unsets `PRINTLOG_HOME`, and asserts the default (`150`) is still read when the `settings` fixture sets `PRINTLOG_HOME`. A second assertion checks that `get_settings()` reads the trap value **without** the fixture's `PRINTLOG_HOME`, proving the trap is effective. The real repository root is never written by tests. Update AC-CFG-09 to "a trap `.env` in the (patched) default home".

### F-M2 — `run()` has no testable shape: the first-run tests and AC-RUN-02 need it to run without starting uvicorn, against the right engine and logging
- **Type:** gap / not verifiable. **Fixable.**
- **Where:** §1.1 l.16–18 (`run()` validates, generates secrets, migrates, seeds the admin, imports `printlog.main`, starts uvicorn); §7 *First run* l.574 ("reused on the next run"); §7 *Configuration* l.584; AC-RUN-02 ("a session from the first run is still valid; a signed URL rendered in the first run still works"); §7 l.541 (the `engine` fixture replaces the engine cached by `get_engine()`).
- **Problem:**
  1. Every success-path first-run test reaches `uvicorn.run`, which blocks. The spec does not say whether tests patch `uvicorn.run` or call a separate function.
  2. Migrations run on the file database at `DATABASE_URL`, but admin seeding goes through `get_engine()`. If the test also uses the `engine` fixture, the admin is written to the in-memory test engine, not the migrated file; if it does not, `get_engine()` caches an engine on that test's `tmp_path` and nothing resets it, so a later test that uses `db_session()` without the fixture talks to a deleted directory.
  3. `run()` calls `configure_logging()`; if that sets handlers or `propagate=False` on the `printlog` logger, `caplog` assertions in every later test can silently stop seeing records.
  4. AC-RUN-02's "session still valid" and "signed URL still works" cannot be checked without a server; it reduces to "the same secret values are read on the second run".
- **Fix:** split `run()` into `bootstrap() -> Settings` (secret generation, validation, directory creation, migrations, admin seeding; no `nicegui` import, no server) and `run()` (calls `bootstrap()`, `configure_logging()`, sets `NICEGUI_STORAGE_PATH`, imports `printlog.main`, calls `uvicorn.run`). First-run tests call `bootstrap()` against a file database in the test's `PRINTLOG_HOME`, with `get_engine.cache_clear()` (done by the autouse `settings` fixture as well). One test calls `run()` with `uvicorn.run` patched and asserts it received `printlog.main.app`, `HOST`, `PORT`. `configure_logging()` must keep `propagate=True` (or the test restores logger state). AC-RUN-02 becomes "the second `bootstrap()` returns the same `secret_key`/`storage_secret` and logs no generation `WARNING`".

### F-M3 — The BOM rule covers `run()`'s own read of `.env` but not the settings loader, so the two can disagree about whether a secret exists
- **Type:** contradiction (within §1.1) / technical risk. **Fixable.**
- **Where:** §1.1 l.16 ("ignores a leading UTF-8 BOM when reading"); §1.2 (`pydantic-settings` reads `<PRINTLOG_HOME>/.env`).
- **Problem:** `pydantic-settings` reads `.env` through `python-dotenv` with `env_file_encoding` (default: platform/`utf-8`), so a BOM becomes part of the first key (`﻿SECRET_KEY`). If `SECRET_KEY` is the first line of a `.env` saved by Windows Notepad, `run()` (BOM-aware) sees it as set and does not generate it, while `get_settings()` sees it as missing and `require_web_secrets()` fails with a "missing" error the spec says cannot happen (missing secrets are generated). The reverse ordering can append a second `SECRET_KEY`.
- **Fix:** `Settings.model_config` sets `env_file_encoding="utf-8-sig"`, and `run()`/`bootstrap()` decides "missing" by asking the settings object (environment + `.env`), not by parsing the file itself. Add a first-run test with a BOM-prefixed `.env` whose first line is `SECRET_KEY=<32+ chars>`: nothing is appended and the app's secret equals that value.

---

## 3. Low-impact findings

Twelve round-4 low items repeat unchanged.

- **L1** (repeat; r4 L1, r3 L1, r2 L4, r1 L2): the header (l.3) and changelog (l.1017) still call v1.8 "sixth QA pass fixes". Use "sixth QA pass fixes + spec-review rounds 1–4".
- **L2** (repeat; r4 L2, r3 L2, r2 L5): the header split list includes `scope.md`, which D5 does not list. Add "(`scope.md` added in round 2)".
- **L3** (repeat; r4 L3, r3 L3, r2 L7): `PUBLIC_PREFIXES` matches `"/login"` with `startswith`, also exempting any future `/login…` path. Match it exactly, or say this is accepted.
- **L4** (repeat; r4 L4, r3 L4): §7 UI test (2) says "a CLI-created user" (l.609); the same paragraph says users are created through `services/user.py`.
- **L5** (repeat; r4 L5, r3 L5): l.39 `DomainError("failure_reason_required", …)` uses a string; use `ErrorCode.FAILURE_REASON_REQUIRED`.
- **L6** (repeat; r4 L6, r3 L6): the *Middleware* (l.572) and *First run* (l.574) bullets sit under *Unit Tests (`tests/unit/`)* while saying they live in `tests/integration/`.
- **L7** (repeat; r4 L7, r3 L7): checklist item 2 says "while the dashboard is open", but M2.2 owns it when only `/catalogs` has a mutating action. Write "while a page with a mutating action is open".
- **L8** (repeat; r4 L8, r3 L8): UI test (3) is vacuous in M3.4 (**Nueva impresión** is disabled there in every case); M3.5a *Tests* should extend it to assert the button is enabled once both catalogs are active.
- **L9** (repeat; r4 L9, r3 L9): first-run admin seeding defines no success log. State "one `INFO` with `user_id`" (AC-RUN-06 forbids the username).
- **L10** (repeat; r4 L10, r3 L10): the M0.1 PR "references its own issue" (l.729), but the issue script is committed in that PR. State that the script runs from the M0.1 branch before the PR is opened.
- **L11** (repeat; r4 L11): M3.5c *Tests* adds no test of its own; its stale-tab `not_found` path is manual only (item 10). Say so explicitly.
- **L12** (repeat; r4 L12): AC-CFG-03 says "see F13" (an `acceptance-cases.md` section label) in a cell that otherwise cites spec sections. Use "see AC-RUN-01–05".
- **L13** (new, r4 F-M2 residue): §7 *First run* (l.574) does not list the no-trailing-newline case (AC-RUN-04) or a CRLF `.env`, which the r4 fix asked for.
- **L14** (new): §7 l.609 mentions `uv run python -m tests.run_all` before the sentence that defines it as the fallback; move the "run from the repository root" note after the fallback definition.

---

## 4. Five most likely uncovered edge cases

1. **The catalog changes while the job modal is open** (repeat, r3/r4 #1). The preview uses the values loaded at open; the save recaptures current values (or raises `inactive_*`), so the saved `production_cost` can differ from the preview silently. Default: compare the preview's snapshot inputs with the captured ones on save; if they differ, keep the modal open, refresh the preview and notify *"Los precios del catálogo cambiaron; revisá el costo y guardá de nuevo."*
2. **Two tabs edit the same job** (repeat, r3/r4 #2). Last write wins per field; if both replace the image, one new file becomes an orphan. Default: list it as an accepted MVP limitation in §1.1 and `README.md`, next to the orphan-file limitation.
3. **A second `uv run printlog`, or `PORT` already in use** (repeat, r3/r4 #3). uvicorn prints a multi-line traceback after migrations and a possible `.env` append, against the one-line error style. Default: catch the bind error, print one line naming `HOST:PORT`, exit `1`.
4. **A DST gap or overlap in a configurable `TIMEZONE`** (repeat, r3/r4 #4). A `printed_at` typed into a spring-forward gap or an autumn overlap has no defined behavior. Default: reject a gap with *"Ingresá una hora válida (HH:mm)."*, resolve an overlap with `fold=0`, and test both with `Europe/Madrid`.
5. **`PRINTLOG_HOME` is relative, missing, or not writable** (repeat, r4 #5). A relative value resolved against the working directory breaks "works from any working directory"; a missing one is neither created nor rejected. Default: `run()` and the CLI resolve it to an absolute path, exit `1` with one line naming `PRINTLOG_HOME` if it does not exist, and log the resolved path at startup.

---

Round: 5
High: 1 (fixable 1, owner 0)
Medium: 3
Same as last round: no
File: _docs/spec-review/round-5/spec.md
