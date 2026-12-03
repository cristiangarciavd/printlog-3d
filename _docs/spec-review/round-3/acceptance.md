# Acceptance review — round 3

- **Spec:** `spec-v1.8.md` (single file at the repo root; the `_docs/spec/` split happens in M0.1, decision D5)
- **Owner decisions:** `_docs/spec-review/decisions.md` (D1–D8)
- **Criteria:** `_docs/scorecard.md`. Scope from the orchestrator: **MVP, criteria 1–6, max 12; target 12/12** (D1).
  Criteria 7–12 are post-MVP (D1, D2). They are not scored and are not findings.
- **Compared with:** `_docs/spec-review/round-2/acceptance.md` (7 unresolvable cases U-01..U-07, defects D-1..D-3)
- **Resolvable cases written to:** `_docs/spec/acceptance-cases.md` (overwritten). Earlier IDs are kept, and new
  cases are marked *(r3)*. Every row is re-mapped to the current §10 task names.

## 1. Summary

| | Count |
| --- | --- |
| MVP features covered | 16 (same as round 2) |
| Resolvable cases | 230 (round 2: 211; +19 new) |
| Unresolvable cases (MVP) | **3** (all low); round 2: 7 |
| Round-2 unresolvable cases closed | 7 / 7 |
| Round-2 spec defects fixed | 3 / 3 (D-1 high, D-2 medium, D-3 low) |
| New spec defects | 2 (both low) |
| Score today | 3 / 12 |
| Projected score (MVP as written, with D1–D8) | **12 / 12** |
| Target | 12 / 12 |

The spec now has a rule for every round-2 unresolvable case, and each one has become a resolvable case. The high
defect of round 2 (D-1: "missing secret exits 1" against D6) is fixed in all four places, and secret generation has
moved into M1.1c, where `run()` is built. Three new low-severity gaps remain, and none of them affects the score: how
the missing-glyph WARNING counts glyphs, which check wins on the image route when the id is non-numeric and the
signature is missing, and whether the half-configured admin WARNING fires when users already exist.

## 2. Round-2 unresolvable cases: status

| R2 ID | Rule now in the spec | New case(s) |
| --- | --- | --- |
| U-01 admin variables in `.env` | §1.1 and §1.2: `PRINTLOG_ADMIN_USER`/`PRINTLOG_PASSWORD` are read **only from the process environment**, and `.env.example` lists them as comments | AC-RUN-11, AC-RUN-14, AC-DOC-09 |
| U-02 only one admin variable set | §1.1: one WARNING naming the missing variable plus the `create-admin` hint; the app continues | AC-RUN-12 |
| U-03 `.env` not writable | §1.1: exit `1`, one line naming the file and the variable, no traceback | AC-RUN-13 |
| U-04 where `printed_at` errors are shown | §5: below the **date** input; the time input only gets the error state | AC-JOB-41 |
| U-05 passwords and spaces | §1.1: passwords are never trimmed (CLI, `PRINTLOG_PASSWORD`, login), and every character counts | AC-CLI-13, AC-AUTH-17 |
| U-06 initial filter / browser reload | §5: **Todos** on every page load; the filter is kept only across in-page reloads | AC-DSH-14 |
| U-07 **Quitar imagen** on a pending image | §1.1: always "no image after **Guardar**" (`remove` if a saved image exists); M3.5b test names it | AC-IMG-18 |

## 3. Round-2 defects: status

| R2 defect | Status | Evidence |
| --- | --- | --- |
| D-1 (high) "missing secret exits 1" | Fixed | §1.1 *App lifecycle* (line 18, "set **but** shorter than 32"), §7 *Configuration* (line 578, 31-char `STORAGE_SECRET`), M1.1c *Tests* (line 757), DoD item 1 (line 652). Secret generation moved into M1.1c (line 756); admin seeding stays in M1.2a (line 769). |
| D-2 (medium) README quick start predates D6 | Fixed | M0.1 (line 710): architecture line, bash and PowerShell one-liners around `uv run printlog`, updated in M1.2a. |
| D-3 (low) UI tests still listed as cut in §10 | Fixed | §10 line 681 strikes it through with "(restored as a small suite by decision D3, §7)". |

The round-2 scorecard risks are also closed:
- **Criterion 2:** `backlog.md` is normative, and a PR that changes acceptance criteria also updates the issue,
  which the qa-engineer checks (M0.1 line 720).
- **Criterion 6:** a fallback for the `User` fixture is defined: `tests.run_all`, two pytest processes behind one
  command (§7 line 603).

## 4. New spec defects (fixable by the PM, no owner question)

### N-1 (low): `register_pages()` lives in a module missing from the §2 tree

§1.1 *App lifecycle* (line 18) says pages are registered by "an idempotent `ui.pages.register_pages()`". §2 has no
`src/printlog/ui/pages.py`, and the name `ui.pages` can be misread as NiceGUI's `ui` namespace. The §7 fallback runs
`uv run python -m tests.run_all`, which also needs `tests/__init__.py` and `tests/run_all.py`, and neither is in the
tree.

**Fix:**
- Write the name in full: `printlog.ui.pages.register_pages()`.
- Add `ui/pages.py` to §2.
- Add a note in §7 that applying the fallback also adds `tests/__init__.py` and `tests/run_all.py`.

### N-2 (low): the README quick start is updated in M1.2a, but secrets now ship in M1.1c

M0.1 (line 710) says the quick start is "updated in `M1.2a` when D6 ships". After the D-1 fix, the secrets half of D6
ships in M1.1c. Between M1.1c and M1.2a the README can describe the first run incorrectly. The window is small, but
the README is what criterion 5 is scored on.

**Fix:** "updated in `M1.1c` (secrets) and `M1.2a` (admin seeding)". AC-DOC-01 already names both tasks.

*Note (not a defect):* AC-RTE-06 and §7 "`exp` is stable within the same UTC day" hold only when
`SESSION_EXPIRE_MINUTES` is a multiple of 1440. The test should pin the default (`1440`), as AC-RTE-06 and AC-RTE-10
do. Otherwise "stable within the day" fails for values such as `60`. The rule itself ("first UTC midnight
**after**", strict) is resolvable: AC-RTE-10.

## 5. Cases per feature

| Feature | Tasks | Resolvable | New in r3 | Unresolvable |
| --- | --- | --- | --- | --- |
| F1 Startup & configuration | M1.1a, M1.1c | 12 | 0 | 0 |
| F2 CLI user management | M1.2a | 14 | 2 | 0 |
| F3 Login, session & access | M1.2b, M2.2 | 17 | 1 | 0 |
| F4 Catalogs | M2.0, M2.1, M2.2 | 20 | 0 | 0 |
| F5 Pricing & snapshots | M3.1, M3.3a | 4 | 0 | 0 |
| F6 Print jobs | M3.3a, M3.5a, M3.5c | 42 | 2 | 0 |
| F7 Dashboard list | M1.2b, M2.0, M3.3a, M3.4 | 14 | 1 | 0 |
| F8 Images | M3.2, M3.5b | 18 | 1 | 0 |
| F9 Signed image route | M3.2, M3.3b | 10 | 1 | 1 (U-02) |
| F10 es-AR input parsing | M2.2, M3.5a, M4.2 | 10 | 0 | 0 |
| F11 Quotes & PDF | M3.1, M4.1, M4.2 | 28 | 2 | 1 (U-01) |
| F12 Error display | M1.2a, all UI | 5 | 0 | 0 |
| F13 First run (D6) | M1.1c, M1.2a | 14 | 4 | 1 (U-03) |
| F14 Automated UI tests (D3) | M1.1c, M1.2b, M3.4, M3.5a, M4.2 | 8 | 2 | 0 |
| F15 Repository, process & tracker | M0.1, M4.2, every task | 10 | 2 | 0 |
| F16 Logging & privacy | M1.1a, M1.1c, M1.2b, M3.3a, M4.1 | 4 | 1 | 0 |
| **Total** | | **230** | **19** | **3** |

**Task re-mapping applied to existing cases.** Round-2 rows pointed at tasks that have since been renamed or moved,
so they would have been copied into the wrong issue:
- `M3.3` was split into `M3.3a` (job service: AC-PRC-01, AC-JOB-*, AC-DSH-01..03) and `M3.3b` (route: AC-RTE-*).
- The header moved to `M1.2b` (AC-DSH-11).
- UI test (3) moved to `M3.4` (AC-UIT-04).
- The secrets part of the first run moved to `M1.1c` (AC-CFG-03, AC-RUN-01..05).
- The log-privacy helper is created in `M1.2b`, with cases in M1.2b, M3.3a and M4.1 (AC-LOG-01).
- AC-UIT-01 now names the defined fallback instead of "stop for an owner decision".
- AC-RTE-08 drops the non-numeric-id case, which is now U-02.

**Edges checked for every feature:** empty, maximum, duplicate, units/format, and permissions. The app has a single
role, so the permission cases are the session and signature checks: AC-AUTH-05/06/09/10/13/14/16/17, AC-CLI-09/14,
AC-RTE-01/02/07/10, and AC-UIT-07.

## 6. Unresolvable cases (MVP)

All three are low. Each one names the missing rule and gives a default the PM can adopt in one line.

| ID | Case (Given / When) | Missing rule | Proposed default |
| --- | --- | --- | --- |
| U-01 | Job #7 with part name `"🙂🙂 中"` → generate its quote PDF; assert the `pdf_generator` WARNING | §1.1 *Missing glyphs* requires a WARNING "with `job_id` and the **count** of missing glyphs". It does not say whether that count is distinct characters (`2`) or occurrences (`3`). It does not say how the count is obtained: the `fpdf` logger is set to `ERROR`, so fpdf2's own warning is never emitted and cannot be counted. It also does not say whether the WARNING is logged when the count is `0`. A test cannot assert the number. | Before writing, `pdf_generator` counts the **distinct** code points in the PDF's text that the loaded DejaVu font has no glyph for (fpdf2's loaded-font cmap; fontTools is already a transitive dependency of fpdf2, but no direct import is needed). It logs one WARNING per PDF only when the count is `> 0`. The test expects `count=2` for the case above. AC-LOG-04 already covers everything except the number. |
| U-02 | `GET /api/v1/jobs/abc/image` with no `v`/`exp`/`sig` (the exact request §7 says the integration tests cover) | §6 maps "non-numeric `id`" → `404` and "missing `v`/`exp`/`sig`" → `401`, with no precedence. The parenthetical on job lookup ("if the signature is valid") says that **numeric** ids are checked for signature before lookup, but nothing says this for non-numeric ids. | Fix the order: (1) non-numeric `id` → `404`; (2) missing or malformed `v`/`exp`/`sig`, or a bad or expired signature → `401`; (3) job not found, no image, non-current `v`, or file missing → `404`. State the expected code (`404`) next to the §7 test. |
| U-03 | `users` already has `ana`; the shell still has `PRINTLOG_PASSWORD` exported from an earlier non-interactive `set-password` (`PRINTLOG_ADMIN_USER` unset) → `uv run printlog` | §1.1 says "if only one of them is set, `run()` logs one WARNING … plus the `create-admin` hint". That sentence has no condition on the users table. The earlier sentence "Both are no-ops when secrets or users already exist" suggests no WARNING, so the two can be read either way, and a test author has to pick one. | The half-configured WARNING, like all admin seeding, runs only when `users` is empty. With users present, the admin variables are ignored silently. |

## 7. Scorecard (criteria 1–6)

**Today.** The repository has `README.md` (2 lines), `LICENSE`, `.gitignore`, `spec-v1.8.md`, three reviewer agents
in `.claude/agents/`, `_docs/scorecard.md`, `_docs/spec-review/` (rounds 1–2, questions, decisions) and
`_docs/spec/acceptance-cases.md`. There is no code, no `AGENTS.md`, no CI, no `.github/`, and no tracker issues.
Nothing that affects the score changed since round 2.

**Projected** assumes the MVP (§1–§8, backlog §10) is built as written, with D1–D8.

| # | Criterion (max) | Today | Projected | Evidence / reasoning | What the spec lacks for the maximum (or risk to it) |
| --- | --- | --- | --- | --- | --- |
| 1 | Problem description (2) | 1 | 2 | M0.1 fixes the README content: problem, features, expected behavior with the official example, an architecture line, quick-start one-liners, test command, configuration, limitations, and roadmap. M4.2 adds screenshots. AC-DOC-01. | Nothing. N-2 keeps the quick start accurate between M1.1c and M1.2a. |
| 2 | Product specification (2) | 1 | 2 | Written spec plus D4: a public repo with one issue per §10 task created by a committed script. Each issue has AC and links to cases. Project board, templates, `Closes #n`, implementer comments, qa-engineer reviews, and the issue-sync rule. M4.2 requires tracker evidence in the DoD table. AC-DOC-05/06/10. | Nothing in the spec. The score depends on execution: the evidence (comments, PR links) only exists if agents actually use `gh` on every task. M4.2 checks it at closeout. |
| 3 | Agent team (2) | 1 | 2 | `_docs/agents.md`: roles, inputs, outputs, tools (`gh`), and the hand-off order, plus five agent files (§2, M0.1). AC-DOC-04. | Nothing. |
| 4 | Context management (2) | 0 | 2 | `AGENTS.md` (description, commands, rules, map, links), plus modular `_docs/spec/` with `index.md` (D5, M0.1). AC-DOC-02/03. | Nothing. |
| 5 | Application (2) | 0 | 2 | Browser ↔ NiceGUI (websocket) ↔ `services/` ↔ SQLAlchemy/Alembic ↔ SQLite. `uv run printlog` alone migrates, generates the secrets, and seeds the admin or logs the command (D6). The contradiction from round 2 is gone. AC-CFG-01, AC-RUN-01..14, AC-UIT-05. | Nothing. Residual interpretation risk: there is no separate REST backend. The README architecture line (M0.1) addresses it. |
| 6 | Testing (2) | 0 | 2 | Unit, integration (services and image route via `TestClient`), migration, and frontend tests (`tests/ui/`, `User` fixture, 5 tests, D3). All run with one command and in CI on every PR. A fallback command is defined if the two harnesses cannot share a process. AC-UIT-01..08, AC-DOC-07. | Residual risk: the fallback covers "cannot share one process". It does not cover "the `User` fixture cannot drive the module-level `ui.run_with` app at all". §1.1 mitigates this with middleware on NiceGUI's app and an idempotent `register_pages()`, and the M1.1c smoke check runs before any UI test is written. None of cuts A–C removes UI tests; keep it that way. |
| | **Total (12)** | **3** | **12** | | |

### Path to the target (12/12)

The projection reaches the target, and none of the open items changes it. To keep it safe:

1. Adopt the defaults for U-01..U-03 (one line each). Their cases can then join `acceptance-cases.md`.
2. Fix N-1 (name and place `printlog.ui.pages`; list the fallback files) and N-2 (README updated in M1.1c too).
3. At M4.2, verify tracker evidence on every issue before claiming criterion 2. Nothing in the spec is missing, but
   the evidence only exists if the process is followed.

Round: 3
Unresolvable cases (MVP): 3
Projected score: 12/12 (target 12)
File: _docs/spec-review/round-3/acceptance.md
