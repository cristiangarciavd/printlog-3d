# Owner questions

Open questions that only the owner can decide (product, scope, cost). Answers go to `decisions.md`.

## Round 1 — answered 2026-12-02 (see `decisions.md` D1–D7; Q1 revised: criteria 7–12 out of the MVP, target 12/12)

Source findings: spec F-H1, F-H2, F-H3, F-M2, F-M3, F-M7; backlog H1, H2; acceptance criteria 2, 4, 6–12.
Projected score after the r1 fixes, without these decisions: ~11/24 (target 24/24).

1. **Scope for scorecard 7–12 (12 points): Docker, deployment, CI/CD, observability, alerting, on-call.** Today they are post-MVP (§8, §9 P1–P6) with no tasks and no budget.
   - (a) Keep the MVP as is and add a **production phase** of milestones M5–M7 (with tasks and acceptance criteria taken from P1–P6 and the scorecard), with an extra budget of about 25–30 h (about 1.5 more weeks at 4 h/day).
   - (b) Keep 40 h and cut MVP scope to pay for it.
   - (c) Lower the target.
   - **Recommendation: (a).** The MVP is already at its limit (~40–45 h), and further cuts would hurt the product. P1–P6 are already described, so they only need tasks.
2. **Hosting for the public deployment (dev + prod, with manual promotion and rollback).**
   - **Recommendation:** Fly.io with two apps (`printlog-dev`, `printlog-prod`).
     - Images go to GHCR tagged with the SHA.
     - CD to dev runs on every merge.
     - Prod deploys through `workflow_dispatch` with GitHub Environment approval.
     - Rollback is `fly deploy --image <previous tag>`.
   - **Database:** managed PostgreSQL (Neon free tier, or Fly Postgres).
   - Pre-approve `psycopg[binary]` in the closed dependency list.
   - Estimated cost: USD 0–10 per month.
   - Alternatives: a VPS you already have, or Render/Railway.
3. **Observability and alerting stack.**
   - **Recommendation:** OpenTelemetry SDK, exporting OTLP to **Grafana Cloud (free tier)**.
     - Tempo for traces, Prometheus/Mimir for metrics, Loki for JSON logs. All three share the `trace_id` and are viewed in one UI.
     - The alert is a Grafana alert rule on the error rate of the `login → create job → generate PDF` journey, or on PDF p95 latency.
     - The failure can be forced with a dev-only flag.
   - Adds OpenTelemetry dependencies, which need your approval.
   - Alternative: self-hosted Jaeger + Prometheus + Grafana in compose. It only works locally, so an alert from the public deployment would not fire.
4. **On-call agent: trigger and cost.**
   - **Recommendation:**
     - The Grafana alert calls a webhook that sends a GitHub `repository_dispatch` event.
     - That event starts a GitHub Actions workflow running Claude Code (`anthropics/claude-code-action`), with read access to the logs and traces.
     - The agent opens a PR with the cause, the fix and a test. It never deploys to prod.
   - Requires an Anthropic API key as an Actions secret, with a cost per incident.
   - It would be demoed once with the failure flag from question 3.
5. **Frontend tests (scorecard 6).** The spec removed `nicegui.testing` on day 0.
   - **Recommendation:** bring back a small suite (3–5 tests) with NiceGUI's `User` fixture, which adds no new dependency:
     - redirect to `/login`;
     - login;
     - creating a job from the modal and seeing it in the list;
     - the "no active catalog" state;
     - downloading a quote.
   - Cost: about 3–4 h, added to M3.5a/M4.2 and verified in the M1.1c smoke check.
6. **Public tracker (scorecard 2).**
   - **Recommendation:** GitHub Issues plus a GitHub Project, set up in M0.1:
     - one issue per task, with its acceptance criteria and the cases from `_docs/spec/acceptance-cases.md`;
     - PRs reference `Closes #n`;
     - agents comment on the issue.
   - Requires the repository (or at least its issues) to be **public**. Do you confirm?
7. **Modular spec (scorecard 4).** The v1.4 rule says "single file `_docs/spec.md`, no other copy".
   - **Recommendation:** split it in M0.1 into `_docs/spec/` with these files: `index.md`, `architecture.md`, `data-model.md`, `pricing-and-pdf.md`, `ui.md`, `testing.md`, `backlog.md`, `roadmap.md`, `changelog.md`, plus `acceptance-cases.md`.
   - `AGENTS.md` would point to `index.md`, and each task would link to its files. There would still be a single copy of each topic.
8. **First run with "one command" (scorecard 5).** Today a new clone needs a hand-written `.env` and a `create-admin` run before it works.
   - **Recommendation:**
     - The first time `uv run printlog` runs, it generates any missing `SECRET_KEY`/`STORAGE_SECRET` into `<PRINTLOG_HOME>/.env` and logs that it did.
     - If there are no users and `PRINTLOG_ADMIN_USER` + `PRINTLOG_PASSWORD` are set, it creates that admin. Compose and the deployment use this.
     - Locally, without those variables, it logs the `create-admin` command to run.
   - Alternative: a `/setup` page shown when there are 0 users. That is more scope and attack surface.
9. **Security once public.** The two accepted limitations of §1.1 rely on binding to `127.0.0.1`:
   - the NiceGUI upload POST is not authenticated;
   - non-mutating websocket events do not re-check the session.
   - **Recommendation:**
     - Before going public, add login rate limiting (already in P3) and HTTPS only.
     - Keep both limitations accepted for a personal app, documented in the README. Uploads are already capped at 10 MB and are only stored by a guarded save.
     - Add `/health` to `PUBLIC_PREFIXES`.
   - Alternative: put the deployment behind a basic-auth proxy or Cloudflare Access (more friction for the demo).

## Round 2 — answered 2026-12-02 (see `decisions.md` D8: option (a))

Source findings: spec F-M7, backlog M-7. All high findings in round 2 were fixable and are applied (r2 changelog lines).

10. **Budget: ~49 h vs ~47 h.** The round-1 fixes added work that D1 did not count: M2.0, `_docs/agents.md`, the issue script and templates, the log-privacy test, `diff_job_form()`, image-route parsing tests, and the DoD evidence table. §10 now has an estimate per task, and the total is **~49 h**. Checkpoint 1 is ~23.5 h (day 6), and checkpoint 2 is ~43.5 h, about 3.5 h over day 10.
    - (a) Accept ~50 h (~13 days at 4 h/day), with checkpoint 2 moved to day 11.
    - (b) Keep ~47 h and apply contingency cut A (image edge cases: MPO, animated, 16-bit grayscale → `invalid_image`) on day 0. That saves about 1.5–2 h.
    - **Recommendation: (a).** It is +2 h on a course project. Cut A removes behavior that phones produce (MPO), and A–C stay available as contingency.

## Round 4 — answered 2026-12-02 (see `decisions.md` D9)

Source finding: spec F-H2 (round 4).

11. **`pytest-asyncio` for NiceGUI's `User` plugin.** §7 says `pytest-asyncio` is not added, and D3 said "no new dependency", but the `nicegui.testing` user plugin likely requires it. Recommendation: allow it as a dev-only dependency with `asyncio_mode = "strict"`. **Answer: allowed as a test-only dependency.**
