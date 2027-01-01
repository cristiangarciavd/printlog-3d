## 10. Vertical Task Backlog (M0 -> M4)

**Schedule & tracking:** ~50 h budget over ~13 working days at ~4 h/day (decision D8): ~40 h for the functional MVP plus ~7 h from decisions D3 (UI tests, ~4 h), D4–D5 (tracker and spec split, ~2 h), and D6 (first run, ~1 h), plus ~2–3 h from the round-1 fixes (M2.0, `_docs/agents.md`, issue script, log-privacy test, and others). Tracking happens on the public GitHub Project (decision D4); this section is the source the issues are created from.
* **Day-0 cuts (applied, not contingent):**
  * v1.6: clipboard paste, session auth on the image route (replaced by signed URLs), ~~`refresh_snapshots`~~ (restored as a manual refresh by decision D15, `M3.6`), Windows CI (replaced by manual Windows runs), and ~~automated `nicegui.testing` UI tests~~ (restored as a small suite by decision D3, §7). After the D5 split, only `scope.md` (§8) lists cut and out-of-scope items; other files link to it instead of restating them.
  * v1.7 (sixth QA pass, which estimated the v1.6 scope at ~50–65 h): the REST API and JWT auth, the CLI commands other than `create-admin`/`set-password` (with `users.is_active` and the last-active-user guard), dashboard pagination (replaced by a 200-job limit), the `immutable`/`no-cache` caching matrix, the `fontTools` glyph filter and its PDF spike, and the full 18-item checklist (reduced to 11 items with partial re-runs).
  * All are listed in §8. The sixth QA pass estimates the remaining scope at ~40–45 h.
* **Rule for contingency cuts:** a cut may only remove work from a milestone that **has not started** at the checkpoint where it is applied. Cutting finished work saves nothing.
* **Checkpoint 1 (end of day 6):** `M3.1` is done, and the official example yields `$ 659` and `$ 1.318 / $ 1.977 / $ 2.636`.
  * If not met → apply **cut A** (in M3.2, if it has not started).
* **Checkpoint 2 (end of day 12):** `M3.5` and `M3.6` are done (the job modal works end to end).
  * If not met → apply **cut B**; if still at risk, also **cut C** (both in M4.1/M4.2, not started yet).
* **Contingency cut list (in order):**
  - **A. Image edge cases beyond the core (saves ~1.5–2 h):** MPO, animated images, and 16-bit grayscale are rejected with `invalid_image` instead of being converted (JPEG/PNG/WebP in standard modes, EXIF orientation, resize, and the decompression-bomb guard stay).
  - **B. Quote modal live total (saves ~1 h):** the modal validates the inputs and the total appears only in the PDF.
  - **C. `custom` tier (saves ~0.5 h):** quotes support only `2x`/`3x`/`4x`.
* **Miss larger than the cuts:** the calendar had ~1.5 h of slack (13 days × 4 h = 52 h vs ~50.5 h estimated); decision D19 adds ~3.5 h for `M3.6a`–`M3.6c` (~54 h, about one more working day), so the slack is gone and the MVP may end on day 14. If checkpoint 1 is missed by more than cut A saves, cut A is applied and the overrun is taken from that slack; if checkpoint 2 is missed by more than cuts B + C save, `M4.2`'s manual items slide past day 13 and the slip is recorded in `_docs/lessons.md` (no further scope is cut without the owner).
* Every applied cut is recorded in `_docs/lessons.md` (date, checkpoint, reason); its items move to §8 *Out of Scope*, and the related DoD, test, and checklist items are struck through, not silently dropped.
* Actual hours per milestone are recorded in `_docs/lessons.md` to recalibrate future estimates.

* **Estimates (h):** M0.1 4 · M1.1a 3 · M1.1b 2.5 · M1.1c 4 (the walking skeleton, first-run secrets and smoke check; a further overrun is absorbed by cut A at checkpoint 1) · M1.2a 3 · M1.2b 3 · M2.1 2.5 · M3.1 2 (checkpoint 1: ~24 h) · M3.2 3.5 · M2.0 1.5 · M2.2 2.5 · M3.3a 2.5 · M3.6a 1.5 · M3.3b 1.5 · M3.4 2 · M3.5a 3.5 (the longest task) · M3.5b 2 · M3.6b 1 · M3.5c 1 · M3.6c 1 (checkpoint 2: ~47.5 h) · M4.1 3 · M4.2 3.5 (a 1.5 · b 2) — **total ~54 h**: the ~50 h budget (decision D8) plus ~3.5 h for D15's `M3.6a`–`M3.6c`, accepted by the owner (decision D19); checkpoint 1 ≈ day 6, checkpoint 2 ≈ day 12.
* **Execution order (solo, one task at a time):** `M0.1` → `M1.1a` → `M1.1b` → `M1.1c` → `M1.2a` → `M1.2b` → `M2.1` → `M3.1` → *checkpoint 1* → `M3.2` → `M2.0` → `M2.2` → `M3.3a` → `M3.6a` → `M3.3b` → `M3.4` → `M3.5a` → `M3.5b` → `M3.6b` → `M3.5c` → `M3.6c` → *checkpoint 2* → `M4.1` → `M4.2`. This order keeps every contingency-cut target (cut A → `M3.2`; cuts B/C → `M4.1`/`M4.2`) unstarted at its checkpoint. A task ID without a letter (e.g., "`M1.1` done") means all its lettered parts are merged.
* **Every task** follows `_docs/task-template.md`: *Read first* (spec sections), *Context*, *Depends on*, *Acceptance Criteria*, and *Tests* (the tests the PR adds; a task is not done while CI is red). Manual checks name their `_docs/process.md` checklist item numbers and add a run-log row.

### After the MVP — Calculadora (#104, decision D32)
Spec #145 (~6 h). Normative like the M0-M4 tasks: each issue body copies its entry below. Strictly sequential.
* **#148 — Pure calculator pricing function (~5 h):**
  * *Read first:* §4.1 *Rounding*, *Implementation*, *Calculator*; §4.2 *Single cost function*; E1-E23; `_docs/lessons.md` *Exact cost rounding*.
  * *Context:* one formula for jobs and the calculator (D32 default 1).
  * *Depends on:* #145.
  * *Acceptance Criteria:* `compute_piece_costs()`, `PieceInputs`, `PieceCosts`, `TierCosts` in `services/pricing.py` per §4.1; `compute_job_costs()` takes its numbers from it with its signature and snapshot rules unchanged; cases AC-CALC-01 to 10; every F5 case passes unchanged; no `float`; only `pricing.py` and its unit tests change.
  * *Tests:* unit tests for AC-CALC-01 to 10, including the `fractions.Fraction` property test (AC-CALC-10).
* **#149 — `/calculator` page, part 1 (~10 h):**
  * *Read first:* §5 *Layout* (header) and `/calculator`; *UI texts* `/calculator` row and the `{le}` map; §3.1 bounds; D32.
  * *Context:* filaments, print time, printer and power, kWh and margin, the live result and tiers, the `—` state, **Limpiar**; supplies, labour and commission come in #150.
  * *Depends on:* #148.
  * *Acceptance Criteria:* `schemas/calculator.py` (`CalculatorInput`), `ui/calculator.py`, the header link; cases AC-CALC-11 to 24; the existing header assertions in the UI tests are updated to the D32 order, and AC-USR-01's header is superseded by AC-CALC-11; nothing is written (AC-CALC-23).
  * *Tests:* `User` tests for AC-CALC-11 to 24; a schema unit test for each field's bounds and error key.
* **#150 — `/calculator` page, part 2 (~8 h):**
  * *Read first:* §5 `/calculator` *Insumos*, *Mano de obra*, *Comisión de venta*, *Resultado*; §4.1 *Calculator* (profit, commission); D32.
  * *Context:* completes #104.
  * *Depends on:* #149.
  * *Acceptance Criteria:* cases AC-CALC-25 to 30; `_docs/process.md` gets manual checklist item 24 (the calculator at 1280 × 720: sticky **Resultado**, E11 with `13 %`) and the owner's run-log row; README feature list mentions the Calculadora.
  * *Tests:* `User` tests for AC-CALC-25 to 29 and the automatable part of AC-CALC-30.
* Follow-ups, not estimated: #146 (profiles), #147 (job, quote or summary from the result).

### After the MVP — Print time as hours + minutes (#157, decision D33)
Spec #159 (~1 h). Normative like the M0-M4 tasks: the issue body copies its entry below.
* **#160 — Print time inputs `Horas` + `Minutos` with a minutes-only switch (~4 h):**
  * *Read first:* §5 *Print time input*, *Live preview*, *Unsaved changes*, *Edit sends only changes*, `/calculator` *Tiempo de impresión*, *Read once*, *Limpiar*; *UI texts* job modal and `/calculator` rows and the `{le}` map; D33.
  * *Context:* the job modal (create and edit) and `/calculator` enter the print time as `Horas` + `Minutos` by default, or minutes only with `Cargar solo minutos`; the mode is one per-user preference in `app.storage.general`. Labour time stays in minutes (#158).
  * *Depends on:* #159.
  * *Acceptance Criteria:* cases AC-JOB-79 to 87, AC-CALC-31 to 35 and the updated AC-JOB-71, AC-CALC-12, AC-CALC-23, AC-PRS-06; the job modal hint reads *"…gramos y tiempo…"*; no migration and no change to `schemas/` or `services/` (`print_time_minutes` and its bounds unchanged); only `src/printlog/ui/`, `tests/` and `_docs/process.md` change; `_docs/process.md` gets manual checklist item 25 (the job modal and `/calculator` at 1280 × 720 in both modes: no overflow, every field with a visible label) and the owner's run-log row.
  * *Tests:* `User` tests for AC-JOB-79 to 87 and AC-CALC-31 to 35 (layout: manual item 25); unit tests for the conversion and split-mode validation helper; existing UI tests that type the print time updated to the default split mode (or switch to minutes mode).

### M0 — Repo & Agent Process
* **M0.1 — Repository, Agent Process & CI Setup:**
  * *Read first:* header, §2, §7 *CI*, §8 *DoD*, §10.
  * *Context:* Establish project conventions, agent instructions, templates, and CI before feature work. Process docs are short stubs (except the manual checklist, whose minimum content is defined in §7).
  * *Depends on:* None.
  * *Acceptance Criteria:*
    * In place:
      * `pyproject.toml` (with `uv` and the closed dependency list, including the test-only `pytest-asyncio` of decision D9; `uv lock` run, so the *Version pinning* bounds are set here) and its `[tool.pytest.ini_options]`: `pythonpath = ["."]`, `addopts = "--import-mode=importlib"`, `asyncio_mode = "strict"`, `asyncio_default_fixture_loop_scope = "function"` (§7); the `filterwarnings` entry of §1.3 is added by `M1.1b`.
      * `.gitignore` (including `.env`, `data/`, `.nicegui/`) and `.gitattributes`.
      * `.env.example`: secret-generation command, `HOST`/`PORT` with the `0.0.0.0` warning, a note that `PRINTLOG_HOME` is read only from the environment, and the two accepted limitations of §1.1 (non-mutating websocket events, upload POST).
      * `README.md` (in English) with at least: the problem (cost tracking and quotes for a solo 3D-print seller), the features, the expected behavior with the official example (§4.3: `$ 659` → quote `$ 7.118`), a one-line architecture note (browser ↔ NiceGUI websocket ↔ `services/` ↔ SQLite; no REST API), quick start as bash and PowerShell one-liners (`uv run printlog`: secrets are generated on the first run; the admin comes from `PRINTLOG_ADMIN_USER`/`PRINTLOG_PASSWORD` or the logged `create-admin` command; decision D6 — updated in `M1.2a` when D6 ships), test command, configuration table (§1.2), accepted limitations (127.0.0.1 binding, orphan files, signed URLs not revoked on logout, non-mutating websocket events not re-checking the session, the unauthenticated upload POST), and a link to the roadmap (§9). Updated with screenshots in `M4.2`.
      * `.github/workflows/tests.yml` per §7 *CI* (on every `pull_request` and on `push` to `main`), plus one placeholder test so the first run is green (pytest exits `5` with no tests).
    * Docs with their minimum content:
      * `AGENTS.md`: a 3–5 line project description, setup/run/test commands, coding conventions, the closed-dependency rule, the "check the installed version's docs" rule, a map of `src/printlog/`, and links to `_docs/spec/index.md`, `_docs/team/`, `_docs/process.md`, `_docs/task-template.md`, and `_docs/lessons.md`.
      * `_docs/team/`: one short file per role, from the agent guide's templates, each ending with its hand-off block: **PM** (`pm.md`: grooms the issue, writes no code) → **Engineer** (`software-engineer.md`: one task → one branch and PR with tests) → **QA** (`qa-engineer.md`: reviews the PR against the task's acceptance criteria and the spec; comments, never pushes), plus **Researcher** (`researcher.md`: sourced facts for research tasks). The **orchestrator** is the owner with Claude Code: picks the next task, launches agents, merges. `_docs/agents.md` is only a pointer to `_docs/team/`. Spec changes go through **spec-reviewer**, **backlog-reviewer**, and **acceptance-reviewer** rounds in `_docs/spec-review/` (owner answers in `decisions.md`).
      * `_docs/process.md`: task flow (pick task → implement → test → review → merge, as in `_docs/team/`), the manual UI checklist (§7), and its empty run-log table.
      * `_docs/task-template.md`: the task template (read first, context, depends on, acceptance criteria, tests).
      * `_docs/lessons.md`: empty, with the format of one entry (including actual hours).
      * `_docs/spec/`: this specification split per the header's *Canonical location* (decision D5), with `index.md` listing the files and what each covers; `_docs/spec/acceptance-cases.md` kept as the index of the per-feature case files in `_docs/spec/acceptance/`. The root `spec-v*.md` files are removed.
    * The repository is public (issues readable without login), and branch protection on `main` requires the CI check (§7 *CI*).
    * **Public tracker (decision D4):** one GitHub issue per §10 task (title `M<x.y> — <name>`, body = the task's *Read first*, *Context*, *Depends on*, *Acceptance Criteria*, *Tests*, plus a link to its `backlog.md` anchor and to its cases in `acceptance/f<NN>-<feature>.md`), created by a small `gh issue create` script committed as `scripts/create_issues.py` (it fails if a task ID has no row in `acceptance/*.md`, matching the exact ID, so `M3.3a` never picks up `M3.3b`); `backlog.md` is normative, and any PR that changes a task's acceptance criteria also updates its issue (checked by the qa-engineer); `gh` is listed in `_docs/team/` as a tool of the PM, the Engineer and QA; a milestone label per `M<x>`, all on one GitHub Project board (Todo / In progress / In review / Done); `.github/ISSUE_TEMPLATE/task.md` and `.github/pull_request_template.md` (`Closes #n`). `_docs/process.md` and `_docs/team/` state that the Engineer comments on the issue when starting, the PR closes it, and QA posts its review on the PR.
      * `.claude/agents/pm.md`, `software-engineer.md`, `qa-engineer.md` and `researcher.md`: short subagent definitions (model and tools) pointing to their `_docs/team/` file; QA has no edit tools; the three reviewer agents already in the repository are kept.
  * *Tests:* the placeholder test; the CI check is green on the M0.1 PR, which references its own issue (the issue script runs from the M0.1 branch before the PR is opened).
