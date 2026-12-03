# Spec Review — Round 3

**Reviewed:** `spec-v1.8.md` (repo root, 1027 lines, with the round-2 fixes and D8 applied), plus `_docs/spec/acceptance-cases.md` where it restates spec rules
**Owner decisions consulted:** `_docs/spec-review/decisions.md` (D1–D8)
**External criteria:** `_docs/scorecard.md`. The MVP is scored on criteria 1–6 only, with a target of 12/12 (D1). Criteria 7–12, hosting, the telemetry stack, the on-call trigger, Docker/PostgreSQL and `psycopg` are out of scope (D1, D2) and are not findings.
**Not raised:** the `_docs/spec/` split (planned for M0.1, D5); the budget (D8); anything else D1–D8 already answers.
**Previous rounds:** `round-1/spec.md` (5 high, 15 medium), `round-2/spec.md` (3 high, 7 medium)

---

## 0. Round-2 status and scorecard reachability

### Round-2 findings

| Finding | Status | Evidence |
|---|---|---|
| F-H1 missing secret exits vs. D6 | **Fixed** | l.18, l.578, M1.1c tests (31-char secret), DoD bullet 1 all say "set but short exits; missing is generated". The D6 secrets part moved into M1.1c (l.756). *Residue:* the acceptance cases still assign it to M1.2a (F-M4 below). |
| F-H2 `User` fixture vs. module-level app | **Mostly fixed** | Middleware on NiceGUI's app, idempotent `register_pages()`, extended smoke check, defined fallback (`tests.run_all`). *Residue:* the smoke check runs only **one** `User` test, so a per-test reset that drops the middleware would not show up (F-H1 below). |
| F-H3 UI tests listed as cut | **Fixed** | l.25, l.634, l.681 (struck through, "restored by D3"); single-list rule for `scope.md` added. |
| F-M1 README quick start | **Fixed** | M0.1 README (l.710), update in M1.2a (l.769). |
| F-M2 AC sync rule | **Fixed** | M0.1 *Public tracker* (l.720). |
| F-M3 first-run details | **Fixed** | All six points are in §1.1 l.16, §1.2 l.116 and §7 l.568. |
| F-M4 UI test (3) owner | **Fixed** | M3.4 *Tests* (l.870). *Note:* the test is vacuous at M3.4 (L8). |
| F-M5 log test owners | **Fixed** | M1.2b, M3.3a, M4.1 each own one case. |
| F-M6 fpdf2 glyph warning leak | **Partly fixed** | The `fpdf` logger is silenced, but the spec does not say how the glyph count is obtained, or where the silencing happens in tests (F-M1 below). |
| F-M7 budget | **Closed by D8** | §10 l.679, l.696. |
| L1 spike wording, L2 `Percent`, L3 kWh cost, L6 UI test user | Fixed (L6 only partly, see L4) | |
| L4 "sixth QA pass" label, L5 `scope.md` vs D5, L7 `/login` prefix | **Repeat** (low) | See L1–L3 below. |

Round-2 edge cases 1 (id reuse), 3 (stale quote modal) and 4 (copied `.env.example`, read-only home) are now covered. Edge cases 2 (concurrent edits) and 5 (DST) are still open and are listed again in §4.

### Scorecard (criteria 1–6, spec as written)

| # | Criterion (max) | Reachable | Why |
|---|---|---|---|
| 1 | Problem description (2) | 2 | M0.1 defines the README content, including the problem, the features, the official example and a quick start that follows D6. |
| 2 | Spec + public tracker (2) | 2 | D4 is in M0.1, the DoD and M4.2. One issue-closing rule contradicts the "PR closes the issue" rule (F-M3). |
| 3 | Agent team (2) | 2 | `_docs/agents.md` defines the roles, inputs, outputs, tools and hand-offs, and §2 lists the agent files. |
| 4 | Context management (2) | 2 | `AGENTS.md` points to `_docs/spec/index.md` and the other modular docs. |
| 5 | Application (2) | 2 | One command (`uv run printlog`) with the D6 first run, fully specified. |
| 6 | Testing (2) | 2 (at risk) | Unit, integration and UI suites run with one command. Two risks: the `User`-fixture reset (F-H1), and a middleware test the `TestClient` cannot set up (F-M2). |
| | **Total** | **12/12 reachable** | The one high finding is fixable. |

---

## 1. High-impact findings

### F-H1 — The smoke check cannot detect a per-test reset that drops the auth middleware, and the re-registration hook is unnamed
- **Type:** technical risk
- **Impact:** high. A failure would surface in M1.2b (UI tests (1) and (2)) or M3.4, after the app lifecycle is built, and the defined fallback (a second pytest process) does not fix it. **Fixable** (a technical choice, not a product rule).
- **Where:**
  - §1.1 *App lifecycle* (l.18): the auth middleware is registered once, at module import, on NiceGUI's app. "Page functions are registered by an idempotent `ui.pages.register_pages()`, so a per-test reset by the `User` plugin can re-register them."
  - M1.1c smoke check (l.753): "**a** `User`-fixture test … a stub middleware registered on NiceGUI's app runs for it".
  - §2 repository tree: there is no `ui/pages.py`.
- **Problem:**
  1. **The reset can clear the middleware.** The spec itself says the `User` plugin resets NiceGUI globals between tests. Depending on the installed version, that reset can clear NiceGUI's app state, including `user_middleware` and `middleware_stack`. If it does, the middleware registered at import exists only for the **first** `User` test.
     - The smoke check has a single `User` test, so it passes in both file orders.
     - The problem then appears in M1.2b, the first task with two `User` tests: test (2) passes, and test (1) fails or passes for the wrong reason, depending on order.
     - The fallback (running `tests/ui/` in a separate process) does not help, because the reset happens inside that process too.
  2. **No caller for `register_pages()`.** The spec says a reset "can re-register" the pages, but names neither who calls `register_pages()` after a reset (an autouse fixture in `tests/ui/conftest.py`? the plugin's `main_file`?) nor the module it lives in. `ui.pages` is not in §2, and the name reads like NiceGUI's own `ui` namespace.
- **Fix:**
  - Rename the function to `printlog.ui.pages.register_ui()` (add `ui/pages.py` to §2). Make it idempotent for **both** the page functions and the auth middleware: add the middleware only if it is not already in `nicegui_app.user_middleware`.
  - `printlog.main` calls it once. An autouse fixture in `tests/ui/conftest.py` calls it after the plugin's reset and before each test.
  - Extend the M1.1c smoke-check AC to **two** `User` tests. Each asserts that the stub middleware ran, and the pair passes in both orders next to a `client` test.
  - If the installed version cannot keep a middleware across resets, record it in `_docs/lessons.md` and move the session check into a page decorator for the `User` tests only. That is the owner-stop condition, now detected in M1.1c instead of M1.2b.

---

## 2. Medium-impact findings

### F-M1 — How the missing-glyph count is obtained, and where the `fpdf` logger is silenced in tests
- **Type:** gap / technical risk. **Fixable.**
- **Where:** §1.1 *Missing glyphs* (l.73); §1.1 *No customer data in logs* (l.22); M4.1 *Tests* (emoji-only marker).
- **Problem:**
  - `pdf_generator.py` must log "the **count** of missing glyphs". The only source of that information is fpdf2's own warning, and `configure_logging()` raises the `fpdf` logger to `ERROR`, so that warning never reaches a handler. Counting missing characters needs the font's cmap. The `fontTools` filter is cut (§8), so an agent must guess between an fpdf2 internal attribute, a direct `fontTools` import (a transitive dependency, which the closed-list rule does not address), and a logging filter.
  - The tests never call `run()`, so `configure_logging()` does not run in the suite. The emoji-marker case (M4.1) then sees fpdf2's warning, which contains the emoji, and fails. If someone "fixes" it inside the test, production is not covered.
- **Fix:**
  - Silence the warning in `pdf_generator.py` itself, not only in `configure_logging()`. Wrap generation in a filter on the `fpdf` logger that **drops** the glyph-warning records and **counts** them (one record per font = the count of fonts with gaps), or compute the count from the loaded font's cmap through the installed fpdf2's font object. Pick one in M4.1 and record it in `_docs/lessons.md`.
  - State that a direct `fontTools` import is not allowed (or is allowed as fpdf2's own dependency); either answer follows the closed-list rule once it is written down.
  - The PDF case of the marker test runs without `configure_logging()`, which proves the production path.

### F-M2 — The `token_version` mismatch middleware test cannot be set up through `TestClient`
- **Type:** not verifiable. **Fixable.**
- **Where:** §7 *Middleware* (l.566): "a session whose `token_version` no longer matches → redirect to `/login`" through the `client` fixture.
- **Problem:** a NiceGUI session is created by the login page over the websocket, which `TestClient` cannot drive. To build a session with a stale `token_version`, the test would have to forge a Starlette `SessionMiddleware` cookie signed with `STORAGE_SECRET` and write NiceGUI's per-user storage file. The spec does not mention this, and the format depends on the NiceGUI version. An agent would guess or skip the case.
- **Fix:** move this case to the `User`-fixture suite as UI test (2b): log in, run `set_password` through the service, open `/`, and end on `/login`. It reuses test (2)'s setup at almost no cost. The `TestClient` middleware tests keep the three cases that need no session. Also add an expired-session case to the same `User` test, with `clock.now()` patched past `login_at + SESSION_EXPIRE_MINUTES`.

### F-M3 — M1.1c's issue "closes when the Windows row exists", but PRs close issues with `Closes #n`
- **Type:** contradiction. **Fixable.**
- **Where:** M1.1c AC (l.755); M0.1 *Public tracker* (l.720: "the PR closes it"); `.github/pull_request_template.md` (`Closes #n`); M4.2 tracker evidence ("every §10 issue is closed by a merged PR that references it").
- **Problem:**
  - Merging the M1.1c PR auto-closes the issue before the Windows run exists.
  - If the PR uses `Refs #n` instead, the M4.2 evidence rule "closed by a merged PR" fails for M1.1c.
- **Fix:** run the Windows `uv run pytest` on the M1.1c **PR branch** before merging, and add its run-log row in that same PR. The PR then closes the issue normally, and "M1.2a does not start before it" holds automatically. Change l.755 and §7 *CI* ("at the end of M1.1" → "on the M1.1c PR branch, before merge").

### F-M4 — The acceptance cases still assign D6 secret generation to M1.2a
- **Type:** contradiction (`acceptance-cases.md` vs. §10). **Fixable.**
- **Where:**
  - `acceptance-cases.md` AC-CFG-03 and AC-RUN-03 (task `M1.2a`, secrets only);
  - M1.1c AC l.756 and *Tests* l.757 (the secrets part is in M1.1c).
- **Problem:** the M0.1 issue script links each task's cases from `acceptance-cases.md`. M1.1c's issue would then lack the cases it must pass, and M1.2a's issue would list cases already done.
- **Fix:** re-tag AC-CFG-03 and AC-RUN-03 to `M1.1c`. AC-RUN-01, which mixes secrets with the `create-admin` hint, stays in `M1.2a`. This is for the acceptance reviewer.

### F-M5 — Test support files and the fallback runner are outside the repository tree, and their import mechanism is unspecified
- **Type:** gap. **Fixable.**
- **Where:** §1.1 l.22 (`tests/helpers.py`, imported by tests); §7 *UI tests* fallback (`uv run python -m tests.run_all`); M0.1 (`scripts/` for the issue script); §2 tree (none of them listed).
- **Problem:**
  - `from tests.helpers import …` and `python -m tests.run_all` only work if `tests` is importable: a `tests/__init__.py` (which changes pytest's rootdir-based module names) or `pythonpath = ["."]` in `[tool.pytest.ini_options]`.
  - `python -m tests.run_all` also only works from the repository root.
  - Agents will each pick a different approach.
- **Fix:**
  - Add `tests/helpers.py`, `tests/run_all.py` (only if the fallback is applied) and `scripts/create_issues.*` to §2.
  - State `pythonpath = ["."]` in `pyproject.toml` (no `tests/__init__.py`).
  - If the fallback is applied, make it a `[project.scripts]` entry (`uv run printlog-test`), so it works from any directory, like `uv run printlog`.

---

## 3. Low-impact findings

- **L1** (repeat of r2 L4, r1 L2): the header (l.3) and the changelog both call v1.7 and v1.8 the "sixth QA pass". Rename v1.8 "sixth QA pass fixes + spec-review rounds 1–3".
- **L2** (repeat of r2 L5): the header's split list adds `scope.md` (§8), which D5 does not list. `decisions.md` is owner-only, so add a note in the header: "`scope.md` added to the D5 list in round 2".
- **L3** (repeat of r2 L7): `PUBLIC_PREFIXES` uses `startswith("/login")`, which also exempts any future `/login…` path. Match `"/login"` exactly, or note that this is accepted.
- **L4** (partial repeat of r2 L6): §7 UI test (2) still says "a CLI-created user", while the next sentence says users are created through `services/user.py`. Write "a user created through `services/user.py`".
- **L5**: §1.1 l.39 writes `DomainError("failure_reason_required", "failure_reason")` with a plain string, while l.41 says `DomainError` "only accepts `ErrorCode` members". Write `DomainError(ErrorCode.FAILURE_REASON_REQUIRED, "failure_reason")`.
- **L6**: §7 lists the *Middleware* and *First run* tests under the *Unit Tests (`tests/unit/`)* heading while saying they live in `tests/integration/`. Move both bullets under *Service Integration Tests*.
- **L7**: checklist item 2 says "while the dashboard is open", but M2.2 (`/catalogs`, the first mutating handler) owns it. Write "while a page with a mutating action is open".
- **L8**: UI test (3) is vacuous in M3.4, because M3.4 renders **Nueva impresión** disabled "until wired" in all cases. In M3.4 the test should assert the message and **Ir a Catálogos**. M3.5a should extend test (3), or test (4), to assert that the button is enabled once both catalogs are active.
- **L9**: first-run admin seeding does not say what it logs on success. The general rule forbids usernames, so state "one `INFO` with `user_id`".
- **L10**: M0.1's PR must reference its own issue, but the issue script is committed in that same PR. State that the script is run from the M0.1 branch before the PR is opened.

---

## 4. Five most likely uncovered edge cases

1. **The catalog changes while the job modal is open.** The live preview computes costs from the catalog values loaded when the modal opened. If another tab edits that filament's price (or deactivates it) before **Guardar**, the save recaptures the **current** values (or raises `inactive_filament`). The saved `production_cost` then differs from the preview, with no message, which breaks the "preview = saved" promise for the user. Default: on save, compare the snapshot inputs used by the preview with the ones captured. If they differ, keep the modal open, refresh the preview and notify "Los precios del catálogo cambiaron; revisá el costo y guardá de nuevo."
2. **Two tabs edit the same job** (carried over from r2). The last write wins field by field with no warning, and if both replace the image, one new file becomes an orphan. Default: accept it as an MVP limitation in §1.1 and `README.md`, or add an `updated_at` precondition on edit that raises `not_found`-style "changed elsewhere".
3. **Appending to an existing `.env` that has no trailing newline, CRLF line endings, or a UTF-8 BOM.** `SECRET_KEY=…` gets glued to the last line (e.g., `TIMEZONE=America/Argentina/MendozaSECRET_KEY=…`). That corrupts both variables, and the next run fails with a confusing `TIMEZONE` error. Default: add a newline first if the file does not end with one, and write with `newline=""` while keeping the file's existing line ending.
4. **A second `uv run printlog` while one is running, or `PORT` already in use.** uvicorn fails with a multi-line traceback, against the "one line naming the problem" style. Migrations run again against a database that is in use, and a first-run `.env` append can race. Default: catch the bind error and print one line naming `HOST`:`PORT`, then exit `1`.
5. **Non-existent or ambiguous local times** (carried over from r2). `TIMEZONE` is configurable. A `printed_at` typed in a DST spring-forward gap or an autumn overlap has no defined behavior (`fold`, or rejection), and neither does the future-date check near the overlap. Default: reject a gap time with *"Ingresá una hora válida (HH:mm)."* and resolve an overlap with `fold=0`, both tested with a DST zone.

---

Round: 3
High: 1 (fixable 1, owner 0)
Medium: 5
Same as last round: no
File: _docs/spec-review/round-3/spec.md
