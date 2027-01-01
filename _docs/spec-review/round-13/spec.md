# Spec review, round 13: D33 print time as `Horas` + `Minutos` (PR #161)

Scope: only what the PR changes (D33, `ui.md`, `ui-texts-and-routes.md`, AC-JOB-71 and 79-87, AC-CALC-12, 23 and 31-35, AC-PRS-06, `acceptance-cases.md`, backlog #160). Other files and `src/printlog/ui/` were read only for consistency. The approved es-AR texts and the D33 decisions are not re-raised.

The conversion arithmetic, the limits (0-336, 0-59, 1-20160), the case counts in `acceptance-cases.md` and the relation to D32 defaults 6 and 11 are consistent. No high finding.

## Medium

### M1. Invalid split values with the same total are lost silently (contradiction, fixable)
§5 *Unsaved changes* compares the total while the fields read as whole numbers. In an edit of a `420` job, typing `6` / `60` gives the same total. The modal is then not dirty, **Guardar** stays disabled (D20), the "El máximo es 59." error can never appear (job modal errors show on save) and Esc closes without asking. The preview shows `—` with no reason.

Fix: compare totals only while both fields are valid (whole numbers, `Horas` 0-336, `Minutos` 0-59). Otherwise the print time counts as changed. Add a case to AC-JOB-85: `6` / `60` enables **Guardar**, which shows the error.

### M2. Dirty rule is undefined after a toggle with bad text, and for empty against `0` (ambiguous, fixable)
"Else the texts of the current mode" has nothing to compare with when the current mode differs from the opening mode (open in split, switch to minutes, type `abc`). On create the opening value is empty, and the spec does not say whether `0` / empty (total `0`) equals it.

Fix: "Text that does not read as a whole number is always a change. Both empty is its own value, different from a total of `0`."

### M3. Lifetime and precedence of the pair errors (gap, fixable)
A pair error sits under `Horas` but can be caused or fixed by `Minutos` (`336` / `1`, both empty). Today the job modal clears an error only on the input that changed (`_on_change`), so the `Horas` message would stay after `Minutos` is corrected. It is also not said whether pair checks run when a field already has its own error (`336` / `60` has both).

Fix: "Any edit of `Horas` or `Minutos` clears the errors of both. Pair checks run only when both fields pass their own checks."

### M4. When errors show after a successful conversion (ambiguous, fixable)
"`30000` → `500` / `0`, which then shows *El máximo es 336 h.*" reads as immediate. The job modal otherwise shows range errors on **Guardar**. On `/calculator` errors show only for edited inputs, and the converted inputs were never edited, so the message may not appear at all. Old-mode errors are not mentioned either. No case covers `30000`.

Fix: "A conversion clears the print time errors. The job modal shows the new ones on **Guardar**. On `/calculator` the edited state carries over to the target inputs, so the error shows at once." Add `30000` to AC-CALC-34.

### M5. A rejected toggle and the stored preference (ambiguous, fixable)
*Remembered per user* says the preference "is written on every toggle". *Switching converts* says a rejected toggle goes back. It is not said whether the rejected position is stored. Putting the switch back in NiceGUI also fires the value-change handler again, which must not convert or write a second time.

Fix: "Only an accepted toggle writes the preference. The revert runs no conversion and no write." Add to AC-JOB-84: after the `abc` step the stored mode is still `split`.

### M6. Duration helper when the total is over 20160 (ambiguous, fixable)
*Print time input* lists when the helper is empty: a field invalid, total `0`, or both empty. With `336` / `1` neither field is invalid, but AC-JOB-82 and AC-CALC-33 expect no helper. Minutes mode "as before" shows a helper for `20161` (`minutes_helper` hides only text that is invalid or `<= 0`).

Fix: in split mode add "or the total is over `20160`" to the list, and state that minutes mode keeps its current helper.

### M7. "At 1280 px neither screen overflows" has no check (not verifiable, fixable)
This criterion of #160 in `backlog.md` has no acceptance case, and no manual checklist item is added. The listed tests are `User` and unit tests, which cannot check layout.

Fix: add a manual item to `_docs/process.md` (job modal and `/calculator` at 1280 × 720, both modes) with a run-log row, and name it in the criterion.

## Low

- L1. D33 cites "(D13)" for the approval of the texts, but D13 is about duplicate names and catalog actions. Drop or correct the reference.
- L2. §5 *Read once* says "no handler writes (the only write of the page is ...)", which contradicts itself. Say "no handler writes to the database or disk".
- L3. The format of converted text from `1000` up (`1230` or `1.230`) is not stated. Suggest plain digits, as the edit modal fills minutes today.
- L4. AC-JOB-84's last step needs "switch off" first, because the previous step leaves minutes mode.
- L5. AC-CALC-33 refers to "AC-JOB-82's message under the same field", but AC-JOB-82 has no `Minutos` `-1`. "In turn" also does not say that each input starts again from `2` / `30`.
- L6. In the job modal an empty minutes-mode input currently shows "Ingresá un número válido." on save (`parse_int("")`), while both empty in split mode shows "Completá este campo.". No case fixes the minutes-mode message.

## Five most likely uncovered edge cases

1. Edit of a job, split fields changed to an invalid combination with the same total (`6` / `60` for `420`) (M1).
2. `336` / `1` shows the pair error, then the user clears `Minutos`: the message under `Horas` must go (M3).
3. Minutes mode `30000`, switch off, on both screens (M4).
4. Both split fields hold bad text and the user toggles: do both show errors, and is the stored mode unchanged (M5).
5. The mode is changed in another browser tab while a modal or `/calculator` is open: the open form presumably keeps its mode and the next open reads the new one. Not stated as a case.

## Response (engineer, PR #161)

- M1, M2: §5 *Unsaved changes* compares by total only while every field of the current mode passes its own checks, otherwise the print time counts as changed; empty is its own value. AC-JOB-85 gains the `6` / `60` step. D33 default 5.
- M3: pair checks run only when both fields pass their own checks; any edit of either field clears the errors of both (§5, D33 default 2); AC-CALC-33 gains `336` / `1` then clear `Minutos`.
- M4: a conversion clears the print time errors; the job modal shows the new ones on **Guardar**, `/calculator` carries the edited state over and shows them at once; AC-CALC-34 gains `30000`.
- M5: only an accepted toggle writes; the revert runs no conversion and no write; AC-JOB-84 checks the stored mode.
- M6: split-mode helper also empty over `20160`; minutes mode keeps its helper.
- M7: the #160 backlog criterion now has `_docs/process.md` add manual item 25 (both screens at 1280 × 720, both modes) with a run-log row, as #150 did for item 24; the process file itself changes in #160.
- L1 reference dropped; L2 reworded; L3 plain digits; L4 and L5 fixed (AC-CALC-33 lists each message and restarts from `2` / `30`).
- Skipped: L6 (the minutes-mode message for an empty input is the pre-D33 behaviour; changing it is outside D33). Edge case 5 is covered by a sentence in *Remembered per user* (an open form keeps its mode), not a case.
- No new UI text.
