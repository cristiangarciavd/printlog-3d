# PrintLog 3D

A local web app for a solo 3D-print seller: log each print job against
printer and filament catalogs, see what it really cost, get suggested
prices, and turn a job into a quote PDF in ARS.

Official example (spec §4.3): a job with a production cost of `$ 758`
(filament, energy and printer wear, plus the 15 % error margin) gets
suggested prices of `$ 1.600 / $ 2.300 / $ 3.100 / $ 3.800`, and a quote
of 4 units at `3x` with a 10 % discount totals `$ 8.280`.

## Features (MVP)

- **Access:** single-role login; users created from the CLI, on first run,
  or with **Crear usuario** on the login page (`ALLOW_SIGNUP`)
- **Catalogs and variables:** printers (spare parts and useful life, so wear
  is derived), filaments and supplies, with deactivate and reactivate; the
  **Catálogos y variables** page also holds the kWh price, the error margin
  and the labour rate;
  each catalog table has search and status filters and a pager, and the page
  has three tabs (**Variables e Impresoras**, **Filamentos**, **Insumos**)
- **Print jobs:** grams, minutes, status, optional image, labour (design and
  post-processing), cost snapshot and `2x / 3x / 4x / 5x` suggested prices; the list has
  filters (part, printer, material, dates, status), sorting by date, cost or
  part, and a pager (10, 25 or 50 per page), all remembered per user
- **Quote PDF:** one page in Spanish (es-AR), with tier, quantity and discount
- **Calculadora** (`/calculator`, after the MVP): what-if cost and prices of
  one piece with the job's cost model (filaments, time, printer and power,
  supplies, labour), the `2x / 3x / 4x / 5x` tiers with profit and the price
  with a sales commission; nothing is saved

## Screenshots

Sample data only, taken at 1280 px on 2026-12-23.

**Dashboard with jobs**

![Job list with filters, pager and price tiers](docs/screenshots/dashboard.png)

**Job modal**

![Edit job modal with the price preview](docs/screenshots/job-modal.png)

**Quote PDF page**

![Quote PDF with filaments, notes and supplies](docs/screenshots/quote-pdf.png)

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

### Configuration

Settings are read from `.env` in `PRINTLOG_HOME` (or from the environment);
relative paths are resolved against `PRINTLOG_HOME`.

| Setting | Default | Meaning |
| --- | --- | --- |
| `PRINTLOG_HOME` | the repository root | Folder that holds `.env`, `data/` and `.nicegui`; read only from the environment, never from `.env` |
| `SECRET_KEY` | generated on the first run | Signs the image URLs; at least 32 characters |
| `STORAGE_SECRET` | generated on the first run | Signs the NiceGUI browser storage (the session cookie); at least 32 characters |
| `HOST` | `127.0.0.1` | Address to listen on; `0.0.0.0` exposes the app on the local network |
| `PORT` | `8080` | Port to listen on (`1`-`65535`) |
| `SESSION_EXPIRE_MINUTES` | `1440` | Absolute session lifetime in minutes (`1`-`43200`) |
| `ALLOW_SIGNUP` | `true` | Shows **Crear usuario** on `/login` and enables `/signup` |
| `DATABASE_URL` | `sqlite:///data/printlog.db` | SQLite database |
| `UPLOAD_DIR` | `data/uploads` | Folder for job images |
| `DEFAULT_KWH_COST` | `150` | kWh price in whole ARS (`0`-`10000`); seeds the kWh variable on the first start only |
| `BUSINESS_NAME` | `3D Print Studio` | Name in the quote PDF header (1-100 characters) |
| `TIMEZONE` | `America/Argentina/Mendoza` | IANA zone for visible dates; an invalid zone stops the start with an error naming it |
| `PRINTLOG_ADMIN_USER`, `PRINTLOG_PASSWORD` | unset | First-run admin (see below); read only from the environment |

### First user

To create the first user on the first run, set `PRINTLOG_ADMIN_USER` and
`PRINTLOG_PASSWORD` (at least 10 characters) in the environment of that one
command:

```bash
PRINTLOG_ADMIN_USER=ana PRINTLOG_PASSWORD='choose-a-password' uv run printlog
```

```powershell
$env:PRINTLOG_ADMIN_USER='ana'; $env:PRINTLOG_PASSWORD='choose-a-password'; uv run printlog
```

Both are read only from the environment, never from `.env`. Without them,
the first run logs the command to create a user. Users can also be managed
from the CLI at any time (the password is asked twice, or taken from
`PRINTLOG_PASSWORD` when it is set):

```bash
uv run python -m printlog.cli create-admin <username>
uv run python -m printlog.cli set-password <username>
```

Run these commands exactly as written: `uv run printlog set-password` is
not a command, because `uv run printlog` always starts the app and ignores
any arguments.

`set-password` signs the user out of every open session. Once a user exists,
first-run seeding is skipped, so a leftover exported `PRINTLOG_PASSWORD`
(for example from a non-interactive `set-password`) is ignored by
`uv run printlog`. In PowerShell, `$env:` variables stay set for the whole
session; remove them with `Remove-Item Env:PRINTLOG_PASSWORD`.

### Sign-up from the login page

With `ALLOW_SIGNUP=true` (the default), the login page shows **Crear
usuario**, and anyone who can open the app can create a user at `/signup`
(same rules as `create-admin`; every user has the same role). Set
`ALLOW_SIGNUP=false` in `.env` to hide it: `/signup` then redirects to
`/login`, and the CLI and first-run seeding still work.

### Your account

A logged-in user opens **Mi cuenta** (`/account`) to change their own username
and password. A password change signs out their other sessions and keeps the
current one (decision D25).

Accepted limitation: login and sign-up have no rate limiting. Keep
`HOST=127.0.0.1`; before exposing the app (`HOST=0.0.0.0`), set
`ALLOW_SIGNUP=false` (decision D7).

### Updating

Stop the app and copy the database file (by default `data/printlog.db`)
before you update. The next start applies the new migrations, and some of
them (multi-filament jobs and job supplies, decisions D26 and D27) are
one-way: the copy is the only way back to the old version. Migration `0002`
(filament lines per job) is one-way, `0003` (the supplies catalog) can be
reversed, and `0004` (supply lines per job, `supplies_cost` and `total_cost`)
is one-way too. `0005` (the cost variables table) can be reversed; `0006`
(printer spare parts and useful life) and `0007` (job cost snapshots, labour
and the `5x` tier) are one-way (decisions D29 and D30). `0008` (a part-name search key and
indexes for the job list filters, D31) can be reversed. `DEFAULT_KWH_COST`
only seeds the kWh variable on the first start; after that the price is
edited on **Catálogos y variables**.

## Status

- Specification v1.8 approved; split by topic in
  [`_docs/spec/`](_docs/spec/index.md)
- M1 (walking skeleton), M2 (catalogs) and M3 (print jobs) are done. **M4
  (quote PDF and closeout)** is in progress: the quote PDF service and modal,
  the job list layout and column widths, the column picker, **Mi cuenta** and
  sign-up are merged, and so are the multi-filament jobs (D26: filament
  lines, the job modal **Filamentos** section, the list filament dialog) and
  the supplies catalog (D27); supplies on jobs (the job modal **Insumos**
  section, the list **Insumos** column and dialog, and the job's `Costo total`)
  and the quote extras (D28: notes, selected supplies and the **Filamentos**
  row in the PDF) are merged too; the new cost model (D29 and D30: printer spare parts and useful life, the
  error margin, labour, the `5x` tier and the **Variables** section on
  **Catálogos y variables**) is merged as well, and so is the D31 list work (job list filters, sort and
  paging, the **Catálogos y variables** tabs and catalog paging); what remains is the M4
  closeout (#63)
- Work is tracked on the
  [project board](https://github.com/users/cristiangarciavd/projects/1)
- MVP plan: milestones M0 to M4 ([backlog](_docs/spec/backlog.md));
  production work comes after ([roadmap](_docs/spec/roadmap.md))

## Working on it

The project is built by AI coding agents with human review. Agents start
from [`AGENTS.md`](AGENTS.md); the work cycle is in
[`_docs/process.md`](_docs/process.md).

## License

[MIT](LICENSE)
