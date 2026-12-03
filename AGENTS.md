# Commands

- `uv sync` - install dependencies
- `uv run pytest` - the whole suite (what CI runs)

# Rules

- Dependencies go in `pyproject.toml`. The list is closed (spec header): do not add one without asking
- Before using a library API, check the docs of the **installed** version (`uv pip show <pkg>`); NiceGUI 3 differs from 2.x
- "Do task N" means the full cycle in `_docs/process.md`: branch, implement, test, PR, merge, then a separate docs review
- Everything in the repo is in English, except UI texts, UI errors and PDF content: Spanish (es-AR)
- MVP first: milestones M0 to M4. Do not pick up roadmap work (`_docs/spec/roadmap.md`) unless the user asks

# Documents

- `_docs/spec/index.md` - spec header and the list of spec files; read only the files a task needs
- `_docs/spec/acceptance-cases.md` - index of the Given/When/Then cases: feature -> file in `_docs/spec/acceptance/`, id range; read only your task's feature file
- `_docs/spec-review/decisions.md` - owner decisions (D1...); do not re-raise them
- `_docs/process.md` - how work is organized
- `_docs/task-template.md` - the shape every issue follows
- `_docs/team/` - one file per role: `pm.md`, `software-engineer.md`, `qa-engineer.md`, `researcher.md`; subagents in `.claude/agents/`
- `_docs/token-budget.md` - how to keep token use low
- `_docs/lessons.md` - lessons learned; add one when something goes wrong
- Task backlog: GitHub issues, grouped by milestone

# Do not read

- `_docs/outdated/`: superseded documents kept for history (e.g. the unsplit spec). Open them only when the user asks by name; never update or cite them
- `_docs/spec-review/round-*/` and `_docs/spec/changelog*.md`: review history, not rules
- `uv.lock`
