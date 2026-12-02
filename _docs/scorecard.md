Production readiness scorecard (12 criteria, 24 points; 10 = acceptable).
1. Problem description (2): README clearly describes the problem, functionality and expected
   behavior. 1 = brief/unclear.
2. Product specification (2): written spec + PUBLIC task tracker; tasks have acceptance criteria;
   evidence that agents used the tracker. 1 = spec without public tracker.
3. Agent team (2): agent roles and how they work together are defined. 1 = roles unclear.
4. Context management (2): AGENTS.md that describes the project and points to modular docs.
   1 = AGENTS.md only.
5. Application (2): frontend talks to backend, data persists in a DB, runs locally with ONE
   command. 1 = parts exist but not fully connected.
6. Testing (2): unit AND integration tests (incl. frontend), one command, passing. 1 = one kind.
7. Containerization (2): full system incl. DB via Docker/Compose, one command. 1 = manual steps.
8. Deployment (2): reachable public URL or clear deployment demo. 1 = steps described only.
9. CI/CD (3): CI tests + automatic CD to dev + manual deploy to prod, with a rollback path.
   2 = CI + automatic CD. 1 = CI on every PR.
10. Observability (2): a key user journey with metrics, traces and structured logs sharing a
    trace ID; no customer data or credentials in telemetry; viewable in a UI. 1 = logs only.
11. Alerting on user impact (1): at least one alert on user impact.
12. On-call agent (2): an agent wakes up on an alert and fixes the issue.