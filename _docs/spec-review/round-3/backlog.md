# Backlog review - round 3

Scope: `spec-v1.8.md` section 10 (19 tasks: M0.1, M1.1a-c, M1.2a-b, M2.0, M2.1, M2.2, M3.1, M3.2, M3.3a-b, M3.4, M3.5a-c, M4.1, M4.2) checked against sections 1-9, the Definition of Done (section 8) and `_docs/scorecard.md` criteria 1-6.
Excluded by decisions: criteria 7-12 and everything deferred with them (D1, D2, D7); the budget (~50 h, ~13 days, checkpoint 2 on day 11, cuts contingent) is set by D8. The absence of `_docs/spec/*` (except `acceptance-cases.md`) and of `_docs/task-template.md` is not flagged (D5; M0.1 creates them). I used the template fields listed in section 10 (*Read first*, *Context*, *Depends on*, *Acceptance Criteria*, *Tests*) because the file does not exist yet.
Scale: High = blocks a task from passing or a scorecard point; Medium = rework or ambiguity; Low = polish.

## 0. Status of round-2 findings

| Round-2 finding | Status |
| --- | --- |
| H1 (M1.2b header and UI test 2, manual item 2) | Fixed. `ui/layout.py` moved to M1.2b; manual item 2 moved to M2.2. One leftover in M-3 below |
| M-1 (missing secret vs D6) | Fixed (M1.1c tests a 31-character secret; DoD item 1 reworded) |
| M-2 (M3.4 without tests; UI test 3) | Fixed (UI test 3 in M3.4, row buttons rendered there) |
| M-3 (M3.3 / M3.5a too large) | M3.3 split into a/b with `M2.1` dependency. M3.5a kept whole, flagged "the longest task" (accepted option); see M-2 |
| M-4 (log test split) | Fixed (M1.2b helper + failed login, M3.3a job save, M4.1 PDF) |
| M-5 (checklist items 8, 11) | Fixed (item 8 large-photo in M3.5b; item 11 in M1.1c) |
| M-6 (M0.1 ACs: public repo, branch protection, evidence, README limits) | Fixed. Case-ID re-mapping only partly fixed, see M-4 |
| M-7 (estimates) | Fixed (estimates added; sum checked below) |
| M-8 (M1.1c middleware stub) | Fixed |
| L-1 M2.0 numbering | Partly fixed (a note "runs after M3.2" was added); remaining nit in L-1 |
| L-2, L-4, L-5 | Not fixed, repeat as L-2, L-3, L-4 (low) |
| L-3 (M4.2 dependencies) | Fixed |

## 1. Coverage table

### 1.1 Scorecard criteria 1-6 (max 12)

| # | Criterion | Task(s) | Status |
| --- | --- | --- | --- |
| S1 | Problem description (README) | M0.1 (README minimum content, limitations list), M1.2a (quick start), M4.2 (screenshots) | Covered |
| S2 | Spec + PUBLIC tracker, ACs, evidence agents used it | M0.1 (public repo, issue per task, board, templates, branch protection, "implementer comments"), M4.2 (every issue closed by a merged PR with an implementer comment; DoD table) | Covered, with checkable ACs |
| S3 | Agent team defined | M0.1 (`_docs/agents.md`, `implementer.md`, `qa-engineer.md`) | Covered |
| S4 | Context management (AGENTS.md + modular docs) | M0.1 (`AGENTS.md`, spec split, `index.md`); M1.1c adds the NiceGUI API names to `AGENTS.md` | Covered |
| S5 | Application, one command, UI -> service -> DB | M1.1a-c (skeleton), M1.2a-b (first run, login), M2-M4 | Covered |
| S6 | Unit AND integration tests incl. frontend, one command, passing | Unit: M1.1a/b, M2.0, M2.1, M3.1, M3.2, M3.5a/b, M4.1. Integration: M1.1c, M1.2b (middleware), M3.3a/b. UI: tests 1-2 M1.2b, 3 M3.4, 4 M3.5a, 5 M4.2 | Covered |

MVP criteria without a task: 0.

### 1.2 Definition of Done items

All 10 items map to tasks (1: M1.1a/c; 2: M1.2a/b; 3: M2.1/M2.2; 4: M3.2-M3.5c; 5: M2.0, M2.2, M3.4, M3.5a; 6: M4.1/M4.2; 7: M1.1c/M1.2a; 8: M0.1, M1.1c, M4.2; 9: M1.1a, M2.0; 10: M0.1, M4.2).

### 1.3 Manual checklist items (section 7)

| Item | Task | | Item | Task |
| --- | --- | --- | --- | --- |
| 1 | M1.2b | | 7 | M3.4 |
| 2 | M2.2 | | 8 | M3.5a (double click), M3.5b (large photo) |
| 3 | M2.2 (price), M3.5a (grams) | | 9 | M4.2 |
| 4, 5 | M3.5b | | 10 | M3.5c |
| 6 | M2.2, M3.5a | | 11 | M1.1c |

All 11 have an owner.

### 1.4 UI tests (D3)

(1), (2) M1.2b; (3) M3.4; (4) M3.5a; (5) M4.2. Each sits in a task that builds the feature (except the `/` page dependency in M-3).

### 1.5 Hidden scope

None. Every bullet traces to sections 1-9 or to D3-D6. Items that are not in the section 2 tree but are required by tasks are listed in L-7.

## 2. Findings

### High

None.

### Medium

**M-1 - M1.1a depends on a task that comes later (`Money`). Fixable.**
M1.1a's AC validates `DEFAULT_KWH_COST` (rounded up, `0`-`10000`) and its test is "settings bounds". Section 1.1 says `DEFAULT_KWH_COST` reuses the `Money` validator, and section 2 puts `Money` in `schemas/types.py`, which M2.1 builds (after M1.1a, M1.1b, M1.1c, M1.2a, M1.2b). M1.1a cannot reuse a type that does not exist yet.
Fix: move the first version of `schemas/types.py` (`TrimmedStr`, `Money`, and the Decimal `BeforeValidator` with its unit tests) into M1.1a, and keep in M2.1 only `Grams`, `Percent`, the catalog schemas and the remaining error-type tests. Alternative: M1.1a uses a private validator in `config.py` and M2.1 refactors it, but that duplicates the rule the spec says must exist once.

**M-2 - Schedule has no slack, and the contingency cuts cannot absorb a miss. Fixable (add data); no new owner decision, D8 stands.**
Estimates sum correctly: checkpoint 1 = 4 + 2.5 + 2.5 + 3.5 + 3 + 3 + 3 + 2 = 23.5 h against 24 h (day 6); checkpoint 2 = 43.5 h against 44 h (day 11); total 49 h against 52 h of calendar (13 x 4 h) and the ~50 h budget. Slack is 0.5 h at each checkpoint. Three tasks look optimistic for what their ACs contain:
- M0.1 (4 h): spec split into ~10 files, 5 process docs, README, `.env.example`, `pyproject` + `uv lock`, CI, two agent prompts, issue/PR templates, the `gh` issue script for 19 issues, public repo and branch protection.
- M1.1c (3.5 h): since D6 it also holds secret generation into `.env` (unwritable-file case, cache clear), the six-part smoke check with a possible `tests.run_all` fallback, the `client` fixture, and the Windows run.
- M3.5a (3.5 h): the largest AC list (preview, four input helpers, selectors, `diff_job_form()`, snapshots, errors, guard, two UI test families, three manual items).
The cuts do not help early: before checkpoint 1 only cut A exists (a few image edge cases inside M3.2); cuts B and C only touch M4. An overrun in M0.1-M3.1 or in M3.5a has no listed remedy.
Fix: write the hours each cut saves next to A, B, C (for example A ~0.5 h, B ~0.5 h, C ~0.5 h) and state which task slides if checkpoint 1 or 2 is missed by more than that. Optionally split M0.1 into M0.1a (docs, CI, README) and M0.1b (spec split, tracker, issue script) so the board shows progress and the PR size stays reviewable.

**M-3 - The `/` page and the page registration are owned by nobody before M3.4. Fixable.**
M1.1c builds "a minimal NiceGUI page listing printers" (no URL given). M1.2b's UI tests need `/`: test (1) ends on `/login` (works through the middleware even without a page), but test (2) must end on `/` **with the header visible**, and the header (`ui/layout.py`) is rendered by a page. M1.2b's AC does not say that the skeleton page is `/`, nor that it uses the layout. Also section 1.1 requires an idempotent `ui.pages.register_pages()` (re-run per test by the `User` plugin) but no task names it, and section 2 has no `ui/pages.py` (see L-7). Without it the UI-test setup invented in M1.1c is undefined.
Fix: M1.1c AC: the skeleton page is registered at `/` through `register_pages()` (idempotent, called from `main.py`); M1.2b AC: the page uses `layout.py` and the logged-in `User` test asserts the header texts; M3.4 replaces the skeleton page body, not the registration.

**M-4 - Acceptance cases still point to task IDs that do not exist as issues. Fixable.**
Round-2 M-6 asked for the lettered IDs. `_docs/spec/acceptance-cases.md` now uses M1.1a-c, M1.2a-b, M3.5a-c, but the job-service and image-route cases (AC-JOB-*, AC-RTE-01..05, 07..09, about 50 rows) use `M3.3`, which was split into `M3.3a` (service) and `M3.3b` (route). The `gh` script links cases to each issue by task ID, so the issues `M3.3a` and `M3.3b` would find none (or both, if matched by prefix). The same file is the evidence list for the qa-engineer.
Fix: re-map AC-RTE-01..05, 07..09 to `M3.3b`, the AC-JOB rows to `M3.3a` (the acceptance reviewer or M0.1 does this), and add to M0.1's script an AC: "each issue lists at least one case; the script fails if a task ID has none". Also check the rows that cite `M3.5` or `M4.1, M3.4` pairs after the re-map.

### Low

- **L-1: M2.0 order and dependencies.** M2.0 sits in the Catalogs milestone, depends on `M1.2b` although it no longer uses anything from it (the layout moved), and is executed after M3.2. The "runs after `M3.2`" note exists, but the stale `M1.2b` dependency and the ID are confusing on the board. Fix: remove `M1.2b` from *Depends on*, or rename it `M3.1b`.
- **L-2: M3.1 still has no *Tests* line** (round-2 L-2), and does not say why it depends on `M2.1` (the maximum-bounds test needs the schema bounds). Add the line and the reason.
- **L-3: `filterwarnings` entry placed before the column exists** (round-2 L-4). M1.1a lists it; the Decimal round-trip test that proves it is in M1.1b. Move the entry to M1.1b.
- **L-4: M3.1 example inputs** (round-2 L-5): "quote total `$ 7.118` / discount `790`" does not state its inputs (tier `3x` = 1977, quantity 4, discount 10 %). State them once, per section 4.3.
- **L-5: M3.1 and `job_state` type.** `compute_job_costs(job_state, ...)` is tested in M3.1, but `PrintJobCreate` is created in M3.3a. Say that M3.1 defines `job_state` as a plain dataclass or protocol (no Pydantic dependency), which M3.3a then fills.
- **L-6: M3.5c and M3.3b test statements.** M3.5c says tests are "covered by the delete integration test (`M3.3`)": the reference is stale (M3.3a), and the UI part (confirmation, `not_found` on a stale tab) has only manual item 10, which section 7 accepts, so say so. M3.3b's AC omits the `500` body `{"detail": "Internal server error"}` (AC-RTE-09, section 6); add it.
- **L-7: Section 2 tree misses files that tasks create:** `scripts/` (M0.1 issue script), `tests/helpers.py` (M1.2b), `tests/run_all.py` (only if the M1.1c fallback applies), `ui/pages.py` (or wherever `register_pages()` lives), `services/auth.py` login function (M1.2b uses it; no task names it explicitly). Update the tree so the implementer does not invent locations.
- **L-8: M0.1 self-reference.** The M0.1 PR "references its own issue", but the script that creates issues is part of M0.1. Say that the M0.1 issue is created by hand (or by the first script run) before the PR is opened.

## 3. Per-task checks

| Task | One PR? | Checkable ACs? | Read first? | Dependencies | Own tests? |
| --- | --- | --- | --- | --- | --- |
| M0.1 | Heavy, docs only (M-2) | Yes (public repo, branch protection, tracker) | Yes | OK | Placeholder test, green CI |
| M1.1a | Yes | Yes | Yes | Needs `Money` (M-1) | Yes |
| M1.1b | Yes | Yes | Yes | OK | Yes |
| M1.1c | Heavy (M-2) | Yes; smoke check manual | Yes | OK | Yes; page URL/registration (M-3) |
| M1.2a | Yes | Yes | Yes | OK | Yes |
| M1.2b | Yes | Yes; `/` page assumed (M-3) | Yes | OK | Yes (middleware, UI 1-2, log case) |
| M2.0 | Yes | Yes | Yes | Stale `M1.2b` (L-1) | Yes |
| M2.1 | Yes | Yes | Yes | OK | Yes |
| M2.2 | Yes | Yes | Yes | OK | Parsing table; rest manual |
| M3.1 | Yes | Yes (L-4) | Yes | Reason missing (L-2) | No *Tests* line (L-2) |
| M3.2 | Yes | Yes | Yes | OK | Yes |
| M3.3a | Yes | Yes | Yes | OK | Yes, with log case |
| M3.3b | Yes | Yes (L-6) | Yes | OK | Yes |
| M3.4 | Yes | Yes | Yes | OK | UI test 3 |
| M3.5a | Largest task, accepted (M-2) | Yes | Yes | OK | Yes (preview = saved, UI 4) |
| M3.5b | Yes | Yes | Yes | OK | Pure intent helper test |
| M3.5c | Yes | Yes | Yes | OK | Manual only for the UI part (L-6) |
| M4.1 | Yes | Yes | Yes | OK | Yes, with log case |
| M4.2 | Yes, but dense (2.5 h) | Yes (DoD table, evidence) | Yes | OK | UI test 5 and manual run |

## 4. Order and walking skeleton

- M1.1a-c is a real walking skeleton: UI page -> service -> DB, `uv run printlog`, migrations, `client` fixture, one `User` test, CI green from M0.1. The only task that blocks everything is M1.1c (with its manual Windows run before M1.2a), which is acceptable for a skeleton.
- No cycles. Graph: M0.1 -> M1.1a -> M1.1b -> M1.1c -> M1.2a -> {M1.2b, M2.1}; M2.1 -> M3.1 -> {M3.2 needs M1.1, M1.2a only}; {M3.1, M2.0, M2.1} -> M2.2; {M2.1, M3.1, M3.2} -> M3.3a -> M3.3b; {M2.2, M3.3} -> M3.4 -> M3.5a -> {M3.5b, M3.5c}; {M3.1, M3.3} -> M4.1; {M2.0, M3.4, M3.5, M4.1} -> M4.2. The one backward edge is M1.1a -> `Money` from M2.1 (M-1).
- The execution order respects every dependency except that one. Cut A targets M3.2, cuts B/C target M4.1/M4.2, all unstarted at their checkpoints, as designed.

Round: 3
High: 0 (fixable 0, owner 0)
Medium: 4
Uncovered criteria: 0
File: _docs/spec-review/round-3/backlog.md
