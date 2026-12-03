# Acceptance review — round 2

- **Spec:** `spec-v1.8.md` (single file at the repo root; the `_docs/spec/` split is M0.1, decision D5)
- **Owner decisions:** `_docs/spec-review/decisions.md` (D1–D7, answered 2026-12-02)
- **Criteria:** `_docs/scorecard.md`. Scope given by the orchestrator: **MVP, criteria 1–6, max 12; target 12/12** (D1).
  Criteria 7–12 are out of scope and are not findings (D1, D2).
- **Resolvable cases written to:** `_docs/spec/acceptance-cases.md` (overwritten; round-1 IDs kept, new ones appended,
  every row now names its §10 task so the PM can copy it into that issue)

## 1. Summary

| | Count |
| --- | --- |
| MVP features covered | 16 (12 from round 1 + first run D6, UI tests D3, repo/process/tracker, logging & privacy) |
| Resolvable cases | 211 (round 1: 143) |
| Unresolvable cases (MVP) | 7 (1 medium, 6 low) — round 1: 17 |
| Spec defects found (contradiction or stale text, no owner question needed) | 3 (1 high, 1 medium, 1 low) |
| Score today | 3 / 12 |
| Projected score (MVP as written, with D1–D7) | 12 / 12 |
| Target | 12 / 12 |

All 17 round-1 unresolvable cases are closed by the r1 edits (table in §2). The owner decisions D3–D6 bring the
projection from 6/12 (criteria 1–6 of round 1) to 12/12. The one thing that must be fixed before M1.1c starts is
defect **D-1**: four places in the spec still say that a missing secret makes `uv run printlog` exit `1`. Decision D6
says it is generated instead. The text contradicts itself on the first-run case, which is exactly the case criterion
5 is scored on.

## 2. Round-1 unresolvable cases: status

| R1 ID | Rule now in the spec | Covered by |
| --- | --- | --- |
| U-01 expiry boundary | §1.1 `now >= login_at + minutes` | AC-AUTH-12 |
| U-02 code → field | §1.1 *Error Model* fixed table | AC-ERR-04, AC-JOB-16, AC-JOB-36 |
| U-03 bad image on receipt | §1.1 cheap format check on receipt | AC-IMG-15, AC-IMG-16 |
| U-04 both references invalid | §1.1 printer first | AC-JOB-33 |
| U-05 `null` in `*Update` | §3.1 `missing`; only `notes`/`failure_reason` nullable | AC-JOB-32, AC-CAT-19 |
| U-06 idempotent (de)activation | §3.2 | AC-CAT-16 |
| U-07 long `notes`/`failure_reason` | §3.1 2000 chars | AC-JOB-31 |
| U-08 quote live total on invalid input | §5 `—` | AC-QTE-24 |
| U-09 `Cantidad` format | §4.4 `1.000` | AC-QTE-22 |
| U-10 signed URL at `exp` | §1.1 `now >= exp` | AC-RTE-07 |
| U-11 `PORT`/`SESSION_EXPIRE_MINUTES` bounds | §1.2 | AC-CFG-11 |
| U-12 empty `PRINTLOG_PASSWORD` | §1.1 counts as set | AC-CLI-11 |
| U-13 `(#id) (inactivo)` | §5 | AC-CAT-18 |
| U-14 parse-message precedence | §5 | AC-PRS-09 |
| U-15 `FAILED` preview | §5 | AC-JOB-37 |
| U-16 **Salir** destination | §1.1 → `/login` | AC-AUTH-11 |
| U-17 empty-after-trim type | §3.1 `string_too_short` | AC-CAT-02, AC-JOB-39 |

## 3. Spec defects (fixable by the PM, no owner question)

### D-1 (high): "missing secret exits 1" contradicts decision D6

D6 and §1.1 *Single-Command Startup* say a missing `SECRET_KEY`/`STORAGE_SECRET` is **generated** into
`<PRINTLOG_HOME>/.env`, and only a value that is **set but shorter than 32** exits `1`. Four other places still
describe the pre-D6 behavior:

| Place | Stale text |
| --- | --- |
| §1.1 *App lifecycle* (line 18) | "A missing or short secret exits `1` with one line naming the variable and no traceback (tested)." |
| §7 *Configuration* (line 577) | "`run()` with a missing `STORAGE_SECRET` exits `1` naming it (no traceback)." |
| M1.1c *Tests* (line 752) | "`run()` exits `1` naming a missing `STORAGE_SECRET`." |
| §8 DoD item 1 (line 651) | "missing or too-short `SECRET_KEY`/`STORAGE_SECRET` … produce an error naming the variable" |

It also creates an ordering bug. M1.1c builds `run()` and its "missing secret exits 1" test. M1.2a then adds the
generation (line 764), which flips that behavior and breaks the M1.1c test. Between the two tasks, the walking
skeleton and the NiceGUI smoke check of M1.1c need a hand-written `.env`.

**Fix:**
- Replace "missing or short" with "set but shorter than 32 characters" in the four places.
- Change the M1.1c test to "a `STORAGE_SECRET` set to 31 characters exits `1` naming it".
- Move the secret generation into M1.1c, where `run()` is built. Admin seeding stays in M1.2a, because it reuses
  the `create-admin` service.
- Optional: define the only case where a missing secret still exits `1`, which is when `.env` cannot be written
  (U-03 below).

The acceptance cases follow D6 (AC-CFG-03 was rewritten, and AC-RUN-01..05 were added). AC-CFG-02 covers the "set but
short" rule.

### D-2 (medium): README quick start predates D6

M0.1 (line 708) defines the README quick start as "install, `.env`, `create-admin`, `uv run printlog`". That is
four manual steps, while criterion 5 is scored on "runs locally with ONE command" and D6 exists to make that true.
**Fix:** lead the quick start with `uv run printlog` (secrets auto-generated, `create-admin` command logged), plus
the one-liner that seeds the admin in bash and in PowerShell (`$env:PRINTLOG_ADMIN_USER="ana"; ...`). Keep the
manual `.env` path as "optional configuration". Add one line on architecture (browser ↔ NiceGUI over websocket ↔
`services/` ↔ SQLAlchemy ↔ SQLite) so a reader sees that the frontend talks to the backend and that data persists,
even though there is no REST API (see criterion 5 below).

### D-3 (low): §10 day-0 cuts still list the UI tests

§10 *Day-0 cuts* (line 680) still lists "automated `nicegui.testing` UI tests" as cut in v1.6. §8 strikes it
through and D3 restores it. A reader of `backlog.md` after the split would see the cut and not the restore.
**Fix:** strike it through with "(restored by D3, §7)", the same as §8.

*Note (not a defect):* the header's split list adds `scope.md` for §8, which D5's list does not name. This is
harmless because each topic still exists once, but `index.md` must list it.

## 4. Cases per feature

| Feature | Tasks | Resolvable | Unresolvable |
| --- | --- | --- | --- |
| F1 Startup & configuration | M1.1a, M1.1c | 12 | 0 |
| F2 CLI user management | M1.2a | 12 | 1 (U-05) |
| F3 Login, session & access | M1.2b | 16 | 0 |
| F4 Catalogs | M2.0, M2.1, M2.2 | 20 | 0 |
| F5 Pricing & snapshots | M3.1 | 4 | 0 |
| F6 Print jobs | M3.3, M3.5a, M3.5c | 40 | 1 (U-04) |
| F7 Dashboard list | M2.0, M3.4 | 13 | 1 (U-06) |
| F8 Images | M3.2, M3.5b | 17 | 1 (U-07) |
| F9 Signed image route | M3.2, M3.3 | 9 | 0 |
| F10 es-AR input parsing | M2.2, M3.5a, M4.2 | 10 | 0 |
| F11 Quotes & PDF | M3.1, M4.1, M4.2 | 26 | 0 |
| F12 Error display | M1.2a, all UI | 5 | 0 |
| F13 First run (D6) | M1.2a (M1.1c after D-1) | 10 | 3 (U-01, U-02, U-03) |
| F14 Automated UI tests (D3) | M1.1c, M1.2b, M3.5a, M4.2 | 6 | 0 |
| F15 Repository, process & tracker | M0.1, M4.2 | 8 | 0 |
| F16 Logging & privacy | M1.1a, M1.1c, M3.3, M4.1 | 3 | 0 |
| **Total** | | **211** | **7** |

These edges were checked for every feature: empty, maximum, duplicate, units/format, and permissions. The app has a
single role, so the permission cases are the session and signature checks: AC-AUTH-05/06/09/10/13/14/16,
AC-CLI-09 and AC-RTE-01/02/07.

## 5. Unresolvable cases (MVP)

Each case names the missing rule and gives a proposed default that the PM can adopt.

### Medium

| ID | Case (Given / When) | Missing rule | Proposed default |
| --- | --- | --- | --- |
| U-01 | `PRINTLOG_ADMIN_USER` and `PRINTLOG_PASSWORD` are written in `<PRINTLOG_HOME>/.env` (not in the process environment), `users` is empty → `uv run printlog` | D6 and §1.1 do not say where these two variables are read from. They are not in the §1.2 settings list or in the M0.1 `.env.example` content. `PRINTLOG_PASSWORD` is called an "environment variable" for the CLI, but if it becomes a `pydantic-settings` field it is also read from `.env`, which keeps a plaintext admin password on disk. This decides whether the README one-liner (D-2) or a `.env` edit is the documented first run, so it affects criterion 5. | Read both **only from the process environment**, like `PRINTLOG_HOME` (never from `.env`). List them in §1.2 as "first-run / CLI only", and in `.env.example` as a commented note with the one-liner. A value found only in `.env` is ignored, and the `create-admin` WARNING is logged as usual. |

### Low

| ID | Case (Given / When) | Missing rule | Proposed default |
| --- | --- | --- | --- |
| U-02 | `users` empty; only one of `PRINTLOG_ADMIN_USER` / `PRINTLOG_PASSWORD` is set → `uv run printlog` | §1.1 covers "both set" (create) and "not set" (log the command), but not a half-configured pair. | Treat it as not set: log the `create-admin` WARNING, naming the missing variable (never the value), and start. Do not exit. |
| U-03 | `PRINTLOG_HOME` or `.env` is not writable, and a secret is missing → `uv run printlog` | D6 says only "appends it to `.env` (creating the file)". | Exit `1` with one line naming the variable and the `.env` path (no traceback, no value). This is also the only case where a missing secret still exits `1` (see D-1). |
| U-04 | Job modal: a `printed_at` error (`printed_at_in_future`, `timezone_aware`) | `printed_at` is entered in **two** inputs (date and time, §5), and §1.1 shows a field error "inline below that field". The spec does not say which input shows it. | Show it under the **date** input, and mark the time input with the error state without repeating the text. |
| U-05 | `create-admin bob` (or the login form) with the password `"  secreto123  "` | §1.1 trims usernames but says nothing about passwords: are they trimmed, and does the 10-char rule count the spaces? | Never trim passwords (CLI, `PRINTLOG_PASSWORD`, login). The length rule counts every character. |
| U-06 | Open `/` for the first time, or reload the browser after choosing `FAILED` | §5 lists the filter values and says reloads after a save or delete keep the filter. It does not give the initial value or say whether a browser reload keeps it. | **Todos** on every page load. The filter is kept only across in-page reloads (save, delete, `not_found`). |
| U-07 | Edit modal of a job with saved image A: upload B (intent `replace`), then click **Quitar imagen** on the B preview | §1.1 defines **Quitar imagen** only "on the saved image" (→ `remove`). On a pending image it could go back to `keep` (A shown again) or move to `remove` (no image). | **Quitar imagen** always means "no image after **Guardar**": `remove` if the job has a saved image, otherwise no image. To get A back, the user clicks **Cancelar**. Add it to the intent-helper unit test (M3.5b). |

## 6. Scorecard (criteria 1–6)

"Today" counts only what is in the repository now: `README.md` (2 lines), `spec-v1.8.md`, three reviewer agents in
`.claude/agents/`, `_docs/scorecard.md`, and `_docs/spec-review/` (questions, decisions, round-1 reviews). There is
no code, no `AGENTS.md`, no CI, no `.github/`, and no tracker issues yet. "Projected" assumes the MVP (§1–§8, backlog
§10) is built as written, with D1–D7.

| # | Criterion (max) | Today | Projected | Evidence / reasoning | What the spec lacks for the maximum (or risk to it) |
| --- | --- | --- | --- | --- | --- |
| 1 | Problem description (2) | 1 | 2 | Today the README is one line. M0.1 fixes the minimum content: problem, features, expected behavior with the official example, quick start, test command, configuration, limitations and roadmap link. M4.2 adds screenshots. AC-DOC-01. | Nothing for the score. Two things lower the risk: the quick start should show the one-command path (D-2), and a one-line architecture note (D-2). |
| 2 | Product specification (2) | 1 | 2 | Today: a written spec with a backlog and acceptance criteria, but no public tracker. D4/M0.1 add one public issue per §10 task with its AC and cases, a Project board, issue/PR templates, `Closes #n`, implementer comments on issues and qa-engineer reviews on PRs. DoD item 10 requires it. AC-DOC-05/06. | Nothing for the score. Risk: after M0.1, AC live both in `_docs/spec/backlog.md` and in the issues. State which one wins when they differ (suggestion: the issue, with the PR updating `backlog.md` in the same change), so D5's "each topic once" holds. |
| 3 | Agent team (2) | 1 | 2 | Today three reviewer agents exist, but no document describes how they work together. M0.1 adds `_docs/agents.md` (role, inputs, outputs, tools, hand-off sequence) and the `implementer` and `qa-engineer` agent files, and §2 lists all five. AC-DOC-04. | Nothing. |
| 4 | Context management (2) | 0 | 2 | Today there is no `AGENTS.md`. M0.1 adds `AGENTS.md` with a project description and links to `_docs/spec/index.md`, `agents.md`, `process.md`, `task-template.md` and `lessons.md`, plus the modular `_docs/spec/` (D5). AC-DOC-02/03. | Nothing. `index.md` must list `scope.md` (§3 note). |
| 5 | Application (2) | 0 | 2 | The NiceGUI UI calls `services/`, which persist to SQLite through SQLAlchemy and Alembic. `uv run printlog` migrates, generates the secrets, and seeds or prompts for the admin (D6). AC-CFG-01, AC-RUN-01..10, AC-UIT-05. | **Fix D-1**: as written, the spec contradicts itself on the exact first-run case. Resolve U-01 so the documented one command is unambiguous. Risk: an evaluator who expects a separate frontend and REST backend may read "frontend talks to backend" strictly. The README architecture line (D-2) should show the browser ↔ server websocket and the service layer. |
| 6 | Testing (2) | 0 | 2 | Unit, integration (services and image route through `TestClient`), migration, and **frontend** tests (`tests/ui/`, NiceGUI `User` fixture, 5 tests, D3), all through `uv run pytest`, which CI runs on every PR and push to `main`. The DoD requires 100 % passing. AC-UIT-01..06, AC-DOC-07. | Risk: feasibility is only proven in the M1.1c smoke check, and the fallback is "the task stops for an owner decision". If the `User` fixture cannot load the module-level `app`, criterion 6 drops to 1. **Suggestion:** pre-agree the fallback now, so it does not block the schedule. For example, build the `ui.run_with` app in a factory used only by `tests/ui/`, or run `User` tests against a minimal NiceGUI app that mounts the same page functions. UI tests (3)–(5) land in M3.5a and M4.2, after both checkpoints, but none of cuts A–C removes them. Keep it that way. |
| | **Total (12)** | **3** | **12** | | |

### Path to the target (12/12)

The projection already reaches the target. To keep it safe:

1. **Before M1.1c:** fix D-1 (the four stale "missing secret exits 1" texts, the M1.1c test, and moving the secret
   generation into M1.1c). This is the only item that would make a correct implementation fail its own tests.
2. **In M0.1:** README quick start with the one-command path and an architecture line (D-2), and adopt the U-01
   default in §1.2 and `.env.example`.
3. **Before M1.1c:** agree a fallback for the `User`-fixture feasibility gate (criterion 6 risk).
4. Adopt the defaults of U-02..U-07 (one line each) so that their cases can join `acceptance-cases.md` in round 3.
   Then fix D-3.

Round: 2
Unresolvable cases (MVP): 7
Projected score: 12/12 (target 12)
File: _docs/spec-review/round-2/acceptance.md
