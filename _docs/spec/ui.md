## 5. Screens (NiceGUI)

All visible text is in Spanish (es-AR); the canonical texts are in *UI texts* at the end of this section.

**Target screen (decision D11):** desktop browsers only, from 1280 px wide (with the default `HOST` the app listens on `127.0.0.1`, §1.2). Narrow-screen and mobile layouts are post-MVP (§8); on a narrower window, wide tables scroll horizontally inside their container.

**Layout & display formats:**
* Header on every authenticated page: **Trabajos** (`/`) | **Catálogos** (`/catalogs`) | **Salir** (logout).
* Filament summary: `"{material} {color} ({brand})"`, e.g., `"PLA Negro (Grilon3)"`. Job rows show `filament_label_snapshot`.
* Grams: one decimal with comma and `.` thousands, e.g., `"27,2 g"`, `"1.500,0 g"` (same formatter in lists and in the input helper). Duration: `"45 min"` under one hour, `"2 h"` for exact hours, `"2 h 15 min"` otherwise; no days (`20160` → `"336 h"`). Money: `"$ 1.318"`.
* **Catalog ordering:** active items first, then inactive ones. Printers are ordered by `name, id`; filaments by `material, color, brand, id`. Comparison ignores case and accents. Sorting happens **in Python** in the catalog service (catalogs are small), with the key `sort_key(s) = NFKD(s)` with combining marks removed, then `casefold()`, so SQLite and PostgreSQL return the same order. Job-modal selectors use the same order.
* **Duplicate names** are allowed for printers and filaments. A selector shows `"{name} (#{id})"` for printers, and `"{material} {color} ({brand}) (#{id})"` for filaments, when two or more items **in that selector** have the same label, compared with the catalog `sort_key()` (case- and accent-insensitive). When an item is also inactive, the suffixes combine as `"{label} (#{id}) (inactivo)"`. The label builder is a pure function in `ui/` with a unit test.
* **Numeric input (es-AR, strict):** in the UI, `,` is the decimal separator and `.` is the thousands separator, consistent with how values are displayed. Parsing is a pure function in `ui/parsing.py` (`parse_decimal()` and `parse_int()`) that checks **format only**; ranges are checked by the schemas.
  * Leading/trailing spaces are trimmed; an optional leading `-` is accepted (so the schema reports the range error).
  * Integer part: `^[0-9]+$` (no separators) **or** `^[0-9]{1,3}(\.[0-9]{3})+$` (groups of exactly 3 digits). Patterns use `[0-9]`, never `\d`, because Python's `\d` also matches non-ASCII digits (e.g., fullwidth `２７`).
  * `parse_decimal()`: integer part, optionally followed by `,[0-9]+`.
  * `parse_int()` (minutes, watts, quantity, discount): integer part only; any `,` is invalid. Returns `int`.
  * Any other `.` is invalid with the message *"Usá coma para los decimales (ej.: 27,32)."* (never silently read as thousands). Any other character is invalid with *"Ingresá un número válido."*, which wins when both apply (the dot hint is shown only when the text contains nothing but `[0-9]`, `.`, `,`, and an optional leading `-`; e.g., `27.3x` → *"Ingresá un número válido."*).
  * Reference table (also the unit test):

    | Input | `parse_decimal()` | `parse_int()` |
    | --- | --- | --- |
    | `20000` | `20000` | `20000` |
    | `20.000` | `20000` | `20000` |
    | `1.500,5` | `1500.5` | invalid (`,`) |
    | `27,2` | `27.2` | invalid (`,`) |
    | ` 27,32 ` | `27.32` | invalid (`,`) |
    | `0,01` | `0.01` | invalid (`,`) |
    | `-5` | `-5` | `-5` |
    | `27.32` | invalid (dot hint) | invalid (dot hint) |
    | `27.3` | invalid (dot hint) | invalid (dot hint) |
    | `1.5` | invalid (dot hint) | invalid (dot hint) |
    | `20.00` | invalid (dot hint) | invalid (dot hint) |
    | `1.5000` | invalid (dot hint) | invalid (dot hint) |
    | `1,2,3` | invalid | invalid |
    | `,5` | invalid | invalid |
    | `$ 100`, `abc`, empty | invalid | invalid |
    | `２７` (fullwidth digits) | invalid | invalid |
* Below every numeric input, a helper shows the interpreted value (e.g., `"= $ 20.000"`, `"= 1.500,0 g"`), so a misread separator is visible before saving. The print-time input (minutes) shows the converted duration (e.g., `135` → `"= 2 h 15 min"`).
* **Grams warning:** in the grams input only, text that is a single `.` group of exactly three digits (`^[0-9]{1,3}\.[0-9]{3}$`, e.g., `0.850`, `1.234`) is still read as thousands, but the helper adds *"¿Quisiste decir 1,234?"* (with the same digits and a comma), because slicers show grams with a dot as the decimal separator. Saving is not blocked. The check is a pure function in `ui/parsing.py` with a unit test.

1. **`/login`:** Username and password login form; redirects to `/` on success. Expired or revoked sessions redirect here. A user with a valid session who opens `/login` is redirected to `/`. Wrong credentials show *"Usuario o contraseña incorrectos."*
2. **`/` (Print Jobs Dashboard):**
   * **Job list:**
     * Ordered by print date, newest first (`printed_at DESC, id DESC`).
     * **List limit (no pagination in the MVP, §8):** the list shows the `200` most recent jobs matching the filter. When more exist, a note below the list says *"Mostrando los 200 trabajos más recientes."* After a save or delete (or a `not_found` reload), the list reloads keeping the current status filter. The job service provides `list_jobs(db, status, limit=200)` and `count_jobs(db, status)`.
     * Columns: thumbnail (the same placeholder when the job has no image or its file is missing), print date, part name, printer name (`printer_name_snapshot`), filament summary (snapshot), grams, duration, status (`OK`/`FAILED`), `production_cost`, and `2x/3x/4x` prices (or `—` when `FAILED`).
     * **Failure reason in the list (decision D12):** for a `FAILED` job, the status cell shows `failure_reason` as a second line below the badge, cut to its first 60 characters with `…` appended when longer (pure helper in `ui/`, unit-tested); the full text is in the edit modal. `notes` are not shown in the list. Before cutting, the helper collapses each run of whitespace (newlines included) to one space; 60 characters show in full, 61 or more show the first 60 plus `…`.
     * **Text in the job list:** text cells (`Pieza`, `Impresora`, `Filamento`, the D12 line) wrap inside a maximum column width and break long words (`overflow-wrap: anywhere`); they are never cut, except the D12 line. At 1280 px the table fits without horizontal scroll; if the three row actions do not fit as text buttons, they are icon buttons with the *UI texts* label as tooltip and `aria-label`.
     * Filter by status: **Todos**, `OK`, `FAILED`. Every page load starts on **Todos**; the filter is kept only across in-page reloads (save, delete, `not_found`), not across a browser reload.
     * Thumbnails use `<img loading="lazy">` with the signed image URL (§1.1 *Serving*); they are the stored 1600 px JPEGs (separate thumbnail files are post-MVP).
     * **States (in priority order):**
       1. **No active catalog:** if there is no active printer **or** no active filament, the dashboard shows *"Necesitás al menos una impresora y un filamento activos."* with a **Ir a Catálogos** button, and every **Nueva impresión** button is disabled. The job list (if any) is still shown below the message.
       2. **Empty state:** otherwise, when there are no matching jobs, show a message and a **Nueva impresión** button. The message is *"Todavía no registraste impresiones."* when there are no jobs at all, and *"No hay trabajos con este filtro."* when only the status filter leaves the list empty.
   * **New / Edit Job Modal:**
     * Fields: part name, printer select, filament select, grams used, print time in minutes, print date and time (`printed_at`, defaults to now, in `TIMEZONE`), status (`OK`/`FAILED`), conditional `failure_reason` (required when `FAILED`), and notes.
     * **Empty inputs:** empty selectors and empty optional text fields are **omitted** from the schema input (never passed as `None`), so an empty required selector raises `missing` and shows *"Elegí una opción."*.
     * The modal body scrolls; the **Cancelar** / **Guardar** row stays visible at the bottom of the dialog (also on a 1280 × 720 screen).
     * **Printed date and time:** a `ui.input` with a date picker plus a `ui.input` with a time picker (`HH:mm`, 24 h), both in `TIMEZONE`; minute precision. The date input shows and accepts `dd/mm/aaaa` (the picker uses the matching Quasar mask `DD/MM/YYYY`). Any `printed_at` error (parse, `timezone_aware`, `printed_at_in_future`) is shown below the **date** input, and the time input only gets the error state. Typed text that is not a valid date or time shows *"Ingresá una fecha válida (dd/mm/aaaa)."* / *"Ingresá una hora válida (HH:mm)."* next to the field and does not save. These are UI parse messages in `ui/messages.py`, not `ErrorCode` members. Parsing is a pure function in `ui/parsing.py` with a unit test.
     * **Optional image:** file upload only (`JPG/PNG/WebP`, `<= 10 MB`). A thumbnail preview of the pending or saved image is shown with **Quitar imagen**. Image changes follow the `keep`/`replace`/`remove` intent of §1.1 and are applied only on **Guardar**; **Cancelar** leaves the saved image untouched.
     * **Live preview** of `production_cost` and the `2x/3x/4x` tiers. The preview calls `pricing.compute_job_costs()` (§4.2), the same function the save path uses (existing snapshots when printer and filament are unchanged; current catalog values otherwise), so the previewed values match what is saved. While any input needed for the cost is empty or invalid, the preview shows `—` in every value instead of a number. With status `FAILED`, it shows `production_cost` and `—` for the three tiers (as the list does).
     * **Defaults:** on create, printer and filament are empty unless exactly one active item exists, which is then preselected; status `OK`.
     * **Edit sends only changes:** on edit, the modal builds `PrintJobUpdate` only with fields whose parsed value differs from the loaded job (pure helper `diff_job_form()`, unit-tested), plus the image intent; **Guardar** with no changes and intent `keep` is a no-op (`updated_at` unchanged).
     * Saving builds the input schema, calls the job service (which creates/updates the job and stores the pending image in one operation), and shows validation errors in Spanish via `ui/messages.py`.
   * **Row Actions:**
     * **Editar.**
     * **Eliminar:** deletes the job and its image; requires confirmation.
     * **Quote PDF:** enabled for `OK` jobs. Opens a modal (title and part name per *UI texts*) with client name, quantity (integer `1`–`1000`), tier `2x/3x/4x/custom` (each tier button shows its price; `custom` is labelled **Otro precio**) plus a custom price input when `custom`, discount (integer `0`–`100`), a live preview, and `.pdf` download. The live preview shows the rows of the PDF table (§4.4) with the current values: `Pieza`, `Filamento`, `Cantidad`, `Precio unitario`, `Subtotal`, `Descuento (n %)` (only when the discount is `> 0`; with an empty or invalid discount the row shows as `Descuento` with value `—`), and `Total` (bold). The modal sends `unit_price` only when the tier is `custom` (a typed custom price stays in its input but is not sent with another tier), so `unit_price_not_allowed` cannot come from the UI. Defaults: client name empty, quantity `1`, tier `3x`, discount `0`. While quantity, discount, or (for `custom`) the custom price is empty or invalid, the rows that depend on it (and the total) show `—`. The live total calls the same pure quote function (`pricing.compute_quote()`) that the PDF service uses. On **Descargar**, the PDF service reads the job again: the PDF always uses the stored values at that moment (if the job changed to `FAILED` meanwhile, `failed_job_quote` is shown as a notify; if it was deleted, `not_found`). The UI generates the PDF by calling the PDF service and delivers the bytes with NiceGUI's download API (e.g., `ui.download.content(...)`; check the installed version), using the filename of §4.4.
   * **Mutating handlers** are the ones that write to the database or disk or produce a file: save (including any image change), delete, generate PDF (also in `/catalogs`: save, deactivate, reactivate). They are wrapped with `@require_user` (§1.1) and run their service call in `run.io_bound` (§1.1 *Event loop*). Opening a modal, changing a filter, the live previews, clicking **Quitar imagen**, and receiving an uploaded image into memory are not mutating.
   * **Success notifications:** every successful mutating handler shows `ui.notify(type="positive")` with its *UI texts* message; a **Guardar** that is a no-op (no changes) closes the modal without a notification. After a save or delete, the notification is shown once the list reload succeeds; if the reload fails, the UI shows the unexpected-error notify instead.
   * **No double submit:** disabling a button on the server does not stop click events the browser already sent, so every mutating handler is protected by an **in-flight guard**:
     * On entry, if the guard flag of that modal or row action is already set, the handler returns immediately without doing anything. Otherwise it sets the flag and disables its button.
     * On success, a save closes the modal **before** the flag is cleared, so a queued second click finds no modal to act on.
     * The flag is cleared and the button re-enabled in a `finally`.
     * The guard is a small reusable helper in `ui/`. Its unit test starts two calls **concurrently** (`asyncio.gather`) on a fake async action that awaits before finishing, and asserts the action ran once. (Two sequential calls would legitimately run twice.)
3. **`/catalogs` (Printers & Filaments):**
   * Manage **Printers** (create, edit, deactivate, reactivate) and **Filaments** (create, edit, deactivate, reactivate). Create and edit use a modal dialog (one per catalog, same form for both), like the job modal.
   * One table per catalog: active items first, with an `activo` badge and a **Desactivar** button; inactive items at the bottom, greyed out, with an `inactivo` badge and a **Reactivar** button (ordering per *Catalog ordering* above). Every row also has **Editar**. Columns — printers: name, power (`W`), wear (`$/h`), status, actions; filaments: material, color, brand, price (`$/kg`), status, actions.
   * A catalog with no items shows its *UI texts* empty message inside the table area, with its **Nueva impresora** / **Nuevo filamento** button above the table as usual.
