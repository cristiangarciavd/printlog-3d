# Spec Review — Round 6

**Reviewed:** `spec-v1.8.md` (repo root, 1047 lines, with the round-5 fixes in the §11 `r5` changelog lines), plus `_docs/spec/acceptance-cases.md` where it restates spec rules
**Owner decisions consulted:** `_docs/spec-review/decisions.md` (D1–D9)
**External criteria:** `_docs/scorecard.md`. The MVP is scored on criteria 1–6 only, target 12/12 (D1). Criteria 7–12, hosting, the telemetry stack, the on-call trigger, Docker/PostgreSQL and `psycopg` are out of scope (D1, D2) and are not findings. `pytest-asyncio` as a test-only dependency (D9) and the ~50 h budget (D8) are not questioned.
**Not raised:** the `_docs/spec/` split (planned for M0.1, D5); anything else D1–D9 already answers.
**Previous rounds:** `round-1` (5 high, 15 medium), `round-2` (3 high, 7 medium), `round-3` (1 high, 5 medium), `round-4` (2 high, 4 medium), `round-5` (1 high, 3 medium)

---

## 0. Round-5 status and scorecard reachability

### Round-5 findings

| Finding | Status | Evidence |
|---|---|---|
| F-H1 D9 applied only in §7 *Test Database* | **Fixed** | Header l.5 lists `pytest-asyncio` (test-only, D9); §7 l.542 sets `asyncio_mode = "strict"`, `asyncio_default_fixture_loop_scope = "function"` and `pytestmark = pytest.mark.asyncio` for `tests/ui/`, `anyio` for every other async test; §7 l.609 says the only added dependency is `pytest-asyncio`; M0.1 l.714 puts both ini options in `pyproject.toml`. |
| F-M1 trap `.env` written into the real repository root | **Fixed in the spec body; not in the acceptance cases** | l.20: the default-home function is patched to a `tmp_path` fake root; tests never write to the real root. AC-CFG-09 (`acceptance-cases.md` l.36) still says "A 'trap' `<repo>/.env`". See F-M2. |
| F-M2 `run()` has no testable shape | **Mostly fixed** | l.18: `run()` = `bootstrap()` + import `printlog.main` + `uvicorn.run`; first-run tests call `bootstrap()`; one `run()` test patches `uvicorn.run`; `configure_logging()` keeps `propagate` and adds its handler once. Open: the step order inside `bootstrap()` (F-M1), the engine reset (F-M3), and AC-RUN-02 still requires a live session and signed URL (F-M2). |
| F-M3 BOM rule only in `run()`, not in the settings loader | **Fixed** | l.105: `env_file_encoding="utf-8-sig"`; `run()` decides "missing" through the settings object. §7 l.574 lists the BOM case. |
| L1 header version line | **Fixed** | l.3 now says "spec-review rounds 1–5". |
| L2 `scope.md` not in D5 | **Fixed** | l.4 "(added in spec-review round 2)". |
| L3 `/login` prefix | **Fixed** (accepted) | l.68 states it is accepted. |
| L4 "CLI-created user" | **Fixed** | l.609 "a user created through `services/user.py`". |
| L5 string error code | **Fixed** | l.39 uses `ErrorCode.FAILURE_REASON_REQUIRED`. |
| L6 integration bullets under *Unit Tests* | **Repeat** | l.572, l.574 still sit under *Unit Tests (`tests/unit/`)*. |
| L7 checklist item 2 wording | **Fixed** | l.615. |
| L8 UI test (3) vacuous in M3.4 | **Fixed** | M3.5a *Tests* l.895 extends it. |
| L9 admin-seeding success log | **Repeat** | l.16 still defines no success record. |
| L10 M0.1 issue chicken-and-egg | **Fixed** | l.729. |
| L11 M3.5c test owner | **Fixed** | l.911. |
| L12 AC-CFG-03 "see F13" | **Repeat** | `acceptance-cases.md` l.30 (folded into F-M2 below). |
| L13 first-run cases missing from §7 | **Fixed** | l.574 lists no trailing newline, CRLF and BOM. |
| L14 `tests.run_all` mentioned before it is defined | **Repeat** | l.609. |

Round-5 edge cases: none of the five is covered; they are listed again in §4 (four of them for the fourth time).

### Scorecard (criteria 1–6, spec as written)

| # | Criterion (max) | Reachable | Why |
|---|---|---|---|
| 1 | Problem description (2) | 2 | M0.1 README minimum content (problem, features, official example, D6 quick start); screenshots in M4.2. |
| 2 | Spec + public tracker (2) | 2 | D4 covered in M0.1 (issues, board, templates, script), DoD, M4.2 tracker evidence. |
| 3 | Agent team (2) | 2 | `_docs/agents.md` roles and hand-offs; agent files in §2. |
| 4 | Context management (2) | 2 | `AGENTS.md` links `_docs/spec/index.md` and the modular docs. |
| 5 | Application (2) | 2 | One command (`uv run printlog`) with the D6 first run; UI → services → SQLite. |
| 6 | Testing (2) | 2 | Unit, integration and `User` UI suites under one command; D9 now consistent. Remaining risks are test mechanics only (F-M3). |
| | **Total** | **12/12 reachable** | No high finding. |

---

## 1. High-impact findings

None.

---

## 2. Medium-impact findings

### F-M1 — The step order inside `bootstrap()` is stated two different ways, and the literal order loses the startup `INFO` logs and can modify `.env` before a short-secret exit
- **Type:** ambiguous / contradiction (within §1.1). **Fixable.**
- **Where:**
  - l.16: generate missing secrets, append to `.env`, then "`get_settings.cache_clear()` before validating and importing `printlog.main`"; "At startup it logs the effective absolute paths…".
  - l.18: "`run()` is `bootstrap()` (validate settings, generate missing secrets, migrate, seed the admin, configure logging)". Here validation comes **before** generation and `configure_logging()` comes **last**.
  - AC-RUN-05: a 20-char `SECRET_KEY` → exit `1`, "`.env` not modified".
- **Problem:**
  1. If `require_web_secrets()` runs before generation (l.18 order), a fresh home fails with "missing `SECRET_KEY`", which D6 says cannot happen. If it runs only after generation (l.16 order), a set-but-short `SECRET_KEY` together with a missing `STORAGE_SECRET` appends `STORAGE_SECRET` to `.env` and then exits, which breaks AC-RUN-05 (".env not modified").
  2. If `configure_logging()` runs last, every record emitted earlier at `INFO` (the effective paths, NiceGUI storage path, migrations, admin created) is dropped in production: the `printlog` logger has no handler yet and Python's last-resort handler prints `WARNING`+ only, without the configured format. Tests do not notice, because `caplog` captures at the root.
- **Fix:** state the order once, in l.18: (1) `configure_logging()`; (2) load settings (`TIMEZONE`, `PORT`, bounds; exit `1` naming the variable); (3) a secret that is **set but shorter than 32** exits `1` before anything is written; (4) generate the missing secrets into `.env`, `get_settings.cache_clear()`; (5) `require_web_secrets()` (now only a safety net); (6) create directories and log the effective paths; (7) migrate; (8) seed the admin. Update l.16 to refer to this list instead of restating it, and fix l.73 ("tests, which never call `configure_logging()`"), which is no longer true because first-run tests call `bootstrap()`.

### F-M2 — The round-5 fixes were not carried into `acceptance-cases.md`, which the issue script copies into the tracker
- **Type:** contradiction (spec body vs acceptance cases) / not verifiable. **Fixable.**
- **Where:**
  - AC-CFG-09 (`acceptance-cases.md` l.36): "A 'trap' `<repo>/.env` with `DEFAULT_KWH_COST=999`". Body l.20: the trap lives in a patched `tmp_path` fake root; "tests never write to the real repository root".
  - AC-RUN-02 (l.288): "a session from the first run is still valid; a signed URL rendered in the first run still works". Body l.18: first-run tests call `bootstrap()`, with no server; neither condition can be checked that way.
  - AC-CFG-03 (l.30): "see F13" (r5 L12, repeated).
- **Problem:** M0.1's script puts these cases into the GitHub issues of M1.1a and M1.1c. An implementer who follows AC-CFG-09 literally writes into the real root, which holds the developer's generated secrets (the risk r5 F-M1 removed). AC-RUN-02 cannot be closed by any test the spec defines, so the issue's acceptance criteria are not verifiable.
- **Fix:**
  - AC-CFG-09: "A trap `.env` with `DEFAULT_KWH_COST=999` in a `tmp_path` fake root returned by the patched default-home function | settings are read through the `settings` fixture | `150`; without the fixture's `PRINTLOG_HOME`, the trap value `999` is read (the trap is effective); the real repository root is never written."
  - AC-RUN-02: "Then: the second `bootstrap()` logs no generation `WARNING`, leaves `.env` byte-identical, and `get_settings()` returns the same `secret_key` and `storage_secret` as the first run (so existing sessions and signed URLs stay valid)."
  - AC-CFG-03: "see AC-RUN-01–05".

### F-M3 — "First-run tests call `bootstrap()` with the lazy engine reset" names no reset mechanism, so a file-backed engine stays cached across tests
- **Type:** gap / technical risk (test isolation). **Fixable.**
- **Where:** l.18 ("with the lazy engine reset (so seeding writes to the migrated database)"); l.47 (`get_engine()` creates the engine lazily and caches it); §7 l.541 (the `engine` fixture monkeypatches the cached engine); §7 l.544 (the autouse `settings` fixture clears only `get_settings`).
- **Problem:** `bootstrap()` seeds the admin through `get_engine()`, which caches an engine bound to `<tmp_path>/data/printlog.db`. Nothing clears it after the test. A later test that uses `db_session()` without the `engine` fixture (e.g., a CLI test, which also migrates and reads through `get_engine()`) gets that stale engine pointing to a deleted directory, or to a file another test created; on Windows the open SQLite connection also keeps the file locked in the `tmp_path` that pytest tries to clean. The result depends on test order, and the Windows manual run (M1.1c) is where it would show.
- **Fix:** `database.reset_engine()` (dispose the cached engine, then clear the cache) is the single reset function. The autouse `settings` fixture calls it before and after each test, next to `get_settings.cache_clear()`; the `engine` fixture keeps replacing the cache for service tests. State it in l.18, §7 l.544 and the M1.1a acceptance criteria (`database.py`).

---

## 3. Low-impact findings

- **L1** (repeat; r5 L6, r4 L6, r3 L6): the *Middleware* (l.572) and *First run* (l.574) bullets sit under *Unit Tests (`tests/unit/`)* while saying they live in `tests/integration/`. Move them to *Service Integration Tests*.
- **L2** (repeat; r5 L9, r4 L9, r3 L9): first-run admin seeding defines no success record. State "one `INFO` with `user_id`" (AC-RUN-06 forbids the username).
- **L3** (repeat; r5 L14): l.609 says `uv run python -m tests.run_all` is run from the repository root before the sentence that defines `tests.run_all` as the fallback. Move the note after the fallback definition.
- **L4** (new): M1.1c's acceptance criteria (l.759) still describe `run()` as "validate, migrate, import `main`, start `uvicorn`" without `bootstrap()`, and neither M1.1c *Tests* (l.766) nor §7 lists the single `run()` test with `uvicorn.run` patched (asserting it received `printlog.main.app`, `HOST`, `PORT`). Add both.
- **L5** (new): l.73 says the `fpdf` logger level "holds in tests, which never call `configure_logging()`"; first-run tests now call it through `bootstrap()`. Reword as "holds whether or not `configure_logging()` ran" (also part of the F-M1 fix).

---

## 4. Five most likely uncovered edge cases

1. **The catalog changes while the job modal is open** (repeat, r3–r5 #1). The preview uses the values loaded at open; the save recaptures current values (or raises `inactive_*`), so the saved `production_cost` can silently differ from the preview. Default: compare the preview's snapshot inputs with the captured ones on save; if they differ, keep the modal open, refresh the preview and notify *"Los precios del catálogo cambiaron; revisá el costo y guardá de nuevo."*
2. **Two tabs edit the same job** (repeat, r3–r5 #2). Last write wins per field; if both replace the image, one new file becomes an orphan. Default: list it as an accepted MVP limitation in §1.1 and `README.md`, next to the orphan-file limitation.
3. **A second `uv run printlog`, or `PORT` already in use** (repeat, r3–r5 #3). uvicorn prints a multi-line traceback after migrations and a possible `.env` append, against the one-line error style. Default: catch the bind error, print one line naming `HOST:PORT`, exit `1`.
4. **A DST gap or overlap in a configurable `TIMEZONE`** (repeat, r3–r5 #4). A `printed_at` typed into a spring-forward gap or an autumn overlap has no defined behavior. Default: reject a gap with *"Ingresá una hora válida (HH:mm)."*, resolve an overlap with `fold=0`, and test both with `Europe/Madrid`.
5. **`PRINTLOG_HOME` is relative, missing, or not writable** (repeat, r4–r5 #5). A relative value resolved against the working directory breaks "works from any working directory"; a missing one is neither created nor rejected. Default: `run()` and the CLI resolve it to an absolute path, exit `1` with one line naming `PRINTLOG_HOME` if it does not exist, and log the resolved path at startup.

These five have now been repeated for several rounds without a decision. If the owner wants none of them in the MVP, one line in §8 per item (or a single "accepted edge cases" list) would close them.

---

Round: 6
High: 0 (fixable 0, owner 0)
Medium: 3
Same as last round: no
File: _docs/spec-review/round-6/spec.md
