## 10. Vertical Task Backlog (M0 -> M4) (continued)

### M2 — Catalogs (Printers & Filaments)
* **M2.0 — UI Foundation (Formatting, In-Flight Guard)** (runs after `M3.2`; see *Execution order*):
  * *Read first:* §5 *Layout & display formats*, *No double submit*; §4.4 *Currency*.
  * *Context:* Shared UI pieces that `M2.2`, `M3.4`, `M3.5`, and `M4.2` use, built once.
  * *Depends on:* `M3.1`.
  * *Acceptance Criteria:*
    * `ui/formatting.py`: grams (`27,2 g`), duration (`45 min`, `2 h`, `2 h 15 min`, `336 h`), dates (`dd/mm/aaaa HH:mm` in `TIMEZONE`), and the selector label builder (`(#id)`, `(inactivo)`); money display re-exports the `M3.1` currency formatter (no second implementation).
    * `ui/inflight.py`: the in-flight guard of §5.
    * `ui/formatting.py`: the `failure_reason` preview helper of §5 (D12).
  * *Tests:* the formatter and label unit tests of §7, including the `failure_reason` preview helper; the concurrent in-flight-guard test.
* **M2.1 — Printer & Filament Schemas & Services:**
  * *Read first:* §1.1 *Validation Boundary*, §3.1, §3.2, §5 *Catalog ordering*.
  * *Context:* Implement validation and business logic for printers and filaments (models already exist from `M1.1b`).
  * *Depends on:* `M1.2a`.
  * *Acceptance Criteria:*
    * `schemas/types.py` completed (`TrimmedStr` and `Money` exist from `M1.1a`; adds `Grams` with the order of checks, the float → Decimal conversion, the non-finite/unparsable handling, and the standard error types in §3.1/§1.1; `Percent` as `StrictInt` `0`–`100`).
    * Catalog schemas (`*Create`, `*Update`, with `extra="forbid"` and the `null` rule of §3.1) and services (create, partial update, idempotent deactivate/reactivate; no physical deletion), with the §5 catalog ordering (sorted in Python, accent- and case-insensitive).
  * *Tests:* the validation/rounding unit tests of §7; catalog integration tests.
* **M2.2 — Catalogs UI (`/catalogs`):**
  * *Read first:* §5 *Numeric input*, `/catalogs`, *Mutating handlers*; §1.1 *Where errors are shown*.
  * *Context:* Build NiceGUI UI for managing printers and filaments.
  * *Depends on:* `M2.0`, `M2.1`.
  * *Acceptance Criteria:*
    * `/catalogs` supports creating, editing (also inactive items), deactivating, and reactivating printers and filaments, with the columns of §5.
    * Inactive items are at the bottom (greyed, `inactivo` badge, **Reactivar** button) and hidden from new-job selectors.
    * Active items show the `activo` badge and **Desactivar**; every row has **Editar**; an empty catalog shows its empty message; the catalog texts and success notifications of §5 *UI texts*.
    * Numeric inputs use the es-AR parser (`parse_decimal()` / `parse_int()`, with the message precedence of §5) with the interpreted-value helper (`ui/parsing.py`).
    * Validation errors are shown in Spanish (`ui/messages.py`), inline or as notify per §1.1.
    * Create/edit in a modal dialog.
    * Mutating handlers use `@require_user`, the in-flight guard, and `run.io_bound` (§5).
    * Manual: checklist items 2 (first mutating handler), 3, and 6 (catalog part), with a run-log row.
  * *Tests:* every row of the §5 parsing table, for both functions.
