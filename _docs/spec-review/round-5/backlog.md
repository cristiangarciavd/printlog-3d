# Backlog review - round 5

Scope: `spec-v1.8.md` section 10 (19 tasks: M0.1, M1.1a-c, M1.2a-b, M2.0, M2.1, M2.2, M3.1, M3.2, M3.3a-b, M3.4, M3.5a-c, M4.1, M4.2 with parts a/b) checked against sections 1-9, the Definition of Done (section 8), section 7, `_docs/spec/acceptance-cases.md` and `_docs/scorecard.md` criteria 1-6.
Excluded by decisions D1-D9: criteria 7-12 and what was deferred with them; the budget (~50 h, ~13 days, checkpoint 2 on day 11, cuts contingent, D8); `pytest-asyncio` as a test-only dependency (D9, I do not question the decision, only that no task carries it). The absence of `_docs/spec/*` (except `acceptance-cases.md`) and of `_docs/task-template.md` is not flagged (D5; M0.1 creates them). I used the template fields listed in section 10.
Scale: High = blocks a task from passing or a scorecard point; Medium = rework or ambiguity; Low = polish.

## 0. Status of round-4 findings

| Round-4 finding | Status |
| --- | --- |
| H-1 (M1.1b had no acceptance case, so the issue script fails) | Fixed. `acceptance-cases.md` has F17 (AC-DB-01..07, M1.1b/M1.1a) and AC-DOC-11 (dry run finds a row for each of the 19 IDs). I checked all 19 IDs appear in the Task column |
| M-1 (M4.2 too dense) | Partly fixed. M4.2 now says "one issue in two parts" (a: modal + UI test 5 ~1 h; b: closeout ~1.5 h), but the total stayed 2.5 h and the issue/PR mechanics are undefined. See M-3 |
| M-2 (M4.1 glyph/log AC) | Fixed. M4.1 AC states `job_id`, the `count=2` case, the font-lacks-the-code-points precondition, the `fpdf` logger and the `_docs/lessons.md` attribute; *Tests* has the count test |
| M-3 (M3.1 four items) | Partly fixed. *Tests* line, `Depends on` reason and quote inputs are in. The `job_state` fix is wrong (a `Literal`), see M-1 |
| L-1 (M2.0 depends on `M1.2b`) | Not fixed. Repeats as L-1 |
| L-2 (`filterwarnings` placement) | Not fixed. Repeats as L-2 |
| L-3 (M3.5c stale `M3.3`; M3.3b `500` body) | Not fixed. Repeats as L-3 |
| L-4 (`pythonpath = ["."]` no owner) | Not fixed in the task (section 7 now says "set in `M0.1`", but M0.1's AC does not list it). Folded into H-1 |
| L-5 (where the middleware stub is registered) | Not fixed. Repeats as L-4 |
| L-6 (M0.1 self-reference) | Not fixed. Repeats as L-5 |
| L-7 (UI test count and "CLI-created user" wording) | Not fixed. Repeats as L-6 |
| L-8 (`services/auth.py` has no owner) | Not fixed. Repeats as L-7 |

The r4 changelog lines name only the M4.1/M3.1/M4.2/M1.1b/H-1 fixes; the L items were never claimed, so these are repeats, not regressions.

## 1. Coverage table

### 1.1 Scorecard criteria 1-6 (max 12)

| # | Criterion | Task(s) | Status |
| --- | --- | --- | --- |
| S1 | Problem description (README) | M0.1 (minimum content, official example, limitations), M1.1c/M1.2a (quick start per D6), M4.2b (screenshots) | Covered |
| S2 | Spec + PUBLIC tracker, ACs, agent evidence | M0.1 (public repo, issue per task from `backlog.md` + cases, board, templates, branch protection, implementer comments), M4.2b (closed issues, comments, DoD table) | Covered. The M4.2 issue mechanics are unclear (M-3) |
| S3 | Agent team defined | M0.1 (`_docs/agents.md`, `implementer.md`, `qa-engineer.md`; the three reviewer agents already exist) | Covered |
| S4 | Context management | M0.1 (`AGENTS.md`, spec split, `index.md`); M1.1c adds NiceGUI API names | Covered |
| S5 | One command, UI -> service -> DB | M1.1a-c, M1.2a-b, M2-M4 | Covered |
| S6 | Unit AND integration tests incl. frontend, one command, passing | Unit: M1.1a/b, M2.0, M2.1, M3.1, M3.2, M3.5a/b, M4.1. Integration: M1.1c, M1.2a/b, M3.3a/b. UI: smoke x2 M1.1c; tests 1, 2, 2b M1.2b; 3 M3.4; 4 M3.5a; 5 M4.2a | Covered, but the test tooling (D9, `pythonpath`, importlib mode) has no owner (H-1) |

MVP criteria without a task: 0.

### 1.2 Definition of Done items

All 10 items map to tasks (1: M1.1a/c; 2: M1.2a/b; 3: M2.1/M2.2; 4: M3.2-M3.5c; 5: M2.0, M2.2, M3.4, M3.5a; 6: M4.1/M4.2a; 7: M1.1c/M1.2a; 8: M0.1, M1.1c, M4.2b; 9: M1.1a, M2.0; 10: M0.1, M4.2b).

### 1.3 Manual checklist (section 7) and UI tests

All 11 items have an owner (1 M1.2b; 2, 3, 6 M2.2 plus M3.5a; 4, 5 M3.5b; 7 M3.4; 8 M3.5a/M3.5b; 9 M4.2b; 10 M3.5c; 11 M1.1c). UI tests (1), (2), (2b) M1.2b; (3) M3.4; (4) M3.5a; (5) M4.2a. Each sits in a task that builds the feature.

### 1.4 Hidden scope

None found. Every bullet traces to sections 1-9 or D3-D6, D9.

## 2. Findings

### High

**H-1 - The pytest/pyproject test configuration has no owning task, and `pytest-asyncio` (D9) is not in any task or in the closed dependency list. Fixable.**
The header's closed list says `dev: pytest, httpx, pytest-mock, pypdf`, and `AGENTS.md` (M0.1) says a new dependency "requires explicit approval recorded in the task". D9 approves `pytest-asyncio` (dev group, `asyncio_mode = "strict"`) and section 7 mentions it, but M0.1's `pyproject.toml` AC just says "the closed dependency list", and M1.1c (the first task whose `User` tests need it) does not mention it. An implementer following the rules either cannot add it (blocking the M1.1c smoke check, which blocks everything after) or adds it without the recorded approval. The same gap holds for the other `[tool.pytest.ini_options]` entries that section 7 says are "set in `M0.1`": `pythonpath = ["."]` (needed by `tests.helpers` in M1.2b and `tests.run_all`), `addopts = "--import-mode=importlib"` (needed so same-named test files in `unit/`, `integration/`, `ui/` do not collide) and `asyncio_mode = "strict"`. M0.1's AC lists none of them (r4 L-4 repeated).
Fix: add to M0.1's `pyproject.toml` AC: "dev group = `pytest`, `httpx`, `pytest-mock`, `pypdf`, `pytest-asyncio` (approved by decision D9, test-only); `[tool.pytest.ini_options]` with `pythonpath = ["."]`, `addopts = "--import-mode=importlib"`, `asyncio_mode = "strict"`; no `tests/__init__.py`". Add the same dev-dependency line to the header *Target Stack* (spec reviewer file, so only flagged here). Move the `filterwarnings` entry decision to L-2.

### Medium

**M-1 - M3.1's `job_state` fix contradicts section 4.2. Fixable.**
M3.1 now says "`job_state` is a `Literal["OK","FAILED"]` parameter". Section 4.2 defines `compute_job_costs(job_state, existing_job | None, printer, filament, kwh_cost)` where `job_state` is the **merged final state** (grams, minutes, status, printer/filament ids). A bare status literal cannot carry `grams_used` or `print_time_minutes`, so the official example (`$ 659`) cannot be computed from it. M3.3a would then have to change the signature and rewrite M3.1's tests, the very rework r4 asked to avoid.
Fix: "M3.1 defines `JobState`, a frozen dataclass (`grams_used: Decimal`, `print_time_minutes: int`, `status: Literal["OK","FAILED"]`, `printer_id`, `filament_id`) in `services/pricing.py` with no Pydantic dependency; M3.3a builds it from the validated `PrintJobCreate` or from the stored job merged with the update". Also move the "Depends on `M2.1` because ..." sentence and the quote-example sentence into the template fields (*Depends on*, AC) instead of the loose paragraph after the AC list, since the issue script copies fields.

**M-2 - The smoke check records its results, but the tasks that depend on them do not say how. Fixable.**
Section 1.1 says the plugin's reset fixture name, the observed reset behavior, and the choice of the **second fallback** (`@require_session_page` on every page except `/login`) are recorded in `_docs/lessons.md` by the M1.1c smoke check. M1.1c's AC lists the API names for `AGENTS.md` but not the reset fixture name, the reset behavior, or the fallback decision. M1.2b ("the real auth middleware replaces the stub inside `register_ui()`") has no AC for the case where the fallback was chosen (decorator on pages, and UI test 2b/middleware tests asserting through it). If the smoke check chooses the fallback, M1.2b's scope changes silently.
Fix: M1.1c AC: "records in `_docs/lessons.md`: installed NiceGUI version, the plugin's reset fixture name and reset behavior, and one of (middleware kept / `register_ui()` re-adds it / second fallback `@require_session_page`)". M1.2b AC: "if `_docs/lessons.md` records the second fallback, `register_ui()` wraps every page except `/login` with `@require_session_page`, which calls the same check function; UI tests (1), (2), (2b) pass through it".

**M-3 - M4.2 is split in the text but not in the tracker, and its hours are still unrealistic. Fixable (hours within D8).**
(a) Mechanics: one task ID (`M4.2`, one issue, `Closes #n`) now has two parts. Two PRs cannot both say `Closes #n` (the first would close the issue). Say: part a's PR uses `Refs #n`, part b's uses `Closes #n`, or make them two issues and add `M4.2a`/`M4.2b` rows to `acceptance-cases.md` and the dry-run list (then 20 issues, and AC-DOC-11 changes).
(b) Circularity: the M4.2 AC "every §10 issue is closed by a merged PR that references it" includes M4.2's own issue, which only closes when the PR that checks it merges. State "all issues except `M4.2` are checked before the PR; `M4.2` is evidenced by the closeout PR itself".
(c) Hours: a = ~1 h and b = ~1.5 h still total the old 2.5 h. Part a (modal with five fields, validation, live total, in-flight guard, `run.io_bound`, download, UI test 5) at 1 h is also the target of cut B, which says it saves ~1 h, i.e. all of a. Part b is a full 11-item manual run, a Windows `pytest` run, three screenshots, 19 issue checks and a 10-row DoD table in 1.5 h with no code, and it is the first thing to slide past day 13. r4 asked for ~1.5 h + ~2 h, taking the 1 h from slack.
Fix: set a = 1.5 h, b = 2 h (total 50 h = the D8 budget, still inside the 52 h calendar; checkpoints unchanged); cut B then saves ~1 h of the 1.5 h. Update the total in the *Estimates* line and the "~49 h" mentions.

**M-4 - M1.1c is overloaded for 3.5 h and mixes two features. Fixable.**
M1.1c contains: `main.py`/`entry.py`/`run()`, the skeleton page and `register_ui()`, the `client` fixture, validation exits, the D6 secrets generation with its `.env` rules (newline, line endings, BOM, `cache_clear()`, unwritable file, 5+ cases AC-RUN-01..05/13/14, AC-CFG-03), the NiceGUI smoke check (upload, download, two `User` tests, both file orders, fallback decision), the manual checklist item 11, and a manual Windows run that gates the merge. It is the task that blocks everything, so an overrun here moves every checkpoint. The first-run secrets generation is independent of the skeleton (the skeleton can start with secrets set by hand) and `M1.2a` already owns the admin half of D6.
Fix: move the secrets-generation part and its tests (AC-RUN-01..05, 13, 14, AC-CFG-03) from M1.1c to M1.2a (or a new `M1.1d`), re-balance the hours (M1.1c ~2.5 h, the other task +1 h; the total is unchanged), and let M1.1c's `run()` fail with the one-line error on a missing secret until then. If the owner prefers the current shape, say that M1.1c is expected to take ~4.5 h and that the day-6 checkpoint absorbs it with cut A.

### Low

- **L-1: M2.0** still depends on `M1.2b` (r4 L-1), which it no longer uses since the header moved to M1.2b. Remove it; `M2.2` and `M3.4` get the layout through `M1.2b` transitively. M2.0 also sits in milestone M2 but runs after M3.2 (the order is explicit, so only relabel if the board is by milestone).
- **L-2: `filterwarnings` entry** is in M1.1a's AC, and its test (round-trip `Decimal("27.2")`, AC-DB-03) is in M1.1b. Move the entry to M1.1b (or add the test to M1.1a).
- **L-3: M3.5c and M3.3b.** M3.5c *Tests* still says "covered by the job-service delete integration test (`M3.3`)": use `M3.3a`, and say the UI part (confirmation, stale-tab `not_found`) is checked only by manual item 10. M3.3b's AC omits the `500` body `{"detail": "Internal server error"}` (section 6): add it with an exception handler on the parent app and one integration test.
- **L-4: where the middleware stub is registered.** M1.1c's first AC puts the stub in `main.py` "registered before `ui.run_with`"; its smoke check says "registered by `register_ui()`", and section 1.1 says `main.py` calls `register_ui()` before `ui.run_with`. Say once: "the stub is added by `register_ui()`, which `main.py` calls before `ui.run_with`".
- **L-5: M0.1 self-reference.** The M0.1 PR "references its own issue", but `scripts/create_issues.py` is part of M0.1. State that the M0.1 issue is created by hand before the PR is opened (the script then skips or recreates it).
- **L-6: UI test count and wording.** D3 accepted 3-5 tests; section 7 now lists (1), (2), (2b), (3), (4), (5) plus two smoke `User` tests. Say "5 scenarios, one with a second case (2b)" and whether the two smoke tests stay in the repository (AC-UIT-10 suggests yes). Section 7 test (2) still says "a CLI-created user" while the same paragraph says UI tests use `services/user.py`; use one wording.
- **L-7: `services/auth.py`** (login: verify password, build session values) is in the section 2 tree but in no AC. M1.2b's `/login` needs it, and `services/user.py` (used by UI tests) is also unnamed. Put both in M1.2a's AC next to password hashing.
- **L-8: M0.1 size.** 4 h for the tree of docs, the spec split into ten files, CI, the issue script with the exact-ID matching, 19 issues, the board and branch protection is tight but docs-only; an overrun is absorbed by the end slack. No change required; noted only because the issue script's parsing of `backlog.md` is real code.

## 3. Per-task checks

| Task | One PR? | Checkable ACs? | Read first? | Dependencies | Own tests? |
| --- | --- | --- | --- | --- | --- |
| M0.1 | Heavy, docs only (accepted) | Yes; pytest config missing (H-1) | Yes | OK | Placeholder test, green CI |
| M1.1a | Yes | Yes | Yes | OK | Yes |
| M1.1b | Yes | Yes | Yes | OK | Yes; cases exist now |
| M1.1c | Heavy (M-4) | Smoke check outputs incomplete (M-2) | Yes | OK | Yes |
| M1.2a | Yes | Yes | Yes | OK | Yes |
| M1.2b | Yes | Fallback case missing (M-2) | Yes | OK | Yes (middleware, UI 1, 2, 2b, log case) |
| M2.0 | Yes | Yes | Yes | Stale `M1.2b` (L-1) | Yes |
| M2.1 | Yes | Yes | Yes | OK | Yes |
| M2.2 | Yes | Yes | Yes | OK | Parsing table; rest manual |
| M3.1 | Yes | `job_state` wrong (M-1) | Yes | OK, reason in a loose paragraph | Yes |
| M3.2 | Yes | Yes | Yes | OK | Yes |
| M3.3a | Yes | Yes | Yes | OK | Yes, with log case |
| M3.3b | Yes | Yes (L-3) | Yes | OK | Yes |
| M3.4 | Yes | Yes | Yes | OK | UI test 3 |
| M3.5a | Largest, accepted | Yes | Yes | OK | Yes |
| M3.5b | Yes | Yes | Yes | OK | Pure intent helper test |
| M3.5c | Yes | Yes | Yes | OK | Manual for the UI part (L-3) |
| M4.1 | Yes | Yes | Yes | OK | Yes, with log case |
| M4.2 | Two parts, issue mechanics undefined (M-3) | Yes | Yes | OK | UI test 5 and manual run |

## 4. Order and walking skeleton

- M1.1a-c is a real walking skeleton: page at `/` -> `services/printer.py` -> SQLite, `uv run printlog`, migrations, `client` fixture, two `User` tests, CI green from M0.1, Windows run before merge. Its weight is the only concern (M-4).
- No cycles. Graph: M0.1 -> M1.1a -> M1.1b -> M1.1c -> M1.2a -> {M1.2b, M2.1, M3.2}; M2.1 -> M3.1 -> M2.0; {M2.0, M2.1} -> M2.2; {M2.1, M3.1, M3.2} -> M3.3a -> M3.3b; {M2.2, M3.3} -> M3.4 -> M3.5a -> {M3.5b, M3.5c}; {M3.1, M3.3} -> M4.1; {M2.0, M3.4, M3.5, M4.1} -> M4.2a -> M4.2b. The execution order respects every dependency, and cut targets (M3.2; M4.1/M4.2) are unstarted at their checkpoints. After M-3, cuts B/C should name `M4.2a`.
- Arithmetic re-checked: 23.5 h at checkpoint 1 (day 6 = 24 h), 43.5 h at checkpoint 2 (day 11 = 44 h), total 49 h, 52 h of calendar. With M-3 (+1 h) the total is 50 h, equal to the D8 budget; this is not a new owner question.
- Nothing blocks everything except M1.1c, acceptable for a skeleton.

Round: 5
High: 1 (fixable 1, owner 0)
Medium: 4
Uncovered criteria: 0
File: _docs/spec-review/round-5/backlog.md
