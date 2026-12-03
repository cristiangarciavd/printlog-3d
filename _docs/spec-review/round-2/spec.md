# Spec Review — Round 2

**Reviewed:** `spec-v1.8.md` (repo root, single file, 1009 lines, with the round-1 fixes applied) and `_docs/spec/acceptance-cases.md` where it restates spec rules
**Owner decisions consulted:** `_docs/spec-review/decisions.md` (D1–D7)
**External criteria:** `_docs/scorecard.md`. MVP scope is criteria 1–6 only, target 12/12 (D1). Criteria 7–12, hosting, the telemetry stack, the on-call trigger, Docker/PostgreSQL and `psycopg` are out of scope (D1, D2) and are not findings.
**Not raised:** the missing `_docs/spec/` split (planned for M0.1, D5); anything D1–D7 already answers.
**Previous round:** `_docs/spec-review/round-1/spec.md` (5 high, 15 medium)

---

## 0. Scorecard reachability (criteria 1–6, spec as written)

| # | Criterion (max) | Reachable | Why |
|---|---|---|---|
| 1 | Problem description (2) | 2 | M0.1 now defines README content. The quick start still contradicts D6 (F-M1). |
| 2 | Spec + public tracker (2) | 2 | D4 is in M0.1 and the DoD. The issues and the spec duplicate the AC with no sync rule (F-M2). |
| 3 | Agent team (2) | 2 | `_docs/agents.md` defines the roles and hand-offs, and §2 lists the agent files. |
| 4 | Context management (2) | 2 | `AGENTS.md` points to the modular `_docs/spec/` (D5). |
| 5 | Application (2) | 2 (at risk) | D6 first run is specified, but the startup rules contradict each other (F-H1), and some first-run details are open (F-M3). |
| 6 | Testing (2) | 2 (at risk) | Unit, integration and UI suites are defined. The `User` fixture probably bypasses the auth middleware and resets NiceGUI globals (F-H2). |
| | **Total** | **12/12 reachable** | The target is reachable once the 3 high findings (all fixable) are closed |

Round-1 status: F-H1 to F-H3 are closed by D1, D3 and D4. F-H4 and F-H5 are fixed. F-M1, F-M2, F-M4 and F-M8 to F-M15 are fixed. F-M3 is closed by D6, F-M5 and F-M6 are fixed for the MVP part, and F-M7 is closed by D2 and D7. The remaining findings are new or come from the round-1 changes.

---

## 1. High-impact findings

### F-H1 — "Missing secret exits 1" contradicts D6 "missing secret is generated"
- **Type:** contradiction
- **Impact:** high. **Fixable** (D6 already decides it).
- **Where:**
  - §1.1 *Single-Command Startup* (l.16) follows D6: a missing secret is generated, and only a secret that is "**set but** shorter than 32 characters" exits.
  - §1.1 *App lifecycle* (l.18): "A missing or short secret exits `1` with one line naming the variable and no traceback (tested)."
  - §7 *Configuration* (l.577): "`run()` with a missing `STORAGE_SECRET` exits `1` naming it".
  - M1.1c *Tests* (l.752): "`run()` exits `1` naming a missing `STORAGE_SECRET`".
  - §8 DoD bullet 1 (l.651): "missing or too-short `SECRET_KEY`/`STORAGE_SECRET` … produce an error naming the variable".
  - `_docs/spec/acceptance-cases.md` AC-CFG-03: "`STORAGE_SECRET` is missing → exits with an error".
- **Problem:** M1.1c will build and test "missing → exit 1". M1.2a then has to implement D6 generation, which breaks that test and the DoD bullet. Two DoD bullets (1 and 7) cannot both pass. Since M1.1c runs before M1.2a, an agent on M1.1c cannot tell which behavior is final.
- **Fix:**
  - Change l.18, l.577, l.752 and DoD bullet 1 to: "a secret that is **set but shorter than 32 characters** (including an empty value) exits `1`, naming the variable, with no traceback. A missing secret is generated (D6)."
  - Make the M1.1c test "a 31-character `STORAGE_SECRET` exits `1`".
  - Either move D6 generation into M1.1c (it lives in `run()`, which M1.1c builds) or state that M1.1c's `run()` exits on a missing secret only until M1.2a replaces that branch. Moving it is cleaner.
  - Flag AC-CFG-03 for the acceptance reviewer.

### F-H2 — NiceGUI `User` fixture vs. the module-level `run_with` app: middleware bypass and global reset
- **Type:** technical risk
- **Impact:** high (could force a rewrite of the §1.1 app lifecycle late in the plan). **Fixable** (a technical fallback, not a product choice).
- **Where:** §1.1 *App lifecycle* ("`ui.run_with` is never called a second time in a process"; the middleware is added to the parent FastAPI `app`), §7 *UI tests* (tests (1)–(5) in the same `uv run pytest` run as the session-scoped `client` fixture), M1.1c smoke check ("one `User`-fixture test opens the page").
- **Problem:**
  - **Middleware bypass.** `ui.run_with(app)` mounts NiceGUI's own app inside the parent FastAPI `app`. NiceGUI's `User` fixture sends simulated requests to NiceGUI's app, not to the parent. So the auth middleware registered on the parent probably never runs in `tests/ui/`.
    - UI test (1) ("`/` without a session ends on `/login`") would then fail.
    - Worse, it could pass for the wrong reason if a page function redirects on its own. §1.1 says page functions do **not** repeat the check.
  - **Global reset.** The user plugin resets NiceGUI globals between tests and loads the app per test (through a `main_file` or a module under test). The spec forbids calling `run_with` twice and builds `app` once at import.
    - With the session-scoped `client` fixture in the same process, the reset can break the `TestClient` tests, or they can break the `User` tests, depending on test order.
  - **Risk is found late.** The M1.1c smoke check only "opens the page", which proves neither point. The failure would show up at M1.2b (tests (1)–(2)), after the app lifecycle is built. The only fallback named is "stop for an owner decision".
- **Fix:**
  1. Register the auth middleware on NiceGUI's app (`from nicegui import app as nicegui_app; nicegui_app.add_middleware(...)`), so the parent app and the `User` fixture both go through it. Keep the image route on the parent app.
  2. Put page registration in an idempotent `register_pages()` function, so a per-test reset can re-register pages without calling `run_with` again.
  3. Extend the M1.1c smoke-check AC:
     - a `User` test of `/` without a session ends on `/login`, which proves the middleware runs;
     - the `User` tests and the `client` tests pass in one `uv run pytest` run, in both orders (e.g., `-p no:randomly`, then the `tests/ui` files first);
     - `user.download` (or the version's equivalent) captures a download, which UI test (5) needs.
  4. State the fallback now instead of "stop": if (1)–(2) do not work, the UI tests run in a separate pytest invocation, both chained by one command (e.g., a `[tool.pytest]` setting or a `uv run pytest` wrapper script). This still satisfies "one command".

### F-H3 — The backlog still lists automated UI tests as an applied day-0 cut
- **Type:** contradiction
- **Impact:** high (two sections contradict; once split, `backlog.md` and `testing.md` are read separately). **Fixable** (D3).
- **Where:**
  - §10 *Day-0 cuts (applied, not contingent)*, l.680: "v1.6: … and automated `nicegui.testing` UI tests".
  - §1.1 *UI ↔ Backend Boundary*, l.25: "so future UI tests (post-MVP) can patch…".
  - §7 *UI tests* and §8 (struck through, "restored by decision D3").
- **Problem:** After the D5 split, an implementer reading `backlog.md` sees UI tests as cut. One reading `architecture.md` sees them as post-MVP. `testing.md`, the M1.2b, M3.5a and M4.2 *Tests*, and the DoD require them.
- **Fix:** In l.680, strike the item through and add "(restored by D3)". In l.25, write "so UI tests (§7) can patch …". Add a sentence to the D5 split rule: "No file may restate a cut or scope item; `scope.md` (§8) is the only list."

---

## 2. Medium-impact findings

### F-M1 — The README quick start contradicts the D6 one-command first run
- **Type:** contradiction. **Fixable.**
- **Where:** M0.1 README content (l.708: "quick start (install, `.env`, `create-admin`, `uv run printlog`)"); D6; scorecard 5.
- **Fix:**
  - Quick start = `uv sync` (optional), then `uv run printlog`. Secrets are generated on the first run. Create the admin with `PRINTLOG_ADMIN_USER`/`PRINTLOG_PASSWORD` or with the logged `create-admin` command.
  - The README cannot describe D6 before M1.2a ships it, so add a README update to the M1.2a AC.

### F-M2 — The AC exist twice (issues and `backlog.md`) with no sync rule
- **Type:** hidden scope / ambiguous. **Fixable.**
- **Where:** M0.1 *Public tracker* (issue body = the task's Read first, Context, Depends on, AC, Tests); §10 ("this section is the source the issues are created from"); D5 ("each topic exists once").
- **Problem:**
  - Every later spec-review round that edits a task leaves its issue stale. An implementer working from the issue then builds the old AC.
  - Creating about 20 issues by hand is unbudgeted work.
  - The implementer's issue comments need the `gh` CLI and auth, which `_docs/agents.md` must list under tools/permissions.
- **Fix:**
  - `backlog.md` is normative. Each issue body copies the AC and links to the `backlog.md` anchor.
  - Any PR that changes a task's AC also updates its issue, and the qa-engineer checks this.
  - Issues are created by a small script or `gh issue create` loop in M0.1. List `gh` under the implementer's and qa-engineer's tools.

### F-M3 — D6 first-run details an agent must guess
- **Type:** gap. **Fixable.**
- **Where:** §1.1 *Single-Command Startup*; §1.2 (no admin variables listed); M0.1 `.env.example`; §1.1 *CLI* (`PRINTLOG_PASSWORD` is "the environment variable").
- **Open points and proposed defaults:**
  1. **Only one admin variable set** (`PRINTLOG_ADMIN_USER` without `PRINTLOG_PASSWORD`, or the reverse). Default: log the same `create-admin` `WARNING`, plus one `WARNING` naming the missing variable. Never exit.
  2. **Where the admin variables are read from.** If `run()` reads them through `pydantic-settings`, a `PRINTLOG_PASSWORD` left in `.env` becomes the password for every later admin creation. If the CLI reads only the real environment, the two paths behave differently. Default: both are read **only from the process environment** (like `PRINTLOG_HOME`), and neither is ever written to `.env`. List both in §1.2 and in `.env.example`, commented out.
  3. **Blank placeholders in `.env.example`.** If `.env.example` contains `SECRET_KEY=` and the user copies it to `.env`, the value is "set but short", so the first run exits instead of generating. Default: `.env.example` leaves both secrets commented out (`# SECRET_KEY=`), and the README says not to fill them.
  4. **Stale settings cache.** After appending to `.env`, `run()` must call `get_settings.cache_clear()` before it validates and imports `printlog.main`, or the cached settings lack the new secrets.
  5. **`.env` cannot be written** (read-only `PRINTLOG_HOME`). Default: exit `1` with one line naming the file and the variable, and no traceback.
  6. **Test placement.** The first-run tests are listed under *Unit Tests*, but they write files and run migrations. Move them to `tests/integration/`.

### F-M4 — UI test (3) is assigned to M3.5a, but M3.4 builds the state it checks
- **Type:** gap (backlog). **Fixable.**
- **Where:** M3.4 AC (the "no active catalog" state and the disabled **Nueva impresión**; *Tests*: "none new"); M3.5a *Tests* ("UI tests (3) and (4)").
- **Fix:** Move UI test (3) to M3.4 *Tests*, so the task that builds the state ships its test. M3.5a keeps (4).

### F-M5 — The no-customer-data log test is split across three tasks, and only one owns it
- **Type:** gap (backlog). **Fixable.**
- **Where:** §1.1 (one test covering a job save, a failed login and a PDF generation); M3.3 *Tests* ("job save part"). M1.2b and M4.1 do not mention it.
- **Fix:** Add "no-customer-data log test (failed-login part)" to M1.2b *Tests* and "(PDF part)" to M4.1 *Tests*. Make the test parametrized, so each task adds one case.

### F-M6 — fpdf2's own missing-glyph warning leaks part and client text into the logs
- **Type:** contradiction / technical risk. **Fixable.**
- **Where:** §1.1 *PDF / Missing glyphs* ("fpdf2 logs its own warning"); §1.1 *No customer data in logs*.
- **Problem:**
  - fpdf2 logs the missing glyphs on its own `fpdf` logger, and that record contains characters taken from `part_name` and `client_name`. This breaks the rule.
  - The marker-string test cannot catch it, because ASCII markers always have glyphs.
- **Fix:**
  - `configure_logging()` sets the `fpdf` logger to `ERROR` (or adds a filter that drops the glyph list).
  - `pdf_generator.py` logs its own `WARNING` with `job_id` and the **count** of missing glyphs.
  - Extend the marker test with an emoji-only marker in `part_name` and assert that no record contains it.

### F-M7 — Budget: round-1 fixes added work outside the ~47 h
- **Type:** hidden scope. **Owner decision** (cost and schedule).
- **Where:** §10 *Schedule* (~40 h functional MVP + ~7 h for D3–D6); l.682 (the sixth QA pass estimated the pre-r1 scope at ~40–45 h).
- **Problem:**
  - D1 allows budget growth "only by the work decisions D3–D6 add".
  - The round-1 fixes also added work that is not counted:
    - M2.0 (shared formatters, in-flight guard);
    - `_docs/agents.md` and `implementer.md`;
    - README content;
    - the issue and PR templates;
    - the marker-string log test;
    - `diff_job_form()`;
    - the threadpool middleware check;
    - the image-route parsing tests;
    - the DoD evidence table.
  - A realistic range is ~49–55 h against 47 h. Contingency cuts A–C save perhaps 3–4 h.
- **Fix:** The owner either (a) accepts ~50 h (~13 days) and moves checkpoint 2 to day 11, or (b) adds a cut D (e.g., the grams "¿Quisiste decir…?" hint, or the 16-bit grayscale conversion moved into cut A's list) and keeps 47 h. Record the choice in `decisions.md`.

---

## 3. Low-impact findings

- **L1** (carried over from r1 L3) — §7 *Spikes* says "none remain in v1.7". The M1.1c NiceGUI 3 smoke check is a spike with an owner-stop exit. Rename it or update the wording.
- **L2** (carried over from r1 L4) — §1.1 l.28 lists `Percent` among the trimming and rounding `Annotated` types, but it is a non-rounding `StrictInt` (§3.1, M2.1).
- **L3** (carried over from r1 L6) — §3.1 l.241 lists "kWh cost" as a monetary *input* rounded by the schema types, but it only comes from settings (§1.2 rounds `DEFAULT_KWH_COST` up). State that the settings reuse the `Money` validator.
- **L4** (carried over from r1 L2) — The header (l.3) and changelog both label v1.7 and v1.8 "sixth QA pass".
- **L5** — The header's split list adds `scope.md` (§8), which D5 does not list. This is harmless, but D5 should be updated (or a note added) so the two lists match.
- **L6** — UI test (2) says "a CLI-created user". In-process tests should create the user through `services/user.py`, not by running the CLI. Say so.
- **L7** — `PUBLIC_PREFIXES` uses `startswith("/login")`, which also exempts any future `/login…` path (e.g., `/logins`). Use `"/login"` as an exact match plus the `"/_nicegui"` prefixes, or accept and note it.

---

## 4. Five most likely uncovered edge cases

1. **SQLite reuses a deleted job id, and a stale tab silently edits the wrong job.** `print_jobs.id` has no `AUTOINCREMENT`. A sequence of events shows the problem:
   - tab B has job 42 open;
   - tab A deletes job 42 (the highest id) and creates a new job, which SQLite numbers 42 again;
   - tab B saves, and its `PATCH` lands on the new job instead of returning `not_found`.

   The image route is safe because the image UUID differs, but the data edit is not. Fix with `sqlite_autoincrement=True` on `print_jobs` (PostgreSQL sequences never reuse ids), or with an `updated_at` precondition on edit.
2. **Two tabs edit the same job at once.** The last write wins, field by field, with no warning. If both replace the image, one new file becomes an orphan. No optimistic check (`updated_at` compare) is specified.
3. **Stale quote modal.** The quote modal is opened, then the job is edited in another tab (new tier prices, or switched to `FAILED`). The live total was computed from the values loaded when the modal opened, but the PDF uses the stored values. So the PDF total differs from the preview, or the user gets `failed_job_quote` as a notify. Whether the modal reloads the job at generation and how it reports the change is unspecified.
4. **First run with a copied `.env.example`, or a read-only home.** Empty `SECRET_KEY=` lines count as "set but short" and exit instead of generating. A read-only `PRINTLOG_HOME` makes the append fail with no defined message (F-M3).
5. **Non-existent or ambiguous local times.** The default zone has no DST, but `TIMEZONE` is configurable. A typed `printed_at` in a spring-forward gap or an autumn overlap has no defined behavior (`fold`, or rejection with a message), and the "not in the future" check near the overlap is undefined.

---

Round: 2
High: 3 (fixable 3, owner 0)
Medium: 7
Same as last round: no
File: _docs/spec-review/round-2/spec.md
