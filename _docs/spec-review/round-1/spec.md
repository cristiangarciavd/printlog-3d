# Spec Review — Round 1

**Reviewed:** `spec-v1.8.md` (repo root, single file, 910 lines)
**Owner decisions consulted:** `_docs/spec-review/decisions.md` (none yet)
**External criteria:** `_docs/scorecard.md` (target 24/24)
**Previous round:** none

---

## 0. Scorecard reachability (spec as written)

| # | Criterion (max) | Reachable with v1.8 | Why |
|---|---|---|---|
| 1 | Problem description (2) | 1–2 | `README.md` is required "in English" but its content is never defined (F-M1) |
| 2 | Spec + public tracker (2) | 1 | Backlog lives only inside the spec; no public tracker, no evidence-of-use rule (F-H3) |
| 3 | Agent team (2) | 1 | Only `.claude/agents/qa-engineer.md` ("a short QA reviewer prompt"); no roles or collaboration defined (F-H4) |
| 4 | Context management (2) | 1–2 | `AGENTS.md` links one ~900-line spec; spec forbids modular split ("single file") (F-M2) |
| 5 | Application (2) | 2 (at risk) | `uv run printlog` + SQLite; but first run needs a hand-written `.env` and a CLI `create-admin` (F-M3) |
| 6 | Testing (2) | 1 | No frontend tests: `nicegui.testing` cut on day 0 (F-H2) |
| 7 | Containerization (2) | 0 | Roadmap P1, out of MVP, no task (F-H1) |
| 8 | Deployment (2) | 0 | Roadmap P3, no task (F-H1) |
| 9 | CI/CD (3) | 0–1 | `tests.yml` exists but its trigger is unspecified; CD/rollback are P2 (F-H1, F-M4) |
| 10 | Observability (2) | 0–1 | Plain-text stdlib logs only; P4 roadmap (F-H1, F-M5, F-M6) |
| 11 | Alerting (1) | 0 | P5, no task (F-H1) |
| 12 | On-call agent (2) | 0 | P6, no task (F-H1) |
| | **Total** | **~7–11 / 24** | Target 24/24 is not reachable; even the "10 = acceptable" bar is at risk |

---

## 1. High-impact findings

### F-H1 — Scorecard criteria 7–12 (12 of 24 points) are out of scope with no tasks or budget
- **Type:** gap / hidden scope
- **Impact:** high — **owner decision** (scope, schedule, cost)
- **Where:** §8 *Out of Scope* last bullet (Dockerfile, compose, CI/CD, deployment, observability, alerting, on-call all post-MVP); §9 P1–P6 (one paragraph each, no acceptance criteria, no dependencies, no hours); §10 (budget ~40 h already fully consumed by M0–M4, estimate 40–45 h).
- **Problem:** The spec cannot reach 24/24. P1–P6 are not in the backlog, so no agent will build them; they have no AC, so nothing about them can be verified. Budget has zero slack for them.
- **Proposed fix:** Owner chooses one of:
  1. Add milestones **M5 (Docker/Compose + Postgres CI)**, **M6 (CI/CD dev+prod with rollback, public deploy, `/health`)**, **M7 (OpenTelemetry journey, alert, on-call agent)** with tasks in the §10 format (context, depends on, AC) and an hour estimate; extend the budget accordingly (rough: +20–30 h), or
  2. Keep the 40 h budget and cut further MVP scope (candidates: contingency cuts A–C applied on day 0, image edge cases, single-page PDF test at max lengths) to fund M5–M7, or
  3. Lower the target score explicitly and record it in `decisions.md`.
  In every case, P1–P6 must gain verifiable AC (e.g., "`docker compose up` starts app + PostgreSQL; `GET /health` returns 200"; "merge to `main` deploys image `:<sha>` to dev automatically"; "`workflow_dispatch` prod deploy with environment approval; rollback = redeploy previous tag, documented and demoed once").

### F-H2 — Testing criterion requires frontend tests; spec has none
- **Type:** gap (scorecard)
- **Impact:** high — **owner decision** (reverses a v1.6 day-0 cut)
- **Where:** §7 *UI tests* ("no automated UI tests"), §8 (cut `nicegui.testing`, Playwright post-MVP).
- **Problem:** Scorecard 6 = "unit AND integration tests (incl. frontend)". Max reachable is 1/2.
- **Proposed fix:** Re-add a minimal UI test layer: 3–5 tests with `nicegui.testing` `User` fixture (ships with NiceGUI, no new dependency): unauthenticated `/` → `/login`; login success; create a job via the modal and see it in the list; quote modal download triggered. Add it to M3.5/M4.2 AC and verify feasibility in the M1.1 smoke check, because the `User` fixture's app bootstrapping may conflict with the module-level `ui.run_with` lifecycle of §1.1 (see F-H5). Estimate ~3–4 h.

### F-H3 — No public task tracker; agents' use of it is not evidenced
- **Type:** gap (scorecard)
- **Impact:** high — **owner decision** (repo visibility / tool choice)
- **Where:** §10 backlog exists only in the spec; `_docs/process.md` task flow (M0.1) does not name a tracker.
- **Problem:** Scorecard 2 caps at 1 without a PUBLIC tracker with per-task AC and evidence agents used it.
- **Proposed fix:** In M0.1 AC: create one GitHub Issue per §10 task (body = context, depends on, AC copied from the spec), plus a GitHub Project board; the repository (or at least the tracker) is public. `_docs/process.md` task flow: "pick issue → branch `m<x.y>-…` → PR referencing `Closes #n` → QA agent review comment → merge". `AGENTS.md` states that rule. Owner confirms the repo can be public.

### F-H4 — Agent team roles and collaboration are not defined
- **Type:** gap (scorecard)
- **Impact:** high — **fixable**
- **Where:** §2 tree (`.claude/agents/qa-engineer.md` only), M0.1 ("a short QA reviewer prompt"). The repository already contains `.claude/agents/spec-reviewer.md` and `_docs/spec-review/`, which the spec does not mention.
- **Problem:** Scorecard 3 needs roles and how they work together; spec defines one role and no hand-offs. P6 introduces an on-call agent that is not in the tree.
- **Proposed fix:** Add `_docs/agents.md` (linked from `AGENTS.md`) listing each agent (orchestrator/PM, implementer, `qa-engineer`, `spec-reviewer`, later `on-call`), its inputs, outputs, tools/permissions, and the hand-off sequence per task (issue → implementer PR → qa-engineer review → human merge). Add `spec-reviewer.md` and `_docs/spec-review/` to §2 and the M0.1/DoD lists.

### F-H5 — Module-level `app` consumes `STORAGE_SECRET` at import, before `run()` validates it
- **Type:** contradiction / technical risk
- **Impact:** high — **fixable**
- **Where:** §1.1 *App lifecycle* ("builds the FastAPI `app` once, at module level ... then calls `ui.run_with(...)` last"; "`run()` validates settings"), §1.1 *Backend & Frontend Integration* (`ui.run_with(app, storage_secret=settings.storage_secret)`), §1.1 *Settings access* (settings read "at call time, never at import time"), §1.1 CLI ("does not require `SECRET_KEY` or `STORAGE_SECRET`"), §7 (tests import the same `app`; settings changed per test via fixture).
- **Problem:** `run_with` needs `storage_secret` when `printlog.main` is imported, i.e., before `run()` (same module) can call `require_web_secrets()`. Consequences an agent must guess: (a) importing `main` with no secret either crashes or registers storage with `None`; (b) the "error naming the offending variable" can't come from `run()` if import already failed; (c) tests import `app` at collection time, before the `settings` fixture sets any env var, so the secret used by the app is whatever happened to be in the environment, contradicting "settings read at call time" and test isolation.
- **Proposed fix:** Split entrypoint and app: `printlog/__main__`-style `printlog.entry:run()` validates settings (`require_web_secrets()`), applies migrations, **then** imports `printlog.main` and starts uvicorn. State that `printlog.main` reads `get_settings().storage_secret` at import and that `tests/conftest.py` sets a fixed dummy `STORAGE_SECRET`/`SECRET_KEY` (≥ 32 chars) at module top level before any `printlog.main` import. Add an M1.1 AC and a test: missing `STORAGE_SECRET` → `uv run printlog` exits 1 naming the variable, without a traceback.

---

## 2. Medium-impact findings

### F-M1 — README content is undefined (scorecard 1)
- **Type:** gap — **fixable**
- **Where:** M0.1 ("`README.md` (in English)"), §1.1 / §8 mentions of limitations to document.
- **Fix:** Define README minimum sections in M0.1 AC: problem statement (cost/quote logging for a solo 3D-print business), features, expected behavior (cost formula + official example), quick start (one command), configuration table, accepted limitations (127.0.0.1, orphan files, signed URLs), roadmap. Update it at M4.2.

### F-M2 — "Single-file spec" rule vs scorecard 4 "modular docs"
- **Type:** contradiction (spec vs scorecard) — **owner decision**
- **Where:** header "Canonical location: `_docs/spec.md` ... no other copy"; M0.1; DoD ("`_docs/spec.md` (the only copy of the spec)").
- **Problem:** A 900-line monolith pointed to by `AGENTS.md` is weak evidence of modular context management; the review workflow already expects `_docs/spec/`.
- **Fix:** Split into `_docs/spec/` (`index.md`, `architecture.md`, `data-model.md`, `pricing-and-pdf.md`, `ui.md`, `testing.md`, `backlog.md`, `changelog.md`) with `AGENTS.md` pointing to the index and each task linking its sections; update header, §2, M0.1 and DoD.

### F-M3 — "One command" startup needs manual first-run steps (scorecard 5)
- **Type:** gap — **owner decision**
- **Where:** §1.1 startup (exits if secrets missing), §1.1 CLI (users only via CLI).
- **Problem:** Fresh clone → `uv run printlog` fails until the user writes `.env` with two secrets, then the app is unusable until `create-admin` is run separately.
- **Fix:** Either (a) document a single bootstrap command (e.g., `uv run printlog init` creates `.env` with generated secrets + prompts admin) or (b) for compose, seed via env vars (`PRINTLOG_ADMIN_USER`/`PRINTLOG_PASSWORD`). Owner picks; add to M1.2 AC.

### F-M4 — CI trigger and PR flow unspecified (scorecard 9 level 1)
- **Type:** gap — **fixable**
- **Where:** §7 *CI*, M0.1 (`tests.yml` "running `uv run pytest` on `ubuntu-latest`").
- **Fix:** State `on: pull_request` and `push: branches: [main]`, `uv sync --locked`, cache; branch protection requires the check. Add to M0.1 AC.

### F-M5 — Logging format contradicts P4 (JSON + trace_id); telemetry data rules absent
- **Type:** contradiction — **fixable**
- **Where:** §1.1 *Logging* (fixed text format `%(asctime)s %(levelname)s ...`), §9 P4 (JSON logs sharing `trace_id`, no customer data).
- **Problem:** P4 would rewrite every caplog-based assertion convention and the log format; nothing today forbids logging `client_name`, `part_name`, usernames or signed URLs (which contain `sig`).
- **Fix:** Now: route logging through one `configure_logging()` with a formatter switch (`LOG_FORMAT=text|json`), and add a rule: never log `client_name`, `part_name`, `notes`, passwords, usernames on failure, or full signed URLs (log job_id only). P4 then only adds `trace_id`.

### F-M6 — Tracing the journey through NiceGUI websocket events
- **Type:** technical risk — **fixable**
- **Where:** §9 P4 journey `login → create job → generate PDF`; §1.1 (events arrive over the websocket, bypass HTTP middleware).
- **Problem:** OpenTelemetry FastAPI auto-instrumentation sees HTTP requests only; job save and PDF generation are websocket handlers running in `run.io_bound` threads, so spans and `trace_id` will not propagate without explicit context handling.
- **Fix:** Designate the existing `@require_user` + in-flight guard wrapper as the single instrumentation point (start span, bind `trace_id` to a `contextvars`-based log filter, copy context into `run.io_bound`). State it in §1.1 so the wrapper is built with that seam in M1.2.

### F-M7 — Deployment invalidates accepted security limitations and misses runtime pieces
- **Type:** contradiction / hidden scope — **fixable**
- **Where:** §1.1 accepted limitations ("acceptable because the app listens on `127.0.0.1`"), `PUBLIC_PREFIXES`, closed dependency list; §9 P1/P3.
- **Problems:** (a) a container must bind `0.0.0.0` and P3 is public, so the unauthenticated upload POST under `/_nicegui` and the non-rechecked websocket reads become exposed — P3 only adds login rate limiting; (b) `/health` is not in `PUBLIC_PREFIXES`, so it would redirect to `/login`; (c) PostgreSQL needs a driver (`psycopg`) not in the closed list; (d) `data/uploads` and `.nicegui/` need persistent volumes; NiceGUI needs a single uvicorn worker / sticky sessions.
- **Fix:** Extend P1/P3 AC with: `/health` added to `PUBLIC_PREFIXES` (with a middleware test); upload size cap enforced server-side and the two limitations closed or re-accepted by the owner before public exposure; `psycopg[binary]` pre-approved for P1; compose volumes for uploads, DB and `.nicegui`; single worker.

### F-M8 — Test `NICEGUI_STORAGE_PATH` cannot come from `tmp_path`
- **Type:** technical risk / ambiguous — **fixable**
- **Where:** §7 ("Sets `NICEGUI_STORAGE_PATH` to a `tmp_path` directory before anything imports `nicegui`"), §7 *Configuration* test ("defaults to `<PRINTLOG_HOME>/.nicegui`").
- **Problem:** `nicegui` is imported at collection time (test modules import `printlog.main`), before any function-scoped `tmp_path` exists. The default-path test also can't observe `setdefault` after the first import.
- **Fix:** Set it at the top of `tests/conftest.py` with `tempfile.mkdtemp()` (or in `pytest_configure`); extract the default computation to a pure `config.nicegui_storage_path(home)` and test that function instead.

### F-M9 — `TestClient` against the NiceGUI-mounted `app` and its lifespan
- **Type:** technical risk — **fixable**
- **Where:** §7 middleware tests and image-route integration tests via `TestClient` on the module-level `app`.
- **Problem:** NiceGUI's startup/shutdown hooks registered by `run_with` may not tolerate running repeatedly per test (one `with TestClient(app)` per test), and page routes may need that startup to have run.
- **Fix:** One session-scoped `client` fixture; add to the M1.1 NiceGUI 3 smoke check: "middleware tests and the image route pass through `TestClient` in the same process, twice".

### F-M10 — What the HTTP middleware checks on page loads is ambiguous
- **Type:** ambiguous — **fixable**
- **Where:** §1.1 *Per-request check* ("On every UI page load ... verifies user exists, `token_version` ..., not expired") vs *Two layers of protection* (middleware "guards page requests").
- **Problem:** Unclear whether the middleware does the full DB-backed check (sync DB call inside an async middleware, blocking the loop) or only checks for `user_id`, leaving the full check to page functions.
- **Fix:** State: middleware does the full check through `await run.io_bound(check_session, ...)` (or `starlette.concurrency.run_in_threadpool`), clears `app.storage.user` on failure, then redirects; page functions rely on it. Add a middleware test with a mismatched `token_version`.

### F-M11 — Image route: FastAPI's default `422` conflicts with the defined `401`/`404` bodies
- **Type:** contradiction — **fixable**
- **Where:** §6 table and *Error bodies*.
- **Problem:** If `v`/`exp`/`sig` are declared as required query params or `{id}` as `int`, a missing parameter or `/jobs/abc/image` returns FastAPI's `422` validation body, not `401`/`404`.
- **Fix:** Declare `v`, `exp`, `sig` as `str | None = None` and `id` as `str`; any missing/malformed value → `401` (signature) or `404` (non-numeric id). Add both cases to the image-route integration tests.

### F-M12 — Duplicate-label selector rule sits in the wrong task
- **Type:** gap (backlog) — **fixable**
- **Where:** M2.2 AC ("duplicate printer names shown as `"{name} (#{id})"` in selectors"); M3.5 AC silent; §5 *Duplicate names* (printers **and** filaments, inside the job-modal selectors).
- **Fix:** Move the AC to M3.5 and cover both printers and filaments with the `sort_key()` comparison; make the label builder a pure function with a unit test.

### F-M13 — Does the edit modal send all fields or only changed ones?
- **Type:** ambiguous — **fixable**
- **Where:** §1 reading note (`PATCH` = `exclude_unset`), §7 ("an empty update is a no-op (`updated_at` unchanged)"), §5 job modal.
- **Problem:** If the UI always builds `PrintJobUpdate` with every form field, `updated_at` changes on every save and the no-op rule never applies from the UI; whether "Guardar" with no changes touches `updated_at` is a guess.
- **Fix:** State that the modal sends only fields whose value differs from the loaded job (plus the image intent), so an unchanged save is a no-op; add a pure `diff_job_form()` helper with a unit test.

### F-M14 — SQLite concurrent writes from `run.io_bound` threads
- **Type:** technical risk — **fixable**
- **Where:** §1.1 *Event loop*, *Database Sessions* (only `check_same_thread=False`).
- **Problem:** Two tabs saving at once run two writer threads; SQLite's default busy timeout is 5 s via Python but a long Pillow-processing transaction plus commit ordering can surface `database is locked` as the generic error.
- **Fix:** Specify `connect_args={"check_same_thread": False, "timeout": 30}` and keep image processing (step 1 of the save order) outside the DB transaction; state it explicitly.

### F-M15 — Unspecified UI defaults: catalog table columns, quote modal defaults
- **Type:** gap — **fixable**
- **Where:** §5 `/catalogs` ("one table per catalog") and *Quote PDF* modal.
- **Fix:** Printers: name, power (W), wear ($/h), status, actions. Filaments: material, color, brand, price ($/kg), status, actions. Quote modal defaults: quantity `1`, tier `3x`, discount `0`, client name empty. Job modal printer/filament default: none selected (or the only active item when there is exactly one).

---

## 3. Low-impact findings

- **L1** — Changelog v1.8 says "lazy `database.get_engine()` replaced by an `engine` fixture", but the body keeps the lazy engine and adds the fixture. Reword.
- **L2** — Header line 3 labels v1.8 "sixth QA pass fixes" while v1.7 is also "sixth QA pass"; one of them is the seventh.
- **L3** — §7 *Spikes* says "none remain in v1.7"; v1.8 adds the M1.1 NiceGUI 3 smoke check, which is effectively a spike. Update wording.
- **L4** — §1.1 lists `Percent` among the "trimming and rounding" `Annotated` types, but it is a `StrictInt` with no rounding.
- **L5** — §7 lists the middleware tests under *Unit Tests*; they go through `TestClient` and belong in `tests/integration/`.
- **L6** — §3.1 lists "kWh cost" as a monetary *input* rounded by the schema types, but it only comes from `.env` (§1.2); say whether settings reuse the `Money` validator.
- **L7** — DoD repository list omits `.claude/agents/qa-engineer.md` and `README.md` content, both required by M0.1.
- **L8** — `cli.py` sets `NICEGUI_STORAGE_PATH` before importing `nicegui`, but the CLI has no reason to import `nicegui`; say "if it imports it" or require that it doesn't.

---

## 4. Five most likely uncovered edge cases

1. **Two tabs edit the same job concurrently** — last write wins silently; if both replace the image, each deletes the "previous" file it read, so one tab can delete the file the other just committed (broken thumbnail) or leave an orphan. No optimistic check (`updated_at` compare) is specified.
2. **Editing an inactive catalog item** — §3.2 allows deactivate/reactivate, but not whether an inactive printer/filament can be edited without reactivating, nor whether the edit modal is available on greyed rows.
3. **List state after save/delete/`not_found` reload** — whether the status filter (and scroll position) is preserved after the list reloads is not specified; resetting to **Todos** would hide the just-saved `FAILED` context.
4. **Non-existent or ambiguous local times** — `TIMEZONE` is configurable; for a zone with DST, a typed `printed_at` in the spring gap or the autumn overlap has no defined behavior (`fold`, rejection message).
5. **Image route for a deleted job / malformed request** — a still-valid signed URL for a job that was deleted, and requests with missing or non-numeric parameters (see F-M11), fall outside the defined error table; also a 0-byte or truncated upload is only implicitly covered by "cannot be processed".

---

Round: 1
High: 5 (fixable 2, owner 3)
Medium: 15
Same as last round: no
File: _docs/spec-review/round-1/spec.md
