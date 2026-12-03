# Backlog review - round 4

Scope: `spec-v1.8.md` section 10 (19 tasks: M0.1, M1.1a-c, M1.2a-b, M2.0, M2.1, M2.2, M3.1, M3.2, M3.3a-b, M3.4, M3.5a-c, M4.1, M4.2) checked against sections 1-9, the Definition of Done (section 8), `_docs/spec/acceptance-cases.md` and `_docs/scorecard.md` criteria 1-6.
Excluded by decisions: criteria 7-12 and what was deferred with them (D1, D2, D7); the budget (~50 h, ~13 days, checkpoint 2 on day 11, cuts contingent) is set by D8. The absence of `_docs/spec/*` (except `acceptance-cases.md`) and of `_docs/task-template.md` is not flagged (D5; M0.1 creates them). I used the template fields listed in section 10.
Scale: High = blocks a task from passing or a scorecard point; Medium = rework or ambiguity; Low = polish.

## 0. Status of round-3 findings

| Round-3 finding | Status |
| --- | --- |
| M-1 (`Money` needed by M1.1a) | Fixed. `TrimmedStr`/`Money` and their tests are in M1.1a; M2.1 completes the file |
| M-2 (no slack; cuts without hours) | Fixed. Hours per cut (A 1.5-2, B ~1, C ~0.5) and a rule for a miss larger than the cuts are in section 10. Estimates re-added: checkpoint 1 = 23.5 h (day 6 = 24 h), checkpoint 2 = 43.5 h (day 11 = 44 h), total 49 h. M0.1 was not split (optional); see M-1 below for the last task |
| M-3 (`/` page and registration owned by nobody) | Fixed. M1.1c registers the page at `/` through `register_ui()`; M1.2b uses `layout.py` and asserts the header; M3.4 replaces the body. One small ambiguity remains (L-5) |
| M-4 (case IDs `M3.3`) | Mostly fixed. Cases use `M3.3a`/`M3.3b`, and the script matches exact IDs and fails on a task with no cases. But **M1.1b has no case**, so the script fails (H-1) |
| L-1 (M2.0 stale `M1.2b` dependency / ID) | Not fixed, repeats as L-1 |
| L-2, L-4, L-5 (M3.1 *Tests* line, dependency reason, example inputs, `job_state` type) | Not fixed, third round. Promoted to M-3 |
| L-3 (`filterwarnings` placement) | Not fixed (M1.1a still lists it; the round-trip test is in M1.1b). Repeats as L-2 |
| L-6 (M3.5c stale `M3.3`; M3.3b `500` body) | Not fixed. Repeats as L-3 |
| L-7 (section 2 tree) | Fixed: `scripts/`, `tests/helpers.py`, `tests/run_all.py`, `ui/pages.py`, `tests/ui/conftest.py`, `services/auth.py` are in the tree. `pythonpath = ["."]` still has no owner (L-4) |
| L-8 (M0.1 self-reference) | Not fixed. Repeats as L-6 |

## 1. Coverage table

### 1.1 Scorecard criteria 1-6 (max 12)

| # | Criterion | Task(s) | Status |
| --- | --- | --- | --- |
| S1 | Problem description (README) | M0.1 (minimum content, limitations), M1.2a (quick start), M4.2 (screenshots) | Covered |
| S2 | Spec + PUBLIC tracker, ACs, agent evidence | M0.1 (public repo, issue per task, board, templates, branch protection, implementer comments), M4.2 (every issue closed by a merged PR, implementer comment, DoD table) | Covered. M0.1's issue script AC cannot pass today (H-1) |
| S3 | Agent team defined | M0.1 (`_docs/agents.md`, `implementer.md`, `qa-engineer.md`; the three reviewer agents already exist in `.claude/agents/`) | Covered |
| S4 | Context management | M0.1 (`AGENTS.md`, spec split, `index.md`); M1.1c adds NiceGUI API names | Covered |
| S5 | One command, UI -> service -> DB | M1.1a-c, M1.2a-b, M2-M4 | Covered |
| S6 | Unit AND integration tests incl. frontend, one command, passing | Unit: M1.1a/b, M2.0, M2.1, M3.1, M3.2, M3.5a/b, M4.1. Integration: M1.1c, M1.2a/b, M3.3a/b. UI: smoke x2 M1.1c, tests 1, 2, 2b M1.2b, 3 M3.4, 4 M3.5a, 5 M4.2 | Covered |

MVP criteria without a task: 0.

### 1.2 Definition of Done items

All 10 items map to tasks (1: M1.1a/c; 2: M1.2a/b; 3: M2.1/M2.2; 4: M3.2-M3.5c; 5: M2.0, M2.2, M3.4, M3.5a; 6: M4.1/M4.2; 7: M1.1c/M1.2a; 8: M0.1, M1.1c, M4.2; 9: M1.1a, M2.0; 10: M0.1, M4.2).

### 1.3 Manual checklist (section 7) and UI tests

All 11 items have an owner (1 M1.2b; 2, 3, 6 M2.2 plus M3.5a; 4, 5 M3.5b; 7 M3.4; 8 M3.5a/M3.5b; 9 M4.2; 10 M3.5c; 11 M1.1c). UI tests (1), (2), (2b) M1.2b; (3) M3.4; (4) M3.5a; (5) M4.2. Each sits in a task that builds the feature.

### 1.4 Hidden scope

None found. Every bullet traces to sections 1-9 or D3-D6. Only observation: the UI suite is now 6 named tests plus 2 smoke tests (L-7).

## 2. Findings

### High

**H-1 - M0.1's issue script fails on day 1 because `M1.1b` has no case in `acceptance-cases.md`. Fixable.**
M0.1 requires `scripts/create_issues.py` to fail if a task ID has no row in `acceptance-cases.md` (exact ID match). I listed every task ID used in that file: all 19 tasks appear except `M1.1b`. Its content (models, initial migration, migration test, `grams_used` round-trip, longest label fits) is covered by no case. As written, the M0.1 AC cannot be met without someone editing the cases file, and the first PR would stall or the rule would be quietly relaxed.
Fix: add at least two cases for `M1.1b` (e.g. migration from empty DB equals models; `27.2` round-trips as `Decimal("27.2")`; a 204-character label fits `String(210)`), assigned by the acceptance reviewer before M0.1 starts. Add to M0.1: "the script is run in dry-run mode in CI or by hand and lists 19 issues".

### Medium

**M-1 - M4.2 is the last task, the densest, and carries the whole closeout; an overrun has no remedy. Fixable.**
M4.2 (2.5 h) contains: the quote modal (defaults, validation, live total, download, in-flight guard), UI test 5, the full 11-item manual checklist (needed for item 9 and the "one full run"), the closeout Windows run, README screenshots, tracker evidence for 19 issues, and the 10-row DoD evidence table. A full manual run alone plausibly takes ~1 h. Cuts B/C remove ~1.5 h of modal work but not the checklist, Windows run or DoD table; the "miss larger than the cuts" rule says its manual items slide past day 13, which means the MVP is declared late exactly at the DoD step. It is also not one reviewable PR.
Fix: split into `M4.2a` (quote modal + UI test 5, ~1.5 h; the target of cuts B/C) and `M4.2b` (closeout: full checklist run, Windows run, screenshots, tracker evidence, DoD table, ~2 h, no code). Total estimate becomes ~50 h at most, still inside D8's ~50 h and the 52 h calendar. Update dependencies (`M4.2b` depends on `M4.2a`) and the issue count (20). If the owner prefers no split, state the realistic hours (3.5-4 h) and take them from the stated 3 h slack.

**M-2 - M4.1 AC does not make the glyph/log behavior checkable. Fixable.**
Section 1.1 defines: `fpdf` logger set to `ERROR` at import of `pdf_generator.py`, one own `WARNING` with `job_id` and the count of distinct missing code points only when `> 0` (`"🙂🙂 中"` -> `count=2`), the attribute used recorded in `_docs/lessons.md`, and the fallback if fpdf2 raises. M4.1's AC only says "never make generation fail (section 1.1 PDF)". The tests line lists the emoji/CJK case but not the `caplog` assertion of the count, nor the lessons entry. Also, section 5 says the PDF service re-reads the stored job at download (`not_found`, `failed_job_quote`), and M4.1 does not say the service takes `job_id`, not a job object.
Fix: add to M4.1 AC: "logs one WARNING `printlog.services.pdf_generator` with `job_id` and `count=2` for `"🙂🙂 中"`, nothing when count is 0; no fpdf2 warning leaks to logs; the character-map attribute used is written to `_docs/lessons.md`"; "the service takes `(db, job_id, QuoteRequest)` and reads the stored job (`NotFoundError` if deleted)". Add the `caplog` count test to *Tests*.

**M-3 - M3.1 carries four unfixed items from rounds 2-3. Fixable.**
(a) No *Tests* line (ACs say "Unit tests verify", which is acceptable, but the template field is empty); (b) no reason for `Depends on M2.1` (it needs `Money`/`Grams` bounds for the maximum-bounds test; `Money` is already in M1.1a, so the real need is `Grams` and the catalog schemas); (c) the quote example "`$ 7.118` / discount `790`" does not state its inputs (tier `3x` = 1977, quantity 4, discount 10 %); (d) `compute_job_costs(job_state, ...)` is tested before `PrintJobCreate` exists (M3.3a), so `job_state` has no defined type.
Fix: add a *Tests* line; "Depends on `M2.1` (for `Grams` and the catalog bounds used by the maximum-bounds test)"; state the three quote inputs; say M3.1 defines `job_state` as a plain dataclass/protocol with no Pydantic dependency, which M3.3a fills.

### Low

- **L-1: M2.0.** Still depends on `M1.2b`, which it no longer uses (the layout moved), and sits in the Catalogs milestone while running after M3.2. Remove `M1.2b` from *Depends on* or rename it. Note that M2.2 and M3.4 get the layout through M1.2b transitively, so removing it is safe.
- **L-2: `filterwarnings` entry** is listed in M1.1a, but the test proving it is in M1.1b. Move the entry to M1.1b or add the round-trip test to M1.1a.
- **L-3: M3.5c and M3.3b.** M3.5c *Tests* still says "covered by the job-service delete integration test (`M3.3`)": use `M3.3a` and say the UI part (confirmation, stale-tab `not_found`) is manual item 10 only. M3.3b AC still omits the `500` body `{"detail": "Internal server error"}` of section 6 (needs an exception handler on the parent app and an integration test).
- **L-4: `pythonpath = ["."]`** in `[tool.pytest.ini_options]` (section 7, needed for `tests.helpers` and `tests.run_all`) has no owner. Add to M0.1's `pyproject.toml` AC or to M1.1a with the conftest.
- **L-5: where the middleware stub is registered.** M1.1c's first AC puts the stub in `main.py` before `ui.run_with`; its smoke check says the stub is "registered by `register_ui()`", and section 1.1 says `main.py` calls `register_ui()`. Say once: "the stub is added by `register_ui()`, which `main.py` calls before `ui.run_with`".
- **L-6: M0.1 self-reference.** The M0.1 PR "references its own issue" but the script that creates issues is part of M0.1. State that the M0.1 issue is created by hand before the PR is opened.
- **L-7: UI test count.** D3 accepted "3-5 tests"; the backlog now has tests 1, 2, 2b, 3, 4, 5 plus two smoke `User` tests in M1.1c (8 total). This is not a decision violation (2b splits one middleware case; the smoke tests are throwaway checks), but say in section 7 that the suite is "5 scenarios + 2b", and whether the two smoke tests stay in the repository. Also section 7 says test (2) logs in with a "CLI-created user" while the same paragraph says UI tests create users through `services/user.py`; use one wording.
- **L-8: `services/auth.py`.** It is in the section 2 tree, but no task names the login function (verify password, build session values) that M1.2b's `/login` calls. Put it in M1.2a's AC (next to "password hashing") or M1.2b's.

## 3. Per-task checks

| Task | One PR? | Checkable ACs? | Read first? | Dependencies | Own tests? |
| --- | --- | --- | --- | --- | --- |
| M0.1 | Heavy, docs only (accepted) | Yes; issue script AC blocked by H-1 | Yes | OK | Placeholder test, green CI |
| M1.1a | Yes | Yes | Yes | OK | Yes |
| M1.1b | Yes | Yes | Yes | OK | Yes; no acceptance case (H-1) |
| M1.1c | Heavy, accepted | Yes; smoke check manual | Yes | OK | Yes |
| M1.2a | Yes | Yes | Yes | OK | Yes |
| M1.2b | Yes | Yes | Yes | OK | Yes (middleware, UI 1, 2, 2b, log case) |
| M2.0 | Yes | Yes | Yes | Stale `M1.2b` (L-1) | Yes |
| M2.1 | Yes | Yes | Yes | OK | Yes |
| M2.2 | Yes | Yes | Yes | OK | Parsing table; rest manual |
| M3.1 | Yes | Partly (M-3) | Yes | Reason missing | No *Tests* line (M-3) |
| M3.2 | Yes | Yes | Yes | OK | Yes |
| M3.3a | Yes | Yes | Yes | OK | Yes, with log case |
| M3.3b | Yes | Yes (L-3) | Yes | OK | Yes |
| M3.4 | Yes | Yes | Yes | OK | UI test 3 |
| M3.5a | Largest, accepted | Yes | Yes | OK | Yes |
| M3.5b | Yes | Yes | Yes | OK | Pure intent helper test |
| M3.5c | Yes | Yes | Yes | OK | Manual only for the UI part (L-3) |
| M4.1 | Yes | Partly (M-2) | Yes | OK | Yes, with log case |
| M4.2 | No, dense (M-1) | Yes | Yes | OK | UI test 5 and manual run |

## 4. Order and walking skeleton

- M1.1a-c is a real walking skeleton: page at `/` -> `services/printer.py` -> SQLite, `uv run printlog`, migrations, `client` fixture, two `User` tests, CI green from M0.1, Windows run before merge. M1.1c is the only task that blocks everything, acceptable for a skeleton.
- No cycles. Graph: M0.1 -> M1.1a -> M1.1b -> M1.1c -> M1.2a -> {M1.2b, M2.1, M3.2}; M2.1 -> M3.1 -> M2.0; {M2.0, M2.1} -> M2.2; {M2.1, M3.1, M3.2} -> M3.3a -> M3.3b; {M2.2, M3.3} -> M3.4 -> M3.5a -> {M3.5b, M3.5c}; {M3.1, M3.3} -> M4.1; {M2.0, M3.4, M3.5, M4.1} -> M4.2. The backward edge of round 3 (M1.1a -> `Money`) is gone.
- The execution order respects every dependency. Cut A targets M3.2, cuts B/C target M4.1/M4.2, all unstarted at their checkpoints. After the M-1 split, cuts B/C should name `M4.2a`.
- Arithmetic check: 23.5 h at checkpoint 1 (day 6 = 24 h), 43.5 h at checkpoint 2 (day 11 = 44 h), total 49 h, 52 h of calendar. Slack at each checkpoint is 0.5 h, so a first miss is absorbed only by cut A (~1.5-2 h, M3.2) and then by the 3 h end slack; this is as set by D8 and is not re-raised.

Round: 4
High: 1 (fixable 1, owner 0)
Medium: 3
Uncovered criteria: 0
File: _docs/spec-review/round-4/backlog.md
