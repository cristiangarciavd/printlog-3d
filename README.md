# PrintLog 3D

A local web app for a solo 3D-print seller: log each print job against
printer and filament catalogs, see what it really cost, get suggested
prices, and turn a job into a quote PDF in ARS.

Official example (spec §4.3): a job with a production cost of `$ 659`
gets suggested prices of `$ 1.318 / $ 1.977 / $ 2.636`, and its quote PDF
totals `$ 7.118`.

## Features (MVP)

- **Access:** single-role login; users created from the CLI or on first run
- **Catalogs:** printers and filaments, with deactivate and reactivate
- **Print jobs:** grams, minutes, status, optional image, cost snapshot and
  `2x / 3x / 4x` suggested prices
- **Quote PDF:** one page in Spanish (es-AR), with tier, quantity and discount

Architecture in one line: browser ↔ NiceGUI websocket ↔ `services/` ↔
SQLite. There is no REST API. Stack: Python 3.12, `uv`, FastAPI, NiceGUI 3,
SQLAlchemy 2, Alembic, `fpdf2`.

## Running it

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync          # install dependencies
uv run printlog  # start the app
uv run pytest    # run the test suite
```

Then open <http://127.0.0.1:8080>. The first `uv run printlog` generates
`SECRET_KEY` and `STORAGE_SECRET` into `.env` at the repository root (it
logs their names, never their values), creates `data/`, and applies the
database migrations. Every setting is listed in [`.env.example`](.env.example).

## Status

- Specification v1.8 approved; split by topic in
  [`_docs/spec/`](_docs/spec/index.md)
- Current milestone: **M1, walking skeleton**
- MVP plan: milestones M0 to M4 ([backlog](_docs/spec/backlog.md));
  production work comes after ([roadmap](_docs/spec/roadmap.md))

## Working on it

The project is built by AI coding agents with human review. Agents start
from [`AGENTS.md`](AGENTS.md); the work cycle is in
[`_docs/process.md`](_docs/process.md).

## License

[MIT](LICENSE)
