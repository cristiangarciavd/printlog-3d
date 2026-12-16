# Owner decisions

Owner answers to spec-review questions (`questions.md`). Reviewers must not re-raise anything answered here.

## Round 1 (answered 2026-12-02)

- **D1 — Scope and target score (Q1, revised by the owner the same day):** scorecard criteria **7–12** (containerization with PostgreSQL, public deployment, CD to dev/prod with rollback, observability, alerting, on-call agent) **stay out of the MVP**; they belong to later course modules (§9 roadmap). The MVP is scored on criteria **1–6 only (max 12)**. **Target projected score: 12/12** (the owner first set 14 with criterion 7 inside, then moved criterion 7 out). The MVP budget grows only by the work decisions D3–D6 add.
- **D2 — Hosting, observability stack, on-call trigger (Q2–Q4):** deferred with criteria 7–12 (including Docker/Compose, PostgreSQL in CI, and the `psycopg` driver); not decided now. Reviewers must not raise them as MVP gaps.
- **D3 — Frontend tests (Q5):** accepted. A small automated UI suite (3–5 tests) with NiceGUI's `User` fixture (`nicegui.testing`, no new dependency): redirect to `/login`, login, "no active catalog" state, creating a job from the modal and seeing it in the list, quote download. Feasibility checked in the M1.1c smoke check.
- **D4 — Public tracker (Q6):** accepted. The repository is public. GitHub Issues + a GitHub Project, set up in M0.1: one issue per task with its acceptance criteria (and cases from `_docs/spec/acceptance-cases.md`); PRs reference `Closes #n`; agents comment on the issue.
- **D5 — Modular spec (Q7):** accepted. In M0.1 the spec is split into `_docs/spec/` (`index.md`, `architecture.md`, `data-model.md`, `pricing-and-pdf.md`, `ui.md`, `testing.md`, `backlog.md`, `roadmap.md`, `changelog.md`, plus `acceptance-cases.md`); `AGENTS.md` points to `index.md`; each topic exists once. This replaces the v1.4 "single file" rule.
- **D6 — One-command first run (Q8):** accepted. The first `uv run printlog` generates missing `SECRET_KEY`/`STORAGE_SECRET` into `<PRINTLOG_HOME>/.env` and logs it; if there are no users and `PRINTLOG_ADMIN_USER` + `PRINTLOG_PASSWORD` are set, it creates that admin (later reused by Compose); otherwise it logs the `create-admin` command to run.
- **D7 — Security when exposed (Q9):** accepted. Applies when the app is exposed (deployment module, D1): login rate limiting and HTTPS only; the two accepted limitations of §1.1 stay accepted and documented in `README.md`; `/health` is added to `PUBLIC_PREFIXES` when it is built (not in the MVP).

## Round 2 (answered 2026-12-02)

- **D8 — Budget (Q10):** option (a). The MVP budget is **~50 h over ~13 working days** at ~4 h/day (task estimates total ~49 h). Checkpoint 1 stays at day 6; checkpoint 2 moves to **day 11**. Contingency cuts A–C stay contingent (not applied on day 0).

## Round 4 (answered 2026-12-02)

- **D9 — `pytest-asyncio` (Q11):** allowed as a **test-only** (dev dependency group) dependency, for NiceGUI's `User` plugin; `asyncio_mode = "strict"`, so only tests that opt in run under it. Runtime dependencies stay unchanged; this amends D3's "no new dependency".

## Definition of Ready (confirmed 2026-12-03)

- **D10 — Accepted edge cases:** the five defaults in §8 *Accepted edge cases* are approved as written (catalog values at save time; last write wins between tabs; `uvicorn`'s own error on a busy port; `zoneinfo` with `fold=0`; `PRINTLOG_HOME` relative → resolved once, missing or unwritable → exit `1`).
- **Hours:** the owner confirms ~4 h/day over 13 working days for the ~50.5 h estimate.
- **Decisions D1–D9:** reviewed and confirmed by the owner (a second read is planned).
- **UI prototype:** in progress in a separate session, built from §5; not a blocker for M0.1–M3.3, which have no screen design beyond the walking skeleton.

## UI prototype gaps (answered 2026-12-03)

- **D11 — Target screen:** desktop only, from 1280 px wide. The app listens on `127.0.0.1`, so phones cannot reach it; narrow-screen and mobile layouts and LAN access are post-MVP (§8). The prototype's mobile frame is a reference for later, not an MVP screen.
- **D12 — Failure reason in the job list:** `FAILED` rows show `failure_reason` as a second line below the status badge (first 60 characters, `…` when longer). `notes` stay out of the list.
- **D13 — Accepted edge cases added with the UI gaps:** two printers (or filaments) with the same name look the same in the job list; a catalog action already done in another tab still shows its notify. Approved together with PR #3.
- **Approval:** spec changes from the prototype go through one `spec-reviewer` round, then the owner approves the PR before it is merged.

## Grooming of #9 (decided 2026-12-03)

- **D14 — Packaging:** the project is installed as a package: `[tool.uv] package = true` with a `[build-system]` on `uv_build` (editable install by `uv sync`), so `[project.scripts]` installs `printlog` and `uv run printlog` works from any working directory. The build backend is allowed despite the closed dependency list.

## Prototype feedback (decided 2026-12-03)

- **D15 — Recalculate with current prices (MVP, manual only):** catalog edits and `DEFAULT_KWH_COST` changes never rewrite existing jobs automatically; snapshots keep the history. `refresh_snapshots` returns to the MVP: the **Recalcular con precios actuales** checkbox in the job edit modal, plus a bulk button in the job list that recaptures snapshots and recalculates costs and prices after a confirmation. Tracked in #18 (M3); the spec changes are made while grooming it.
- **D16 — Cost constants tab (after the MVP):** a UI tab to edit the kWh cost and other cost factors (the UI-editable `settings` table already planned for *After the MVP*). Tracked in #19.

## Owner feedback, M2.2 browser check (decided 2026-12-05)

- **D17 — Unsaved changes in modals (MVP):** a modal with unsaved changes does not close on outside click or Esc; it asks to confirm discarding them. Applies to the catalog modals and the job modal (#35). Tracked in #43 (M3).
- **D18 — Printer power maximum 10000 W:** the printer power maximum is raised from 5000 W to 10000 W. Tracked in #44 (M3), which changes the spec bounds. Context: the owner wants to cover larger machines; the idea of printer spare-parts and maintenance costs is filed as #45 (after the MVP).

## Owner decision, spec-review round 8 (decided 2026-12-05)

- **D19 — D15 adds ~3.5 h to the MVP:** the MVP accepts the extra hours of `M3.6a` (1.5 h), `M3.6b` (1 h) and `M3.6c` (1 h), or more if needed; nothing moves after the MVP and no contingency cut is added. Order: `M3.6a` after `M3.3a`, `M3.6b` after `M3.5b`, `M3.6c` after `M3.5c`, all before checkpoint 2 (§10). Tracked in #18 (finding F-M4 of round 8).

## Owner decision, PR #53 review (decided 2026-12-09)

- **D20 — Nothing changed, nothing saved:** in an edit modal **Guardar** stays disabled until `is_dirty()` is true, and a save that writes nothing shows no notify. Checking **Recalcular con precios actuales** (D15) counts as a change, but if the refresh then writes nothing because the values were already current, the modal just closes with no notify (not *"Cambios guardados."*). The disabled **Guardar** in the job and catalog edit modals is implemented by #58; the D15 checkbox behaviour by #50.

## Owner decision, #62 grooming (decided 2026-12-13)

- **D21 — PDF dependencies:** `fpdf2` is added to the runtime dependencies and `pypdf` to the `dev` group (tests only), each pinned from the resolved version to the next major. Both were already in the spec's stack list but not in `pyproject.toml`. fpdf2's own transitive dependency (`fonttools`) comes with it; nothing else is added. Tracked in #62 (M4.1).

## Owner decision, job date (decided 2026-12-14)

- **D22 — Job date only, no time:** a job records only a date. The job modal has one date input (`dd/mm/aaaa`, date picker) and no time input; the job list shows `dd/mm/aaaa`. Storage is unchanged and needs no migration: the UI sends the chosen date as 00:00 local in `TIMEZONE` (`zoneinfo`, `fold=0`), so today is never "in the future" and the service's `printed_at > now` check means "a date after today". An edit that does not change the date text does not send `printed_at`, so older jobs keep their stored time (no longer shown). Sort order stays `printed_at DESC, id DESC`. The quote PDF `Fecha` is the generation date and does not change. Tracked in #69 (M4).

## Owner decision, #70 (decided 2026-12-14)

- **D23 — Per-job recalculation is a row action:** one job is recalculated with current prices from its job list row, not from the edit modal. Each row (`OK` and `FAILED`) gets an icon button **Recalcular con precios actuales** (`autorenew`) after **Presupuesto PDF**: one click, no confirmation, `update_job(..., refresh_snapshots=True)`, then the list reloads keeping the filter and shows *"Precios actualizados."*, or *"Ya tenía los precios actuales."* when nothing was written. The edit modal checkbox is removed. This replaces the per-job part of D15 and the checkbox sentences of D20; the bulk button of D15 and the rest of D20 stay. Tracked in #70 (M4).

## Owner decision, job list columns (decided 2026-12-14)

- **D24 — Job list column picker and resizable widths (MVP):** a gear button at the right end of the job list toolbar (tooltip *"Columnas"*) opens a menu to show or hide columns (`Fecha`, `Impresora`, `Filamento`, `Gramos`, `Duración`, `Estado`, `Costo`, `2x`, `3x`, `4x`) and **Restablecer columnas**; the thumbnail, `Pieza` and `Acciones` are always shown. The user can also resize column widths (#76). Grooming choices: the CSS-grid list of #68 stays (`ui.table` and `ui.aggrid` render rows in the browser and would rebuild the row actions and tests); a hidden column is not rendered (header, cells, grid track); the choice is per user in NiceGUI `app.storage.general` under `job_list_prefs[str(user_id)] = {"hidden": [...], "widths": {...}}` (not `app.storage.user`, cleared on logout; not `app.storage.browser`, read-only in event handlers), with no database migration; invalid stored data falls back to the defaults; changing columns is not mutating. Column picker tracked in #72, widths in #76 (M4).

## Owner decision, user section and sign-up (decided 2026-12-14)

- **D25 — User section and sign-up (MVP):** after login, a **Mi cuenta** page (`/account`) where the logged-in user changes their own username and password; and creating a user from the login page behind `ALLOW_SIGNUP` (default `true`). Grooming choices: the editable user data is the username only (no display name or email, which would need a migration); a password change requires the current password, increments `token_version` (every other session of that user is logged out) and keeps the current session; a rename keeps every session (sessions are keyed by `user_id`); no rate limit or lockout (D7). Still a single role, and no management of other users. Tracked in #74 (`/account`) and #77 (sign-up). With `ALLOW_SIGNUP=false` there is no link, `/signup` redirects to `/login` and the handler refuses.

## Owner decisions, multi-filament jobs, supplies and the quote (decided 2026-12-16)

- **D26 — Several filaments per job (MVP, #89):** a job has 1..N filament lines (filament + grams); the print time stays one value per job; the filament cost sums every line, each line with its own price snapshot; energy and wear are unchanged; the `2x/3x/4x` tiers work as before. The job modal has a **Filamentos** section with **Agregar filamento** and removable extra lines; the job list `Gramos` is the sum of the lines and `Filamento` is the material when every line has the same material, else **Multifilamento**; an info icon (2+ lines) opens a dialog with material, color, brand, grams and cost per line; the row and bulk recalculation (D15, D23) refresh every line; no rule forces the same material or brand. Existing jobs migrate to one line each with no change in their costs. Tasks: #92 (data, migration, pricing, service), #93 (modal), #94 (list info dialog). Spec: `data-model.md` §3.1-§3.2, `pricing-and-pdf.md` §4.1-§4.4 (E1-E3, E9), `ui.md` §5.
- **D27 — Supplies (Insumos) catalog and per-job supplies (MVP, #90):** a third catalog **Insumos** (name + unit cost; create, edit, deactivate, reactivate) and 0..N supply lines per job: a catalog supply + quantity, or **Otro** (free name, quantity, unit cost). `supplies_cost = Σ quantity × unit cost`; `total_cost = production_cost + supplies_cost`; for an `OK` job each tier is `production_cost × k + supplies_cost` (supplies added **after** the multiplication). A `FAILED` job's cost includes every filament line and every supply line, and its tiers stay `—` (owner confirmation of the PM default, 2026-12-16, #91). The recalculation refreshes catalog supply prices; an **Otro** line keeps its typed cost. The job list gets an **Insumos** column with the supplies total and an info dialog (name, quantity, unit cost, line total). The quote tier prices already include supplies. Tasks: #95 (catalog), #96 (data, pricing, recalculation), #97 (modal), #98 (list column and dialog). Spec: `data-model.md`, `pricing-and-pdf.md` §4.1-§4.4 (E4-E9), `ui.md` §5, `architecture-config-repo.md` §1.3.
- **PM defaults for D26 / D27 (grooming choices, proposed in #91; owner review when approving the PR):**
  1. **Bounds:** 1-16 filament lines per job, a filament at most once per job; 0-10 supply lines per job, a catalog supply at most once per job (**Otro** lines may repeat); supply `quantity` is a whole number `1`-`100`; supply `unit_cost` (catalog and **Otro**) is whole ARS `0`-`1.000.000`, rounded up; supply names `1`-`100` characters.
  2. **One exact ceiling:** `production_cost` takes one exact ceiling over the whole sum of every line, energy and wear, never one per line; the per-line cost in the info dialog is display only (`ceil(g · p / 1000)`), so the shown line costs may add up to more than the filament part of `production_cost` (E3).
  3. **Snapshots:** the printer, kWh and every filament line's snapshots move together as one *production group*, kept only while the printer and the **set** of filaments are unchanged (grams and line order may change); a catalog supply line keeps its name and unit-cost snapshot while that supply stays on the job; an **Otro** line is never recaptured. The manual refresh (D15, D23) recaptures the production group and every catalog supply line.
  4. **`Filamento` summary:** a one-line job shows its full label as today (`PLA Negro (Grilon3)`); from two lines, the material when every line's material is equal under `sort_key()`, else `Multifilamento`. Used by the job list and the info icon. *(The quote PDF row and the quote modal preview use the D28 rule instead.)*
  5. **`FAILED` jobs:** `total_cost` includes every filament line and every supply line; the tiers stay `None` (`—`). *(Confirmed by the owner, 2026-12-16.)*
  6. **Storage and list:** `supplies_cost` and `total_cost` are stored on `print_jobs`; the list `Costo` shows `total_cost`; the new `Insumos` column sits between `Estado` and `Costo` and shows `—` for a job with no supply line; migrations `0002` (filament lines) and `0004` (job supply lines) are one-way (`0003` creates the `supplies` table).
- **D28 — Quote modal notes and selected supplies; PDF `Filamentos` row (MVP, #99):** the quote PDF `Fecha` is the generation date (as today, not `printed_at`). The PDF row `Filamento` becomes `Filamentos` and lists only the distinct **material types** of the job's filament lines, comma-separated, in line order, with no colours, brands or repeats, also for a one-line job (`PLA`; PLA white + PLA black -> `PLA`; PLA + PETG -> `PLA, PETG`); this overrides PM default 4 for the PDF and the quote modal preview. `Pieza`, `Cantidad`, `Precio unitario`, `Subtotal`, `Descuento` and `Total` do not change. The quote modal gets two optional extras: **Notas** (free text) and **Incluir insumos**, which, when checked, shows the job's supply lines as checkboxes to pick which ones to mention. The PDF then shows a `Notas` section with the text when notes are given, and an `Insumos utilizados` list with the selected supply names (names only, no prices) when supplies are selected; nothing when neither is chosen. Prices do not change (supplies are already in the tiers, D27). Grooming choices proposed in #91 (owner review): materials are compared with `sort_key()` and the first line's text is shown; notes are trimmed, at most `2000` characters, an empty text means no notes; **Incluir insumos** is shown only for a job with supply lines, starts unchecked, and checking it shows every line checked; the selection is by supply-line id and lines that no longer belong to the job at download time are dropped; the single-page rule of §4.4 holds with four distinct materials and without notes and supplies, and a PDF with notes, supplies or more materials may take a second page (text is never cut); a repeated id in `supply_line_ids` is dropped silently; supply lines are updated in place on a job edit, so their ids survive and an open quote modal only loses a line that was removed; two **Otro** lines with the same name are both listed; while `Notas` has text the quote modal uses the D17 discard guard (spec-review round 9, finding S8). Spec: `pricing-and-pdf.md` §4.4, `ui.md` §5 *Quote PDF*.
