# Lessons

## NiceGUI 3 smoke check (M1.1c, 2026-12-03)

- **Installed version:** NiceGUI 3.19.0 (with pytest-asyncio 1.5.0).
- **Reset fixture:** the plugin's `user` fixture calls
  `nicegui.testing.user_simulation.user_simulation()`, which wraps the test
  in the `nicegui_reset_globals()` context manager (also exposed as the
  `nicegui_reset_globals` fixture, which `user` does not request). It removes
  NiceGUI's page routes (all but `/_nicegui/...`), clears `user_middleware`,
  sets `middleware_stack = None`, clears `Client.page_routes` and resets
  `app`, clients and storage; then it calls `ui.run(root=None,
  storage_secret='simulated secret')`, so `ui.run_with`'s secret is not used
  in `User` tests. On teardown it also pops the modules of page functions not
  under `tests.` (`printlog`, `printlog.ui`, `printlog.ui.pages`) from
  `sys.modules`: patch UI modules through module objects imported at
  collection time, not by dotted string after a `User` test.
- **Strict mode:** the plugin's `user` is a plain `@pytest.fixture` async
  generator, which pytest-asyncio does not run with `asyncio_mode =
  "strict"` ("requested an async fixture 'user', with no plugin or hook that
  handled it"). `tests/ui/conftest.py` redefines `user` as a
  `@pytest_asyncio.fixture` with the same body; the plugin stays loaded with
  `-p nicegui.testing.user_plugin` in `addopts` for its `pytest_configure`
  (session-unique temporary storage path). The autouse fixture requests that
  `user`, so `register_ui()` runs after the reset.
- **Path that applies:** middleware **re-added by `register_ui()`**. After a
  reset `add_middleware` would put it outside NiceGUI's `SessionMiddleware`,
  so `register_ui()` moves it to the end of `user_middleware` (innermost, the
  place it ends up in `main.py`). The second fallback
  (`@require_session_page`) is not needed.
- **`tests.run_all` fallback:** not applied. `User` tests and the
  session-scoped `client` tests pass in one `uv run pytest`, in both file
  orders (`tests/ui tests/integration` and the reverse).
- **Process note:** the user plugin imports `nicegui` when pytest starts, so a
  test can no longer assert `"nicegui" not in sys.modules` in-process; check
  in a subprocess instead.
