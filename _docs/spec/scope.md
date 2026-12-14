## 8. Out of Scope (MVP) & Definition of Done

### Out of Scope (Planned After MVP)
* Multi-user roles; a user-management UI for other users (list, create, deactivate, delete; users are managed via CLI in the MVP). A logged-in user's own username and password are changed on `/account` (decision D25); sign-up from the login page is #77.
* Splitting a print job into multiple parts (e.g., box, board, pieces) and/or multiple filaments, with grams and time summed per job (`job_parts`).
* Multiple images per job; HEIC support (`pillow-heif`); drag-and-drop image input.
* Narrow-screen and mobile layouts, and phone access over the local network (the MVP is desktop only, decision D11).
* **Cut on day 0 (v1.6):**
  * Clipboard image paste (Ctrl+V, the **Pegar imagen** button, the websocket transport, and the `/ui/paste-image` fallback). If added later, it should send the blob with `fetch` POST instead of over the websocket.
  * Reading the NiceGUI session from the image route (the MVP uses signed URLs).
  * Windows CI (the MVP has one manual Windows run).
  * ~~Automated UI tests with `nicegui.testing`~~ (restored as a small suite by decision D3, §7).
* **Cut on day 0 (v1.7):**
  * The REST API: `/api/v1` CRUD for printers, filaments, and jobs, `PUT`/`DELETE /jobs/{id}/image`, `POST /jobs/{id}/quote-pdf`, JWT login (`PyJWT`, `JWT_EXPIRE_MINUTES`), Bearer auth on the image route, OpenAPI docs, the HTTP error mapping, and API tests. The services already have the shape a future API needs.
  * CLI commands `rename-user`, `activate-user`, `deactivate-user`, and `delete-user`, `users.is_active`, and the last-active-user guard.
  * Dashboard pagination (the MVP shows the 200 most recent jobs).
  * The `immutable`/`no-cache` caching variants of the image route.
  * The `fontTools` missing-glyph filter with its own warning (the MVP relies on fpdf2).
  * The full 18-item manual checklist (reduced to 11 items with partial re-runs, §7).
* Orphan-file cleanup command for `UPLOAD_DIR`.
* Full built-in calculator replicating every formula/factor from the external Excel spreadsheet.
* UI-editable electricity rate (`settings` table) and rolling `FAILED` print costs into `OK` parts.
* Text search, filament stock tracking (`remaining_grams`), and failure analytics.
* Persisted/numbered quotes and separate thumbnail files.
* PDF text shaping and right-to-left layout for complex scripts (e.g., Arabic, Hebrew) and CJK fonts.
* Playwright end-to-end browser tests.
* **Accepted edge cases (MVP defaults; no extra UI, each covered by the named task's tests or manual run):**
  * *Catalog changed while the job modal is open:* the saved job uses the catalog values read at save time (the snapshots, §4.2); the preview may have shown older values; no warning (`M3.5a`). The same holds with **Recalcular con precios actuales** checked, and for a modal left open while another tab runs the bulk recalculation (the save merges with the stored, refreshed job) (`M3.6b`).
  * *Jobs change between the bulk confirmation and **Recalcular**:* the title's `n` may be stale; the service works on the jobs that match when it runs and the notify reports its return value (`M3.6c`). The same holds with **Recalcular con precios actuales** checked, and for a modal left open while another tab runs the bulk recalculation (the save merges with the stored, refreshed job) (`M3.6b`).
  * *Jobs change between the bulk confirmation and **Recalcular**:* the title's `n` may be stale; the service works on the jobs that match when it runs and the notify reports its return value (`M3.6c`).
  * *Two tabs edit the same job:* last write wins on the fields each save changes (`diff_job_form()`), with no conflict detection; a tab acting on a deleted job gets `not_found` (§1.1) (`M3.5c`).
  * *Port in use or a second instance:* `uvicorn` fails to bind and the process exits non-zero with its own error; two instances on one database are unsupported (`M1.1c`).
  * *DST gaps and overlaps in `TIMEZONE`:* the default zone has no DST; for a zone that has it, a local `printed_at` is converted with `zoneinfo` and `fold=0` (a time in a gap moves forward, an ambiguous time is the first occurrence); no error (`M3.5a`). Since D22 the UI sends 00:00: a 00:00 in a DST gap is moved forward and stays on the same date (#69).
  * *Jobs saved before D22 (date only):* they keep their stored time, which is no longer shown; on the same date they sort by that time, above new jobs stored at 00:00 (#69).
  * *`TIMEZONE` changed after jobs exist:* a job can show one day earlier or later, because its stored 00:00 is converted to the new zone (#69).
  * *Two printers (or filaments) with the same name in the job list:* rows show only the snapshot name (`printer_name_snapshot`, `filament_label_snapshot`), without the selectors' `(#id)` suffix, so their jobs look the same; the owner avoids duplicate names if that matters (`M3.4`, manual item 7).
  * *Catalog action already done in another tab:* deactivating an inactive item (or reactivating an active one) is an idempotent no-op (§3.2), and the UI still shows the action's positive notify (`M2.2`).
  * *Relative, missing, or unwritable `PRINTLOG_HOME`:* a relative value is resolved against the current working directory once at startup; a directory that does not exist or cannot be written exits `1` with one line naming `PRINTLOG_HOME`, no traceback (`M1.1a`).
* `Dockerfile`, `docker-compose.yml` with PostgreSQL, CI/CD beyond the basic MVP test workflow, public deployment, observability, alerting, and on-call response: scorecard criteria 7–12, later course modules (decisions D1, D2; see *Production roadmap (after the MVP)*).

### Definition of Done (MVP)
- [ ] `uv run printlog` creates `data/` if needed, applies Alembic migrations from an empty database (from any working directory, with paths resolved against `PRINTLOG_HOME` and logged at startup), and starts the application on `HOST`:`PORT` (default `127.0.0.1:8080`); a set-but-short `SECRET_KEY`/`STORAGE_SECRET` and an invalid `TIMEZONE` produce an error naming the variable (missing secrets are generated, decision D6).
- [ ] Users can be created and re-passworded via CLI (`create-admin`, `set-password`, `argon2-cffi`), which applies migrations itself and does not require web secrets. Duplicate usernames exit with code `1`. `set-password` revokes existing UI sessions. A logged-in user changes their own username and password on `/account` (decision D25); a password change revokes their other sessions and keeps the current one. Login/logout and the absolute 24 h session expiry work in NiceGUI (including on websocket events via `@require_user`).
- [ ] Printers and filaments can be created, edited, deactivated, and reactivated via the UI (no physical delete); inactive items appear at the bottom of `/catalogs`; editing a catalog item does not change existing jobs.
- [ ] Print jobs can be created, edited (partial update with the defined status transitions), filtered (`OK`/`FAILED`), and deleted (removing the disk image) from the UI. A job's snapshots are refreshed to the current catalog and kWh values only on request: the edit modal's **Recalcular con precios actuales** checkbox and the job list's bulk button with confirmation (decision D15); nothing is recalculated automatically. A job's snapshots are refreshed to the current catalog and kWh values only on request: the edit modal's **Recalcular con precios actuales** checkbox and the job list's bulk button with confirmation (decision D15); nothing is recalculated automatically. Their optional image can be uploaded, replaced, and removed (applied on **Guardar** only). Thumbnails load through signed URLs. All of this follows the six-snapshot, trimmed `failure_reason`, inactive catalog selection, image processing, missing-file, `printed_at` ordering, 200-job list limit, empty-state, and delete-confirmation rules.
- [ ] The UI parses numbers in es-AR format per the §5 reference table (`,` decimal, `.` thousands in groups of 3, a dot hint otherwise), shows the interpreted value below each numeric input, shows every validation error in Spanish, blocks job creation with a clear message when no active printer or filament exists, prevents double submits with the in-flight guard, and runs mutating work off the event loop (`run.io_bound`).
- [ ] Quote PDFs generate in `ARS` whole numbers (`$ 7.118` format) with the DejaVu font (unsupported glyphs never make generation fail), the image only when the job has one (no empty space otherwise, `80 × 90 mm` box), a single page at maximum input lengths, `2x/3x/4x/custom` tier handling, quantity bounds (`1`–`1000`), integer discount support (`0`–`100`), zero-price rejection, and the slug fallback.
- [ ] On first run, `uv run printlog` generates missing secrets into `.env` and seeds the admin from the environment, or logs the `create-admin` command (decision D6).
- [ ] `uv run pytest` passes 100% across unit, integration, UI (`tests/ui/`), and migration suites on `ubuntu-latest` in CI, and in the two manual Windows runs (M1.1c PR branch and closeout); the manual UI checklist meets the run and re-run rules of §7.
- [ ] Visible dates use `dd/mm/aaaa` in `TIMEZONE` (decision D22); naive timestamps read from the database are interpreted as UTC. No test-coverage percentage threshold is required.
- [ ] Repository includes `README.md` (minimum content of `M0.1`, with screenshots), `AGENTS.md` (with the closed-dependency rule and links to the modular docs), `_docs/agents.md` and the agent files of §2, `_docs/process.md` (with the manual checklist, its run log, and the DoD evidence table), `_docs/task-template.md`, `_docs/lessons.md`, `_docs/spec/` (one file per topic, linked from `AGENTS.md`), GitHub issue and PR templates, one public GitHub issue per §10 task on a GitHub Project board with merged PRs referencing them (decision D4), `.env.example`, `.gitignore`, `.gitattributes`, CI workflow, and English documentation.
