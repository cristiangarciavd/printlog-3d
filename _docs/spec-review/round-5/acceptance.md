# Acceptance review — round 5

- **Spec:** `spec-v1.8.md` (single file at the repo root; the `_docs/spec/` split happens in M0.1, decision D5)
- **Owner decisions:** `_docs/spec-review/decisions.md` (D1–D9)
- **Criteria:** `_docs/scorecard.md`. Scope from the orchestrator: **MVP, criteria 1–6, max 12; target 12/12** (D1).
  Criteria 7–12 are post-MVP (D1, D2). They are not scored and are not findings.
- **Compared with:** `_docs/spec-review/round-4/acceptance.md` (1 unresolvable case U-01; defects N-2, N-3, N-4)
- **Resolvable cases written to:** `_docs/spec/acceptance-cases.md` (overwritten). Earlier IDs are kept; new cases
  are marked *(r5)*.

## 1. Summary

| | Count |
| --- | --- |
| MVP features covered | 17 (unchanged) |
| Resolvable cases | 257 (round 4: 248; +9 new) |
| Unresolvable cases (MVP) | **0** (round 4: 1) |
| Round-4 unresolvable cases closed | 1 / 1 |
| Round-4 defects fixed | 3 / 3 (N-2, N-3, N-4) |
| New spec defects | 2 (both low) |
| Score today | 3 / 12 |
| Projected score (MVP as written, with D1–D9) | **12 / 12** |
| Target | 12 / 12 |

The round-4 unresolvable case U-01 (what counts as a numeric image `id`) now has a rule in §6, so it has become two
resolvable cases. All three round-4 defects are fixed. This round found no new unresolvable case. It found two new
low defects, both about wording. One is a dependency list that was not updated for D9. The other is a BOM rule that
names only one of the two `.env` readers. Neither changes the projected score.

## 2. Round-4 unresolvable case: status

| R4 ID | Rule now in the spec | New case(s) |
| --- | --- | --- |
| U-01 numeric image `id` | §6 *Parameter parsing* (line 529): "(1) an `id` that does not match `^[0-9]+$` (ASCII digits only; parsed with `int()`) → `404`". Changelog r4 (line 1043): "image-route `id` is numeric only if it matches `^[0-9]+$`". | AC-RTE-13 (`-1`, `+7`, `١٢`, `" 7"`, `7.0` → `404` without a signature), AC-RTE-14 (`007` is job 7: `200` with job 7's valid signature, `401` without one) |

*Interpretation note on AC-RTE-14 (not counted as unresolvable).* §6 says the `id` is "parsed with `int()`", and
§1.1 builds the signature from the integer `job_id`. The natural reading is that verification uses the parsed
integer, so `007` gives `200`. The round-4 proposal also said "the signature message uses that integer", but that
part was not copied into §6. If the owner wants no room for doubt, add those five words to §6. A test written as
AC-RTE-14 will catch the other implementation either way.

## 3. Round-4 defects: status

| R4 defect | Status | Evidence |
| --- | --- | --- |
| N-2 README quick start only updated in M1.2a | **Fixed** | M1.1c AC (line 764): "the `README.md` quick start notes that secrets are generated on first run (the admin part is added in `M1.2a`)". M0.1 (line 717) still only names `M1.2a`, which is cosmetic now that M1.1c owns the secrets note. AC-DOC-01 is now tagged `M1.1c` too. |
| N-3 duplicate test file names break collection | **Fixed** | §7 (line 609): `addopts = "--import-mode=importlib"` with `pythonpath = ["."]`, set in M0.1. New case AC-DOC-13. |
| N-4 emoji might have a glyph in DejaVu Sans | **Fixed** | M4.1 AC (line 927): the count test "first checks that the bundled DejaVu font lacks both code points". AC-LOG-05 already asserted this. |

## 4. New findings

### N-5 (low): the dependency lists and §7 *UI tests* were not updated for D9

D9 allows `pytest-asyncio` as a test-only dependency, and §7 *Test Database* (line 542) records it. Three other
places still contradict it:

- Header line 5, *Target Stack*: "(dev: `pytest`, `httpx`, `pytest-mock`, `pypdf`) … This list is closed: any new
  dependency requires explicit approval". `pytest-asyncio` is not on the list. After the D5 split, this line is the
  one that `AGENTS.md`'s closed-dependency rule points to.
- §7 *UI tests* (line 609): "NiceGUI's `User` fixture (`nicegui.testing`, plugin `nicegui.testing.user_plugin`;
  **no new dependency**)".
- §7 does not say which marker the `User` tests use. Line 542 says "Async tests use `@pytest.mark.anyio`". Under
  `asyncio_mode = "strict"`, the `User` tests have to opt in to pytest-asyncio (e.g., `@pytest.mark.asyncio` or a
  `pytestmark` in `tests/ui/`). A test author who follows line 542 literally would mark them `anyio`, and they could
  fail in a way that is hard to diagnose.

**Risk:** an implementer or qa-engineer who follows the closed list could reject the M1.1c PR that adds
`pytest-asyncio`, or mark the UI tests the wrong way. That costs time on criterion 6. It does not lower the projected
score.

**Fix (three short edits):** add `pytest-asyncio` (test-only, D9) to the header's dev list. Replace "no new
dependency" in §7 *UI tests* with "`pytest-asyncio` as a dev dependency, D9". Add one sentence to §7: "tests in
`tests/ui/` opt in to pytest-asyncio (marker recorded by the M1.1c smoke check); every other async test uses
`@pytest.mark.anyio`". AC-UIT-11 covers the outcome.

### N-6 (low): the BOM rule names only `run()`'s reader, not the settings loader

§1.1 line 16: "appending first adds a newline if the file does not end with one, keeps the file's existing line
endings, and ignores a leading UTF-8 BOM when reading". As written, this applies to the code in `run()` that decides
whether a secret is missing. `get_settings()` reads the same file through `pydantic-settings`, which by default does
not strip a BOM (its `env_file_encoding` defaults to the platform encoding). If the first line of a BOM file is
`SECRET_KEY=…`:

- `run()` sees the key and does not generate it;
- the settings loader sees a key named `﻿SECRET_KEY` (or `ï»¿SECRET_KEY` under cp1252 on Windows) and treats
  `SECRET_KEY` as missing.

The two readers then disagree. The likely result is a startup error or a crash after the "no generation" decision.
Windows editors can save `.env` files with a BOM, and the owner works on Windows (§7 manual Windows runs), so this is
a realistic first-run failure for criterion 5.

The expected outcome is clear from the intent ("the BOM is ignored"), so AC-RUN-17 is written as a resolvable case.
It will fail unless both readers handle the BOM.

**Fix (one line in §1.2):** "`.env` is read with `env_file_encoding="utf-8-sig"`, so a leading BOM is ignored by
both the settings loader and `run()`." AC-RUN-17 is the test.

*Note (not a defect, carried from rounds 3–4):* "`exp` is stable within the same UTC day" (§7 line 591) holds only
when `SESSION_EXPIRE_MINUTES` is a multiple of 1440. AC-RTE-06 and AC-RTE-10 pin `1440`.

## 5. Cases per feature

| Feature | Tasks | Resolvable | New in r5 | Unresolvable |
| --- | --- | --- | --- | --- |
| F1 Startup & configuration | M1.1a, M1.1c | 13 | 1 (AC-CFG-13) | 0 |
| F2 CLI user management | M1.2a | 14 | 0 | 0 |
| F3 Login, session & access | M1.2b, M2.2 | 17 | 0 | 0 |
| F4 Catalogs | M2.0, M2.1, M2.2 | 20 | 0 | 0 |
| F5 Pricing & snapshots | M3.1, M3.3a | 4 | 0 | 0 |
| F6 Print jobs | M3.3a, M3.5a, M3.5c | 42 | 0 | 0 |
| F7 Dashboard list | M1.2b, M2.0, M3.3a, M3.4 | 14 | 0 | 0 |
| F8 Images | M3.2, M3.5b | 18 | 0 | 0 |
| F9 Signed image route | M3.2, M3.3b | 14 | 2 (AC-RTE-13, -14) | 0 |
| F10 es-AR input parsing | M2.2, M3.5a, M4.2 | 10 | 0 | 0 |
| F11 Quotes & PDF | M3.1, M4.1, M4.2 | 28 | 0 | 0 |
| F12 Error display | M1.2a, all UI | 5 | 0 | 0 |
| F13 First run (D6) | M0.1, M1.1c, M1.2a | 17 | 2 (AC-RUN-16, -17) | 0 |
| F14 Automated UI tests (D3) | M1.1c, M1.2b, M3.4, M3.5a, M4.2 | 13 | 3 (AC-UIT-11, -12, -13) | 0 |
| F15 Repository, process & tracker | M0.1, M4.2, every task | 13 | 1 (AC-DOC-13) | 0 |
| F16 Logging & privacy | M1.1a, M1.1c, M1.2b, M3.3a, M4.1 | 6 | 0 | 0 |
| F17 Data layer, models & migration | M1.1a, M1.1b | 9 | 0 | 0 |
| **Total** | | **257** | **9** | **0** |

**What the new cases cover (round-4 spec changes):**
- §6 numeric `id` rule: AC-RTE-13, AC-RTE-14.
- `.env` append rules (line endings, BOM): AC-RUN-16, AC-RUN-17. AC-RUN-04 already covered the missing trailing
  newline.
- D9 and `asyncio_mode = "strict"`: AC-UIT-11.
- Second fallback `@require_session_page`: AC-UIT-12 (applies only if the smoke check triggers it).
- `register_ui()` resets a built `middleware_stack` and inserts the middleware inside NiceGUI's session middleware:
  AC-UIT-13. AC-UIT-10 now says the stub counter lives in `app.storage.user` and that the autouse fixture requests the
  plugin's reset fixture.
- `PRINTLOG_HOME`/`NICEGUI_STORAGE_PATH` set at conftest top level and the autouse `settings` fixture: AC-CFG-13.
- `--import-mode=importlib`: AC-DOC-13.

**Other edits to existing rows:** AC-DOC-01 is tagged `M1.1c` and says which part of the README quick start each task
adds (follows the N-2 fix). AC-UIT-10 is updated as described above. AC-LOG-05 now also refers to M4.1.

**Edges checked for every feature:** empty, maximum, duplicate, units/format, and permissions. The app has a single
role, so the permission cases are the session and signature checks: AC-AUTH-05/06/09/10/13/14/16/17,
AC-CLI-09/14, AC-RTE-01/02/07/10/11/12/13/14, AC-UIT-07/09/12.

**Task coverage check** (a row counts for every task ID in its Task cell, exact match): every §10 task ID has at
least one row (19/19). Changes from round 4: M0.1 12 (+1), M1.1a 11 (+1), M1.1c 24 (+6: AC-RUN-16/17,
AC-UIT-11/12/13, AC-DOC-01), M1.2b 24 (+1: AC-UIT-12), M3.3b 12 (+2). Other tasks are unchanged.

## 6. Unresolvable cases (MVP)

None. Every case this round could be given an expected result from the spec or an owner decision. The cases nearest
to the line (AC-RTE-14, AC-RUN-17) are explained in §2 and N-6. In each, the intent fixes the expected result; what
is missing is the wording that tells the implementer how to get there.

## 7. Scorecard (criteria 1–6)

**Today.** Nothing that affects the score has changed in the repository since round 4. It has `README.md` (2 lines:
a name and a one-line description), `LICENSE`, `.gitignore`, `spec-v1.8.md`, three reviewer agents in
`.claude/agents/`, `_docs/scorecard.md`, `_docs/spec-review/` (rounds 1–4, questions, decisions), and
`_docs/spec/acceptance-cases.md`. There is no code, `AGENTS.md`, CI, `.github/`, or tracker issue.

**Projected** assumes the MVP (§1–§8, backlog §10) is built as written, with D1–D9.

| # | Criterion (max) | Today | Projected | Evidence / reasoning | What the spec lacks for the maximum (or risk to it) |
| --- | --- | --- | --- | --- | --- |
| 1 | Problem description (2) | 1 | 2 | M0.1 fixes the README content: problem, features, expected behavior with the official example, architecture line, bash/PowerShell quick start (secrets in M1.1c, admin in M1.2a), test command, configuration, limitations, roadmap. M4.2 adds screenshots. AC-DOC-01, AC-RUN-10. | Nothing. |
| 2 | Product specification (2) | 1 | 2 | Written spec, plus D4: public repo, one issue per §10 task created by a committed script with exact-ID case matching (19/19 tasks have rows), issue/PR templates, `Closes #n`, implementer comments, qa-engineer reviews, issue-sync rule, and tracker evidence checked in M4.2. AC-DOC-05/06/10/11/12. | Nothing in the spec. The score still depends on execution: the evidence exists only if agents use `gh` on every task. |
| 3 | Agent team (2) | 1 | 2 | `_docs/agents.md` (roles, inputs, outputs, tools, hand-off order) plus five agent files (§2, M0.1). AC-DOC-04. | Nothing. |
| 4 | Context management (2) | 0 | 2 | `AGENTS.md` (description, commands, rules, map, links) plus the modular `_docs/spec/` with `index.md` (D5, M0.1). AC-DOC-02/03. | Nothing. N-5 asks that the closed dependency list that `AGENTS.md` points to match D9. |
| 5 | Application (2) | 0 | 2 | Browser ↔ NiceGUI (websocket) ↔ `services/` ↔ SQLAlchemy/Alembic ↔ SQLite. `uv run printlog` alone migrates, generates secrets (with defined newline, line-ending and BOM handling), and seeds the admin or logs the command (D6). AC-CFG-01, AC-RUN-01..17, AC-DB-01, AC-UIT-05. | Fix N-6 (settings read `.env` as `utf-8-sig`), or a BOM `.env` on Windows can break the one-command first run. Residual interpretation risk: there is no separate REST backend, which the README architecture line (M0.1) explains. |
| 6 | Testing (2) | 0 | 2 | Unit, integration (services and image route via `TestClient`), migration, and frontend tests (`tests/ui/`, `User` fixture, 5 tests plus 2b, D3), all under one command and in CI on every PR. Collection is safe with duplicate file names (importlib mode). The re-registration seam is proven in the M1.1c smoke check, with two defined fallbacks. AC-UIT-01..13, AC-DOC-07/13. | Fix N-5 (dev list, "no new dependency", UI-test marker under strict mode). None of cuts A–C removes UI tests. |
| | **Total (12)** | **3** | **12** | | |

### Path to the target (12/12)

The projection reaches the target. To keep it safe:

1. Fix N-5: add `pytest-asyncio` (test-only, D9) to the header's dev list, remove "no new dependency" from §7 *UI
   tests*, and state the marker for `tests/ui/`.
2. Fix N-6: one line in §1.2 so the settings loader also reads `.env` as `utf-8-sig`.
3. Optional: add "the signature is verified with that integer" to §6 check 1 (AC-RTE-14).
4. Keep `acceptance-cases.md` covering every §10 task ID whenever a task is added or split (AC-DOC-11).
5. At M4.2, check the tracker evidence on every issue before claiming criterion 2.

Round: 5
Unresolvable cases (MVP): 0
Projected score: 12/12 (target 12)
File: _docs/spec-review/round-5/acceptance.md
