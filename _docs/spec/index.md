# PrintLog 3D — Technical and Functional Specification (MVP)

**Version:** 1.8 (v1.7 + sixth QA pass fixes and spec-review rounds 1–8: test isolation, app/engine lifecycle, UI texts, PDF texts, parsing, CLI, UI prototype gaps)  
**Canonical location:** `_docs/spec/` (this file is split there in M0.1 per decision D5: `index.md`, `architecture.md` (§1–§2), `data-model.md` (§3), `pricing-and-pdf.md` (§4), `ui.md` (§5–§6), `testing.md` (§7), `scope.md` (§8, added in spec-review round 2), `roadmap.md` (§9), `backlog.md` (§10), `changelog.md` (§11), plus `acceptance-cases.md`; section numbers are kept in the headings so `§` references stay valid; each topic exists in exactly one file).  
**Target Stack:** Python 3.12+, `uv`, FastAPI, NiceGUI 3.x, SQLAlchemy 2.0, Alembic, `pydantic-settings`, `python-multipart`, `fpdf2`, `argon2-cffi`, `Pillow`, `tzdata` (dev: `pytest`, `httpx`, `pytest-mock`, `pypdf`, `pytest-asyncio` (test-only, decision D9)). `uvicorn` comes with NiceGUI. Build backend: `uv_build` (decision D14). This list is closed: any new dependency requires explicit approval recorded in the task (rule stated in `AGENTS.md`).  
**Version pinning:** `pyproject.toml` pins `nicegui>=3,<4`; every other runtime dependency gets a lower bound equal to the version resolved in M0.1 and an upper bound at the next major version (e.g., `pydantic>=2.x,<3`, `sqlalchemy>=2.0,<2.1`). `AGENTS.md` tells agents to check the documentation of the **installed** version (`uv pip show --python .venv <pkg>`) before using an API, because NiceGUI 3 changed APIs from 2.x (e.g., `ui.upload` events).  
**Goal:**
1. **Problem:** a solo 3D-print seller has no reliable record of what each print really cost, so prices and quotes are guesses.
2. **MVP:** a local web app that logs print jobs against printer and filament catalogs, computes their production cost and suggested prices (`$ 758` → `$ 1.600 / $ 2.300 / $ 3.100 / $ 3.800`, §4.3, decisions D29, D30, with the default 15 % error margin), and turns a job into a quote PDF in ARS (`$ 8.280`).
3. **Success:** scorecard criteria 1–6 at the projected 12/12 (decision D1), the official example reproduced by the tests, and the §8 *Definition of Done* met within the ~50 h budget (decision D8) plus the ~3.5 h D15 adds (decision D19).

**MVP features** (each has Given/When/Then cases in `acceptance-cases.md`; the other case groups are cross-cutting: F1 startup, F12 errors, F14 UI tests, F15 process, F16 logging, F17 data layer):
1. **Access** (§1.1 *Authentication*, §5 `/login`; cases F2, F3, F13): **Given** a user created by the CLI or the first run, **when** they log in, **then** they reach `/`, and without a valid session every page ends on `/login`.
2. **Catalogs and variables** (§3, §5 `/catalogs`; cases F4): **Given** the **Catálogos y variables** page, **when** a printer, filament or supply (decision D27) is created, edited, deactivated, or reactivated, **then** the list shows it in the §5 order and only active items can be chosen for new jobs; **when** the kWh price, error margin or labour rate is saved (decision D30), **then** new jobs use it and saved jobs keep theirs until recalculated.
3. **Print jobs with cost** (§3.1, §4.1–§4.3, §5 `/`; cases F5–F10): **Given** an active printer and filament, **when** a job is saved with one or more filament lines (decision D26), optional supply lines (decision D27), optional design and post-processing labour (decision D30), minutes, and status, **then** the list shows it with its snapshots, supplies, total cost (wear from spare parts and useful life, error margin, D30), `2x`-`5x` suggested prices rounded up to the hundred (D29), and optional image (official example: `$ 758`); on request, its snapshots and costs are recalculated with current prices, per job or in bulk (decision D15).
4. **Quote PDF** (§4.3, §4.4, §5 *Quote PDF*; cases F11): **Given** an `OK` job, **when** a tier, quantity, and discount (and optionally notes and the supplies to mention, decision D28) are chosen, **then** a PDF in ARS downloads with the §4.4 filename, on a single page with the §4.4 *Single page* inputs (four distinct materials, no notes, no selected supplies; longer content may take more pages and is never cut) (official example: `$ 8.280`).

**Development & Deployment Context:** Solo personal use with optional future piece sales; MVP in ~13 working days at ~4 h/day (~50 h: the ~40 h functional MVP plus ~7 h added by decisions D3–D6 and ~2–3 h added by the round-1 fixes, decision D8; plus ~3.5 h for D15, decision D19, so ~54 h and about 14 days; including human review of agent output); portable across SQLite (local/tests) and PostgreSQL (roadmap P1 Docker/PostgreSQL CI, P4 monitoring; scorecard criteria 7–12 are post-MVP by decision D1).  
**Reading note (v1.7):** the MVP has no REST API (§6, §8). Where §1–§5 say a value "returns `422`" with a `type`/code, it means the schema raises `pydantic.ValidationError` or the service raises `DomainError` with that type/code, which the UI translates (§1.1 *Error Model*); "returns `404`" means `NotFoundError`. `PATCH` means a partial update through the service with a `*Update` schema (`model_dump(exclude_unset=True)`), and `loc: ["body", "<field>"]` means the error refers to `<field>` (`loc: ["body"]`: no specific field).

## Files

Section numbers stay in the headings, so `§` references work across files. Files marked "(continued)" start mid-section.

| File | Covers |
| --- | --- |
| `index.md` | Header: version, stack, goal, MVP features (this file) |
| `architecture.md` | §1.1 runtime, startup, app lifecycle, settings, logging, UI ↔ service boundary |
| `architecture-validation.md` | §1.1 validation boundary, error model, DB sessions, event loop, clock, language |
| `architecture-auth-images.md` | §1.1 authentication, sessions, CLI, PDF generation, image storage |
| `architecture-config-repo.md` | §1.2 configuration & timezone, §1.3 SQLite ↔ PostgreSQL, §2 repository structure |
| `data-model.md` | §3 entities, fields, deletion & active rules |
| `pricing-and-pdf.md` | §4 rounding, calculations, scenarios, official example, quote PDF |
| `ui.md` | §5 layout, number input, `/login`, `/`, job modal, row actions, `/catalogs` |
| `ui-texts-and-routes.md` | §5 canonical UI texts, §6 HTTP routes (image route) |
| `testing.md` | §7 CI, test isolation, unit and integration tests |
| `testing-ui-and-manual.md` | §7 UI tests, manual checklist, spikes |
| `scope.md` | §8 out of scope, accepted edge cases, Definition of Done |
| `roadmap.md` | §9 production roadmap (after the MVP) |
| `backlog.md` | §10 schedule, checkpoints, cuts, estimates, M0 |
| `backlog-m1.md` | §10 M1 walking skeleton |
| `backlog-m2.md` | §10 M2 catalogs |
| `backlog-m3.md` | §10 M3 print jobs |
| `backlog-m4.md` | §10 M4 quote PDF & MVP closeout |
| `changelog.md` | §11 history v1.0–v1.4 (not normative) |
| `changelog-v1.5-v1.8.md` | §11 history v1.5–v1.8 (not normative) |
| `changelog-reviews.md` | §11 spec-review rounds (not normative) |
| `acceptance-cases.md` | Index of the Given/When/Then cases: conventions, feature (F1–F17) -> file, id range |
| `acceptance/f<NN>-<feature>.md` | The cases of one feature, with their task and spec reference |
