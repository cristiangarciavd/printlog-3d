# Backlog review — round 1

Scope: `spec-v1.8.md` §10 (M0.1 … M4.2, 13 tasks) checked against §1–§9, the Definition of Done (§8) and `_docs/scorecard.md` (target 24/24).
`_docs/spec-review/decisions.md` has no owner decisions yet, so nothing was excluded.
Scale: High = blocks the MVP, the 24/24 target or a clean PR flow; Medium = causes rework or ambiguity; Low = polish.
Note: `_docs/spec/` and `_docs/task-template.md` do not exist. The spec file is the only source, and the template is only described in M0.1 ("context, depends on, acceptance criteria").

## 1. Coverage table

### 1.1 Definition of Done (MVP)

| # | DoD criterion | Task(s) | Status |
| --- | --- | --- | --- |
| D1 | `uv run printlog`: data dir, migrations, paths logged, secret/TIMEZONE errors | M1.1 | Covered |
| D2 | CLI create-admin/set-password, token_version revocation, login/logout, 24 h expiry, `@require_user` | M1.2 | Covered |
| D3 | Catalogs create/edit/deactivate/reactivate, ordering, snapshots untouched | M2.1, M2.2 | Covered |
| D4 | Jobs CRUD, filter, image upload/replace/remove, signed thumbnails, all job rules | M3.2, M3.3, M3.4, M3.5 | Covered; the print-date column format `dd/mm/aaaa HH:mm` and the grams/duration display formatters have no owner (see H5) |
| D5 | es-AR parsing, interpreted-value helper, Spanish errors, no-catalog block, in-flight guard, `run.io_bound` | M2.2, M3.5 | Partial: `ui/parsing.py` and `ui/messages.py` are built in M2.2, but the in-flight guard helper and its `asyncio.gather` test have no task (H5) |
| D6 | Quote PDF (format, DejaVu, image box, single page, tiers, bounds, zero price, slug) | M4.1, M4.2 | Covered; bundling the DejaVu TTF and its LICENSE is not stated anywhere (M-8) |
| D7 | `uv run pytest` 100% in CI, 2 manual Windows runs, checklist run rules | M0.1 (CI), M1.1 (Windows run 1), M4.2 (run 2 and checklist) | Covered |
| D8 | Visible dates `dd/mm/aaaa HH:mm` in TIMEZONE; naive DB timestamps read as UTC | M1.1 (UTCDateTime) | Partial: the display formatter has no owner (H5) |
| D9 | Repo files: AGENTS.md, process.md, task-template.md, lessons.md, spec.md, .env.example, .gitignore, .gitattributes, CI, English docs | M0.1 | Covered |

### 1.2 Scorecard (24 points)

| # | Criterion (points) | Task(s) | Status |
| --- | --- | --- | --- |
| S1 | Problem description (2) | M0.1 (README exists, no content defined) | Partial (M-4) |
| S2 | Spec + PUBLIC task tracker, tasks with acceptance criteria, evidence agents used it (2) | none | UNCOVERED (H3) |
| S3 | Agent team: roles and how they work together (2) | M0.1 (only `qa-engineer.md`) | Partial (M-4) |
| S4 | Context management: AGENTS.md pointing to modular docs (2) | M0.1 (links only `_docs/spec.md`) | Partial (M-4) |
| S5 | Application: frontend to backend to DB, one command (2) | M1.1 | Covered |
| S6 | Testing: unit AND integration incl. frontend, one command (2) | M1.1 onward (unit and service integration) | UNCOVERED for frontend (H2). §7/§8 explicitly cut `nicegui.testing`. |
| S7 | Containerization (2) | none (roadmap P1 only) | UNCOVERED (H1) |
| S8 | Deployment (2) | none (P3 only) | UNCOVERED (H1) |
| S9 | CI/CD with CD to dev, manual prod, rollback (3) | M0.1 gives CI only | UNCOVERED for CD (H1) |
| S10 | Observability (2) | none (P4 only) | UNCOVERED (H1) |
| S11 | Alerting (1) | none (P5 only) | UNCOVERED (H1) |
| S12 | On-call agent (2) | none (P6 only) | UNCOVERED (H1) |

Points with no task: S2 (2), S6 frontend half (1), S7-S12 (12). At most 9 of 24 points are reachable with this backlog (S1, S3, S4, S5 and half of S6; S2 is lost without a tracker).

### 1.3 Spec rules that no task owns (inside the MVP)

| Rule (spec ref) | Where it should live |
| --- | --- |
| In-flight guard helper (`ui/`) and its concurrent unit test (§5, §7) | not in any task; M2.2 and M3.5 only *use* it |
| Header navigation Trabajos / Catálogos / Salir and shared layout (§5) | M1.2 or M2.2 |
| Display formatters: grams (`27,2 g`), duration (`2 h 15 min`, `336 h`), date `dd/mm/aaaa HH:mm` with tests (§5, §7) | M3.1 only covers currency |
| Grams "¿Quisiste decir 1,234?" pure check and test (§5) | M3.5 |
| Date/time input parsing and its unit test (§5, §7) | M3.5 names the inputs, not the test |
| Bundled DejaVu Sans regular + bold + LICENSE in `assets/fonts/` (§1.1, §2) | M4.1 |
| "Trap `.env`" test (`DEFAULT_KWH_COST=999`) (§1.1, §7) | M1.1 |
| `filterwarnings` entry for the SQLAlchemy Decimal warning, `PRAGMA foreign_keys=ON` listener, FK test (§1.3) | M1.1 |
| README / `.env.example` notes on orphan files and on the unauthenticated upload POST and non-mutating websocket events (§1.1) | M0.1 |
| `/login` redirect to `/` for a valid session; `login_at` stored as ISO `Z` (§5, §1.1) | M1.2 (not itemized) |

### 1.4 Tasks with no spec origin (hidden scope)

No clearly invented scope. Two notes:
- M4.2's last criterion, "Every item in the Definition of Done is satisfied", is an omnibus check. It repeats the DoD and cannot be checked as one criterion (M-6).
- M1.1 includes a "minimal NiceGUI page listing printers" and a NiceGUI 3 smoke check. Both come from the spec (v1.8 changelog), so they are not hidden scope. They do make M1.1 too large (H4).

## 2. Findings

### High

**H1 — Scorecard criteria 7-12 (12 of 24 points) have no tasks. Owner decision.**
The spec pushes Docker/Compose, CD to dev, manual prod deploy with rollback, public deployment and `/health`, OpenTelemetry, the user-impact alert and the on-call agent into §9 (P1-P6) and into §8 "Out of Scope". §9 is six one-line bullets. It has no task IDs, no dependencies and no checkable acceptance criteria, and `_docs/spec.md` M0-M4 stops at the MVP. With the backlog as written, 24/24 is impossible, and the 40 h budget (§10) has no room for these either.
Fix, pick one:
(a) Add milestones M5-M10 to §10, one per P-item, each with context, depends-on and checkable ACs. The ACs should come straight from the scorecard wording, e.g. M5 = `docker compose up` starts app + PostgreSQL with one command and CI runs the suite against PostgreSQL; M6 = CD to dev on merge with a SHA-tagged image, a manual approval for prod, and a documented rollback by redeploying the previous tag; M7 = public HTTPS URL, `/health`, login rate limiting; M8 = the login → create job → generate PDF journey with metrics, traces and JSON logs sharing a `trace_id`, no customer data, viewable in a UI; M9 = an alert on error rate or PDF p95 plus the dev-only failure flag; M10 = the on-call agent turns an alert into a PR with cause, fix and test, never deploying to prod. Also add an explicit time budget.
(b) Accept a lower score and mark scorecard 7-12 as out of the target in the spec.
Needs the owner because it changes the budget and the "MVP in 2 weeks" promise.

**H2 — Scorecard 6 requires frontend tests, and the spec excludes them. Owner decision.**
§7/§8 cut `nicegui.testing`; the UI is covered only by a manual checklist. The scorecard gives 1 of 2 points for "one kind" of test, and "unit AND integration tests (incl. frontend)" for 2. Service integration tests alone probably do not count as frontend integration tests.
Fix: add a small task after M3.5 (about 3-4 h): a `nicegui.testing` `user` fixture smoke suite (login redirect, catalog create, job create with the live preview), run by `uv run pytest`. This reverses a day-0 cut, so §8 and the checkpoints must change. Alternative: accept 1/2 and say so.

**H3 — No public task tracker task. Fixable.**
Scorecard 2 needs a PUBLIC tracker with acceptance criteria and evidence that agents used it. §10 lives only inside a markdown spec, and M0.1 sets up no issue tracker (no GitHub Issues/Project, no labels, no issue template, no rule that PRs reference tasks).
Fix: extend M0.1 (or add M0.2): a public GitHub repo with one issue per backlog task (the ACs copied verbatim), labels per milestone, an issue template mirroring `_docs/task-template.md`, a PR template with "Closes #n", and a rule in `AGENTS.md`/`process.md` that agents take a task from the tracker and comment on it. AC: every issue M0.1-M4.2 exists and the first merged PRs link to issues.

**H4 — M1.1 is not one PR. Fixable.**
M1.1 holds config, logging, clock, DB layer, `UTCDateTime`, four models, the first Alembic migration run programmatically, the migration test, the whole conftest, a NiceGUI page, the module-level `app` and `ui.run_with` lifecycle, `uv run printlog` with path creation and validation, the NiceGUI 3 smoke check (upload, download, storage in middleware), and the Windows run. It also blocks every later task. That is far more than one reviewable PR, and the Windows run cannot be done before the work is merged.
Fix: split into
- M1.1a: config + logging + clock + database + `UTCDateTime`, with unit tests (incl. the trap `.env`, relative paths against `PRINTLOG_HOME`, and the FK `PRAGMA`/`filterwarnings` items from §1.3).
- M1.1b: the four models + initial migration + migration test + conftest fixtures.
- M1.1c: `main.py` lifecycle + `uv run printlog` + the minimal printers page (UI → service → DB) + the NiceGUI 3 smoke check; this is the walking skeleton.
- M1.1d (or a closing step in M1.1c): the manual Windows run recorded in `process.md`.

**H5 — Shared UI/format code with no owning task. Fixable.**
The following are required by §5/§7 and the DoD but sit in no acceptance criterion: the in-flight guard helper and its concurrent test; the header navigation and shared page layout; grams, duration and date display formatters with tests; the grams "¿Quisiste decir…?" check; date/time input parsing tests; `ui/image_input.py` (only implied in M3.5). Because M2.2 (first user of the guard) comes before them all, the helper will be written ad hoc in an unrelated PR or twice.
Fix: add to M2.2 (or a new M2.0 "UI foundation") the guard helper + test, the layout/header, and a `ui/formatting.py` with grams/duration/date/currency display helpers and their tests (move the currency formatter's display usage there). Add the grams hint and date/time parsing, with tests, to M3.5.

**H6 — M3.5 is too large and has a weak test story. Fixable.**
M3.5 covers the whole job modal: all inputs and helpers, FAILED reason, inactive items, live preview, the image input component with three intents, snapshots, error display, delete with confirmation, and the guard/`@require_user`/`io_bound` wiring. It also has no test criterion beyond "preview = saved".
Fix: split into M3.5a (modal create/edit without images: inputs, helpers, live preview, errors, `@require_user`/guard/`io_bound`), M3.5b (image input: upload, `on_rejected`, pending preview, keep/replace/remove) and M3.5c (delete + confirmation + `not_found` handling). Give each a checkable test criterion.

### Medium

**M-1 — M0.1: CI is red on day one.** `uv run pytest` with no test files exits with code 5, so the workflow added in M0.1 fails until M1.1. Fix: add a placeholder test (or `--suppress-no-test-exit-code`) in M0.1, and put "workflow is green on the PR" in its AC. Also M0.1 pins "the version resolved in M0.1", but the dependencies are only used from M1.1; state that `uv lock` and the pin step happen there.

**M-2 — Missing dependencies.** M3.4 (the "Ir a Catálogos" button, the no-catalog state) and M3.5 (parsing, messages, guard, selectors with `(#id)`) depend on M2.2 but list only M1.2/M3.3 and M3.4. Add `M2.2` to M3.4. M3.2 should list `M1.1` (config, `UPLOAD_DIR`, clock) explicitly. M4.1 needs `M3.1` (`compute_quote`) and the font asset; add `M3.1`.

**M-3 — M1.2 is large** (CLI, argon2, argparse subclass, login page, middleware, `@require_user`, session expiry, `errors.py`, `messages.py` skeleton, middleware tests). It is closer to 2 PRs. Fix: M1.2a = `errors.py` + `messages.py` + CLI; M1.2b = login/logout + middleware + `@require_user` + tests. M3.2 only needs `errors.py`, so it can start after M1.2a, which gives parallelism.

**M-4 — Scorecard 1, 3, 4 only partially covered.**
- S1: M0.1 says only "README.md (in English)". Add ACs: the README states the problem, the functionality, expected behaviour, the one-command run, and the accepted limitations of §1.1 (orphans, upload POST, websocket re-check).
- S3: only a single `qa-engineer.md` is planned. Add an AC for an `_docs/agents.md` (or a section in `process.md`) naming the roles (implementer, QA, spec reviewer, backlog reviewer), their inputs/outputs, and the hand-off flow. The agents already used for these reviews are not in the spec's tree.
- S4: `AGENTS.md` links only to the spec. Add links to `process.md`, `lessons.md`, the task template and the agents doc, and a short map of the `src/printlog/` layout.

**M-5 — No effort estimates, yet the schedule depends on hours.** Checkpoints are in days, the budget in hours, but no task has an estimate. Checkpoint 1 expects M0.1, M1.1, M1.2, M2.1 and M3.1 within 20 h, while M1.1 alone looks like 8+ h. Fix: add an estimate per task and check that the sum to M3.1 fits day 5; if not, say which task slides.

**M-6 — Weak, uncheckable acceptance criteria.**
- M4.2: "Every item in the Definition of Done is satisfied" is not checkable as written; replace it with a table of DoD items and evidence (command output, checklist run row).
- M2.2, M3.4: "Verified via the manual checklist" does not say which checklist items (items 3, 6, 7 for M2.2/M3.4); name the item numbers and require a row in the run log.
- M3.1: "`None` prices on FAILED" is a service/model rule, and it is not clear it can be tested with a pure function. State what function it is asserted on.

**M-7 — Tasks do not say which spec sections to read.** The template only asks for context, depends-on and ACs, and several tasks are only partly in §10 (e.g. M3.3 relies on §1.1, §3.1, §3.2, §4.2, §6). Add a "Read first" line per task (section numbers) and put it in the template. This matters once the spec moves to `_docs/spec.md`, because section numbers are the only stable pointers.

**M-8 — DejaVu font asset has no owner.** Add to M4.1 an AC that the regular and bold TTFs and their license are committed under `src/printlog/assets/fonts/` and that `pyproject.toml` includes them as package data (an editable install hides a missing package-data entry; this matters for the P1 Docker image).

**M-9 — Contingency cuts interact badly with the order.** Cut A applies to M3.2, which depends only on M1.2 and can be done early (before checkpoint 1), so "not started" will often be false by day 5. Cut B/C target M4.1/M4.2, but M4.1 depends only on M3.3 and may already have started at day 8. The rule "cut only a milestone that has not started" would then block every cut. Fix: schedule M3.2 after M3.1, and M4.1 after M3.5, in the stated order, or list the cuts per task.

### Low

- L-1: M3.1's "maximum-bounds `Integer` test" needs the schemas from M2.1 and the models from M1.1; fine, but name that dependency.
- L-2: M2.1 contains `Percent` (only used by quote/job discount in M4.1); keep it in M2.1 or move it to M4.1.
- L-3: M2.2 "Verified via the manual checklist" while `process.md` run rows are only required at M4.2 and at the end of M1.1; clarify whether a partial run is logged at each milestone.
- L-4: The task IDs in the header ("M3.5 is done") are used by the checkpoints. After H4/H6 splits, update the checkpoint wording to the new IDs.

## 3. Per-task checks

| Task | One PR? | Checkable ACs? | Says which spec files to read? | Dependencies | Brings its own tests? |
| --- | --- | --- | --- | --- | --- |
| M0.1 | Yes | Mostly; README/agents/AGENTS.md too vague (M-4); CI green not required (M-1) | No (M-7) | OK (none) | No tests, red CI (M-1) |
| M1.1 | NO (H4) | Yes, but too many | No | OK | Yes |
| M1.2 | Borderline (M-3) | Yes | No | OK | Middleware tests named; CLI tests only via §7 |
| M2.1 | Yes | Yes | No | OK (`M1.2`; only needs `M1.1` + errors) | Yes |
| M2.2 | Yes if H5 is moved out; otherwise it grows | Mostly (checklist items not named, M-6) | No | OK | Parser table tested; no guard test |
| M3.1 | Yes | Yes | No | OK | Yes |
| M3.2 | Yes (large but cohesive) | Yes | No | Missing `M1.1` (M-2) | Yes |
| M3.3 | Borderline: service + route | Yes | No | OK (transitive M2.1) | Yes |
| M3.4 | Yes | Yes, but no tests, manual only | No | Missing `M2.2` (M-2) | Manual only |
| M3.5 | NO (H6) | Mostly | No | Missing `M2.2` | Only "preview = saved" |
| M4.1 | Yes | Yes | No | Missing `M3.1` | Yes |
| M4.2 | Yes | Last AC is not checkable (M-6) | No | OK | Manual run log |

## 4. Order and walking skeleton

- M1 is a walking skeleton in intent (UI page → DB with tests and CI), but it is hidden inside an oversized M1.1 (H4), and CI is red until M1.1 (M-1). The skeleton has no login yet; that is acceptable because M1.2 follows directly.
- No circular dependencies. The dependency graph is M0.1 → M1.1 → M1.2 → {M2.1 → M2.2, M3.1, M3.2} → M3.3 → M3.4 → M3.5 → M4.1/M4.2. The only task that blocks everything is M1.1, which is why its size matters (H4).
- Parallelism is lost: M3.2 and M3.1 are independent of M2.2, and M4.1 does not need the UI. This is fine for a solo schedule, but the cut rule (M-9) assumes a strict order.

## 5. Open points for the owner

1. Scorecard 7-12: add milestones to the backlog (H1) or accept a lower score?
2. Scorecard 6: reintroduce a small frontend test suite (H2)?
3. Budget: with H1/H2 the 40 h plan is no longer valid; should the schedule be extended?

Round: 1
High: 6 (fixable 4, owner 2)
Medium: 9
Uncovered criteria: 14
File: _docs/spec-review/round-1/backlog.md
