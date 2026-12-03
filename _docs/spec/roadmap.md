## 9. Production roadmap (after the MVP)

* *P1–P6 are scorecard criteria 7–12 and belong to later course modules (decisions D1, D2); hosting, the telemetry stack, and the on-call trigger are decided then (decision D7 applies on exposure). Already in the MVP and reused by them: CI on every PR (§7), the first-run bootstrap (§1.1), the logging seam and the no-customer-data rule (§1.1).*
* **P1 — Containerization & PostgreSQL CI:** Provide `docker-compose` for the application and PostgreSQL, started with one command; the image sets `PRINTLOG_HOME` explicitly (§1.2). CI runs the test suite against PostgreSQL.
* **P2 — CI/CD & Rollback:** CI runs on every pull request. On every merge, CD automatically deploys to dev using an image tagged with the commit SHA. Production deployment is manual and requires approval. Rollback redeploys the previously deployed image tag.
* **P3 — Public Deployment:** Deploy the application publicly over HTTPS and provide a `/health` health check. Add login rate limiting (and on the API login, if the REST API exists by then) before exposing the app publicly.
* **P4 — OpenTelemetry:** Instrument the `login → create job → generate PDF` journey with metrics, traces, and JSON logs sharing a `trace_id`. Do not send customer data or credentials to telemetry; make the signals viewable in a UI.
* **P5 — User-Impact Alert:** Alert on the journey's error rate or PDF p95 latency. Provide a development-only flag to deliberately trigger the failure for validation.
* **P6 — On-Call Agent:** The agent receives the alert, investigates, and opens a PR containing the cause, fix, and a test. It must not deploy to production.
