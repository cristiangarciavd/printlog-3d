Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F17. Data layer, models & migration — §1.1 *Database Sessions*, §1.3, §3.1, §7 *Migration Test* *(r4)*

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-DB-01 *(r4)* | M1.1b | Empty temporary SQLite file | `migrate()` (`alembic upgrade head`, programmatic `Config`) | Every table exists, and `alembic.autogenerate.compare_metadata` against the models returns no differences | §7 *Migration Test*, M1.1b |
| AC-DB-02 *(r4)* | M1.1b | Migrated DB | Run `migrate()` again; and run it from a different working directory | No error, no change (already at head); the `script_location` is absolute, so the working directory does not matter | §1.1 *Single-Command Startup* |
| AC-DB-03 *(r4)* | M1.1b | A job stored with `grams_used = Decimal("27.2")` | Read it back | `Decimal("27.2")`; the SQLAlchemy "Decimal not supported natively" warning does not fail the run (filtered by exact message in `pyproject.toml`, added in M1.1b) | §1.3 |
| AC-DB-04 *(r4)* | M1.1b | Filament with material 50, color 50 and brand 100 characters | Store its label `"{material} {color} ({brand})"` (204 characters) as `filament_label_snapshot` | Stored and read back unchanged (`String(210)`) | §3.1, §7 |
| AC-DB-05 *(r4)* | M1.1b | Models | Inspect columns | Money columns and `production_cost`/tiers are `Integer`; `grams_used` is `Numeric(10, 1)` (the only `Numeric`); every datetime column uses `UTCDateTime`; `price_2x/3x/4x`, `failure_reason`, `image_path`, `notes` are nullable and the rest are not; `users.username` is unique and `users.token_version` defaults to `0`; `print_jobs` has `sqlite_autoincrement=True` | §1.3, §3.1 |
| AC-DB-06 *(r4)* | M1.1a | `UTCDateTime` column | Bind a naive datetime / bind `2026-12-02T10:00-03:00` / read a naive value stored by SQLite | `ValueError` / read back as `2026-12-02T13:00Z` (aware UTC) / returned with `tzinfo=UTC`; `printed_at > clock.now()` does not raise | §1.3 |
| AC-DB-07 *(r4)* | M1.1a | SQLite engine from `get_engine()` | Insert a `print_jobs` row with `printer_id = 999` (no such printer) | `IntegrityError` (`PRAGMA foreign_keys=ON` listener) | §1.3 |
| AC-DB-08 *(r4)* | M1.1a | `DATABASE_URL` pointing at a directory that does not exist | Import `printlog.database` (and, in tests, `printlog.main`) | No connection is opened and no file is created at import time; the engine is created on the first `get_engine()` call and cached | §1.1 *Database Sessions* |
| AC-DB-09 *(r4)* | M1.1a | `engine` fixture in `tests/conftest.py` | A service, `db_session()`, and `get_db` are used in one test | All three use the test engine (the cached engine is replaced with `monkeypatch`); `app.dependency_overrides` is empty | §7 *Test Database* |
