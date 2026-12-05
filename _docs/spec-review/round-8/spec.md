# Spec Review — Round 8

**Reviewed:** the changes of PR #53 (owner decision D15: manual **Recalcular con precios actuales**, per job and in bulk), on the PR branch checked out in the `wt18` worktree. Changed files: `pricing-and-pdf.md` §4.2 (*Single cost function*, *Manual snapshot refresh*), `scope.md`, `backlog.md`, `ui.md` §5 (*Job list*, *New / Edit Job Modal*, *Live preview*, *Edit sends only changes*, *Mutating handlers*, *Unsaved changes*), `ui-texts-and-routes.md` §5 *UI texts*, `acceptance/f05-pricing-snapshots.md` (AC-PRC-06 to 15), `acceptance/f06-print-jobs.md` (AC-JOB-45 to 49), `acceptance/f07-dashboard-list.md` (AC-DSH-18 to 22), `acceptance-cases.md` counts, `backlog-m3.md` (M3.6a/b/c), `testing.md` §7 *Jobs*. Unchanged files were read for cross-checks: `data-model.md` §3.1–§3.2, `architecture.md` *Logging*, `architecture-validation.md` *Error Model*, `testing-ui-and-manual.md`, `acceptance/f14-ui-tests.md`, `index.md`.
**Owner decisions consulted:** `_docs/spec-review/decisions.md` (D1–D18). D15 (manual refresh only, checkbox + bulk button with confirmation), D17 (unsaved-changes guard) and D3/D8 are not reopened. Only how D15 is written down, wired into tasks and tested is reviewed.
**Method note:** read-only tools; no `git diff`. The changed text was located from the brief and by searching for `D15`, `refresh_snapshots`, `recalculate_jobs` and `Recalcular`, then read in full in context.
**Previous rounds:** r1 (5 high, 15 medium), r2 (3/7), r3 (1/5), r4 (2/4), r5 (1/3), r6 (0/3), r7 (0/7).

---

## 0. Summary

- **No high findings.** The new rules are consistent with the rest of §4.2 and §3.2. The refresh reuses `compute_job_costs()` with `existing_job=None`. The check order of `update_job()` is unchanged, so the active checks still run only for an id that differs (§3.2 l.77). Inactive items are allowed, as in *Changed Item While the Other Is Inactive*. `FAILED` tiers stay `None`. Catalog edits still never rewrite jobs on their own (AC-CAT-14, AC-JOB-21, DoD l.40). The D17 dirty rule explicitly includes the checkbox. The bulk handler is listed among the mutating handlers.
- **Arithmetic checked:**
  - AC-PRC-06: filament 816 + energy 56 + wear 186.67 = 1058.67, so `1059`, and the tiers are `2118 / 3177 / 4236`.
  - AC-PRC-09: same inputs, so `1059`.
  - AC-JOB-46: 816 + 21 + 93.33 = 930.33, so `931`, and the tiers are `1.862 / 2.793 / 3.724`.
  - Case counts: F5 15, F6 49 and F7 22 match the index.
- **Nothing blocks #50 (checkbox).** §5 defines the visibility, the reset on open, the preview switch, the save call, the D17 dirty rule, and the "no other change" save and its notify. AC-JOB-45 to 49 make each of these checkable.
- **#51 (bulk button) has two small gaps:** what the confirmation does when `recalculate_jobs()` raises (F-M1), and how `{n}` is formatted from 1000 jobs up (F-M2). Neither forces a rewrite. A sensible default exists for each.
- **6 medium findings:** 5 fixable and 1 owner decision (the hours M3.6 adds to the D8 budget, F-M4).
- **Spanish texts:** grammatical, voseo-consistent and short. Two wording nits are in the low findings (L3, L8).

---

## 1. High-impact findings

None.

---

## 2. Medium-impact findings

### F-M1: The bulk confirmation has no error path
- **Type:** gap. **Fixable.**
- **Where:**
  - `ui.md` §5 *Job list* l.51: "**Recalcular** calls `recalculate_jobs(db, status)`, closes the confirmation, reloads the list … and shows the result notify". Only the success path is described.
  - §1.1 *Where errors are shown* (`architecture-validation.md` l.24).
  - `pricing-and-pdf.md` §4.2 *Bulk transaction* (all-or-nothing, the exception propagates; AC-PRC-14).
- **Problem:** when the service raises (for example, a database locked past `timeout=30`), §1.1 says to show the generic notify. Nothing says whether the confirmation stays open (inviting an immediate retry) or closes, or whether the list reloads. AC-PRC-14 covers only the service side. No UI case covers it, so the #51 implementer and QA would each pick a behavior.
- **Fix:** add to l.51: "If `recalculate_jobs()` raises, the confirmation closes, the list is not reloaded (nothing changed: the run rolled back), and the *Unexpected error* notify is shown." Optionally add a row under M3.6c: "service patched to raise → *"Algo salió mal. Probá de nuevo."*; jobs unchanged."

### F-M2: `{n}` has no number format in the bulk title and notify
- **Type:** ambiguous. **Fixable.**
- **Where:** *UI texts* l.13 (*"¿Recalcular {n} trabajos con los precios actuales?"*) and l.17 (*"Se recalcularon {n} trabajos."*). AC-DSH-21 (only `201`).
- **Problem:** a job count of 1000 or more is realistic for a log app, and §4.4 / §5 format every other displayed integer with `.` thousands (`Cantidad` `1.000`). An implementer could interpolate `str(n)` and get `1000`, or use the es-AR formatter and get `1.000`. The cases cannot tell which is right.
- **Fix:** add to l.13 and l.17: "`{n}` uses the es-AR integer format (`1000` → `1.000`), the same as `Cantidad` in §4.4." Optionally extend AC-DSH-21, or add a unit case for the message builder with `n = 1234` → *"¿Recalcular 1.234 trabajos con los precios actuales?"*.

### F-M3: The bulk log line is defined only for `status="FAILED"`, and "the count" is not named
- **Type:** ambiguous / not verifiable. **Fixable.**
- **Where:**
  - `pricing-and-pdf.md` §4.2 *Bulk transaction* l.57: "One `INFO` log line names the status filter and the count".
  - AC-PRC-15: the exact text `Recalculated 1 print jobs (status filter: FAILED)`, but the case also runs `recalculate_jobs(db)` with `status=None`.
- **Problem:**
  - The text for `None` (`None`? `all`? `Todos`?) is not defined, so the second half of AC-PRC-15 has no exact expected line.
  - "The count" could be the matched jobs (`count_jobs`) or the changed jobs (the return value). In AC-PRC-15's first run the two can differ.
- **Fix:** state in l.57: "the line is `Recalculated {changed} print jobs (status filter: {status or 'all'})`, where `{changed}` is the return value." Add the `None` line (`… (status filter: all)`) to AC-PRC-15.

### F-M4: M3.6a/b/c have no estimates and no place in the execution order, and they push the plan past the D8 slack
- **Type:** gap (hidden scope). **Owner decision (cost).**
- **Where:**
  - `backlog.md` l.21: the *Estimates* line ends at M4.2 with a total of ~50.5 h.
  - l.22: the *Execution order* has no M3.6.
  - l.17: ~1.5 h of slack.
  - Checkpoint 2 (l.11) is defined as "`M3.5` done".
  - `backlog-m3.md` M3.6a/b/c (no hours).
- **Problem:**
  - The three tasks are normative §10 tasks that `scripts/create_issues.py` turns into issues, but the plan does not schedule them.
  - A realistic size is about 1.5 h (service plus 10 integration cases), 1 h (checkbox) and 1 h (button and confirmation), so about 3.5 h in total. That alone is more than the 1.5 h slack, before D17 (#43) and D18 (#44) are counted.
  - It is not stated whether M3.6 comes before or after checkpoint 2, and whether it can be cut. The cut list A–C only touches M3.2 and M4.
- **Fix (needs the owner):** add `M3.6a 1.5 · M3.6b 1 · M3.6c 1` to l.21, update the total, and place `M3.6a → M3.6b → M3.6c` after `M3.5c` in l.22, before *checkpoint 2* or right after it. Then the owner either:
  - (a) accepts the new total (~54 h, about one extra working day), or
  - (b) names what absorbs it (for example, a fourth contingency cut "M3.6c bulk button", keeping the per-job checkbox).

  Record the answer as a decision, as D8 was.

### F-M5: The new `User` tests are not in §7 *UI tests*, and AC-DSH-22's double-click is not reliably checkable with `User`
- **Type:** not verifiable. **Fixable.**
- **Where:**
  - `testing-ui-and-manual.md` l.3 lists UI tests (1)–(5) only (D3: "a small automated suite").
  - M3.6b *Tests* ("AC-JOB-45 to AC-JOB-49 as `User` tests") and M3.6c *Tests* ("AC-DSH-18 to AC-DSH-22 as `User` tests").
  - §5 *No double submit* l.78: the guard is proven by a unit test with `asyncio.gather`, because "two sequential calls would legitimately run twice".
  - The manual checklist l.8–18 has no item for the recalculation.
- **Problem:**
  - §7 is the test-strategy source, and it does not mention these ten cases, so its "small suite" statement no longer describes what CI runs.
  - In a `User` test, two `.click()` calls on **Recalcular** run one after the other. The first one closes the confirmation, so the second click either finds no element (the test errors) or passes trivially. The double-click half of AC-DSH-22 therefore does not prove the guard. The same limitation is why §5 moved the guard proof to a unit test.
- **Fix:**
  - Add to §7 *UI tests*: "(6) the edit modal's **Recalcular con precios actuales** checkbox (AC-JOB-45 to 49, M3.6b); (7) the bulk button and its confirmation (AC-DSH-18 to 21 and the expired-session half of AC-DSH-22, M3.6c)." Note that the suite grows beyond D3's initial five, as the D17 tests already did.
  - Change AC-DSH-22's double-click half to: "covered by the in-flight guard unit test (the handler uses the shared helper) and by manual item 8: double-clicking **Recalcular** runs once (one notify)." Extend checklist item 8 with that sentence.

### F-M6: The Definition of Done does not include D15
- **Type:** gap. **Fixable.**
- **Where:** `scope.md` *Definition of Done* l.40–41 (catalogs: "editing a catalog item does not change existing jobs"; print jobs: create, edit, filter, delete). `index.md` *MVP features* item 3.
- **Problem:** D15 makes the manual refresh MVP scope, but the DoD never mentions it. The M4.2 closeout checks the DoD, so the feature could be missing at closeout without any DoD box failing. Feature 3 in `index.md` also does not mention it, so the F5/F6/F7 cases have no feature-level anchor.
- **Fix:** append to the DoD print-jobs bullet (l.41): "A job's snapshots can be refreshed to the current catalog and kWh values only on request: the edit modal's **Recalcular con precios actuales** checkbox and the job list's bulk button with confirmation (decision D15); nothing is recalculated automatically." Add one clause to `index.md` feature 3: "… and, on request, recalculated with current prices (D15)."

---

## 3. Low-impact findings

- **L1:** `ui.md` l.46 still says the list reloads keeping the filter "after a save or delete (or a `not_found` reload)", while l.50 adds "recalculation". *Success notifications* l.72 ("the notification is shown once the list reload succeeds") also names only save and delete. Add "or a bulk recalculation" to both, so the notify-after-reload order applies to #51 too.
- **L2:** `data-model.md` l.73 ("editing a catalog item never rewrites the history of existing jobs") and l.76, and the `/catalogs` hint *"Editar o desactivar un ítem no cambia los trabajos ya registrados."*, read as absolute. They are still true for the edit itself. Add "(only **Recalcular con precios actuales** does, §4.2)" to l.73. The hint can stay as it is.
- **L3:** the bulk confirmation text says *"Se actualizan el costo y los precios sugeridos…"*, which does not fit a `FAILED` filter, where jobs have no suggested prices. The notify *"Se recalcularon {n} trabajos."* counts **changed** jobs, while the title counts **matched** ones: a user who confirmed 5 and reads "3" may think 2 failed. Consider *"Se actualizaron {n} trabajos."* (with the `0` text unchanged). Alternatively, keep the wording and add to §5 that `n` in the notify is the number of jobs whose values changed.
- **L4:** AC-PRC-09's *Then* says "`1059` with AC-PRC-06's values but the original names". The *Given* should state those inputs directly ("printer 300 W / wear 200, filament 30000/kg, kWh 200, names unchanged"), because AC-PRC-06's rename is part of its *Given*.
- **L5:** `testing.md` l.19 (*Preview = saved*) is still parametrized over three scenarios. The refresh is a fourth path through `compute_job_costs()` (`existing_job=None` on edit). Add it, so the invariant of §5 *Live preview* has a service-level test and not only AC-JOB-48 through the UI.
- **L6:** the `index.md` l.3 version line still says "spec-review rounds 1–7", and `acceptance-cases.md` l.4 still cites "D1–D12", while the rows now cite D15 and D17.
- **L7:** the bulk button opens the confirmation through a non-mutating handler without a guard. A quick double-click could open two confirmations. Add "a second click while the confirmation is open does nothing", which mirrors the D17 rule "A second attempt while the confirmation is open does not open another one".
- **L8:** the checkbox hint *"Usa los valores actuales de la impresora, el filamento y el kWh."*: "el kWh" is a unit, not a value. *"…y del costo del kWh."* is clearer and matches `DEFAULT_KWH_COST`. The same applies to *"…de los catálogos y del kWh."* in the bulk text.
- **L9:** the notify type for the `0` result (*"Los trabajos ya tenían los precios actuales."*) follows from l.72 ("every successful mutating handler shows `type="positive"`"). State it, or choose `info` explicitly, so AC-DSH-20 can assert the type.

---

## 4. Five most likely uncovered edge cases

1. **The job count changes between opening the confirmation and clicking Recalcular.** Another tab creates or deletes jobs, so the title's `n` is stale. If every matching job was deleted, the service returns `0`, and the UI says *"Los trabajos ya tenían los precios actuales."*, which is misleading. Default: the service always works on the jobs that match at run time; the notify reports the returned count; and when `count_jobs()` after the reload is `0`, the empty-state message is enough (accept this and list it in §8 *Accepted edge cases*).
2. **The edit modal is open in tab A (box unchecked) while tab B runs the bulk recalculation.** Tab A then saves a grams change. The service merges with the stored job, which now has the new snapshots, so the saved cost differs from tab A's preview. Default: this matches the existing §8 edge case *Catalog changed while the job modal is open* (values read at save time, no warning). Name the bulk recalculation in that item.
3. **Box checked, then the catalog changes before Guardar.** The preview read the printer, filament and kWh when it last recomputed, but the save reads them again. Default: as in edge case 2, the save-time values win. AC-JOB-48's "the preview and the list show the same cost" holds only when nothing changes in between, which the case should say.
4. **`DEFAULT_KWH_COST` edited in `.env` without a restart.** "The current `DEFAULT_KWH_COST`" means the value the running process loaded (`get_settings()` is cached), so a refresh after editing `.env` but before restarting recaptures the old value. Default: state in §4.2 that "current" means the loaded setting, and that a change in `.env` takes effect after a restart (the settings tab is D16, after the MVP).
5. **A long bulk run on SQLite blocks a save in another tab.** One write transaction over all jobs holds the SQLite write lock. A save in another tab waits up to `timeout=30` and then shows the unexpected-error notify. Default: accept it at personal scale (hundreds to a few thousand jobs run in well under a second). Optionally, the bulk run computes every row before its first `UPDATE`, which keeps the write-lock window short.

---

Round: 8
High: 0 (fixable 0, owner 0)
Medium: 6
Same as last round: no
File: _docs/spec-review/round-8/spec.md
