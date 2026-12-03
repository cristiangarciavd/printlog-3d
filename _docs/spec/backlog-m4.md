## 10. Vertical Task Backlog (M0 -> M4) (continued)

### M4 — Quote PDF & MVP Closeout
* **M4.1 — Quote PDF Service:**
  * *Read first:* §1.1 *PDF*; §4.1, §4.3, §4.4.
  * *Context:* Generate quote PDFs in ARS (`es-AR`) with `fpdf2`, DejaVu font, the optional part image, tier rules, and discount calculation.
  * *Depends on:* `M3.1`, `M3.3`.
  * *Acceptance Criteria:*
    * **Font asset:** DejaVu Sans regular and bold TTFs and their license are committed under `src/printlog/assets/fonts/` and declared as package data in `pyproject.toml`.
    * **Input:** the `QuoteRequest` schema of §4.4 (strict integer `quantity` `1`–`1000`, strict integer `discount_percent` `0`–`100`, `unit_price` rounded up, capped at `300000000`, required for `custom` and rejected with `unit_price_not_allowed` otherwise).
    * **Rules:**
      * Enforces stored tier prices for `2x/3x/4x` and uses `unit_price` only for `custom`; totals come from `compute_quote()`.
      * Characters without a glyph never make generation fail (§1.1 *PDF*); `fit_image()` sizes the image.
      * Rejects `FAILED` jobs (`failed_job_quote`) and zero unit prices (`zero_unit_price`).
    * **Output:**
      * Returns the PDF bytes and the filename with the slug rules and the `pieza` fallback.
      * Follows the §4.4 layout (image in an `80 × 90 mm` box, wrapping cells, `Cantidad` with `.` thousands, a single page at maximum input lengths), omitting the image block (no empty space) when there is no image or the file is missing.
    * The PDF service takes a `job_id` and re-reads the stored job (§1.1); the missing-glyph `WARNING` follows §1.1 *Missing glyphs* (`fpdf` logger silenced in `pdf_generator.py`, `count=2` for `part_name` `"🙂🙂 中"`, after the test first checks that the bundled DejaVu font lacks both code points; the font attribute used recorded in `_docs/lessons.md`).
  * *Tests:* the no-customer-data log test (PDF case, with the emoji-only marker); the missing-glyph count test; the PDF unit tests and quote integration tests of §7, including the `$ 7.118` example, the no-image case, the emoji/CJK case, and the single-page test.
* **M4.2 — Quote Modal in UI & Definition of Done Verification** (one issue in two parts and two PRs: *M4.2a* modal + UI test (5) ~1.5 h, whose PR uses `Refs #n`; *M4.2b* closeout ~2 h, whose PR uses `Closes #n`; the closeout is the first thing to slide past day 13 under the *Miss larger than the cuts* rule):
  * *Read first:* §5 *Quote PDF*; §7 *Manual UI Checklist*; §8 *Definition of Done*.
  * *Context:* Trigger and download quote PDFs from the dashboard and verify all MVP completion criteria.
  * *Depends on:* `M2.0`, `M3.4`, `M3.5`, `M4.1`.
  * *Acceptance Criteria:*
    * The quote modal (defaults of §5) validates quantity and integer discount bounds, shows the live preview rows with the §4.4 labels via `compute_quote()` (`—` per §5), shows the tier buttons with their prices and **Otro precio**, sends `unit_price` only for `custom`, shows *"Presupuesto descargado."*, and downloads the `.pdf` with NiceGUI's download API (in-flight guard, `run.io_bound`).
    * The manual checklist meets the run and re-run rules of §7 (item 9 included), and the closeout Windows `uv run pytest` run is recorded.
    * `README.md` gets screenshots of the dashboard, the job modal, and a quote PDF.
    * UI test (5) of §7 passes.
    * Tracker evidence (decision D4): checked before the closeout PR for every §10 issue except `M4.2` (evidenced by the closeout PR itself): is closed by a merged PR that references it, and each has an Engineer start comment; the DoD table links the board.
    * `_docs/process.md` contains a DoD table: one row per *Definition of Done* item with its evidence (CI run link, run-log row, or file path); every row is filled.
