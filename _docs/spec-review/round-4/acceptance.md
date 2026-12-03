# Acceptance review — round 4

- **Spec:** `spec-v1.8.md` (single file at the repo root; the `_docs/spec/` split happens in M0.1, decision D5)
- **Owner decisions:** `_docs/spec-review/decisions.md` (D1–D8)
- **Criteria:** `_docs/scorecard.md`. Scope from the orchestrator: **MVP, criteria 1–6, max 12; target 12/12** (D1).
  Criteria 7–12 are post-MVP (D1, D2). They are not scored and are not findings.
- **Compared with:** `_docs/spec-review/round-3/acceptance.md` (3 unresolvable cases U-01..U-03, defects N-1, N-2)
- **Resolvable cases written to:** `_docs/spec/acceptance-cases.md` (overwritten). Earlier IDs are kept; new cases
  are marked *(r4)*.

## 1. Summary

| | Count |
| --- | --- |
| MVP features covered | 17 (round 3: 16; new F17 data layer) |
| Resolvable cases | 248 (round 3: 230; +18 new) |
| Unresolvable cases (MVP) | **1** (low); round 3: 3 |
| Round-3 unresolvable cases closed | 3 / 3 |
| Round-3 defects fixed | 1 / 2 (N-1 fixed; N-2 still open, low) |
| New spec defects | 2 (both low) |
| Case-list defect found and fixed in this round | 1 (M1.1b had no case rows; medium for the tracker script) |
| Score today | 3 / 12 |
| Projected score (MVP as written, with D1–D8) | **12 / 12** |
| Target | 12 / 12 |

All three round-3 unresolvable cases now have rules in the spec, and each has become a resolvable case. One new
low-severity unresolvable case was found: what counts as a "non-numeric" `id` on the image route. Two new low spec
defects remain, and one round-3 defect (README update timing) is still open. None of them changes the projected
score.

The most useful finding this round is about the case list itself, not the spec. `scripts/create_issues.py` "fails
if a task ID has no row in `acceptance-cases.md`" (M0.1, line 727), and the round-3 list had **no row for M1.1b**.
The M0.1 issue script would have failed on its first run. This round adds section F17 (9 cases: AC-DB-01..05 for
M1.1b, AC-DB-06..09 for M1.1a), and AC-DOC-11 checks that all 19 task IDs have rows.

## 2. Round-3 unresolvable cases: status

| R3 ID | Rule now in the spec | New case(s) |
| --- | --- | --- |
| U-01 missing-glyph count | §1.1 *Missing glyphs* (line 73): the count is the number of **distinct** code points in the PDF's text that the loaded DejaVu font has no glyph for, read through fpdf2's font object; logged only when `> 0`; the `fpdf` logger is set to `ERROR` in `pdf_generator.py` at import; example `"🙂🙂 中"` → `count=2` | AC-LOG-05, AC-LOG-06 |
| U-02 image-route check order | §6 *Parameter parsing* (line 529): (1) non-numeric `id` → `404`; (2) missing/malformed `v`/`exp`/`sig` or a bad/expired signature → `401`; (3) not found, no image, non-current `v`, missing file → `404`; the §7 test for `/api/v1/jobs/abc/image` expects `404` | AC-RTE-11, AC-RTE-12 |
| U-03 half-configured admin with existing users | §1.1 (line 16): "When users already exist, admin seeding (including both warnings) is skipped entirely and the two variables are ignored." | AC-RUN-15 |

## 3. Round-3 defects: status

| R3 defect | Status | Evidence |
| --- | --- | --- |
| N-1 `register_pages()` not in §2; fallback files missing | **Fixed** | §1.1 line 18 names one idempotent `register_ui()` in `printlog/ui/pages.py`, which registers pages and the auth middleware; §2 lists `ui/pages.py`, `tests/helpers.py`, `tests/run_all.py`, `tests/ui/conftest.py`; §7 line 609 sets `pythonpath = ["."]` and states that there is no `tests/__init__.py`. AC-UIT-07 now uses the new name. |
| N-2 README quick start updated in M1.2a, but secrets ship in M1.1c | **Open (low)** | M0.1 (line 717) still says "updated in `M1.2a` when D6 ships"; M1.1c's acceptance criteria (lines 757–764) do not mention the README. Fix as in round 3: "updated in `M1.1c` (secrets) and `M1.2a` (admin seeding)", plus one bullet in M1.1c. |

## 4. New findings

### C-1 (medium, case list; fixed here): M1.1b had no acceptance-case rows

M0.1 requires `scripts/create_issues.py` to fail when a §10 task ID has no row in `acceptance-cases.md`, matching the
exact ID. In the round-3 list every task except **M1.1b** had at least one row. The M1.1b work (models, initial
migration, migration test, `grams_used` round-trip, 204-character label) was only covered by §7 text, not by cases.

**Fixed in this round:** new section F17 with AC-DB-01..05 (M1.1b) and AC-DB-06..09 (M1.1a). AC-DOC-11 asserts that
the script finds all 19 task IDs, and AC-DOC-12 asserts exact-ID matching (`M3.3a` vs `M3.3b`). No spec change is
needed. The PM should keep this check in mind whenever a task is added or split.

### N-3 (low, new): no `tests/__init__.py` plus three test folders can make collection fail on duplicate file names

§7 (line 609) chooses `pythonpath = ["."]` and **no** `tests/__init__.py`. Under pytest's default `prepend` import
mode, test modules in folders without `__init__.py` are imported by their base name. Two files with the same name
in different folders (likely here: for example `test_print_job.py` in both `tests/unit/` and `tests/integration/`)
stop collection with "import file mismatch". That turns CI red (criterion 6) the first time it happens. It is
easy to fix but costs time to diagnose.

**Fix (one line, pick one):**
- add `addopts = "--import-mode=importlib"` to `[tool.pytest.ini_options]`. This still works with
  `pythonpath = ["."]` for `tests.helpers`. Or
- add a rule to `AGENTS.md`: "test file names are unique across `tests/`".

### N-4 (low, new): the missing-glyph example assumes `🙂` has no glyph in DejaVu Sans

§1.1 line 73 uses `"🙂🙂 中"` → `count=2`. That holds only if the bundled DejaVu Sans has no glyph for U+1F642. DejaVu
Sans covers part of the Emoticons block, and this review did not confirm U+1F642 against the TTF that M4.1 will
commit. If the font has the glyph, the example (and AC-LOG-04/05, AC-QTE-17, the emoji marker of AC-LOG-01) gives
`count=1`, and the "emoji" case tests nothing.

**Fix:** in M4.1, check the chosen characters against the bundled font's character map and record the result in
`_docs/lessons.md`. If `🙂` has a glyph, use an emoji encoded after DejaVu's last release (e.g. U+1F9D9) together with
`中`. AC-LOG-05 already makes the test assert this precondition first, so the test cannot pass for the wrong
reason.

*Note (not a defect, carried from round 3):* "`exp` is stable within the same UTC day" (§7 line 591) holds only when
`SESSION_EXPIRE_MINUTES` is a multiple of 1440. AC-RTE-06 and AC-RTE-10 pin `1440`.

## 5. Cases per feature

| Feature | Tasks | Resolvable | New in r4 | Unresolvable |
| --- | --- | --- | --- | --- |
| F1 Startup & configuration | M1.1a, M1.1c | 12 | 0 | 0 |
| F2 CLI user management | M1.2a | 14 | 0 | 0 |
| F3 Login, session & access | M1.2b, M2.2 | 17 | 0 | 0 |
| F4 Catalogs | M2.0, M2.1, M2.2 | 20 | 0 | 0 |
| F5 Pricing & snapshots | M3.1, M3.3a | 4 | 0 | 0 |
| F6 Print jobs | M3.3a, M3.5a, M3.5c | 42 | 0 | 0 |
| F7 Dashboard list | M1.2b, M2.0, M3.3a, M3.4 | 14 | 0 | 0 |
| F8 Images | M3.2, M3.5b | 18 | 0 | 0 |
| F9 Signed image route | M3.2, M3.3b | 12 | 2 | 1 (U-01) |
| F10 es-AR input parsing | M2.2, M3.5a, M4.2 | 10 | 0 | 0 |
| F11 Quotes & PDF | M3.1, M4.1, M4.2 | 28 | 0 | 0 |
| F12 Error display | M1.2a, all UI | 5 | 0 | 0 |
| F13 First run (D6) | M0.1, M1.1c, M1.2a | 15 | 1 | 0 |
| F14 Automated UI tests (D3) | M1.1c, M1.2b, M3.4, M3.5a, M4.2 | 10 | 2 | 0 |
| F15 Repository, process & tracker | M0.1, M4.2, every task | 12 | 2 | 0 |
| F16 Logging & privacy | M1.1a, M1.1c, M1.2b, M3.3a, M4.1 | 6 | 2 | 0 |
| F17 Data layer, models & migration | M1.1a, M1.1b | 9 | 9 | 0 |
| **Total** | | **248** | **18** | **1** |

**Other edits to existing rows:**
- AC-UIT-07: `register_pages()` → `register_ui()` in `printlog/ui/pages.py`, called by the autouse fixture in
  `tests/ui/conftest.py`.
- AC-AUTH-14: points to UI test (2b) (AC-UIT-09). §7 line 572 moved the stale-`token_version` case out of the
  `TestClient` middleware tests, because login runs over the websocket.
- AC-UIT-03: names the three header texts (M1.2b asserts them).
- AC-DOC-05 names `scripts/create_issues.py`, and AC-DOC-08 names the M1.1c PR-branch Windows run.

**Edges checked for every feature:** empty, maximum, duplicate, units/format, and permissions. The app has a single
role, so the permission cases are the session and signature checks: AC-AUTH-05/06/09/10/13/14/16/17,
AC-CLI-09/14, AC-RTE-01/02/07/10/11/12, AC-UIT-07/09.

**Task coverage check** (rows whose Task cell contains the exact ID; a row tagged with several tasks counts for
each): every §10 task ID has at least one row (19/19). M0.1 11, M1.1a 10, M1.1b 5, M1.1c 18, M1.2a 26, M1.2b 23,
M2.0 5, M2.1 12, M2.2 15, M3.1 8, M3.2 12, M3.3a 35, M3.3b 10, M3.4 14, M3.5a 24, M3.5b 10, M3.5c 2, M4.1 24,
M4.2 14.

## 6. Unresolvable cases (MVP)

| ID | Case (Given / When) | Missing rule | Proposed default |
| --- | --- | --- | --- |
| U-01 (low) | No session → `GET /api/v1/jobs/-1/image`, `/api/v1/jobs/+7/image`, `/api/v1/jobs/١٢/image` (Arabic-Indic digits), each without a signature | §6 check 1 says a "non-numeric `id`" → `404`, and check 2 says a missing signature → `401`. It does not define "numeric". `str.isdigit()` and `int()` accept `"١٢"`, and `int()` also accepts `"-1"`, `"+7"`, and `" 7"`, so these go to check 2 (`401`). An ASCII pattern sends them to check 1 (`404`). A test author has to pick one. §5 already prefers `[0-9]` over `\d` for this reason. | "Numeric" means `^[0-9]+$` (ASCII), parsed with `int()`, and the signature message uses that integer. So `-1`, `+7`, and `١٢` → `404`, and `007` is numeric (job `7`). Add the three inputs to the §6 integration test next to `abc`. One line in §6. |

## 7. Scorecard (criteria 1–6)

**Today.** The repository is unchanged in any way that affects the score. It has `README.md` (2 lines), `LICENSE`,
`.gitignore`, `spec-v1.8.md`, three reviewer agents in `.claude/agents/`, `_docs/scorecard.md`, `_docs/spec-review/`
(rounds 1–3, questions, decisions), and `_docs/spec/acceptance-cases.md`. There is no code, `AGENTS.md`, CI,
`.github/`, or tracker issue.

**Projected** assumes the MVP (§1–§8, backlog §10) is built as written, with D1–D8.

| # | Criterion (max) | Today | Projected | Evidence / reasoning | What the spec lacks for the maximum (or risk to it) |
| --- | --- | --- | --- | --- | --- |
| 1 | Problem description (2) | 1 | 2 | M0.1 fixes the README content: problem, features, expected behavior with the official example, architecture line, bash/PowerShell quick start, test command, configuration, limitations, roadmap. M4.2 adds screenshots. AC-DOC-01, AC-RUN-10. | Nothing for the score. N-2 (README timing between M1.1c and M1.2a) is a short accuracy window. |
| 2 | Product specification (2) | 1 | 2 | Written spec, plus D4: public repo, one issue per §10 task created by a committed script with exact-ID case matching, issue/PR templates, `Closes #n`, implementer comments, qa-engineer reviews, issue-sync rule, and tracker evidence checked in M4.2. AC-DOC-05/06/10/11/12. | Nothing in the spec. C-1 (fixed in the case list) would have broken the issue script in M0.1. The score still depends on execution: the evidence exists only if agents use `gh` on every task. |
| 3 | Agent team (2) | 1 | 2 | `_docs/agents.md` (roles, inputs, outputs, tools, hand-off order) plus five agent files (§2, M0.1). AC-DOC-04. | Nothing. |
| 4 | Context management (2) | 0 | 2 | `AGENTS.md` (description, commands, rules, map, links) plus the modular `_docs/spec/` with `index.md` (D5, M0.1). AC-DOC-02/03. | Nothing. |
| 5 | Application (2) | 0 | 2 | Browser ↔ NiceGUI (websocket) ↔ `services/` ↔ SQLAlchemy/Alembic ↔ SQLite. `uv run printlog` alone migrates, generates secrets, and seeds the admin or logs the command (D6); seeding rules are now complete (AC-RUN-15). AC-CFG-01, AC-RUN-01..15, AC-DB-01, AC-UIT-05. | Nothing. Residual interpretation risk: there is no separate REST backend; the README architecture line (M0.1) explains it. |
| 6 | Testing (2) | 0 | 2 | Unit, integration (services and image route via `TestClient`), migration, and frontend tests (`tests/ui/`, `User` fixture, 5 tests plus 2b, D3), all under one command and in CI on every PR. The re-registration seam (`register_ui()` + autouse fixture) is proven by two `User` tests in the M1.1c smoke check (AC-UIT-10), with a defined fallback. AC-UIT-01..10, AC-DOC-07. | Fix N-3 (`--import-mode=importlib` or unique test file names) so collection cannot break on duplicate names. Residual risk from round 3 is lower now that the smoke check exercises the per-test reset. None of cuts A–C removes UI tests. |
| | **Total (12)** | **3** | **12** | | |

### Path to the target (12/12)

The projection reaches the target. To keep it safe:

1. Adopt the U-01 default (one line in §6).
2. Fix N-2 (README updated in M1.1c too), N-3 (pytest import mode or unique test names), and N-4 (verify the emoji
   against the bundled font in M4.1).
3. Keep `acceptance-cases.md` covering every §10 task ID whenever a task is added or split (AC-DOC-11).
4. At M4.2, verify tracker evidence on every issue before claiming criterion 2.

Round: 4
Unresolvable cases (MVP): 1
Projected score: 12/12 (target 12)
File: _docs/spec-review/round-4/acceptance.md
