# Acceptance review — round 1

- **Spec:** `spec-v1.8.md` (single file at the repo root; no `_docs/spec/` folder yet)
- **Owner decisions:** `_docs/spec-review/decisions.md` (none yet)
- **Criteria:** `_docs/scorecard.md` (12 criteria, max 24; target given by the orchestrator: 24/24)
- **Resolvable cases written to:** `_docs/spec/acceptance-cases.md`

## 1. Summary

| | Count |
| --- | --- |
| MVP features covered | 12 |
| Resolvable cases | 143 |
| Unresolvable cases (MVP) | 17 (3 medium, 14 low) |
| Score today | 3 / 24 |
| Projected score (MVP as written) | 9 / 24 |
| Projected score (MVP + roadmap P1–P6, if built as described) | 19 / 24 |
| Target | 24 / 24 |

The functional spec is unusually precise: almost every rule has a fixed expected result, error type and Spanish
message, and §4.3 gives an official numerical example. The gaps are small and mostly at boundaries.

The score gap is the real problem. §8 puts containerization, deployment, CD, observability, alerting and the on-call
agent **out of the MVP**, and §7 cuts automated UI tests. Implemented as written, the project reaches **9/24**, under
the scorecard's "acceptable" line of 10. Even with the roadmap built, it reaches 19/24, because criteria 1–4 and 6 are
missing documentation and process requirements. Reaching 24/24 is an owner decision about scope against the ~40 h
budget (§10), not something the PM can fix alone.

## 2. Cases per feature

| Feature | Milestone | Resolvable | Unresolvable |
| --- | --- | --- | --- |
| F1 Startup & configuration | M1.1 | 10 | 1 (U-11) |
| F2 CLI user management | M1.2 | 10 | 1 (U-12) |
| F3 Login, session & access | M1.2 | 11 | 2 (U-01, U-16) |
| F4 Catalogs | M2.1, M2.2 | 15 | 3 (U-06, U-13, U-17) |
| F5 Pricing & snapshots | M3.1 | 4 | 0 |
| F6 Print jobs | M3.3, M3.5 | 30 | 5 (U-02, U-04, U-05, U-07, U-15) |
| F7 Dashboard list | M3.4 | 11 | 0 |
| F8 Images | M3.2, M3.5 | 14 | 1 (U-03) |
| F9 Signed image route | M3.3 | 6 | 1 (U-10) |
| F10 es-AR input parsing | M2.2, M3.5 | 8 | 1 (U-14) |
| F11 Quotes & PDF | M4.1, M4.2 | 21 | 2 (U-08, U-09) |
| F12 Error display | all UI | 3 | 0 (U-02 and U-03 affect it) |
| **Total** | | **143** | **17** |

Every case listed in `_docs/spec/acceptance-cases.md` is resolvable: the spec fixes its expected result. The
edges checked for every feature were: empty, maximum, duplicate, units/format, and permissions. Permissions are
simple, because the app has one role. They are covered by AC-AUTH-05/06/09/10, AC-CLI-09 and AC-RTE-01/02.

## 3. Unresolvable cases (MVP)

Each case names the missing rule and gives a proposed default that the PM can adopt or send to the owner.

### Medium

| ID | Case (Given / When) | Missing rule | Proposed default |
| --- | --- | --- | --- |
| U-02 | A job is saved with a printer or filament that another tab deactivated after the modal opened → `inactive_printer` / `inactive_filament` | §1.1 defines `DomainError(code, field)` but does not give the `field` for `inactive_printer`, `inactive_filament`, `printed_at_in_future`, `invalid_image` or `zero_unit_price`. Only `failure_reason_required` (field `failure_reason`) and `failed_job_quote` (`None`) are fixed. The field decides whether the error is shown inline or as a notify (§1.1 *Where errors are shown*). | Add a code → field table to §1.1: `inactive_printer` → `printer_id`, `inactive_filament` → `filament_id`, `printed_at_in_future` → `printed_at`, `invalid_image` → `image`, `zero_unit_price` → `None` (tier) or `unit_price` (custom; unreachable because the schema needs `> 0`). |
| U-03 | The user uploads a non-image or corrupt file that is under 10 MB | §1.1 validates "on save". The spec does not say whether the error appears when the file is uploaded (the modal must show a preview thumbnail) or only when the user clicks **Guardar**, or where it appears (see U-02). Checklist item 4 only covers the oversized case. | Validate the format with Pillow when the file is received in memory (no write, so it is not mutating). Show the image error under the upload field, keep the previous intent, and run the full processing again on **Guardar**. |
| U-05 | Service-level `PATCH` with an explicit `null` for a non-nullable field (e.g., `part_name`, `status`, `grams_used`, `printer_id`, `power_watts`) | The spec only says that `printed_at: null` is rejected (§3.1). `*Update` schemas with optional fields would accept `None`, which then fails as a DB `IntegrityError` or breaks `compute_job_costs()`. | Rule in §3.1: in every `*Update` schema, `null` for a non-nullable column is rejected (Pydantic type `missing`, or a custom `null_not_allowed`), the same as `printed_at`. Only `notes` and `failure_reason` accept `null`. Add a unit test for it. |

### Low

| ID | Case (Given / When) | Missing rule | Proposed default |
| --- | --- | --- | --- |
| U-01 | `now == login_at + SESSION_EXPIRE_MINUTES` exactly | The boundary of `is_session_expired()`, even though §7 unit-tests it. | Expired when `now >= login_at + minutes`. |
| U-04 | A create with both `printer_id` and `filament_id` invalid (missing or inactive) | Whether the user gets one error or both, and in which order. | Report both inline (check both references before raising), or fix the order: printer first. |
| U-06 | Deactivating an already inactive item, or reactivating an active one | The spec does not say whether this is a no-op or an error. | Idempotent no-op; `updated_at` does not exist on catalogs, so nothing changes. |
| U-07 | `notes` or `failure_reason` of 1 MB of text | No maximum length (`Text`). | Limit both to 2000 characters (`string_too_long`). |
| U-08 | Quote modal with an empty or invalid quantity, discount or custom price | §5 does not define the live total's display for invalid input. The job preview uses `—`. | Show `—` in the live total, the same as the job preview. |
| U-09 | Quote with `quantity = 1000` | The PDF `Cantidad` format (`1000` or `1.000`). | Use the es-AR integer format with thousands separators: `1.000`. |
| U-10 | Image request at the exact second `now == exp` | Whether the signature is still valid at that second. | Expired when `now >= exp`. |
| U-11 | `SESSION_EXPIRE_MINUTES=0` or a negative value; `PORT=0` or `70000` | No bounds, while `DEFAULT_KWH_COST` and `BUSINESS_NAME` have them. | `SESSION_EXPIRE_MINUTES` from `1` to `43200`, `PORT` from `1` to `65535`, validated when settings load. |
| U-12 | `PRINTLOG_PASSWORD=""` (set but empty) | Whether "set" includes the empty string. | An empty value counts as set, so it fails the 10-character rule and exits `1`. |
| U-13 | When editing a job, the current inactive printer has a duplicate name | The label format when both `(#id)` and `(inactivo)` apply. | `"{name} (#{id}) (inactivo)"`. |
| U-14 | Input like `27.3x` or `1.5a` | Which message wins when the input has both an invalid `.` and an invalid character. | The generic *"Ingresá un número válido."* wins. The dot hint is shown only when the text contains nothing but digits, `.`, `,` and an optional leading `-`. |
| U-15 | Job modal live preview with status `FAILED` | What the `2x/3x/4x` preview shows (the list uses `—`, and the preview rule only covers invalid input). | Show `—` for the tiers and the computed `production_cost`. |
| U-16 | The user clicks **Salir** | Where the browser goes right after logout. The storage is cleared, so the next `/` redirects (AC-AUTH-11), but the immediate destination is not stated. | Navigate to `/login`. |
| U-17 | Catalog or job string that is empty after trimming | The Pydantic error type, which selects the Spanish message. The §1.1 list names `string_too_long` and `missing` but not this one. | `string_too_short` (`min_length=1`), with a message in `ui/messages.py`. |

### Notes that are not cases

- §2's repository tree lists `.claude/agents/qa-engineer.md` only. The repo already has `spec-reviewer.md`,
  `backlog-reviewer.md` and `acceptance-reviewer.md`, which neither the tree nor M0.1 mention (this affects criterion 3).
- §1.1 says `NotFoundError.loc` is `"job_id"` for the target job. The `loc` for a catalog item as the **target** of
  an update is not given. Catalogs are never deleted, so this cannot happen in the MVP.
- The DoD says "Visible dates use `dd/mm/aaaa HH:mm`", while the PDF `Fecha:` shows only `dd/mm/aaaa` (§4.4). §4.4 is
  more specific and wins. A one-word clarification in the DoD would help.

## 4. Scorecard

"Today" counts only the evidence in the repository now: `README.md` (2 lines), `spec-v1.8.md`, three reviewer
agents in `.claude/agents/`, `_docs/scorecard.md`, and `_docs/spec-review/decisions.md`. There is no code, no
`AGENTS.md`, no CI, and no tracker. "Projected" assumes the MVP (§1–§8, backlog §10) is built exactly as written.
The roadmap (§9) is scored separately because it has no tasks or acceptance criteria.

| # | Criterion (max) | Today | Projected MVP | Projected + roadmap | Evidence / reasoning | What the spec lacks for the maximum |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Problem description (2) | 1 | 1 | 1 | The README is one line. M0.1 only requires "`README.md` (in English)" and two limitation notes. | Minimum README content in M0.1: the problem (cost tracking and quotes for a solo 3D-print seller), the main features, the expected behavior (official example `$ 659` → quote `$ 7.118`), screenshots, and the run and test commands. **Fixable.** |
| 2 | Product specification (2) | 1 | 1 | 1 | The written spec has a backlog with acceptance criteria and a task template, but it lives in Markdown. There is no **public** tracker and no rule for showing that agents used one. | A public tracker (e.g., GitHub Issues + Project): one issue per M-task with its acceptance criteria (from `_docs/spec/acceptance-cases.md`); PRs reference `Closes #n`; agents update issue status. Add this to M0.1 and to `_docs/process.md`. **Owner decision** (tool choice), cheap. |
| 3 | Agent team (2) | 1 | 1 | 1 | Three spec-review agents exist, but no document describes how they work together. The spec adds only `qa-engineer.md` ("a short QA reviewer prompt"). It names no implementer, reviewer or PM roles and no hand-offs. | An agent roster in `_docs/process.md` or `AGENTS.md`: roles (PM/orchestrator, implementer, QA reviewer, spec/backlog/acceptance reviewers, later the on-call agent), each with inputs, outputs and hand-off order, plus the agent files in §2's tree. **Fixable.** |
| 4 | Context management (2) | 0 | 1 | 1 | M0.1's `AGENTS.md` has commands, conventions and a link to `_docs/spec.md`. The spec is deliberately one ~900-line file ("single file", "only copy"), and `AGENTS.md` is not required to describe the project or link to the process docs. | `AGENTS.md` should start with a short project description and link to modular docs. Split the spec into `_docs/spec/` (architecture, data model, pricing, UI, testing, backlog, plus `acceptance-cases.md`), and link `process.md`, `lessons.md` and `task-template.md`. This changes the M0.1 "single file" rule. **Owner decision** (the single-file rule was a deliberate choice). |
| 5 | Application (2) | 0 | 2 | 2 | The NiceGUI UI calls the services, which persist to SQLite through SQLAlchemy and Alembic. `uv run printlog` is one command (DoD 1). | Nothing for the MVP. In the roadmap, `docker compose up` must keep this true with PostgreSQL. |
| 6 | Testing (2) | 0 | 1 | 1 | Unit and integration tests run with one command, `uv run pytest`. But §7 says "no automated UI tests in the MVP" and §8 cuts `nicegui.testing` and Playwright. The criterion requires frontend tests. | At least a small automated frontend suite: NiceGUI's `User` fixture (`nicegui.testing`) for login redirect, job create, the no-active-catalog state and quote download. This brings back a day-0 cut (§8, v1.6). **Owner decision** (it adds about 3–5 h). |
| 7 | Containerization (2) | 0 | 0 | 2 | It is out of the MVP (§8). Roadmap P1 describes `docker-compose` with PostgreSQL started by one command. | P1 has no task, acceptance criteria or estimate. Moving it into the plan is an **owner decision**. P1 must also set `PRINTLOG_HOME` (already stated). |
| 8 | Deployment (2) | 0 | 0 | 2 | It is out of the MVP. Roadmap P3 describes a public HTTPS deployment, `/health` and login rate limiting. | No host, no task, no AC. The rate limiting and `/health` work are not estimated. **Owner decision.** |
| 9 | CI/CD (3) | 0 | 1 | 3 | MVP CI is `tests.yml` on `ubuntu-latest`, but its **trigger is not specified** (1 point requires "CI on every PR"). Roadmap P2 covers automatic CD to dev, manual prod with approval, and rollback to the previous SHA tag. | MVP: state `on: [push, pull_request]` in M0.1 (**fixable**). Full points need P2 to be planned (**owner decision**). |
| 10 | Observability (2) | 0 | 1 | 2 | The MVP has standard-library `logging` with a plain text format, which scores "logs only". Roadmap P4 describes OpenTelemetry on `login → create job → generate PDF` with a shared `trace_id`, no customer data, and a UI. | P4 has no AC. P4 must define which fields are customer data (`client_name`, `part_name`, `username`) and exclude them. **Owner decision** to schedule it. |
| 11 | Alerting (1) | 0 | 0 | 1 | Roadmap P5 describes an alert on journey error rate or PDF p95 latency, with a dev-only failure flag. | P5 has no threshold, channel or AC. **Owner decision.** |
| 12 | On-call agent (2) | 0 | 0 | 2 | Roadmap P6: the agent receives the alert and opens a PR with the cause, fix and a test, and never deploys to prod. | P6 has no agent file, trigger mechanism or AC. **Owner decision.** |
| | **Total (24)** | **3** | **9** | **19** | | |

### Path to the target (24/24)

1. **Fixable by the PM without new scope (+2 projected, MVP → 11/24):** README minimum content (C1 → 2) and the
   agent roster with hand-offs (C3 → 2). The CI trigger `on: [push, pull_request]` secures C9 = 1. Together with
   C4 below, this lifts the project over the "acceptable" line.
2. **Cheap owner decisions (+3, → 14/24):** a public tracker with issues per task (C2 → 2), a modular `_docs/spec/`
   with a richer `AGENTS.md` (C4 → 2), and a small `nicegui.testing` suite (C6 → 2).
3. **Scope owner decisions (+10, → 24/24):** move roadmap P1–P6 into the plan as milestones with acceptance criteria
   (C7 +2, C8 +2, C9 +2, C10 +1, C11 +1, C12 +2). This clearly does not fit the ~40 h MVP budget (§10 already cut
   scope twice to reach ~40–45 h). The owner must choose between a longer schedule, a post-MVP "production"
   phase scored separately, or a target below 24.

The target of 24/24 is **not reachable with the spec as written**. The functional spec does not block it; the
blockers are the scope boundaries in §7 (no UI tests) and §8 (no Docker, deployment, CD, observability, alerting
or on-call).

Round: 1
Unresolvable cases (MVP): 17
Projected score: 9/24 (target 24)
File: _docs/spec-review/round-1/acceptance.md
