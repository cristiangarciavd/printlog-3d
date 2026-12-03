# Acceptance review — round 6

- **Spec:** `spec-v1.8.md` (single file at the repo root; the `_docs/spec/` split happens in M0.1, decision D5)
- **Owner decisions:** `_docs/spec-review/decisions.md` (D1–D9)
- **Criteria:** `_docs/scorecard.md`. Scope from the orchestrator: **MVP, criteria 1–6, max 12; target 12/12** (D1).
  Criteria 7–12 are post-MVP (D1, D2). They are not scored and are not findings.
- **Compared with:** `_docs/spec-review/round-5/acceptance.md` (0 unresolvable cases; defects N-5, N-6; one optional
  wording item for AC-RTE-14)
- **Resolvable cases written to:** `_docs/spec/acceptance-cases.md` (overwritten). Earlier IDs are kept; new cases
  are marked *(r6)*, and changed rows say *(updated r6)*.

## 1. Summary

| | Count |
| --- | --- |
| MVP features covered | 17 (unchanged) |
| Resolvable cases | 265 (round 5: 257; +8 new) |
| Unresolvable cases (MVP) | **0** (round 5: 0) |
| Round-5 defects fixed | 2 / 2 (N-5, N-6), plus the optional AC-RTE-14 wording |
| New spec defects | 4 (all low) |
| Score today | 3 / 12 |
| Projected score (MVP as written, with D1–D9) | **12 / 12** |
| Target | 12 / 12 |

All round-5 findings are fixed, and §6 now says the signature is checked against the parsed integer. This round found
no unresolvable case. It found four new low defects. All of them are about test mechanics or text placement: a
logging order inside `bootstrap()`, two backlog bullets outside *Acceptance Criteria*, the `500` test and
`TestClient`'s default re-raise, and where the `User` plugin is turned on. None changes the projected score. Each one
could cost an implementer between 15 minutes and an hour on criteria 5 or 6.

## 2. Round-5 findings: status

| R5 item | Status | Evidence |
| --- | --- | --- |
| N-5 D9 not carried to the dependency list and §7 | **Fixed** | Header line 5 lists `pytest-asyncio` (test-only, D9). §7 line 609: "the only added dependency is the test-only `pytest-asyncio`". §7 line 542: `asyncio_default_fixture_loop_scope = "function"`, "Every module in `tests/ui/` sets `pytestmark = pytest.mark.asyncio` … every other async test keeps `@pytest.mark.anyio`". M0.1 (line 714) owns the config. AC-UIT-11 is updated, and AC-DOC-15 is new. |
| N-6 BOM rule named only `run()` | **Fixed** | §1.2 line 105: "`env_file_encoding="utf-8-sig"`, so a leading BOM is ignored by the settings loader as well as by `run()`; `run()` decides that a secret is missing through the settings object". AC-RUN-17 is updated, and AC-CFG-14 tests the loader alone. |
| Optional: signature verified against the parsed `int` | **Done** | §6 line 529: "parsed with `int()`, and the signature is verified against that integer, so `007` is job 7". The interpretation note is removed from AC-RTE-14. |

## 3. Round-5 spec changes and their cases

| r5 change (§11 lines 1045–1046) | Case(s) |
| --- | --- |
| D9 carried through (dev list, `pytestmark`, loop scope) | AC-UIT-11 (updated), AC-DOC-15 (new) |
| pytest config owned by M0.1, `filterwarnings` by M1.1b | AC-DOC-15 (new), AC-DB-03 (says M1.1b) |
| Trap-`.env` test uses a fake root | AC-CFG-09 (updated) |
| `run()` = `bootstrap()` + `uvicorn.run`; `configure_logging()` keeps `caplog` working | AC-RUN-18, AC-LOG-07 (new); AC-LOG-03 (note on order, see N-7) |
| `.env` read as `utf-8-sig` | AC-CFG-14 (new), AC-RUN-17 (updated) |
| Image-route signature verified against the parsed integer | AC-RTE-14 (updated) |
| `ErrorCode` in the failure-reason example | AC-ERR-04 (adds the plain-string counter-example) |
| `PUBLIC_PREFIXES` `/login` prefix accepted | AC-AUTH-18 (new) |
| `JobState` frozen dataclass in M3.1 | AC-PRC-05 (new) |
| M1.1c records the reset fixture and chosen path; M1.2b covers the second fallback | AC-UIT-01 (updated), AC-UIT-12 (already tagged M1.2b) |
| M4.2 a/b PRs (`Refs`/`Closes`); tracker evidence excludes M4.2 | AC-DOC-14 (new), AC-DOC-06 (updated: it said every PR has `Closes #n`, which the M4.2a PR no longer does) |
| M3.3b `500` body through an exception handler on the parent app | AC-RTE-09 (updated, see N-9) |
| M3.5c test owner (UI part manual only) | AC-JOB-24, AC-JOB-26 (say which part is manual item 10) |
| `services/auth.py` and `services/user.py` in M1.2a | AC-CLI-15 (new) |
| M1.1c 4 h, total ~50.5 h, M2.0 depends only on M3.1 | Schedule only; no acceptance case |

## 4. New findings

### N-7 (low): `bootstrap()` lists `configure_logging()` last, and §1.1 *Missing glyphs* still says tests never call it

§1.1 *App lifecycle* (line 18): "`run()` is `bootstrap()` (validate settings, generate missing secrets, migrate, seed
the admin, configure logging) followed by importing `printlog.main` and `uvicorn.run(...)`". Read as an order, this
creates two problems.

- **Startup output.** Until `configure_logging()` runs, the `printlog` logger has no handler and an effective level of
  `WARNING`. The D6 generation and seeding `WARNING`s still reach stderr through Python's last-resort handler, but
  without the §1.1 format (no time, level, or logger name). If the path log is written inside `bootstrap()` before
  logging is configured, the `INFO` line with the absolute DB, upload, `.env`, and NiceGUI paths is dropped.
  AC-CFG-01 and AC-LOG-03 then fail on a real `uv run printlog`, but not in tests, because `caplog` captures records
  whatever the handlers are.
- **Contradiction.** §1.1 *Missing glyphs* (line 73) says the `fpdf` level "holds in tests, which never call
  `configure_logging()`". Since round 5, every first-run test calls `bootstrap()`, and so calls `configure_logging()`.
  The rule itself still holds, because `pdf_generator.py` sets the level at import. Only the reason given is wrong.

**Fix (two short edits):** in line 18, put "configure logging" first in the `bootstrap()` list, or add "(logging is
configured first, so every startup record uses the §1.1 format)". In line 73, replace "which never call
`configure_logging()`" with "whether or not `configure_logging()` has run". AC-LOG-03 now notes the order, and
AC-LOG-07 covers repeated calls.

### N-8 (low): two backlog bullets sit outside *Acceptance Criteria* and may not reach their issues

- M1.1b, line 752: "  * The `filterwarnings` entry of §1.3 in `pyproject.toml`." It has the same indentation as
  *Read first* / *Tests*. It is not nested under *Acceptance Criteria*.
- M3.1, line 835: "  * The quote example uses the official job … `job_state` is a `JobState` frozen dataclass …"
  It sits between *Acceptance Criteria* and *Tests* at the field level.

M0.1 says the issue body is "the task's *Read first*, *Context*, *Depends on*, *Acceptance Criteria*, *Tests*". A
script that copies those five labelled fields will drop both bullets. Then the `M1.1b` issue says nothing about
`filterwarnings`, and the `M3.1` issue says nothing about `JobState`. The qa-engineer reviews against the issue's
criteria (AC-DOC-10), so neither item would be checked. AC-DB-03 and AC-PRC-05 limit the damage, because the issues
link their cases.

**Fix:** indent both bullets one level so they sit under *Acceptance Criteria*. Optionally, have
`scripts/create_issues.py` fail on an unlabelled field-level bullet. This could join AC-DOC-11's dry run.

### N-9 (low): the M3.3b `500` test fails with the session-scoped `client` fixture as written

M3.3b (line 868) requires the `500` body "through an exception handler on the parent app", and *Tests* asks for "one
`500` case". §7 (line 541) gives the integration tests one session-scoped `client` fixture, `with TestClient(app)`.
That uses Starlette's default `raise_server_exceptions=True`.

A handler for `Exception` (or `500`) runs inside Starlette's `ServerErrorMiddleware`. That middleware sends the
handler's response and then **re-raises** the exception on purpose so that test clients can raise it. So a test that
uses `client` sees `RuntimeError`, not `500 {"detail": "Internal server error"}`. An implementer who follows the spec
exactly gets a red test and may "fix" it by catching errors inside the route, which drops the parent-app handler that
M3.3b asks for.

The expected result is fixed, so AC-RTE-09 stays resolvable and is written so that it does not depend on the client
setting.

**Fix (one sentence in §7 *Image route* or M3.3b *Tests*):** "the `500` case uses `TestClient(app,
raise_server_exceptions=False)` without `with` (no lifespan, so NiceGUI's startup is not run a second time)."

### N-10 (low): §7 does not say where `nicegui.testing.user_plugin` is enabled

§7 names the plugin (line 609) but not where it is turned on. The obvious place, `pytest_plugins = [...]` in
`tests/ui/conftest.py`, fails at collection in current pytest ("Defining `pytest_plugins` in a non-top-level conftest
is no longer supported"). The plugin must be enabled in `tests/conftest.py` (or the root conftest) or through `-p` in
`addopts`. That loads it for the whole session, including the `client` tests. The M1.1c smoke check would find this,
but it is part of the ~4 h task that already carries the most risk.

**Fix (half a sentence in §7 *UI tests*):** "enabled once in `tests/conftest.py` (`pytest_plugins`), not in
`tests/ui/conftest.py`; the smoke check confirms it does not affect the `client` tests". AC-UIT-01 and AC-UIT-11 cover
the outcome.

*Notes (not defects):*
- Carried from rounds 3–5: "`exp` is stable within the same UTC day" (§7 line 591) holds only when
  `SESSION_EXPIRE_MINUTES` is a multiple of 1440. AC-RTE-06 and AC-RTE-10 pin `1440`.
- `.env` is now decoded as UTF-8 (`utf-8-sig`). A `.env` saved in cp1252 with a non-ASCII `BUSINESS_NAME` (e.g.,
  `Café`) would fail to load. Modern Windows editors save UTF-8 by default. The README configuration table could say
  "`.env` is UTF-8".
- The *Version pinning* example `sqlalchemy>=2.0,<2.1` is a minor-version cap, while the rule says "next major". This
  is an old text and it is harmless. AC-DOC-15 refers to *Version pinning* without restating the bounds.

## 5. Cases per feature

| Feature | Tasks | Resolvable | New in r6 | Unresolvable |
| --- | --- | --- | --- | --- |
| F1 Startup & configuration | M1.1a, M1.1c | 14 | 1 (AC-CFG-14) | 0 |
| F2 CLI user management | M1.2a | 15 | 1 (AC-CLI-15) | 0 |
| F3 Login, session & access | M1.2b, M2.2 | 18 | 1 (AC-AUTH-18) | 0 |
| F4 Catalogs | M2.0, M2.1, M2.2 | 20 | 0 | 0 |
| F5 Pricing & snapshots | M3.1, M3.3a | 5 | 1 (AC-PRC-05) | 0 |
| F6 Print jobs | M3.3a, M3.5a, M3.5c | 42 | 0 | 0 |
| F7 Dashboard list | M1.2b, M2.0, M3.3a, M3.4 | 14 | 0 | 0 |
| F8 Images | M3.2, M3.5b | 18 | 0 | 0 |
| F9 Signed image route | M3.2, M3.3b | 14 | 0 | 0 |
| F10 es-AR input parsing | M2.2, M3.5a, M4.2 | 10 | 0 | 0 |
| F11 Quotes & PDF | M3.1, M4.1, M4.2 | 28 | 0 | 0 |
| F12 Error display | M1.2a, all UI | 5 | 0 | 0 |
| F13 First run (D6) | M0.1, M1.1c, M1.2a | 18 | 1 (AC-RUN-18) | 0 |
| F14 Automated UI tests (D3) | M1.1c, M1.2b, M3.4, M3.5a, M4.2 | 13 | 0 | 0 |
| F15 Repository, process & tracker | M0.1, M4.2, every task | 15 | 2 (AC-DOC-14, -15) | 0 |
| F16 Logging & privacy | M1.1a, M1.1c, M1.2b, M3.3a, M4.1 | 7 | 1 (AC-LOG-07) | 0 |
| F17 Data layer, models & migration | M1.1a, M1.1b | 9 | 0 | 0 |
| **Total** | | **265** | **8** | **0** |

**Rows edited this round:** AC-CFG-09, AC-RTE-09, AC-RTE-14, AC-UIT-01, AC-UIT-11, AC-DOC-06, AC-RUN-17, AC-LOG-03,
AC-ERR-04, AC-JOB-24, AC-JOB-26, AC-DB-03.

**Edges checked for every feature:** empty, maximum, duplicate, units/format, and permissions. The app has a single
role, so the permission cases are the session and signature checks: AC-AUTH-05/06/09/10/13/14/16/17/18,
AC-CLI-09/14/15, AC-RTE-01/02/07/10/11/12/13/14, AC-UIT-07/09/12.

**Task coverage check** (a row counts for every task ID in its Task cell, exact match): every §10 task ID has at
least one row (19/19). Changes from round 5: M0.1 +1 (AC-DOC-15), M1.1a +2 (AC-CFG-14, AC-LOG-07), M1.1c +1
(AC-RUN-18), M1.2a +2 (AC-CLI-15, AC-RUN-18), M1.2b +1 (AC-AUTH-18), M3.1 +1 (AC-PRC-05), M4.2 +1 (AC-DOC-14).

## 6. Unresolvable cases (MVP)

None. The cases nearest to the line are AC-RTE-09 (N-9) and AC-LOG-03 (N-7). In both, the spec fixes the expected
result. What is missing is how the test or startup code reaches it.

## 7. Scorecard (criteria 1–6)

**Today.** Nothing that affects the score has changed since round 5. The repository has `README.md` (2 lines),
`LICENSE`, `.gitignore`, `spec-v1.8.md`, three reviewer agents in `.claude/agents/`, `_docs/scorecard.md`,
`_docs/spec-review/` (rounds 1–5, questions, decisions), and `_docs/spec/acceptance-cases.md`. There is no code,
`AGENTS.md`, CI, `.github/`, or tracker issue.

**Projected** assumes the MVP (§1–§8, backlog §10) is built as written, with D1–D9.

| # | Criterion (max) | Today | Projected | Evidence / reasoning | What the spec lacks for the maximum (or risk to it) |
| --- | --- | --- | --- | --- | --- |
| 1 | Problem description (2) | 1 | 2 | M0.1 fixes the README content: problem, features, expected behavior with the official example, architecture line, bash/PowerShell quick start (secrets in M1.1c, admin in M1.2a), test command, configuration, limitations, roadmap. M4.2 adds screenshots. AC-DOC-01, AC-RUN-10. | Nothing. |
| 2 | Product specification (2) | 1 | 2 | Written spec plus D4: public repo, one issue per §10 task from a committed script with exact-ID case matching (19/19 tasks have rows), templates, `Closes #n` (`Refs #n` for M4.2a), implementer comments, qa-engineer reviews, issue-sync rule, and tracker evidence checked in M4.2. AC-DOC-05/06/10/11/12/14. | Fix N-8 so no acceptance criterion is dropped from its issue. The score depends on execution: the evidence exists only if agents use `gh` on every task. |
| 3 | Agent team (2) | 1 | 2 | `_docs/agents.md` (roles, inputs, outputs, tools, hand-off order) plus five agent files (§2, M0.1). AC-DOC-04. | Nothing. |
| 4 | Context management (2) | 0 | 2 | `AGENTS.md` (description, commands, rules, map, links) plus the modular `_docs/spec/` with `index.md` (D5, M0.1). The closed dependency list now matches D9. AC-DOC-02/03/15. | Nothing. |
| 5 | Application (2) | 0 | 2 | Browser ↔ NiceGUI (websocket) ↔ `services/` ↔ SQLAlchemy/Alembic ↔ SQLite. `uv run printlog` alone migrates, generates secrets (newline, line-ending and BOM handling, both `.env` readers agree), and seeds the admin or logs the command (D6). AC-CFG-01/14, AC-RUN-01..18, AC-DB-01, AC-UIT-05. | Fix N-7 so the startup paths and first-run warnings appear formatted on a real run. Residual interpretation risk: there is no separate REST backend; the README architecture line (M0.1) explains why. |
| 6 | Testing (2) | 0 | 2 | Unit, integration (services and image route via `TestClient`), migration, and frontend tests (`tests/ui/`, `User` fixture, 5 tests plus 2b, D3), all under one command and in CI on every PR. Marker and plugin modes are explicit (`pytestmark` in `tests/ui/`, anyio elsewhere, strict mode). Importlib collection. The test seam for `bootstrap()`/`run()` is defined. AC-UIT-01..13, AC-RUN-18, AC-LOG-07, AC-DOC-07/13/15. | Fix N-9 (`raise_server_exceptions=False` for the `500` case) and N-10 (where the `User` plugin is enabled). Without them, CI is red until someone diagnoses the cause. None of cuts A–C removes UI tests. |
| | **Total (12)** | **3** | **12** | | |

### Path to the target (12/12)

The projection reaches the target. To keep it safe:

1. N-9: one sentence in §7 or M3.3b on `raise_server_exceptions=False` for the `500` test.
2. N-10: half a sentence in §7 *UI tests* on enabling `nicegui.testing.user_plugin` in `tests/conftest.py`.
3. N-7: configure logging first in `bootstrap()`, and fix the reason given in §1.1 *Missing glyphs*.
4. N-8: indent the M1.1b `filterwarnings` bullet and the M3.1 `JobState` bullet under *Acceptance Criteria*.
5. Keep `acceptance-cases.md` covering every §10 task ID whenever a task is added or split (AC-DOC-11). At M4.2, check
   the tracker evidence on every issue except M4.2 before claiming criterion 2 (AC-DOC-14).

Round: 6
Unresolvable cases (MVP): 0
Projected score: 12/12 (target 12)
File: _docs/spec-review/round-6/acceptance.md
