# Backlog review — round 2

Scope: `spec-v1.8.md` §10 (M0.1, M1.1a-c, M1.2a-b, M2.0, M2.1, M2.2, M3.1-M3.4, M3.5a-c, M4.1, M4.2: 20 tasks) checked against §1-§9, the Definition of Done (§8) and `_docs/scorecard.md` criteria 1-6.
Excluded by decisions D1-D7: scorecard 7-12 (Docker, PostgreSQL CI, deployment, CD, observability, alerting, on-call), `/health`, login rate limiting. D5: the absence of `_docs/spec/*` (except `acceptance-cases.md`, which exists) and `_docs/task-template.md` is not flagged.
Scale: High = blocks a task from passing or a scorecard point; Medium = rework or ambiguity; Low = polish.

Round-1 findings H3-H6, M-1 to M-4, M-6 to M-9 are fixed by the v1.8 task split and the M0.1 rewrite. M-5 (no per-task estimates) is still open (see M-7 below).

## 1. Coverage table

### 1.1 Scorecard criteria 1-6 (max 12)

| # | Criterion | Task(s) | Status |
| --- | --- | --- | --- |
| S1 | Problem description (README) | M0.1 (README minimum content), M4.2 (screenshots) | Covered. README limitation list misses two items (M-6) |
| S2 | Spec + PUBLIC tracker, ACs, evidence agents used it | M0.1 (issues, board, templates, "implementer comments"), M4.2 (DoD table row) | Covered, but "public" and "evidence" have no checkable AC (M-6) |
| S3 | Agent team defined | M0.1 (`_docs/agents.md`, `implementer.md`, `qa-engineer.md`) | Covered |
| S4 | Context management (AGENTS.md + modular docs) | M0.1 (`AGENTS.md`, spec split, `index.md`) | Covered |
| S5 | Application, one command, UI -> API -> DB | M1.1c (skeleton), M1.2a (first run), M1.2b, M2-M4 | Covered |
| S6 | Unit AND integration incl. frontend, one command | M1.1a/b (unit, migration), M2.1/M3.3 (integration), UI tests 1-5: M1.1c smoke, M1.2b (1, 2), M3.5a (3, 4), M4.2 (5) | Covered. UI test (2) cannot pass in M1.2b (H1); UI test (3) sits in the wrong task (M-2) |

No criterion among 1-6 is without a task.

### 1.2 Definition of Done (MVP), 10 items

| # | DoD item | Task(s) | Status |
| --- | --- | --- | --- |
| 1 | `uv run printlog`, migrations, paths, config errors | M1.1a, M1.1c | Covered. "Missing secret = error" conflicts with item 7 / D6 (M-1) |
| 2 | CLI, revocation, login/logout, 24 h expiry, `@require_user` | M1.2a, M1.2b | Covered |
| 3 | Catalogs | M2.1, M2.2 | Covered |
| 4 | Jobs CRUD, filter, images, signed thumbnails, rules | M3.2, M3.3, M3.4, M3.5a-c | Covered |
| 5 | es-AR parsing, helpers, Spanish errors, no-catalog block, guard, `run.io_bound` | M2.0, M2.2, M3.4, M3.5a | Covered |
| 6 | Quote PDF | M4.1, M4.2 | Covered |
| 7 | First-run bootstrap (D6) | M1.2a | Covered |
| 8 | `uv run pytest` 100% in CI, 2 Windows runs, checklist rules | M0.1, M1.1c, M4.2 | Covered. Checklist items 8 (second half) and 11 are assigned to no fitting task (M-5) |
| 9 | Visible dates, naive = UTC | M1.1a, M2.0 | Covered |
| 10 | Repo files, tracker, PRs referencing issues | M0.1, M4.2 | Covered |

### 1.3 Spec rules with a partial or missing owner

| Rule (spec ref) | Gap |
| --- | --- |
| No-customer-data log test: job save, failed login, PDF generation in one test (§1.1, §7) | M3.3 owns only the job-save part. Failed login (M1.2b) and PDF (M4.1) are in no task's tests (M-4) |
| `PrintJobCreate` / `PrintJobUpdate` schemas (`schemas/print_job.py`, §2) | Named in no task; only implied by M3.3 validation bullets (M-3) |
| Manual checklist item 11 (other working directory, same session store) | No task names it. Only the closeout full run in M4.2 covers it (M-5) |
| Branch protection on `main` requiring the CI check (§7 *CI*) | Not in M0.1 ACs (M-6) |

### 1.4 Hidden scope

None found. Every task bullet traces to §1-§9 or to decisions D3-D6. The row actions (Edit/Delete/Quote buttons) and the "Nueva impresión" header button are specified in §5 but are built by no named task (M-2).

## 2. Findings

### High

**H1 — M1.2b's UI test (2) and manual item 2 depend on things built later. Fixable.**
M1.2b tests include UI test (2): "logging in ends on `/` with the header visible" (§7). The header (`ui/layout.py`) is built in M2.0, two tasks later. M1.2b also has a **Salir** logout with no layout to hold it. Manual item 2 ("running `set-password` while the dashboard is open: the next save redirects to `/login`") needs a mutating handler, and the first one appears in M2.2. M1.2b therefore cannot meet its own acceptance criteria in the stated order.
Fix: either move the header part of `ui/layout.py` (Trabajos | Catálogos | Salir) into M1.2b and keep only formatting and the guard in M2.0; or reword UI test (2) to "ends on `/`" in M1.2b and add the header assertion in M2.0. Move manual item 2 to M2.2 (first mutating handler), keeping the `@require_user` unit tests in M1.2b.

### Medium

**M-1 — D6 contradicts "missing secret exits 1". Fixable.**
D6 and M1.2a say `run()` generates a *missing* secret into `.env`. M1.1c's test says "`run()` exits `1` naming a missing `STORAGE_SECRET`", §1.1 *App lifecycle* says "A missing or short secret exits `1`... (tested)", §7 *Configuration* repeats it, and DoD item 1 says a missing secret "produces an error naming the variable". Once M1.2a lands, the M1.1c test is wrong. Only a **set but short** secret should exit `1` in `run()`; `require_web_secrets()` for a missing one applies to code paths that do not bootstrap.
Fix: reword M1.1c's test and DoD item 1 to "a short secret (set, under 32 characters) exits `1` naming the variable", and say in M1.2a that it replaces the M1.1c missing-secret test.

**M-2 — M3.4 brings no tests, and a UI test sits in the wrong task. Fixable.**
M3.4 builds the "Necesitás al menos…" state and the disabled **Nueva impresión** button, but its *Tests* line is "none new". UI test (3) checks exactly this behavior and is assigned to M3.5a, which does not build it. M3.4 also does not list who builds the row-action buttons (Edit, Delete, Quote PDF, enabled only for `OK`) or the standalone **Nueva impresión** button when jobs exist.
Fix: move UI test (3) to M3.4 and add one assertion on the empty state. State in M3.4 that the row action buttons and the **Nueva impresión** button are rendered there (disabled or no-op until M3.5a/M3.5c/M4.2 wire them), or state in each of those tasks that it adds its own button.

**M-3 — M3.3 and M3.5a are still large. Fixable.**
- M3.3: job service, `PrintJobCreate`/`PrintJobUpdate` schemas (not named in any AC), `validate_job_state`, list/count, delete, plus the signed image route with its parsing rules and the largest test set (§7 jobs, image route, log test). It has no explicit dependency on `M2.1` (catalog services and `schemas/types.py`, only transitive via `M3.1`).
- M3.5a: preview, es-AR inputs with helpers, duration helper, grams hint, date/time inputs and parsing, selectors, FAILED reason, `diff_job_form()`, snapshots, error display, guard, `@require_user`, `run.io_bound`, two UI tests and three manual items. This is probably the biggest task in the backlog.
Fix: M3.3a = schemas + service; M3.3b = image route and its tests (needed by M3.4 only for thumbnails). Add `M2.1` to M3.3's *Depends on*. Split M3.5a into the form with preview and parsing (create path) and the edit path with `diff_job_form()`, snapshots and `not_found`; or accept it and add an estimate that flags it as the longest task.

**M-4 — The no-customer-data test is split across tasks and part of it is unowned. Fixable.**
§1.1 and §7 describe one unit test over job save, failed login, and PDF generation. M3.3 owns "job save part". The failed-login part belongs to M1.2b and the PDF part to M4.1, but neither lists it, so the combined test may never be completed.
Fix: add "log record check for a failed login" to M1.2b's tests and "log record check for PDF generation" to M4.1's tests, each using the shared marker-string helper created in M3.3 (or create the helper in M1.2b).

**M-5 — Manual checklist items assigned to tasks that cannot satisfy them. Fixable.**
- Item 8 has two halves: double-click **Guardar** (M3.5a, fine) and "saving a large photo (≥ 20 MP) does not freeze a second tab". M3.5a has no image input, so the second half can only run in M3.5b.
- Item 11 (start from another working directory, same `<PRINTLOG_HOME>/.nicegui` and database) belongs to M1.1c and is cheap to check there, but only the M4.2 full run covers it.
Fix: M3.5b gets item 8 (large-photo part); M1.1c gets item 11 with a partial run-log row.

**M-6 — M0.1 acceptance criteria miss checkable points for scorecard 1 and 2 and for CI. Fixable.**
- The repository must be **public** (D4, scorecard 2). No AC says so, and none checks that the issues are readable without login.
- "Evidence agents used the tracker": the AC states a rule ("the implementer comments on the issue") but nothing checks it. Add to M0.1 or M4.2: at least one merged PR per milestone closes its issue, and the issue has an implementer comment.
- Branch protection on `main` requiring the CI check (§7 *CI*) is not an AC.
- README limitations list in M0.1 names 127.0.0.1 binding, orphan files and signed URLs, but §1.1 also requires the non-mutating websocket events and the upload POST in `README.md`.
- `_docs/spec/acceptance-cases.md` still maps cases to old IDs (`M1.1`, `M1.2`, `M3.5`) and is generated from `spec-v1.8.md`. The issue bodies link cases by task, so the mapping must use the lettered IDs.
Fix: add these as M0.1 ACs; re-map the case IDs in the acceptance-cases file (acceptance reviewer or M0.1).

**M-7 — No per-task estimates; the end of the schedule is tight. Owner decision (or fixable by adding estimates).**
Round-1 M-5 is still open. The budget is ~47 h over ~12 days, but no task carries an hour estimate. Checkpoint 1 (end of day 6, ~24 h) covers M0.1, M1.1a-c, M1.2a-b, M2.1 and M3.1. M0.1 alone includes the spec split, nine docs, two agent files, CI, templates, and about 20 issues. Checkpoint 2 (end of day 10) leaves ~8 h for M4.1, M4.2 (quote modal, full 11-item manual run, Windows run, screenshots, DoD table). Cut C and B only reduce the modal work.
Fix: add an estimate line to each task and show that the sum up to M3.1 fits ~24 h and the sum after M3.5c fits ~8 h. If not, say which task slides or which cut is applied up front. If the owner prefers not to estimate, record that decision.

**M-8 — M1.1c is still heavy and mentions middleware that does not exist yet. Fixable.**
M1.1c holds `main.py`, `entry.py`, the skeleton page and service, the `client` fixture, one `User`-fixture test, a six-part NiceGUI smoke check (including "reads `app.storage.user` from the HTTP middleware", which is built in M1.2b), an `AGENTS.md` update, and the Windows run after merge. "Routes and middleware registered before `ui.run_with`" has no middleware to register.
Fix: say that M1.1c registers a throwaway middleware stub (or an empty list) only to prove the order, and that the real middleware replaces it in M1.2b; or move the "reads `app.storage.user` from middleware" part of the smoke check to M1.2b. Consider moving the Windows run into its own checkable AC row (it is already post-merge, so M1.1c's "done" is ambiguous: say the issue closes when the run-log row exists).

### Low

- L-1: `M2.0` is numbered inside the Catalogs milestone, depends on `M3.1`, and runs after `M3.2`. Renumber it (e.g., `M3.1b`) or note the order next to the ID to avoid confusion on the board.
- L-2: M3.1 has no *Tests* line (its ACs are the tests) and does not say why it depends on `M2.1` (maximum-bounds test uses the schema bounds). Say so.
- L-3: M4.2 *Depends on* `M3.5` (all letters, defined in the header) and `M4.1`; add `M3.4` for the Quote PDF row action and `M2.0` for the formatters, even though both are transitive.
- L-4: M1.1a lists the `filterwarnings` entry for the `Numeric` Decimal warning before any `Numeric` column exists (M1.1b). It works, but the Decimal round-trip test that proves it is in M1.1b; move the entry there.
- L-5: M3.1's AC says "unit tests verify" an official-example figure and a quote total of `$ 7.118` / discount `790`; the discount amount is `790` only for a `3x` tier at quantity 4 with 10 %. State the inputs once (the §4.4 example) so the test is unambiguous.

## 3. Per-task checks

| Task | One PR? | Checkable ACs? | Read first? | Dependencies | Own tests? |
| --- | --- | --- | --- | --- | --- |
| M0.1 | Large but docs only (M-7) | Mostly; public repo, branch protection, evidence missing (M-6) | Yes | OK | Placeholder test, green CI |
| M1.1a | Yes | Yes | Yes | OK | Yes |
| M1.1b | Yes | Yes | Yes | OK | Yes |
| M1.1c | Heavy (M-8) | Yes; smoke check is manual | Yes | OK | Yes (M-1 for the secret test) |
| M1.2a | Yes | Yes | Yes | OK | Yes |
| M1.2b | Yes | UI test (2) and manual item 2 cannot pass (H1) | Yes | Needs layout from M2.0 (H1) | Yes; log part missing (M-4) |
| M2.0 | Yes | Yes | Yes | OK | Yes |
| M2.1 | Yes | Yes | Yes | OK | Yes |
| M2.2 | Yes | Yes | Yes | OK | Parsing table only; manual otherwise |
| M3.1 | Yes | Yes (L-2, L-5) | Yes | OK | Yes |
| M3.2 | Yes | Yes | Yes | OK | Yes |
| M3.3 | Borderline (M-3) | Yes | Yes | Add `M2.1` | Yes; log part partial (M-4) |
| M3.4 | Yes | Yes | Yes | OK | No (M-2) |
| M3.5a | Too large (M-3) | Yes | Yes | OK | Yes (UI test 3 misplaced) |
| M3.5b | Yes | Yes | Yes | OK | Intent helper test; manual item 8 half missing (M-5) |
| M3.5c | Yes | Yes | Yes | OK | Via M3.3 delete test |
| M4.1 | Yes | Yes | Yes | OK | Yes; log part missing (M-4) |
| M4.2 | Yes | Yes (DoD table is checkable) | Yes | OK (L-3) | UI test (5), manual run |

## 4. Order and walking skeleton

- M1.1a-c is a real walking skeleton: UI page -> service -> DB, with `uv run printlog`, migrations, CI and one UI test, before any feature work. CI is green from M0.1 (placeholder test).
- No circular dependencies. Graph: M0.1 -> M1.1a -> M1.1b -> M1.1c -> M1.2a -> {M1.2b, M2.1, M3.2}; M2.1 -> M3.1; {M1.2b, M3.1} -> M2.0; {M2.0, M2.1} -> M2.2; {M3.1, M3.2} -> M3.3; {M2.2, M3.3} -> M3.4 -> M3.5a -> {M3.5b, M3.5c}; {M3.1, M3.3} -> M4.1; {M3.5, M4.1} -> M4.2. The only task that blocks everything is M1.1a-c, which is acceptable for a skeleton.
- The stated execution order respects every dependency except the in-task ones in H1 (the header and a mutating handler are needed in M1.2b).
- Contingency cuts: cut A (M3.2) is unstarted at checkpoint 1 and cuts B/C (M4.1/M4.2) are unstarted at checkpoint 2, as designed.

## 5. Open points for the owner

1. M-7: add hour estimates per task, or accept the current coarse budget.
2. None of the other findings needs an owner decision; all are fixable in §10 and §7.

Round: 2
High: 1 (fixable 1, owner 0)
Medium: 8
Uncovered criteria: 0
File: _docs/spec-review/round-2/backlog.md
