# Backlog review - round 6

Scope: `spec-v1.8.md` section 10 (19 task IDs: M0.1, M1.1a-c, M1.2a-b, M2.0, M2.1, M2.2, M3.1, M3.2, M3.3a-b, M3.4, M3.5a-c, M4.1, M4.2 with parts a/b) checked against sections 1-9, section 7, the Definition of Done (section 8), `_docs/spec/acceptance-cases.md` and `_docs/scorecard.md` criteria 1-6.
Excluded by decisions D1-D9: criteria 7-12 and what was deferred with them; the budget (~50 h, ~13 days, checkpoint 2 on day 11, cuts contingent, D8); `pytest-asyncio` as a test-only dependency (D9). The absence of `_docs/task-template.md` and of `_docs/spec/*` other than `acceptance-cases.md` is not flagged (M0.1 creates them, D5); I used the template fields listed in section 10.
Scale: High = blocks a task from passing or a scorecard point; Medium = rework or ambiguity; Low = polish.

## 0. Status of round-5 findings

| Round-5 finding | Status |
| --- | --- |
| H-1 (pytest config and `pytest-asyncio` had no owner) | Fixed. M0.1's `pyproject.toml` AC now names the D9 dependency and the four `[tool.pytest.ini_options]` entries; `filterwarnings` is owned by M1.1b; AC-UIT-11 checks it |
| M-1 (`job_state` wrong type) | Content fixed (`JobState` frozen dataclass). Placement is still loose, see M-1 |
| M-2 (smoke-check outputs and the fallback case) | Fixed. M1.1c records version, reset fixture, reset behavior and path; M1.2b has the `@require_session_page` case |
| M-3 (M4.2 mechanics and hours) | Fixed. `Refs #n` / `Closes #n`, M4.2 excluded from the tracker evidence, 1.5 h + 2 h; total 50.5 h (arithmetic below). One small leftover, L-5 |
| M-4 (M1.1c overloaded) | Not restructured. The estimate line now says 4 h and that an overrun is absorbed by cut A, which is the "keep the shape" option of r5. Accepted; see L-1 |
| L-1 (M2.0 depends on `M1.2b`) | Fixed (depends on `M3.1` only) |
| L-2 (`filterwarnings` placement) | Fixed in text (M0.1 says M1.1b adds it). The bullet sits outside the AC list, see M-1 |
| L-3 (M3.5c `M3.3`; M3.3b `500` body) | Fixed |
| L-4 (where the stub is registered) | Partly fixed. M1.2b is clear; M1.1c's first AC still says the stub is "registered before `ui.run_with`" in `main.py`. Repeats as L-2 |
| L-5 (M0.1 self-reference) | Fixed (the script runs from the M0.1 branch before the PR is opened) |
| L-6 (UI test count and wording) | "CLI-created user" wording fixed. The count/smoke-test wording is not fixed. Repeats as L-3 |
| L-7 (`services/auth.py`, `services/user.py` owner) | Fixed (M1.2a *Tests*). Small gap, L-4 |
| L-8 (M0.1 size) | No change required |

## 1. Coverage table

### 1.1 Scorecard criteria 1-6 (max 12)

| # | Criterion | Task(s) | Status |
| --- | --- | --- | --- |
| S1 | Problem description (README) | M0.1 (minimum content, official example, limitations), M1.1c / M1.2a (quick start per D6), M4.2b (screenshots) | Covered |
| S2 | Spec + PUBLIC tracker, ACs, agent evidence | M0.1 (public repo, issue per task, board, templates, branch protection, implementer comments), M4.2b (issue checks, DoD table) | Covered |
| S3 | Agent team defined | M0.1 (`_docs/agents.md`, `implementer.md`, `qa-engineer.md`; reviewer agents already exist) | Covered |
| S4 | Context management | M0.1 (`AGENTS.md`, spec split, `index.md`); M1.1c adds NiceGUI API names | Covered |
| S5 | One command, UI -> service -> DB | M1.1a-c, M1.2a-b, M2-M4 | Covered |
| S6 | Unit AND integration tests incl. frontend, one command, passing | Unit: M1.1a/b, M2.0, M2.1, M3.1, M3.2, M3.5a/b, M4.1. Integration: M1.1c, M1.2a/b, M3.3a/b. UI: smoke x2 M1.1c; tests 1, 2, 2b M1.2b; 3 M3.4; 4 M3.5a; 5 M4.2a. Tooling: M0.1 | Covered |

MVP criteria without a task: 0.

### 1.2 Definition of Done (10 items)

All map to tasks (1: M1.1a/c; 2: M1.2a/b; 3: M2.1/M2.2; 4: M3.2-M3.5c; 5: M2.0, M2.2, M3.4, M3.5a; 6: M4.1/M4.2a; 7 (first run): M1.1c/M1.2a; 8 (tests, Windows runs): M1.1c, M4.2b; 9 (dates): M2.0, M1.1a; 10 (repo): M0.1, M4.2b).

### 1.3 Manual checklist (11 items) and UI tests

All 11 items have an owner (1 M1.2b; 2, 3, 6 M2.2 plus M3.5a; 4, 5 M3.5b; 7 M3.4; 8 M3.5a/M3.5b; 9 M4.2b; 10 M3.5c; 11 M1.1c). UI tests (1), (2), (2b) M1.2b; (3) M3.4; (4) M3.5a; (5) M4.2a. Unchanged since r5.

### 1.4 Hidden scope

None found. Every bullet traces to sections 1-9 or D3-D6, D9.

## 2. Findings

### High

None. No criterion lacks a task, no task blocks on a missing dependency, and no cycle exists.

### Medium

**M-1 - Template fields are still outside the acceptance-criteria list in M1.1b and M3.1, so the issue script drops them. Fixable.**
`scripts/create_issues.py` builds each issue body from the task's template fields (M0.1 *Public tracker*). Two load-bearing items sit in loose bullets, at the indent of the field labels, not inside *Acceptance Criteria* or *Depends on*:
- M1.1b: "The `filterwarnings` entry of §1.3 in `pyproject.toml`." (the AC that makes the `Decimal("27.2")` round-trip test pass without noise, AC-DB-03).
- M3.1: the paragraph holding the quote example inputs, the `JobState` definition (which M3.3a must build) and the reason for `Depends on M2.1`.
This was r5 M-1's last sentence; the content moved, the placement did not. The implementer of M3.3a reads the M3.1 issue and will not see `JobState`.
Fix: indent the M1.1b bullet under its *Acceptance Criteria*; in M3.1 add `JobState` as an AC bullet ("`services/pricing.py` defines `JobState` ... ; `M3.3a` builds it ..."), the quote example inputs into the quote AC, and the "needed for the schema bounds used by the maximum-bounds test" reason after `M2.1` in *Depends on*.

**M-2 - The `bootstrap()` seam of section 1.1 is not in any task. Fixable.**
Section 1.1 (r5) says `run()` is `bootstrap()` (validate settings, generate missing secrets, migrate, seed the admin, configure logging) followed by importing `printlog.main` and `uvicorn.run(...)`; first-run tests call `bootstrap()` with the lazy engine reset and "the single `run()` test patches `uvicorn.run`". M1.1c's AC still describes only `entry.py (run(): validate, migrate, import main, start uvicorn)`, and M1.2a's admin seeding says "`run()` seeds the admin". Two tasks write tests against a function neither names; an implementer can write the logic inline in `run()` and then M1.2a's tests (and the AC-RUN-* cases) have no seam, forcing a refactor of M1.1c's merged code.
Fix: M1.1c AC: "`entry.py` with `bootstrap()` (validate, generate missing secrets, migrate, configure logging) and `run()` (`bootstrap()`, import `main`, `uvicorn.run`), per §1.1 *App lifecycle*"; M1.1c *Tests*: "first-run tests call `bootstrap()`; one `run()` test patches `uvicorn.run`". M1.2a AC: "admin seeding is a step of `bootstrap()`".

### Low

- **L-1: M1.1c weight (r5 M-4, accepted shape).** M1.1c holds `main.py`/`entry.py`, the skeleton page, the `client` fixture, validation exits, the D6 secrets generation (AC-CFG-03, AC-RUN-01..05, 13, 14, 16, 17 with CRLF/BOM/unwritable-file cases), the smoke check with its fallback decision, checklist item 11 and the Windows run before merge, in 4 h. It blocks everything and checkpoint 1 has zero slack (24.0 h of 24 h). The spec's answer is cut A (1.5-2 h, M3.2 only) plus the 1.5 h end slack, which is consistent with the cut rules, so no fix is required. If the owner wants less risk, move the D6 secrets part and AC-RUN-* tests to M1.2a (the total does not change); this is not a blocker.
- **L-2: stub registration wording (r5 L-4 repeat).** M1.1c first AC: "a pass-through middleware stub registered before `ui.run_with`" in `main.py`; the smoke-check AC and M1.2b say it is added only by `register_ui()`, which `main.py` calls before `ui.run_with`. Use the M1.2b wording in M1.1c.
- **L-3: UI test count (r5 L-6 repeat).** D3 accepted 3-5 tests; section 7 lists (1), (2), (2b), (3), (4), (5), plus the two M1.1c smoke tests. State "5 scenarios, one with a second case (2b); the two smoke `User` tests stay in the repository (AC-UIT-10)" in M1.1c or section 7.
- **L-4: `services/user.py` function list.** UI test (2b) uses `set_password` through the service, but M1.2a names only "create user". Write "create user, set password (increments `token_version`)", and the CLI commands call these functions.
- **L-5: M4.2 PR template and issue AC split.** The PR template (M0.1) is `Closes #n`; M4.2a's PR needs `Refs #n`. Say in M0.1 that the template offers both. M4.2's AC list is not marked by part, so the single issue cannot show part a done: prefix each bullet with `(a)` or `(b)` (modal and UI test 5 = a; the rest = b).
- **L-6: `ui/messages.py` fill-in.** M1.2a creates the skeleton and the `ErrorCode` completeness test; the Pydantic-type messages and Spanish field labels (`greater_than`, `finite_number`, `unit_price_not_allowed`, ...) have no owner. Say "each UI task adds the messages and labels for its own fields (M2.2 catalogs, M3.5a jobs, M4.2a quote)".
- **L-7: M1.1a logging test.** *Tests* has no case for `configure_logging()` (handler added once, `propagate` untouched, so `caplog` works in later tests). Add one unit test; a regression here would break every later `caplog` assertion.
- **L-8: M2.0 milestone label.** M2.0 carries the `M2` label but runs after M3.2. The order is explicit; only relabel if the board is sorted by milestone.

## 3. Per-task checks

| Task | One PR? | Checkable ACs? | Read first? | Dependencies | Own tests? |
| --- | --- | --- | --- | --- | --- |
| M0.1 | Heavy, docs only (accepted) | Yes | Yes | OK | Placeholder test, green CI |
| M1.1a | Yes | Yes | Yes | OK | Yes (L-7) |
| M1.1b | Yes | `filterwarnings` outside AC (M-1) | Yes | OK | Yes |
| M1.1c | Heavy (L-1) | `bootstrap()` missing (M-2) | Yes | OK | Yes |
| M1.2a | Yes | Yes | Yes | OK | Yes |
| M1.2b | Yes | Yes (incl. fallback) | Yes | OK | Yes |
| M2.0 | Yes | Yes | Yes | OK | Yes |
| M2.1 | Yes | Yes | Yes | OK | Yes |
| M2.2 | Yes | Yes | Yes | OK | Parsing table; rest manual |
| M3.1 | Yes | `JobState` outside AC (M-1) | Yes | OK, reason outside field | Yes |
| M3.2 | Yes | Yes | Yes | OK | Yes |
| M3.3a | Yes | Yes | Yes | OK | Yes, with log case |
| M3.3b | Yes | Yes | Yes | OK | Yes |
| M3.4 | Yes | Yes | Yes | OK | UI test 3 |
| M3.5a | Largest, accepted | Yes | Yes | OK | Yes |
| M3.5b | Yes | Yes | Yes | OK | Pure intent helper test |
| M3.5c | Yes | Yes | Yes | OK | Manual for the UI part |
| M4.1 | Yes | Yes | Yes | OK | Yes, with log case |
| M4.2 | Two PRs, one issue (L-5) | Yes | Yes | OK | UI test 5 and manual run |

## 4. Order and walking skeleton

- M1.1a-c is a real walking skeleton: page at `/` -> `services/printer.py` -> SQLite, `uv run printlog`, migrations, `client` fixture, two `User` tests, CI green from M0.1, Windows run before merge.
- No cycles. Graph: M0.1 -> M1.1a -> M1.1b -> M1.1c -> M1.2a -> {M1.2b, M2.1, M3.2}; M2.1 -> M3.1 -> M2.0; {M2.0, M2.1} -> M2.2; {M2.1, M3.1, M3.2} -> M3.3a -> M3.3b; {M2.2, M3.3} -> M3.4 -> M3.5a -> {M3.5b, M3.5c}; {M3.1, M3.3} -> M4.1; {M2.0, M3.4, M3.5, M4.1} -> M4.2a -> M4.2b. The execution order respects every dependency; cut targets (M3.2; M4.1/M4.2) are unstarted at their checkpoints.
- Arithmetic re-checked: M0.1 4, M1.1a 3, M1.1b 2.5, M1.1c 4, M1.2a 3, M1.2b 3, M2.1 2.5, M3.1 2 = 24 h at checkpoint 1 (day 6 = 24 h); + M3.2 3.5, M2.0 1.5, M2.2 2.5, M3.3a 2.5, M3.3b 1.5, M3.4 2, M3.5a 3.5, M3.5b 2, M3.5c 1 = 44 h at checkpoint 2 (day 11 = 44 h); + M4.1 3 + M4.2 3.5 = 50.5 h against 52 h of calendar (1.5 h slack, as the spec states). The header, section 10 text and *Estimates* line agree. 50.5 h is 0.5 h over the D8 "~50 h" figure, which D8 and r5 already treat as the budget, so this is not a new question.
- Nothing blocks everything except M1.1c, acceptable for a skeleton.

Round: 6
High: 0 (fixable 0, owner 0)
Medium: 2
Uncovered criteria: 0
File: _docs/spec-review/round-6/backlog.md
