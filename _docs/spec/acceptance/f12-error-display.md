Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F12. Error display — §1.1 *Error Model*

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-ERR-01 | M1.2a | `ErrorCode` enum | Unit test iterates it | Every member, `not_found`, and the generic message have a Spanish text | §1.1 |
| AC-ERR-02 | M2.2, M3.5a | A form error that names a field | Save | Shown inline under that field; modal stays open | §1.1 |
| AC-ERR-03 | M3.5a, M4.2 | An error without a field (e.g., `failed_job_quote`, unexpected error) | Action | `ui.notify(type="negative")` | §1.1 |
| AC-ERR-04 | M1.2a | Each `ErrorCode` | Raise `DomainError` | Fields: `inactive_printer` → `printer_id`, `inactive_filament` and `duplicate_filament` → `filament_id`, `inactive_supply` and `duplicate_supply` → `supply_id` (D26, D27; the line index is carried too), `failure_reason_required` → `failure_reason`, `printed_at_in_future` → `printed_at`, `invalid_image` → `image`, `failed_job_quote` → `None`, `zero_unit_price` → `None`; `DomainError` rejects a plain string code (e.g., `"failure_reason_required"` instead of `ErrorCode.FAILURE_REASON_REQUIRED`) | §1.1 |
| AC-ERR-05 | M3.5a | Service raises an unexpected exception during save | Save | Generic unexpected-error message (Spanish) as a notify; modal stays open | §1.1 |
| AC-ERR-06 *(ui)* | M3.5a, #58 | Job modal | Create a job; open it again; change a text to one that parses to the same value and **Guardar** | Notify *"Impresión registrada."*; opened again: **Guardar** disabled (D20); after the same-value change, **Guardar** closes the modal with no notification | §5 *Success notifications* |
| AC-ERR-07 *(ui)* | M3.5a, M3.5c | A job | Edit and save a change; then delete it and confirm | Notify *"Cambios guardados."*; then *"Trabajo eliminado."* (each after the list reloads) | §5 *Success notifications* |
