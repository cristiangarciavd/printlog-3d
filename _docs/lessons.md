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

## Auth middleware and `register_ui()` (M1.2b, 2026-12-03)

- **Built stack after `User` tests:** the plugin's teardown pops
  `printlog.ui.pages` from `sys.modules` but not `printlog.ui.auth_guard`, so
  the `AuthMiddleware` class survives and `register_ui()` (run again when
  `printlog.main` is imported for the session-scoped `client`, after the UI
  tests) finds it already registered. The M1.1c stub lived in `pages.py`, so
  it was a new class each time and always went through the "drop the stack,
  add" path. `register_ui()` now drops a built `middleware_stack` before the
  "already registered" check; otherwise `ui.run_with`'s own `add_middleware`
  fails with "Cannot add middleware after an application has started" when
  `tests/ui` runs before `tests/integration`.
- **Checking order:** run `uv run pytest tests/ui tests/integration` as well
  as the default order after changing `register_ui()` or the middleware.

## Exact cost rounding (M3.1, 2026-12-05)

- **Symptom:** QA found whole-number costs rounded up by 1 ARS: 7 min at 60/h
  gave `production_cost == 8` (true cost 7); 1 min at 3000/h gave 51 (true 50).
  152 of 200,000 random jobs and 11,003 of 241,920 minute-sweep cases were off.
- **Cause:** `hours = Decimal(minutes) / 60` is inexact in a 28-digit context
  (1/60 does not terminate). The error, multiplied by wear and power, pushed a
  whole sum just above the integer, and `ROUND_CEILING` added 1.
- **Fix:** no `hours`. One exact integer numerator over `60000`
  (`grams*price*60 + watts*minutes*kwh + minutes*wear*1000`) and a single
  ceiling with `divmod`; the quote uses the same helper.
- **Test it with exact arithmetic:** regression cases (7 min at 60/h -> 7) and
  a sweep of every minute from 1 to 20160 for several rate sets, compared with
  a `fractions.Fraction` reference. Hand-picked examples pass by luck (60 min
  makes 60/60 exact). Any rounding rule needs this kind of reference.

## Image metadata stripping (M3.2, 2026-12-05)

- **Symptom:** QA saved a JPEG with a `COM` comment (GPS text). The re-encode
  removed EXIF and XMP, but the stored file still held the comment.
- **Cause:** Pillow's JPEG `save()` falls back to `im.info["comment"]` when no
  `comment=` is passed, so metadata kept in `info` survives the re-encode.
- **Fix:** clear `info` before saving. The ICC profile goes too (the spec says
  all metadata), so wide-gamut inputs shift colour slightly.
- **Test the output bytes:** parse the stored JPEG's segments (COM, APP1, ICC)
  for JPEG and PNG inputs, not only `getexif()`.

## Image route input and log filters (M3.3b, 2026-12-05)

- **Symptom:** QA found two bugs in PR #52. A path with thousands of digits
  made `int()` raise (Python's 4300-digit limit) and the route answered 500.
  A request to `/%61pi/...` skipped the access-log filter, so the signed
  query string reached the log.
- **Cause:** the digits were not length-bounded before `int()`, and the
  filter matched the raw path, but the router decodes it first.
- **Fix:** bound the digit string before `int()`; make log filters strip
  unconditionally (here, every access line loses its query string) or match
  the decoded path.
- **Test it:** an over-long digit id and a percent-encoded path, both checked
  against the real response and `caplog`.

## fpdf2 missing glyphs (M4.1, 2026-12-13)

- **Checked:** fpdf2 2.9.0 (with fonttools 4.69.1). A character the loaded
  TTF lacks does not raise: it is not drawn, and `fpdf.output` logs a
  `WARNING` naming the characters. So no characters are removed before
  writing; `pdf_generator.py` sets the `fpdf` logger to `ERROR` at import.
- **Count:** the service reads `pdf.fonts["dejavu"].cmap` (and `"dejavuB"`
  for bold text), the `TTFFont.cmap` dict `{code point: glyph name}`, and
  counts the distinct code points of the drawn text that are not keys.
- **Re-check on upgrade:** both behaviours are version-specific; the
  AC-LOG-04 / -05 tests fail if either changes.

## Slot stack emptied in the first UI test (#113, #118, 2026-12-17)

- **Symptom:** the first `User` test of a full run (`test_header_links_to_account`,
  once `test_page_layout_and_empty_catalogs`) failed now and then on CI with
  "slot stack is empty" from `ui.navigate.to` in `login.py`, so `Salir` never
  showed; a rerun passed. Running the test alone never failed (100/100).
- **Wrong first fix (#113):** blamed a click racing the login redirect and made
  `tests/helpers.log_in` also wait for `NEW_JOB`. It did not touch the cause.
- **Cause (#118):** the session-scoped `client` fixture kept a `TestClient` open
  until the end of the run. Entering it starts NiceGUI on its own event loop in
  an `asyncio-portal` thread, whose app timers kept running into `tests/ui`.
  Every 10 s its `Slot.prune_stacks` deletes every entry of the global
  `Slot.stacks` whose task is not on *its* loop, i.e. all the `User` test's.
  When the tick fell while `login.submit` awaited argon2 in `run.io_bound`, the
  handler came back with no slot. The first `User` test stops the app, which
  ends the leaked timer, so only that test was exposed.
- **Fix:** `client` is package-scoped in `tests/integration/conftest.py`
  (`tests/integration/__init__.py` makes it a package; without it pytest 9
  tears the fixture down only at session end), so the `TestClient` closes
  before `tests/ui`. The `user` fixture fails fast if another NiceGUI loop is
  still running. Not an app bug: production runs one loop.
- **Rule:** never leave a `TestClient` (or anything that starts NiceGUI's
  lifespan) open past its package. A flake only in a full run, never alone,
  points at state leaked from earlier tests: compare the test order on CI.

## Logger level leaked between tests (#127, 2026-12-17)

- **Symptom:** `test_recalculate_log_line` failed when `tests/unit` ran first and
  passed alone: `caplog` held extra `Created print job` INFO lines.
- **Cause:** `test_pdf_generator` calls `configure_logging()`, which sets the
  `printlog` logger to INFO and never undoes it. Later tests then emit INFO
  records that the default WARNING level would drop. Not an app bug.
- **Fix:** autouse `restore_logging` in `tests/conftest.py` restores level,
  handlers, filters and propagate of `printlog`, `fpdf` and `uvicorn.access`.
- **Rule:** a test that changes global state (loggers, env, caches) restores it
  in a fixture; a failure only after other tests points at leaked state.

## Out-of-scope line against an acceptance case (#149, 2026-12-28)

- **Symptom:** #149 put the `Ganancia` and `Con comisión` rows out of scope,
  but its case AC-CALC-17 lists both columns; the PR had to state a deviation.
- **Rule:** when splitting a feature, check each sub-issue's *Out of scope*
  against the acceptance cases it cites. If they still conflict, the case and
  the backlog entry win, and the PR says so.
