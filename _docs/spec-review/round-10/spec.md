# Spec review, round 10: D29 (5x tier, rounding to the hundred) and D30 (cost model, variables, labour)

Scope: the PR #117 changes only (branch `task-101-d29-d30-spec`). Read: `decisions.md` D29, D30 and the 13 orchestrator/spec defaults; `pricing-and-pdf.md`, `data-model.md`, `ui.md`, `ui-texts-and-routes.md`, `architecture.md`, `architecture-config-repo.md`, `architecture-validation.md`, `scope.md`, `testing.md`, `index.md`, `acceptance-cases.md`, and the F4, F5, F6, F7, F11, F17 acceptance files. Owner decisions D1-D30 are not raised again.

## Summary

The arithmetic is correct everywhere. I recomputed E1-E16, the official example, AC-PRC-06 and AC-QTE-44 by hand, and every value matches. The integer-numerator formula of §4.1 *Implementation* is algebraically right: the common denominator `60.000 · L`, times `(100 + f) / 100`, gives `6.000.000 · L`. The snapshot and recalculation rules agree across §3.1, §4.2, §5, §8 and the cases: the margin, `R` and `L` are recaptured only by a refresh, and labour is never recaptured. The `BigInteger` bound holds: E9 `price_5x = 1.683.608.000.000` is well below `2^63 − 1`, every input or snapshot column stays below `2^31 − 1` (the largest is `500.000.000`), and quote math stays within `Decimal`'s 28 digits (`1,68e15 × 100`).

One blocking finding: a startup step is missing from the canonical `bootstrap()` order. The rest are should-fix items: how the seed race and migration `0007` are carried out, two acceptance cases that are not precise enough, one inaccurate UI hint, missing backlog tasks, and two defaults that the owner should confirm on purpose.

## Arithmetic check (all pass)

| Case | Recomputed | Spec |
| --- | --- | --- |
| Official / E1 | 544 + 21 + 93,33 = 658,33 -> 659; raw 1318/1977/2636/3295 -> 1400/2000/2700/3300; quote 3x × 4 = 8000, −10 % -> 7200, discount 800 | match |
| E2 | +367,5 -> 1025,83 -> 1026; 2052/3078/4104/5130 -> 2100/3100/4200/5200; line costs 544, 368 | match |
| E3 | 0,5 + 0,5 = 1 -> 1; tiers 100 × 4 | match |
| E4 | S 800, total 1459; 2118/2777/3436/4095 -> 2200/2800/3500/4100; quote 2800 × 4 = 11200 -> 10080 / 1120 | match |
| E5 | 1026 + 800; 2852/3878/4904/5930 -> 2900/3900/5000/6000 | match |
| E7 | 816 + 56 + 186,67 = 1058,67 -> 1059; S 900; 3018/4077/5136/6195 -> 3100/4100/5200/6200 | match |
| AC-PRC-06 | 1059, no supplies: 2118/3177/4236/5295 -> 2200/3200/4300/5300 | match |
| E8 | 0·k + 100 -> 100 × 4 | match |
| E9 | M 160.000.000, E 33.600.000, Wr 168.000.000.000, F = sum -> P 336.387.200.000; S 1.000.000.000; Lb 2 × 336.000.000; total 338.059.200.000; 5x 1.683.608.000.000 (already a multiple of 100) | match |
| E10 | 658,33 × 1,15 = 757,08 -> 758; 1516/2274/3032/3790 -> 1600/2300/3100/3800 | match |
| E11 | Lb 3000 + 2500; total 6258; 7016/7774/8532/9290 -> 7100/7800/8600/9300 | match |
| E12 | 758 + 800 + 5500 = 7058 | match |
| E13 | 1600 + 138 + 150 = 1888; F 283,2 -> 2172; 4344/6516/8688/10860 -> 4400/6600/8700/10900; `Desgaste` 60 | match |
| E14 | 16,67 + 33,33 = 50; total 709; 1368/2027/2686/3345 -> 1400/2100/2700/3400 | match |
| E15 | 0007 tiers from stored P and S: 2118/2777/3436/4095 -> 2200/2800/3500/4100 | match |
| E16 | refresh at 15 %: 758 + 800 = 1558; 2316/3074/3832/4590 -> 2400/3100/3900/4600 | match |
| AC-QTE-44 | 1.683.608.000.000 × 1000 = 1.683.608.000.000.000 | match |
| Default 9 / 13 | old max P 227.200.000; 5 × P + 1e9 = 2.136.000.000; 4 × P + 1e9 = 1.908.800.000 | match |
| Scope `$ 100.000 / 3.000 h` | 33,33 -> display 34 | match |

## Blocking

### B1. The canonical `bootstrap()` order does not include seeding the variables (contradiction, high, fixable)
- **Files:** `architecture.md` §1.1 *App lifecycle* (steps (1)-(7)) and `data-model.md` §3.1 `cost_variables` *Seed*.
- `architecture.md` says *"`bootstrap()` runs in this order, and every other mention of startup follows it"* and lists 7 steps. Seeding the variables is not one of them. `data-model.md` says *"`bootstrap()` calls it once after `migrate()`"*. An engineer has to guess where the step goes (before or after the admin seeding), and the "every other mention follows it" rule is broken. Existing first-run tests (F13) that check the exact startup log lines may also break when the new `Seeded cost variables` line appears.
- **Fix:** add a step "(6b) `get_variables()` seeds `cost_variables` if empty (one `INFO` line `Seeded cost variables`)" between (6) and (7) in `architecture.md`. Also state that the F13 first-run log assertions now include that line, or that they ignore extra `INFO` lines.

## Should-fix

### S1. The seed race says "rolled back", which could roll back the caller's transaction (technical risk, medium, fixable)
- **File:** `data-model.md` §3.1 `cost_variables` *Seed*; case AC-DB-19.
- `get_variables(db)` is called on the caller's session: the job create/update and the bulk refresh, which promises *"one transaction and one commit"*. A plain `db.rollback()` after the primary-key clash would throw away anything the caller has pending. Production seeds in `bootstrap()`, so the race happens mainly in tests. Still, the rule as written invites the wrong code.
- **Fix:** say the insert runs in a SAVEPOINT (`db.begin_nested()`), so a clash rolls back only that savepoint, or in its own short session before the caller's work starts. Note the pysqlite SAVEPOINT caveat: the engine already uses its own transaction handling, so record the choice in `_docs/lessons.md` if a workaround is needed. Add to AC-DB-19: "a pending change in the caller's session survives the clash".

### S2. Migration `0007` does not say how the tiers are rounded in SQL (technical risk, medium, fixable)
- **File:** `data-model.md` §3.1 *Migrations* `0005`-`0007`.
- The migrations use "plain SQL". SQLite's `CEIL` exists only in builds with math functions, and `x / 100.0` brings in floats. The spec's only expression is the Python `-(-x // 100) * 100`.
- **Fix:** give the SQL: `price_k = ((production_cost * k + supplies_cost + 99) / 100) * 100` (integer division on non-negative integers, correct on SQLite and PostgreSQL), with `WHERE status = 'OK'`. `labour_cost` is `0` at this point, so it is left out.

### S3. Migration `0007`: how NOT NULL columns are added, and when the data step runs (gap, medium, fixable)
- **File:** `data-model.md` §3.1 *Migrations* `0005`-`0007`.
- `0006` states "added nullable, filled, then made `NOT NULL`", and `0004` states the `server_default` route. `0007` states neither for `printer_spare_parts_cost_snapshot`, `printer_useful_life_hours_snapshot`, `error_margin_percent_snapshot` and `labour_cost`. It also does not say whether the tier `UPDATE` runs before or after the `batch_alter_table` block (batch operations are applied when the block exits). Also, `compare_metadata` (AC-DB-01) does not compare server defaults by default, so a leftover `server_default` would not be caught. State whether one is allowed to stay.
- **Fix:** write `0007` as: (1) a batch block that adds the new columns nullable, adds `price_5x`, and changes the types to `BigInteger`; (2) the `UPDATE`s (snapshots, margin `0`, `labour_cost 0`, the tiers); (3) a second batch block that sets the `NOT NULL`s and drops `printer_wear_per_hour_snapshot`. Keep `sqlite_autoincrement` and restore `sqlite_sequence` after each recreate, or do it all in one recreate. Say that no `server_default` stays.

### S4. AC-PRC-29 (Fraction reference) was not extended to D30 (not verifiable, medium, fixable)
- **File:** `acceptance/f05-pricing-snapshots.md` AC-PRC-29; compare with `testing.md` *Exact arithmetic*.
- `testing.md` asks for random `R`, `L`, margin and labour items and checks `labour_cost`. AC-PRC-29, the case that is copied into the issue, still says "1-16 filament lines and 0-10 supply lines" and leaves `labour_cost` out of the compared values. The task's test list would miss the new terms.
- **Fix:** update AC-PRC-29: "random `R` (`0`-`500.000.000`), `L` (`1`-`100.000`), margin `0`-`100`, labour items in every mode; zero mismatches in `production_cost`, `supplies_cost`, `labour_cost`, `total_cost` and the four tiers".

### S5. The Variables hint is wrong for the labour rate (ambiguous, medium, fixable)
- **Files:** `ui.md` §5 `/catalogs` *Variables*, `ui-texts-and-routes.md` *Variables section*.
- *"Los trabajos nuevos usan estos valores. Los ya registrados los toman con Recalcular con precios actuales."* By §4.2, a refresh never applies the labour rate (AC-PRC-37), and new jobs use the rate only as a pre-fill. Read literally, the user expects a refresh to re-price labour.
- **Fix (proposed text):** *"Los trabajos nuevos usan el kWh y el margen de error; los ya registrados los toman con Recalcular con precios actuales. La tarifa de mano de obra solo se propone al cargar un trabajo."* Update AC-CAT-37 to match.

### S6. No backlog task or estimate for D29/D30; the cases point at the spec and research issues (hidden scope, medium, owner decision)
- **Files:** `backlog*.md` (§10), `index.md` *Success* (~54 h budget), and the *Task* column of every new case (`#101, #102`).
- D30 adds a table, three migrations (two of them recreate a table), a new page section, a new modal section, a changed printer form, `BigInteger` columns, and updates to many existing tests. Examples of the test updates: the M3/M4 tests that assert `1977`, `7118`, three tiers and `wear_cost_per_hour`; `backlog-m3.md` and `backlog-m4.md` still cite `$ 1.977` and `$ 7.118`. None of this is in §10. `#101` and `#102` are the spec and research issues, so `scripts/create_issues.py` (*"every §10 task has at least one row"*) has no implementation task to attach these cases to.
- **Fix:** the PM adds implementation tasks, for example: (a) data + migrations `0005`-`0007` + pricing + service; (b) `/catalogs` Variables section + printer form; (c) job modal labour section + preview; (d) job list `5x` column + quote `5x`. Give each an estimate and re-point the cases' *Task* column. The owner accepts the added hours against the D8/D19 budget.

### S7. Default 8 (margin kept on an edit that recaptures the production group) is risky (owner decision, medium)
- **Files:** `decisions.md` default 8; `pricing-and-pdf.md` §4.2 *Error margin*; `scope.md` *Migrated jobs*.
- An edit that changes the printer or filaments of a migrated job takes the current prices and kWh but keeps margin `0`. The result is a mixed state that shows only in the modal's *"Incluye 0 % de margen de error."* line. D30 says "plain edits never apply it" in the context of **existing** jobs and the migration. The default extends this to every job and every edit. It is internally consistent and testable (AC-PRC-36), but the owner may expect "I changed the printer, so the job is priced like a new one".
- **Alternative:** recapture the margin together with the production group; only edits that keep the group keep the margin. Ask the owner to confirm one rule explicitly.

### S8. Default 12 (official example at margin `0 %`) differs from the seeded default `15 %` (owner decision, medium)
- **Files:** `decisions.md` default 12; `pricing-and-pdf.md` §4.3; `index.md` *Goal* (`$ 659` -> `$ 1.400 / …`, `$ 7.200`).
- On a fresh install the seed is `15 %`, so the README walkthrough or a manual run of the official example gives `$ 758` and `$ 2.300` (quote `$ 8.280`), not `$ 659` and `$ 7.200`, unless the user first sets the margin to `0`. Tests are fine because they set the margin, but a human following `index.md` will see different numbers.
- **Fix:** either say in `index.md` *Goal* and the manual checklist "(margin `0 %`; with the default `15 %`: `$ 758`, E10)", or make E10 the headline example. The owner picks one.

### S9. AC-JOB-72 does not name the expected errors for `minutes` (not verifiable, medium, fixable)
- **File:** `acceptance/f06-print-jobs.md` AC-JOB-72.
- "range errors and strict int" for `minutes` `0`, `20161`, `1.5` gives no exact expected values. The rate and amount lower and upper bounds and an explicit `null` on a rejected field are not covered.
- **Fix:** `minutes 0` -> `greater_than_equal`; `20161` -> `less_than_equal`; `1.5` -> `int_type`; `rate 1000001` (hourly) -> `less_than_equal`; `amount -1` -> `greater_than_equal`; `{"mode": "fixed", "amount": 1, "rate": null}` -> valid (if `null` counts as omitted, like `SupplyLine`; see N9).

## Nits

- **N1** `ui-texts-and-routes.md` *Buttons* and `ui.md` *States*: **Ir a Catálogos** keeps the old page name while the header now says **Catálogos y variables**. Keep it (shorter) or rename it, but say which.
- **N2** `ui.md` §5 *Numeric input*: the `parse_int()` list (*minutes, watts, quantity, discount*) should add useful life, error margin and labour minutes.
- **N3** `acceptance/f06-print-jobs.md` AC-JOB-37 and `acceptance/f07-dashboard-list.md` AC-DSH-29 still say `2x/3x/4x` show `—`; make it `2x`-`5x`.
- **N4** `acceptance/f04-catalogs.md` AC-CAT-17: "Edit its wear cost" no longer exists as a field; use "Edit its spare-parts price". The `acceptance-cases.md` convention maps wear *values*, not this action.
- **N5** AC-DSH-70: the *Then* cites E11's `Costo $ 6.258`, but the *Given* has only E1 and a `FAILED` job. Add E11's job to the *Given*.
- **N6** AC-DB-16: "a new job after a deleted one never reuses its id" needs a *Given*: at `0004`, delete the highest-id job, migrate, create a job, and the id is the old max + 1.
- **N7** `backlog.md` Checkpoint 1, `backlog-m3.md` and `backlog-m4.md` cite `$ 1.318 / $ 1.977 / $ 2.636` and `$ 7.118`. They are historical, but they now contradict §4.3. Add "(before D29)".
- **N8** `data-model.md` *Foreign keys during migrations*: "make Alembic batch mode recreate `print_jobs`" now covers `0006`, which recreates `printers`. Reword to "recreate the table". With FKs on, `DROP TABLE printers` would fail on the `print_jobs.printer_id` reference instead of cascading.
- **N9** `data-model.md` *Labour input*: say whether an explicit `null` on a field the mode rejects is accepted, as `SupplyLine` says for `name`/`unit_cost` ("or send `null`").
- **N10** AC-PRC-05 builds `JobState` without `design`/`postprocess`. State in §4.2 that both default to `None`.
- **N11** AC-PRC-37: give the numbers. E11 with kWh `200` and margin `15`: `544 + 28 + 93,33 = 665,33`, × 1,15 = `765,13` -> `production_cost 766`, `total_cost 6266`, raw `7032 / 7798 / 8564 / 9330` -> tiers `7100 / 7800 / 8600 / 9400`.
- **N12** `data-model.md` `printers`: say whether `PrinterCreate.useful_life_hours` is required or defaults to `5000` (the UI always sends it; the CLI and tests may not).
- **N13** `ui.md` *Live preview*: with status `FAILED`, say whether the *"Incluye {f} % de margen de error."* line is shown. It should be, because `production_cost` still includes the margin.
- **N14** `data-model.md` *Seed*: `get_variables()` re-seeds from `DEFAULT_KWH_COST` whenever the row is missing, so "after that `DEFAULT_KWH_COST` is never read again" holds only while the row exists. Say "re-seeded if the row is ever missing".

## Defaults 1-13: risk assessment

| # | Default | Risk |
| --- | --- | --- |
| 1 | `R = wear × 5000`, `L = 5000` | Low. Exact and price-preserving; the made-up `Repuestos` value is an accepted edge case (`scope.md`). |
| 2 | kWh moves to variables; the setting only seeds it | Low. Existing installs seed from their current `.env`, so nothing changes on upgrade. |
| 3 | Page title **Catálogos y variables** | Low (see N1). |
| 4 | Labour rate `$ 5.000/h` | Low. It is only a pre-fill. |
| 5 | One-row `cost_variables` | Low (see S1, N14). |
| 6 | Bounds | Low. All fit `Integer` for inputs; `L = 1` is extreme but bounded by `BigInteger` (E9). |
| 7 | Labour items as inputs, minutes, one ceiling | Low. E14 pins the ceiling. |
| 8 | Margin kept on every edit | **Medium (S7).** Owner should confirm. |
| 9 | `BigInteger` computed columns | Low. Correct; SQLite is unaffected and it is needed for PostgreSQL. |
| 10 | Migrations `0005`-`0007` | Medium as written (S2, S3); the content is right. |
| 11 | Lists and modals | Low. |
| 12 | Official example at `0 %` | **Medium (S8).** |
| 13 | Custom cap `300.000.000` | Low. A user cannot type a custom price equal to a very large tier, which is acceptable. |

## Spanish UI texts

The new labels fit the existing style: `($)` / `(%)` / `(h)` / `(min)` unit suffixes, `= $ 5.000` and `= 15 %` helpers with a space before `%` as in `Descuento (10 %)`, voseo in hints (*Completá…*), and the tooltip and `aria-label` pattern. Only S5 (wrong hint) and N1 (button name) need work. *"Este dato no se usa con esta forma de cobro."* is fine.

## The 5 most likely uncovered edge cases

1. **Labour rate variable set to `0`:** choosing **Por hora** pre-fills `Tarifa ($/h)` with `0`. The item saves with `labour_cost 0` and no warning, and the user may believe labour is counted. Either do not pre-fill `0`, or accept and document it.
2. **Printer `R`/`L` edited, then a job edited with only a different filament set:** the whole production group, including the new `R`/`L`, is recaptured, but the margin stays at the old snapshot (S7). No case covers recapturing `R`/`L` through a filament-set change; AC-PRC-26 lists "the printer" but not `R`/`L` by name.
3. **Quoting a migrated job before any recalculation:** its stored tiers rose by up to `99` with no `updated_at` change, so a quote re-issued from the same job differs from an earlier PDF. No note or case covers it; `scope.md` mentions only the tier change.
4. **Huge tiers in the job list and PDF:** AC-DSH-73 checks 1280 px only with tiers above `$ 1.000.000`. A `$ 1.683.608.000.000` tier, and a PDF `Total` of `$ 1.683.608.000.000.000`, are not checked for width or wrapping in the list or in the single-page PDF test.
5. **The `cost_variables` row missing at runtime** (deleted by hand or a restored old backup): `get_variables()` silently re-seeds from whatever `DEFAULT_KWH_COST` now says, with margin `15`. No case covers it (N14).

Round: 10
High: 1 (fixable 1, owner 0)
Medium: 9
Same as last round: no
File: _docs/spec-review/round-10/spec.md
