Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F10. es-AR number and date input — §5

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-PRS-01 | M2.2 | Every row of the §5 reference table | `parse_decimal()` and `parse_int()` | Exactly the table result | §5 |
| AC-PRS-02 | M2.2, M3.5a | Grams input | `27.32` | *"Usá coma para los decimales (ej.: 27,32)."*; save blocked | §5, checklist 3 |
| AC-PRS-03 | M2.2 | Any numeric input | `$ 100`, `abc`, empty, `２７` | *"Ingresá un número válido."* | §5 |
| AC-PRS-04 | M2.2 | Price input | `20.000` | Helper `= $ 20.000`; saves `20000` | §5, checklist 3 |
| AC-PRS-05 | M3.5a | Grams input | `1.234` / `0.850` | Read as `1234` / `850`; helper adds *"¿Quisiste decir 1,234?"* / *"¿Quisiste decir 0,850?"*; saving allowed | §5 |
| AC-PRS-06 | M3.5a, #160 | Print time input (D33) | `135` in minutes mode; `2` / `15` in split mode | Helper `= 2 h 15 min` in both | §5 *Print time input* |
| AC-PRS-07 | M2.2 | Watts input | `-5` | Parsed as `-5`; the schema's range error is shown inline in Spanish | §5 |
| AC-PRS-08 *(D22)* | M3.5a, #69 | Date input | `31/02/2026` | *"Ingresá una fecha válida (dd/mm/aaaa)."*; no save (no time input since D22) | §5 |
| AC-PRS-09 | M2.2 | Any numeric input | `27.3x`, `1.5a` | *"Ingresá un número válido."* (wins over the dot hint) | §5 |
| AC-PRS-10 | M4.2 | Quote quantity input | `1,5` | Invalid (`parse_int()` rejects `,`) | §5 |
