# Spec Review — Round 4

**Reviewed:** `spec-v1.8.md` (repo root, 1038 lines, with the round-3 fixes in the §11 `r3` changelog lines), plus `_docs/spec/acceptance-cases.md` where it restates or extends spec rules
**Owner decisions consulted:** `_docs/spec-review/decisions.md` (D1–D8)
**External criteria:** `_docs/scorecard.md`. The MVP is scored on criteria 1–6 only, with a target of 12/12 (D1). Criteria 7–12, hosting, the telemetry stack, the on-call trigger, Docker/PostgreSQL and `psycopg` are out of scope (D1, D2) and are not findings.
**Not raised:** the `_docs/spec/` split (planned for M0.1, D5); the budget (D8); anything else D1–D8 already answers.
**Previous rounds:** `round-1/spec.md` (5 high, 15 medium), `round-2/spec.md` (3 high, 7 medium), `round-3/spec.md` (1 high, 5 medium)

---

## 0. Round-3 status and scorecard reachability

### Round-3 findings

| Finding | Status | Evidence |
|---|---|---|
| F-H1 smoke check vs. per-test reset; unnamed re-registration hook | **Mostly fixed** | `register_ui()` in `ui/pages.py` (l.18, §2 l.215), idempotent for pages and middleware, called by `main.py` and an autouse fixture in `tests/ui/conftest.py` (§2 l.229); the smoke check runs **two** `User` tests (l.761). *Residue:* the r3 fix's last point (what to do if the installed version cannot keep a middleware across resets) was not added. The only defined fallback is still the second pytest process, which does not help with this (F-M4). The stub no longer proves that `app.storage.user` can be read from the re-registered middleware, and the fixture order is not defined (F-H1). |
| F-M1 glyph count / `fpdf` logger in tests | **Fixed** | l.73: the count of distinct code points comes from the loaded font's cmap through fpdf2's font object, with no direct `fontTools` import. The `fpdf` logger is set to `ERROR` in `pdf_generator.py` at import. A `WARNING` is logged only when the count is `> 0`. |
| F-M2 `token_version` middleware case not buildable | **Fixed** | §7 l.572 (note) and UI test (2b) l.609; M1.2b *Tests* l.789. |
| F-M3 M1.1c issue closing | **Fixed** | §7 *CI* l.538; M1.1c AC l.763. |
| F-M4 AC-CFG-03 / AC-RUN-03 owner | **Fixed** | `acceptance-cases.md` l.27, l.281 now tag `M1.1c`. |
| F-M5 test support files / import mechanism | **Fixed, with a new risk** | §2 l.224–231; `pythonpath = ["."]` and no `tests/__init__.py` (l.609). This creates a duplicate-basename risk (F-M3). |
| L1–L10 | **All repeat** (low) | None of the ten low items was changed (see §3). L1–L3 are now repeated for the third or fourth time. |

Round-3 edge cases. Case 3 (appending to a `.env` with no trailing newline) is now covered by AC-RUN-04, but only in `acceptance-cases.md`, not in the spec body (F-M2). Cases 1 (catalog changes while the modal is open), 2 (two tabs edit the same job), 4 (second instance or port in use) and 5 (DST gap or overlap) are still open and are listed again in §4.

### Scorecard (criteria 1–6, spec as written)

| # | Criterion (max) | Reachable | Why |
|---|---|---|---|
| 1 | Problem description (2) | 2 | M0.1 defines the README content (problem, features, official example, D6 quick start). |
| 2 | Spec + public tracker (2) | 2 | D4 is covered in M0.1, the DoD and M4.2. Issue closing is now consistent (`Closes #n`). |
| 3 | Agent team (2) | 2 | `_docs/agents.md` defines roles and hand-offs, and §2 lists the agent files. |
| 4 | Context management (2) | 2 | `AGENTS.md` points to `_docs/spec/index.md` and the other modular docs. |
| 5 | Application (2) | 2 | One command (`uv run printlog`) with the D6 first run. |
| 6 | Testing (2) | 2 (at risk) | Unit, integration and UI suites run with one command. Risks: the NiceGUI `User` plugin may need `pytest-asyncio`, which §7 excludes (F-H2, owner). Middleware re-registration may break `app.storage.user` access in the tests (F-H1). The developer's `.env` can leak into tests (F-M1). |
| | **Total** | **12/12 reachable** | One high is fixable and one high needs an owner answer (a dev dependency). |

---

## 1. High-impact findings

### F-H1 — The re-registered auth middleware may sit outside NiceGUI's session middleware, and the smoke-check stub no longer tests storage access
- **Type:** technical risk
- **Impact:** high. A failure would surface in M1.2b (UI tests (1), (2), (2b)), after the lifecycle is built. This is the same class of late failure that r3 F-H1 was meant to catch in M1.1c. **Fixable** (a technical choice).
- **Where:**
  - §1.1 *App lifecycle* (l.18): `register_ui()` "adds the middleware only if it is not already in `nicegui_app.user_middleware`", and the autouse fixture "calls it before every `User` test".
  - M1.1c smoke check (l.761): the stub "runs for **both** (each test asserts a counter it increments)".
  - M1.2b AC (l.785): "the smoke check's 'read `app.storage.user` from the middleware' is verified here". The current smoke-check AC no longer contains that item.
- **Problem:**
  1. **Position.** Starlette's `add_middleware` inserts at index 0, which makes the new middleware the **outermost** one. In `main.py`, `register_ui()` runs before `ui.run_with`, so the middleware NiceGUI adds afterwards (session, request tracking) wraps the auth middleware, and `app.storage.user` works inside it. After a per-test reset, the autouse fixture adds the auth middleware again, now **outside** NiceGUI's session middleware. Reading `app.storage.user` there raises, or finds no session. The counter stub never touches storage, so the smoke check passes either way.
  2. **Fixture order.** Autouse fixtures are set up before the fixtures a test requests explicitly. If the plugin resets inside its `user` fixture setup, the autouse `register_ui()` call runs **before** the reset and is undone by it.
  3. **Adding after start.** Starlette raises `RuntimeError("Cannot add middleware after an application has started")` once `middleware_stack` is built. Suppose a reset clears `user_middleware` but not `middleware_stack`. Then "add only if missing" raises instead of being a no-op.
  4. M1.2b refers to a smoke-check item that no longer exists.
- **Fix:**
  - The M1.1c stub reads `app.storage.user` (for example, it increments a counter stored there, or reads a key the test set). Both `User` tests assert that the read worked.
  - The autouse fixture **requests** the plugin's reset fixture (or `user`), so it runs after the reset. Name the fixture after the M1.1c check and record it in `_docs/lessons.md`.
  - `register_ui()` inserts the auth middleware **inside** NiceGUI's session middleware (at the same index it had in `main.py`, recorded in `_docs/lessons.md`). If `middleware_stack` is already built, it resets it to `None` first.
  - Change M1.2b l.785 to "the M1.1c storage-reading stub is replaced by the real check".

### F-H2 — NiceGUI's `User` plugin may require `pytest-asyncio`, which §7 explicitly excludes
- **Type:** technical risk / contradiction with the closed dependency list
- **Impact:** high. The D3 UI suite (scorecard criterion 6, "incl. frontend") depends on the plugin, and an agent that hits this must stop under the closed-list rule (header l.5). **Owner decision** (adding a dev dependency; D3 said "no new dependency").
- **Where:**
  - §7 l.542: "`pytest-asyncio` is not added"; tests use `@pytest.mark.anyio`.
  - D3 and §7 l.609: "`nicegui.testing` … no new dependency".
  - M1.1c smoke check (l.761).
- **Problem:**
  - NiceGUI's `user_plugin` defines its `user` fixture as an async fixture and, in the 2.x/3.x line, imports `pytest_asyncio`. Its documentation asks for `asyncio_mode = "auto"` in the pytest configuration.
  - `pytest-asyncio` is not a runtime dependency of `nicegui`, so it would not be installed.
  - If this holds for the installed 3.x version, the plugin fails to load. The smoke check fails, and the only defined fallback (a second pytest process) does not help.
  - Running `anyio` and `pytest-asyncio` side by side also needs a stated mode (`strict` vs `auto`), or `anyio`-marked tests may run twice or be collected by the wrong plugin.
- **Fix (proposed owner answer):** pre-approve `pytest-asyncio` as a **dev-only** dependency, conditional on the M1.1c smoke check showing that the installed plugin needs it.
  - If it is added: set `asyncio_mode = "strict"` (only explicitly marked tests and fixtures use it), keep `@pytest.mark.anyio` for the project's own async tests, and record the plugin's need in `_docs/lessons.md`.
  - Update §7 l.542 and the header's dev list to "`pytest-asyncio` only if the NiceGUI `User` plugin requires it (M1.1c)".
  - Alternative (no new dependency): drop the `User` suite and rely on integration tests plus the manual checklist. This lowers criterion 6 to the "frontend via manual checklist" level and goes against D3.

---

## 2. Medium-impact findings

### F-M1 — Settings loaded while tests are collected read the developer's `<repo>/.env` and stay cached for tests that do not request `settings`
- **Type:** gap (test isolation). **Fixable.**
- **Where:** §1.1 *Settings access* (l.20); §7 l.544–545; §1.1 *App lifecycle* ("`ui.run_with` reads `get_settings().storage_secret` when `printlog.main` is imported").
- **Problem:**
  - Test modules import `printlog.main` at collection time. That calls `get_settings()` with the **default** `PRINTLOG_HOME` (the repository root), because the `settings` fixture has not run yet.
  - After the first `uv run printlog`, the repository root has a real `.env` (D6 writes the secrets there, and developers add `DEFAULT_KWH_COST`, `TIMEZONE`, …). Those values are cached by `@lru_cache`.
  - The `settings` fixture clears the cache "before and after each test", but only for tests that **request** it; the spec does not make it autouse.
  - A service test that does not request it (for example, the official example through the job service, which reads `default_kwh_cost`) then uses the developer's `.env` value: it passes in CI and fails locally.
  - An invalid value in the developer's `.env` (for example `TIMEZONE=Mars/Base`) breaks collection of the whole suite.
- **Fix:** `tests/conftest.py` also sets `PRINTLOG_HOME` to a `tempfile.mkdtemp()` directory at module top level, next to `NICEGUI_STORAGE_PATH` and the dummy secrets. Make the `settings` fixture `autouse=True`. The trap-`.env` test then also covers a test that does not request the fixture.

### F-M2 — The `.env` append rule (newline handling) exists only in an acceptance case
- **Type:** gap (spec vs. `acceptance-cases.md`). **Fixable.**
- **Where:** §1.1 *Single-Command Startup* (l.16: "appends it to `<PRINTLOG_HOME>/.env`"); AC-RUN-04 (task M1.1c: an existing `.env` without a trailing newline keeps `TIMEZONE=UTC`, and each secret goes on its own line).
- **Problem:** the implementer reads §1.1, not the acceptance file, and a plain `open(..., "a").write("SECRET_KEY=…\n")` fails AC-RUN-04. Two more cases are not stated anywhere:
  - an existing file with CRLF endings;
  - a file that starts with a UTF-8 BOM, which `python-dotenv`/`pydantic-settings` may read into the first key name.
- **Fix:** add to §1.1: "Before appending, `run()` adds a newline if the file does not end with one. Each secret is written as `NAME=value` on its own line, using the file's existing line ending (`\n` for a new file), encoded in UTF-8 without a BOM." Add a CRLF case to the first-run tests of §7.

### F-M3 — `pythonpath = ["."]` without `tests/__init__.py` breaks on duplicate test file names across `unit/`, `integration/` and `ui/`
- **Type:** technical risk. **Fixable.**
- **Where:** §7 l.609; §2 l.222–229 (three test directories, no `__init__.py`).
- **Problem:**
  - pytest's default `prepend` import mode imports each test file by its **basename** when its directory has no `__init__.py`.
  - `tests/unit/test_print_job.py` and `tests/integration/test_print_job.py` (a natural pairing for M3.3a) then fail collection with "import file mismatch".
  - Different agents will hit this in different tasks and fix it in different ways (renaming files, adding `__init__.py`, or changing the import mode).
- **Fix:** add `addopts = "--import-mode=importlib"` to `[tool.pytest.ini_options]`, next to `pythonpath = ["."]`. Shared code stays in `tests/helpers.py` and conftest fixtures, and test modules never import each other. Alternatively, state a naming rule: test file names are unique across `tests/` (for example `test_<area>_<kind>.py`).

### F-M4 — No defined path if the M1.1c smoke check shows that the middleware cannot survive the plugin's reset
- **Type:** gap (r3 F-H1 residue). **Fixable.**
- **Where:** M1.1c l.761 ("… or the §7 *UI tests* fallback is applied"); §7 l.609 (the fallback is a second pytest process).
- **Problem:** the second-process fallback fixes "`User` tests and `client` tests cannot share a process". It does not fix "a middleware cannot be kept or re-added across `User` tests", because the reset happens inside that second process too. If the smoke check shows this, the agent has to invent a design for M1.2b.
- **Fix:** add a second, named fallback.
  - Under the `User` fixture, the session check also runs in a page decorator `@require_session_page`, applied by `register_ui()` to every page except `/login`. It calls the same check function as the middleware.
  - The middleware stays for production and the `client` tests.
  - The choice is recorded in `_docs/lessons.md` in M1.1c.

---

## 3. Low-impact findings

All ten round-3 low items are unchanged.

- **L1** (repeat of r3 L1, r2 L4, r1 L2): the header (l.3) and the changelog (l.1014) still call v1.8 "sixth QA pass fixes", the same label as v1.7. Use "sixth QA pass fixes + spec-review rounds 1–3".
- **L2** (repeat of r3 L2, r2 L5): the header split list includes `scope.md`, which D5 does not list. Add "(`scope.md` added in round 2)".
- **L3** (repeat of r3 L3, r2 L7): `PUBLIC_PREFIXES` matches `"/login"` with `startswith`, which also exempts any future `/login…` path. Match `/login` exactly, or note that this is accepted.
- **L4** (repeat of r3 L4): §7 UI test (2) still says "a CLI-created user" (l.609), while the same paragraph says UI tests create users through `services/user.py`.
- **L5** (repeat of r3 L5): l.39 `DomainError("failure_reason_required", …)` uses a string. Use `ErrorCode.FAILURE_REASON_REQUIRED`.
- **L6** (repeat of r3 L6): the *Middleware* (l.572) and *First run* (l.574) bullets sit under *Unit Tests (`tests/unit/`)* while saying they live in `tests/integration/`.
- **L7** (repeat of r3 L7): checklist item 2 says "while the dashboard is open", but M2.2 owns it, and at that point only `/catalogs` has a mutating action. Write "while a page with a mutating action is open".
- **L8** (repeat of r3 L8): UI test (3) is vacuous in M3.4 (**Nueva impresión** is disabled there in every case). M3.5a should extend it to assert that the button is enabled once both catalogs are active.
- **L9** (repeat of r3 L9): first-run admin seeding defines no success log. State "one `INFO` with `user_id`" (AC-RUN-06 forbids the username in logs).
- **L10** (repeat of r3 L10): the M0.1 PR "references its own issue" (l.729), but the issue script is committed in that PR. State that the script runs from the M0.1 branch before the PR is opened.
- **L11** (new): M3.5c *Tests* says the delete test is "covered by the job-service delete integration test (`M3.3`)", so M3.5c adds no test of its own. Its `not_found` stale-tab path is checked only manually (item 10). This is acceptable, but say so explicitly.
- **L12** (new): AC-CFG-03 says "see F13", a section label of `acceptance-cases.md`, inside a cell that otherwise cites spec sections. Use "see AC-RUN-01–05".

---

## 4. Five most likely uncovered edge cases

1. **The catalog changes while the job modal is open** (repeat of r3 #1). The preview uses the catalog values loaded when the modal opened. The save recaptures the current values, or raises `inactive_*`. The saved `production_cost` can then differ from the preview with no message. Default: on save, compare the preview's snapshot inputs with the captured ones. If they differ, keep the modal open, refresh the preview and notify *"Los precios del catálogo cambiaron; revisá el costo y guardá de nuevo."*
2. **Two tabs edit the same job** (repeat of r3 #2). The last write wins field by field, and if both tabs replace the image, one new file becomes an orphan. Default: list it as an accepted MVP limitation in §1.1 and `README.md` (next to the orphan-file limitation).
3. **A second `uv run printlog` while one is running, or `PORT` already in use** (repeat of r3 #3). uvicorn prints a multi-line traceback, against the one-line error style, after migrations and a possible `.env` append have already run. Default: catch the bind error, print one line naming `HOST:PORT`, and exit `1`.
4. **A DST gap or overlap in a configurable `TIMEZONE`** (repeat of r3 #4). A `printed_at` typed into a spring-forward gap or an autumn overlap has no defined behavior. Default: reject a gap with *"Ingresá una hora válida (HH:mm)."*, resolve an overlap with `fold=0`, and test both with a DST zone (for example `Europe/Madrid`).
5. **`PRINTLOG_HOME` is relative, does not exist, or is not writable** (new). §1.2 resolves every path against it, but does not say whether a relative `PRINTLOG_HOME` is resolved against the working directory (which would break "works from any working directory"), or whether a missing home is created. Default: `run()` and the CLI resolve it to an absolute path, exit `1` with one line naming `PRINTLOG_HOME` if it does not exist, and log the resolved path at startup.

---

Round: 4
High: 2 (fixable 1, owner 1)
Medium: 4
Same as last round: no
File: _docs/spec-review/round-4/spec.md
