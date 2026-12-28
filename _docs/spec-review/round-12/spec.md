# Spec review, round 12: D32 Calculadora (PR #151, issue #145)

Scope: only what PR #151 changes: `decisions.md` (D32 and its defaults), `pricing-and-pdf.md` (§4.1 *Calculator*, the §4.2 note, E17-E23), `ui.md` §5 `/calculator` and the header, `ui-texts-and-routes.md` (the `/calculator` row, the `{le}` entry, §6 UI pages), `acceptance/f19-calculator.md`, `acceptance-cases.md` (F19 row), `scope.md` §8, `backlog.md` (*After the MVP — Calculadora*). D29 and D30 were read only to check consistency. Nothing already answered in `decisions.md` is raised again.

## Summary

- The arithmetic is correct. I recomputed every worked example and every number in the acceptance cases with exact fractions (details below). The commission formula (`round_up_100(ceil(price_k · 100 / (100 − c)))`) is the same in D32 decision 1, §4.1 and the cases. The Python integer form `-(-price_k · 100 // (100 − c))` is a correct ceiling.
- There is one pricing function. `compute_job_costs()` keeps the snapshot rule and takes every number from `compute_piece_costs()` with `commission_percent = 0` (§4.1 *Calculator*, §4.2 *Single cost function*, D32 default 1). AC-CALC-01, 02, 04 and 10 check that both functions agree. No second formula is written anywhere.
- No high findings. 4 medium, 8 low.

## Recomputation of the worked examples

| # | Check | Result |
| --- | --- | --- |
| E17 | `M = 50·32000/1000 = 1600`; `E = 0,12·2,5·460 = 138`; `Wr = 300000/5000·2,5 = 150`; `F = 1888·0,15 = 283,2` -> display `284`; `ceil(2171,2) = 2172`; raw `4344/6516/8688/10860` -> `4400/6600/8700/10900`; profit `2228/4428/6528/8728` | OK |
| E18 | `544`, `21`, `ceil(93,33…) = 94`, `ceil(98,75) = 99`; `ceil(757,08…) = 758`; tiers `1600/2300/3100/3800`; profit `842/1542/2342/3042` | OK |
| E19 | `/0,9`: `1777,78 -> 1778 -> 1800`; `2555,56 -> 2556 -> 2600`; `3444,44 -> 3445 -> 3500`; `4222,22 -> 4223 -> 4300` | OK |
| E20 | labour `3000 + 5000·30/60 = 5500`; total `6258`; raw `7016/7774/8532/9290` -> `7100/7800/8600/9300`; profit `842/1542/2342/3042`; `/0,87`: `8160,92 -> 8200`, `8965,52 -> 9000`, `9885,06 -> 9900`, `10689,66 -> 10700` | OK |
| E21 | `M = 544 + 367,5 = 911,5 -> 912`; `21`; `94`; `0`; sum `1027` against `ceil(1025,83…) = 1026`; tiers `2100/3100/4200/5200` | OK |
| E22 | every production term `0`; supplies `100`; tiers `round_up_100(100) = 100`; profit `0`; `100·100/50 = 200` | OK (all inputs are inside the bounds: grams `> 0`, price `0` allowed, `L >= 1`) |
| E23 | `price_k · 100 / 1`: `160000/230000/310000/380000`, already multiples of 100 | OK |
| AC-CALC-03 | add-on `3800 · 1,1 = 4180 -> 4200` against gross-up `4300`; for `2x`-`4x` the add-on gives the same values, so `5x` is the right tier to show the difference | OK |
| AC-CALC-09 | E3: `M = 1`, `production_cost 1`, tiers `100`, profit `99` | OK |
| AC-CALC-19 | kWh `200`: `E = 60`; base `1810`; `·1,15 = 2081,5 -> 2082`; raw `4164/6246/8328/10410` -> `4200/6300/8400/10500` | OK |
| AC-CALC-25 | E4: total `1459`; profit `741/1341/2041/2641` | OK |
| AC-CALC-16 | P1S `300000/5000 = 60` -> *"Desgaste: $ 60 por hora."* | OK |
| §4.1 profit bound | `profit_k = round_up_100(raw) − total_cost`, `raw − total_cost = production_cost·(k−1) >= 0`, so `0 <= profit_k − production_cost·(k−1) <= 99` | OK |

## Findings

### Medium

**S1. Medium, contradiction: the list of rounding points in §4.1 leaves out the commission (fixable).**
§4.1 says that rounding happens **only** at the four listed points (production cost, labour, tiers, quote total), with input rounding and "the display-only values below" as the exceptions. The new `price_with_commission_k` adds a ceiling and then a `round_up_100`. It is not stored, but it is a price, not one of the display terms named as exceptions. An engineer or reviewer who reads the list as complete could take the commission rounding for a bug, or could drop the inner `ceil`. Since `round_up_100(ceil(x)) = round_up_100(x)`, dropping it changes nothing as long as integer division is used, but the list should still be complete.
*Fix:* add item 5, "the calculator's price with commission (D32): one ceiling, then `round_up_100`; never stored".

**S2. Medium, ambiguous: the `CalculatorInput` field names and error `loc` keys are not listed (fixable).**
§5 `/calculator` *Bounds* says that `CalculatorInput` "reus[es] the job and catalog field types, so the error `loc` tails match the `{le}` map". It names only one key, `price_per_kg`. A filament line's price error will have the `loc` `("filaments", i, "price_per_kg")`, and kWh and margin may sit at the top level or in a group. The `{le}` map is keyed by "the tail" (`("supplies", "quantity")`), so whether `("filaments", "price_per_kg")` falls back to `price_per_kg` depends on how the existing lookup works. AC-CALC-20 expects *"El máximo es $ 2.000.000."* and *"Tiene que ser al menos 1."* for power. An engineer has to guess the names and may end up with the generic text.
*Fix:* list the fields: `filaments[i].grams_used`, `filaments[i].price_per_kg`, `print_time_minutes`, `power_watts`, `spare_parts_cost`, `useful_life_hours`, `kwh_cost`, `error_margin_percent`, `supplies[i].{supply_id, quantity, name, unit_cost}`, `design` / `postprocess` (`LabourItem`), `commission_percent`, all flat at the top level except the lines. Also state that a line key falls back to its last element (`price_per_kg`), as `grams_used` already does for job lines.

**S3. Medium, not verifiable as written: AC-CALC-23 captures every logger at `DEBUG` (fixable).**
The case asks that "no log record contains an input or result value (e.g. `2172`, `32000`)" with `caplog` at `DEBUG`. At `DEBUG`, `sqlalchemy.engine` inherits the root level and logs result rows. The page's one read of the catalogs returns `price_per_kg 32000`, so the test fails on a record the app did not write. NiceGUI/uvicorn debug output may also carry event payloads. The case cannot pass reliably.
*Fix:* limit the check to the `printlog` logger tree, as F16 does (or set `sqlalchemy` and `nicegui` to `WARNING` in the test), and say so in the case.

**S4. Medium, gap: the backlog entries for #148-#150 are summaries, not tasks (fixable).**
§10 (M0.1) makes `backlog.md` normative and builds every issue body from the task's *Read first*, *Context*, *Depends on*, *Acceptance Criteria* and *Tests*. The new section gives one line per task and says "each issue holds its full task (template)". That reverses the source of truth for these three tasks, and a reviewer cannot check from the repo that, for example, #149 includes updating the existing header tests (L1) or that #150 includes the owner's browser check (AC-CALC-30).
*Fix:* either add a *Read first* line and the case range to each entry (the cases already exist), or state in §10 that the issue is normative for post-MVP tasks.

### Low

- **L1 (gap):** adding **Calculadora** to the header changes the header text that existing UI tests assert (`layout.py` tests; AC-USR-01 still reads `Trabajos | Catálogos | Mi cuenta | Salir`, which has been stale since D30). Name the update of those tests in #149, and mark AC-USR-01 as superseded by AC-CALC-11.
- **L2 (wording, es-AR):** the result row is `Total de costos`, but the job modal preview says `Costo total` (D27) for the same value. Use `Costo total` on the calculator too, unless the owner prefers the new label in both places.
- **L3 (ambiguous):** §5 says that "nothing else touches the database" after the page reads the catalogs once. The page guard (`Protected like /`) reads the user's session row on load. Reword it as "apart from the session check on load".
- **L4 (gap):** `PieceInputs` rejects only an out-of-range commission. Grams with more than one decimal would break the "`10g_i` is a whole number" step silently. For symmetry, raise `ValueError` on grams that are not a multiple of `0,1` (or document that the caller guarantees it).
- **L5 (ambiguous):** labour's "first switch to **Por hora** with an empty rate pre-fills" does not say whether the pre-fill applies per item. The job modal rule applies, but say "for each item" explicitly, and say that after **Limpiar** the pre-fill happens again (the rate is empty again).
- **L6 (not verifiable):** AC-CALC-30 is a manual check (sticky card at 1280 × 720). Per §10, a manual check names its `_docs/process.md` checklist item and adds a run-log row. Name the item in #150.
- **L7 (gap):** the filament select keeps showing the catalog filament after the user types another price. That is correct by the spec (the typed price is used), but nothing on screen says the price is no longer the catalog price. Consider a helper such as *"Precio del catálogo: $ 32.000"*; the owner may skip this.
- **L8 (ambiguous):** "recomputed on every input change". The spec does not say whether this means every keystroke (as the job modal preview does) or on blur. State "as the job modal preview" so the UI tests type the same way.

## Edge cases not covered

1. **No active printer or filament (or an empty catalog):** the calculator still works with typed values, but the spec does not say whether the page shows the job modal's empty state / **Ir a Catálogos**, or just an empty select with only `Otro` (filaments) and no options (printers).
2. **Very large results:** E9's maxima with commission `99` give `$ 168.360.800.000.000` in `Con comisión`. Nothing says how the **Resultado** card (sticky, right column, 1280 px) fits 21-character amounts in a 3-column tier table without wrapping or overflow.
3. **Session revoked or expired while the page is open:** no handler is `@require_user`, so the page keeps computing with the catalog prices it loaded until a reload. This is probably acceptable (nothing is written), but it is not listed with the accepted limitations.
4. **Picking the same filament again after typing a custom price:** a select usually emits no change event for the same value, so the user cannot get the catalog price back that way. This is not specified and not tested (AC-CALC-13 picks `Otro`, not the same filament).
5. **A labour rate variable of `0`:** the first switch to **Por hora** pre-fills `0`, so the line is complete with a `$ 0` labour cost. That is valid, but nothing says whether `0` counts as "empty" for the pre-fill or for the `—` state.

Round: 12
High: 0 (fixable 0, owner 0)
Medium: 4
Same as last round: no
File: _docs/spec-review/round-12/spec.md

## Response (engineer, PR #151)

- **S1** fixed: §4.1 rounding list item 5 (commission: one ceiling, then `round_up_100`; never stored).
- **S2** fixed: §5 `/calculator` *Bounds* lists the `CalculatorInput` fields and the `(list, field)` then last-element `{le}` lookup; only new key `commission_percent`.
- **S3** fixed: AC-CALC-23 checks only the `printlog` logger tree.
- **S4** fixed: `backlog.md` *After the MVP — Calculadora* now has *Read first*, *Context*, *Depends on*, *Acceptance Criteria* and *Tests* for #148-#150 and is normative; the issues copy it.
- **L1** fixed: #149's entry names the header test update; AC-USR-01 marked superseded by AC-CALC-11.
- **L2** fixed: the result uses `Costo total` (D32 default 12); new texts go from 16 to 15.
- **L3**, **L5**, **L8** fixed in §5 `/calculator`. **L4** fixed by documenting that the caller (`CalculatorInput`) guarantees grams in tenths; no extra check in the function.
- **L6** fixed: #150 adds checklist item 24 and a run-log row (AC-CALC-30 names it).
- **L7** skipped: an extra *"Precio del catálogo"* helper is a new text and UI; left to the owner.
- Edge cases 1, 2, 3, 4, 5: stated in §5 `/calculator` (no empty state with an empty catalog; long amounts wrap; expired session noticed on the next load; re-pick another option to restore the catalog price; a `0` rate is a value).
