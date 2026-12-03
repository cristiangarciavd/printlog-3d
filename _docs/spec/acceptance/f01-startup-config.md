Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F1. Startup & configuration — §1.1, §1.2

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-CFG-01 | M1.1c | `PRINTLOG_HOME` without `data/`, `.env` with `SECRET_KEY` and `STORAGE_SECRET` of 32+ chars, at least one user | `uv run printlog` | `data/` and `data/uploads/` are created, migrations are applied, the app listens on `127.0.0.1:8080`; the log shows the absolute DB path, upload dir, `.env` path and NiceGUI storage path | §1.1, §1.2 |
| AC-CFG-02 | M1.1c | `SECRET_KEY` (or `STORAGE_SECRET`) set with 31 characters | `uv run printlog` | Exit `1`, exactly one line naming the variable, no traceback; no server starts and `.env` is not modified | §1.1, §7 *Configuration* |
| AC-CFG-03 | M1.1c | `STORAGE_SECRET` unset in the environment and in `.env` | `uv run printlog` | It is generated into `<PRINTLOG_HOME>/.env` (see F13), and the app starts (decision D6) | §1.1, D6 |
| AC-CFG-04 | M1.1a | `TIMEZONE=Mars/Base` | `uv run printlog` or any CLI command | Error naming `TIMEZONE` (settings load fails), exit `1` | §1.1, §1.2 |
| AC-CFG-05 | M1.1a | `DEFAULT_KWH_COST=10001` / `150.2` / `0` | Settings load | `10001` fails; `150.2` becomes `151`; `0` is valid | §1.2 |
| AC-CFG-06 | M1.1a | `BUSINESS_NAME` of 101 chars, only spaces, or `"  Estudio  "` | Settings load | 101 chars and whitespace-only fail; `"  Estudio  "` becomes `"Estudio"` | §1.2 |
| AC-CFG-07 | M1.1c | App previously run from the repo root | `uv run printlog` from another working directory | Same database, same `UPLOAD_DIR`, same `<PRINTLOG_HOME>/.nicegui` session store (an existing session is still valid) | §1.1, §1.2, checklist 11 |
| AC-CFG-08 | M1.1c | `DATABASE_URL=sqlite:///other/dir/x.db` and `UPLOAD_DIR=media` (both missing) | `uv run printlog` | `<PRINTLOG_HOME>/other/dir/` and `<PRINTLOG_HOME>/media/` are created | §1.2 |
| AC-CFG-09 | M1.1a | A `tmp_path` fake repository root holding a "trap" `.env` with `DEFAULT_KWH_COST=999`; the default-home function patched to return that root; the autouse `settings` fixture active *(updated r6)* | Read `get_settings().default_kwh_cost` | `150` (the fixture's `PRINTLOG_HOME` wins over the default home), never `999`; the test never reads or writes the real repository root | §1.1 *Settings access* |
| AC-CFG-10 | M1.1c | App running | `GET /docs`, `/redoc`, `/openapi.json` | Not served (`docs_url`, `redoc_url`, `openapi_url` are `None`) | §6 |
| AC-CFG-11 | M1.1a | `PORT` `0` / `65536` / `1` / `65535`; `SESSION_EXPIRE_MINUTES` `0` / `43201` / `1` / `43200` | Settings load (web or CLI) | `0`, `65536`, `0`, `43201` fail naming the variable; the others are valid | §1.2 |
| AC-CFG-12 | M1.1c | `NICEGUI_STORAGE_PATH` not set | `run()` | It is set to `<PRINTLOG_HOME>/.nicegui` before `nicegui` is imported, and logged; `config.nicegui_storage_path(home)` returns `home / ".nicegui"`; an already-set value is kept (`setdefault`) | §1.1 *NiceGUI storage path* |
| AC-CFG-13 *(r5)* | M1.1a | `tests/conftest.py` as specified in §7; a test that requests no fixture at all | Collect and run it (test modules import `printlog.main` at collection time) | At import, `PRINTLOG_HOME` and `NICEGUI_STORAGE_PATH` already point to `tempfile.mkdtemp()` directories and the dummy secrets (≥ 32 chars) are set; the autouse `settings` fixture then sets `PRINTLOG_HOME` to the test's `tmp_path`; nothing is read from `<repo>/.env` and nothing is written to `<repo>/.nicegui/` | §7 *Test Database*, §1.1 *Settings access* |
| AC-CFG-14 *(r6)* | M1.1a | `<PRINTLOG_HOME>/.env` saved with a UTF-8 BOM; first line `TIMEZONE=UTC`, second line `DEFAULT_KWH_COST=200` | Settings load (`get_settings()`) | `timezone == "UTC"` and `default_kwh_cost == 200`: the loader uses `env_file_encoding="utf-8-sig"`, so the first key is not read as `﻿TIMEZONE` (or `ï»¿TIMEZONE`) and silently ignored | §1.2 |
