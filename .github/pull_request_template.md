## Summary

What changed and why, in a few lines.

Closes #<issue>

## Test evidence

- `uv run pytest -q`: <passed> passed, <skipped> skipped
- Manual checklist items for the owner (`_docs/process.md` *Manual checks*), if any:

## Checklist

- [ ] Branch `task-<issue>-<slug>` (or `docs-<slug>`), not `main`
- [ ] Every acceptance criterion of the issue is met
- [ ] Tests written for the new behaviour; the whole suite passes
- [ ] PR has the issue's milestone
- [ ] No new dependency outside the closed list in `pyproject.toml`
- [ ] Docs (`README.md`, `AGENTS.md`, `_docs/`) reviewed in a separate `docs-<slug>` PR if they need changes
