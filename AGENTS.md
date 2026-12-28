# Commands

- `uv sync` - install dependencies
- `uv run pytest` - the whole suite (what CI runs)
- `uv run printlog` - start the app on `http://127.0.0.1:8080` (first run generates the secrets into `.env`)

# Rules

- Dependencies go in `pyproject.toml`. The list is closed (spec header): do not add one without asking (the `uv_build` build backend is the one allowed exception, D14)
- Before using a library API, check the docs of the **installed** version (`uv pip show --python .venv <pkg>`; another virtualenv may be active, and plain `uv pip show` would read the wrong one); NiceGUI 3 differs from 2.x
- "Do task N" means the full cycle in `_docs/process.md`: branch, implement, test, PR, merge, then a separate docs review
- Everything in the repo is in English, except UI texts, UI errors and PDF content: Spanish (es-AR)
- MVP first: milestones M0 to M4. Do not pick up roadmap work (`_docs/spec/roadmap.md`) unless the user asks

# NiceGUI 3.19 API in use

Checked against the installed 3.19.0 in M1.1c; 2.x names differ.

- Mount: `ui.run_with(app, storage_secret=...)` once, in `printlog.main`; pages are registered with `ui.page(path)(func)` inside `register_ui()`, and `nicegui.client.Client.page_routes` (func -> path) lists them
- Input errors: a value change runs the element's auto validation *after* the change handlers, and with no `validation=` that clears `.error`; an input whose error a handler sets needs `.without_auto_validation()` (`ui/calculator.py`)
- Upload: `ui.upload(on_upload=handler, auto_upload=True)`; the handler gets `events.UploadEventArguments`, whose file is `e.file` (`FileUpload`: `.name`, `.content_type`, `await e.file.read()` -> bytes, `await e.file.text()`, `await e.file.save(path)`)
- Download: `ui.download.content(data: bytes, filename)` (also `ui.download.file(path)`, `ui.download.from_url(url)`)
- Middleware and storage: `from nicegui import app as nicegui_app`; `nicegui_app.add_middleware(...)`, `nicegui_app.user_middleware`, `nicegui_app.middleware_stack`, `nicegui_app.storage.user`
- Dialog: `ui.dialog().props("persistent")` stops outside-click / Esc closing; Quasar then emits `shake` (`dialog.on("shake", handler)`), not `escapeKey`; `dialog.close()` emits nothing. Do not add `maximized` or `no-shake` to a guarded dialog. Helper: `ui/dialogs.guard_unsaved_changes()` (D17). In `User` tests, `user.find(marker=...).trigger("shake")` stands for an outside click / Esc; the quote modal toggles `persistent` live (`dialog.props("persistent")` / `props(remove="persistent")`) so it guards only while `Notas` has text (D28)
- Hidden `ui.upload` as transport: a visible button opens the picker with `button.on("click", js_handler="() => runMethod(<upload.id>, 'pickFiles', [])")`; see `ui/image_input.py`
- `app.storage.user` is cleared on logout, so per-user preferences live in `app.storage.general` keyed by `user_id` (`ui/column_prefs.py`)
- `sr-only` (absolute) inside a CSS grid takes no cell; use an in-flow element for a hidden header cell
- `User` test traps: `.click()` on a disabled button does nothing (no handler runs); `InFlightGuard` re-enables its button in `finally`, so a modal must re-sync **Guardar** (D20) after a guarded call; a `ui.select` placeholder shows only with `display-value` and `stack-label` set
- `.mark("job-grams-1")` **replaces** the element's markers in 3.19: when rows are removed and the rest re-indexed, call it again on every row (`ui/job_modal.py`)
- `User` race trap: after a redirect (`ui.navigate.to`), `should_see` the new page's content before `.click()`; `tests/helpers.log_in` already does (#113)
- `User` tests share NiceGUI globals (`Slot.stacks`) with any other NiceGUI loop: never keep a `TestClient` open into `tests/ui` (its portal loop's `Slot.prune_stacks` empties the tests' slot stacks); `client` is package-scoped in `tests/integration/`, and the `user` fixture fails if another loop runs (#118)
- `User` tests: the `user` fixture of `tests/ui/conftest.py` (built on `nicegui.testing.user_simulation.user_simulation()`); `await user.open(path)`, `await user.should_see(text)`, `await user.should_not_see(text)`, `user.find(text_or_element_type).click()`, `user.find(ui.upload).elements`, `await upload.handle_uploads([SmallFileUpload(name, content_type, data)])` (from `nicegui.elements.upload_files`), `await user.download.next()` -> `httpx.Response`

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
