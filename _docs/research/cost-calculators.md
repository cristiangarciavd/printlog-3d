# 3D-print piece-cost calculators: survey and recommended model (D30, #102)

Research for issue #102 (D30). Checked 2026-12-16. Amounts in the
examples are in the unit each source uses; printlog-3d works in whole ARS.

Questions from the issue:

1. Which calculator is the owner's reference, and what are its formulas?
2. What inputs, defaults and formulas do other well-known calculators use?
3. Which formula set should printlog-3d adopt, term by term?
4. How does it map to printlog-3d: the "variables" section, the printer
   catalog, per-job fields, the D29 tiers and the D27 supplies, and what
   stays out of the MVP?

## 1. The owner's reference calculator

**Identity: not found.** Searches for its distinctive texts (*Sumar piezas
de otros perfiles*, *Cotización rápida*, *Mayorista (x3)*, *Llaveros (x5)*,
*Comisión externa*, *Perfiles de calculadora*) matched no indexed page. It
is probably behind a login or not indexed. Everything below comes from the
two screenshots the owner supplied, so it is **observed, not documented**.

Inputs and the defaults on screen:

| Section | Field | Value shown |
|---|---|---|
| *Filamento* | *Precio por kilo* ($/kg), *Gramos*; **Agregar filamento** adds lines | `32000`, `0` |
| *Tiempo de impresión* | *Horas*, *Minutos* | `0`, `0` |
| *Impresora y luz* | *Usar el consumo de una máquina guardada…* (select) | - |
| | *Precio del kWh* ($) | `460` |
| | *Consumo real (W)* | `120` |
| | *Vida útil (horas)* | `5000` |
| | *Precio de repuestos* ($) | `300000` |
| | *Margen de error (%)* | `15` |
| *Extras* (optional) | *Insumos* ($) | `0` |
| | *Diseño y modelado*: *Monto fijo* or *Por hora* | `0` |
| | *Posprocesado*: *Monto fijo* or *Por hora* (*Tarifa por hora*, *Horas*) | rate `15002`, `0` h |
| *Sumar piezas de otros perfiles* | saved profile + *Cantidad*; warning: the piece "YA incluye su ganancia", the profit is not applied again | - |
| *Ganancia* | *Multiplicador* (*Mayorista (x3)*, *Minorista (x4)*, *Llaveros (x5)*, *Personalizado*) or *Porcentaje* | `x4` |
| *Comisión de venta* | *Comisión externa (%)* | `0` |

A hint under *Posprocesado* reads: *"Otros makers cobran entre $2.000 y
$8.000 la hora. La mitad cobra menos de $5.000 (según 40 perfiles de la
comunidad)."*

Result breakdown, in screen order: *Costos base*: Material, Electricidad,
Desgaste; *Adicionales*: Margen de error, **Costo de producción**,
Insumos (fijo), **Total de costos**; header: **TOTAL A COBRAR**,
*Con comisión (+0%)*, *Ganancia: ... (x4 sobre el costo de producción)*.

What the layout implies (inferred, uncertain where marked):

- Production cost = material + electricity + wear + error margin. The error
  margin sits after the three base costs and before *Costo de producción*,
  so its base is most likely material + electricity + wear.
- Wear = spare-parts price / useful life x hours (with the defaults,
  `300000 / 5000 = 60 $/h`).
- *Insumos (fijo)* is outside the production cost, and the profit text says
  "x4 sobre el costo de producción": supplies are added **after** the
  multiplier, like D27.
- Whether design and post-processing are multiplied is **not visible**
  (all were `0`).
- Whether *Con comisión* adds the percentage on top or grosses the price
  up is **not visible** (commission was `0`).

## 2. Survey of other calculators

### 2.1 Argentinian maker tools

**Ezeen3D** ([Ezeen3D, Calculadora][ezeen]). This is the closest match to
the reference: same field set (price/kg, kWh, average W, spare-parts
useful life in hours, spare-parts price, error margin %, hours + minutes,
grams, supplies, multiplier).

- Formulas, quoted: *"Material = precio por kilo / 1000 x gramos de
  filamento"*, *"Luz = consumo en kW x horas de impresión x precio kWh"*,
  *"Desgaste = precio de repuestos / horas de vida x tiempo"*.
- The error margin applies to material, electricity and wear.
- *"Total con multiplicador = (material + luz + desgaste + margen de error)
  × multiplicador + insumos"*.
- Default multiplier: *"El ejemplo empieza en ×3"*.
- Its worked example shows filament 2.650,00, electricity 16,80, wear
  34,88, error margin 405,25 and total x3 9.320,81 (ARS). The margin is
  15,0 % of 2.701,68, so the default is consistent with the reference's
  `15`. That ratio is our arithmetic, not a stated default.
- No design or post-processing fields: the page says to compute them
  *"aparte"* or put them in supplies.

**CalcuPrint** ([CalcuPrint][calcuprint]).

- Fixed costs: *Precio por KG de Filamento*, *Precio del KWh*, *Consumo
  de la Impresora (Watts)*, *Vida Útil de la Impresora (Horas)*, *Precio
  Promedio de Repuestos*, *Margen de Error (%)*.
- Per product: quantity, hours, grams; one *Margen de Ganancia* (%) for
  the whole batch.
- Results: material, electricity, printer wear, error margin, batch cost,
  suggested price.
- No formulas or defaults are published.

**BeMiLo** ([Calculadora de Costos 3D, BeMiLo][bemilo]).

- *Fallos / Desgaste* defaults to 10 % of `(insumos + material + luz)`.
  It is one combined term; there is no separate wear-by-hours term.
- Packaging and supplies sit inside the base cost.
- Labour: *"Se suma al final, no se multiplica"*.
- Prices: *Mayorista* `base × 2.3`, *Cliente Final* `base × 3`,
  *MercadoLibre* `base × 4`, each `+ mano de obra`.
- Its electricity formula reads `minutos × consumo × precio_KWH`, with
  power in "W/min". That unit is unusual; we did not check it further.

**3dprint-calc** (open source, ARS; [leanazulyoro/3dprint-calc, GitHub][lean]).

- Material: grams x price/kg.
- Electricity: W x hours x kWh, with a per-material surcharge (ABS/ASA
  +60 %, PETG +15 %, TPU +5 %).
- Wear: printer price / useful life (h) x hours, with a per-material
  surcharge (PETG +30 %, TPU +35 %, ABS/ASA +25 %).
- Failure margin: a % applied to material + electricity + wear.
- Price: `(material + electricity + wear + failure margin) × multiplier`
  (x2 wholesale to x5 retail, or custom), plus labour and extras, which
  skip the margin and the multiplier.
- Optional VAT on top.
- Mercado Libre listing price "so that, after charges, you keep the
  suggested price", which is a gross-up (fee table dated September 2026).
- No commit date was visible.

**Lere3D** ([Lere3D][lere]). The calculator form is not public; this
comes from the landing page.

- Recommended price: *"Despejado sobre comisiones e impuestos, no sumado
  por arriba"* (grossed up, not added on top).
- Its example: break-even with a 13 % marketplace commission is
  `$10.000 ÷ (1 − 0,13) ≈ $11.494`.
- It separates *margen* from *markup* (*"no son lo mismo"*).
- One example figure on the page ("Te quedan $831") does not reconcile
  with the rest. That figure is uncertain.

**Comunidad3D** ([Comunidad3D, Calculadora en pesos argentinos][c3d]).

- Material: grams x price/kg / 1000, *"más lo que se pierde en purgas y
  soportes"*.
- Electricity: hours x kW x kWh price.
- Suggested kWh: *"$ 218,50/kWh"* (Edenor AMBA, no subsidy).
- Profit: a margin of 30 % on cost (slider 0-200 %).
- Wear, failures and packaging appear only as optional extras.
- Commissions and taxes are mentioned in the text, with no field.

### 2.2 International references

**Prusa, 3D printing price calculator** ([Prusa blog, calculator][prusacalc]).

- Inputs: spool price and spool weight, print weight, time, copies,
  power (hint *"around 100W"*), energy cost.
- *Markup* defaults to 20 %. You add it to the material price "depending
  on fail frequency" to cover failed prints.
- Labour: preparation and post-processing, each as minutes x hourly rate.
- Machine: printer cost, investment-return years, *Daily commercial
  usage* default 6 h, *Repair Cost* default 5 % of the purchase price
  "in its lifetime".
- Other costs, and VAT %.
- The page does not state the final formula.

**Prusa, How to calculate 3D printing costs** (Jakub Kočí, 2020-10-13;
[Prusa blog, article][prusaart]).

- Material: `filament price / filament weight (g) × model weight (g)`.
- Electricity: "negligible", with printers drawing around 100-150 W.
- Depreciation: `printer price / required investment return time (h) ×
  print time (h)`, with a 6-month payback (4392 h).
- Labour: 9,50 USD/h, about 5 min of preparation.
- Margin: 30 % of the material cost "for starters".
- Taxes are excluded.

**Omni Calculator** (Bogna Szyk, updated 2024-05-17; [Omni, 3D Printing
Cost Calculator][omni]).

- Material: computed from filament length, diameter and density.
- `labor cost = time × hourly rate`.
- `final price = (material cost + labor cost) × (100% + markup)`: labour
  **is** marked up.
- No electricity, wear or failure terms.

**Snapmaker** (2025-10-02; [Snapmaker blog][snap]).

- Depreciation: `Printer Purchase Cost / Total Expected Lifespan in
  Hours`, with "around 5,000 hours" as a common estimate.
- Energy: `Print Time (h) × (W / 1000) × cost per kWh`; desktop printers
  draw 50-150 W, "use 100W if you're unsure".
- Failure: `Risk-Adjusted Cost = Base Production Cost / (1 - Failure
  Rate)`.
- Labour includes pre-press and post-processing; no rate is given.

### 2.3 Side by side

| Term | Reference (screens) | Ezeen3D | 3dprint-calc | BeMiLo | Prusa | Omni | Snapmaker |
|---|---|---|---|---|---|---|---|
| Material | price/kg x g, N lines | price/kg / 1000 x g | g x price/kg | g / 1000 x price/kg | spool price / spool g x g | density x volume x price | - |
| Electricity | W, kWh | kW x h x kWh | W x h x kWh (+ material %) | min x "W/min" x kWh | W, kWh (formula not shown) | none | h x kW x kWh |
| Wear | spare parts / life h x h | spare parts / life h x h | printer price / life h x h (+ material %) | inside "Fallos/Desgaste" 10 % | printer cost over payback + 5 % repairs | none | printer cost / life h |
| Error margin | % (base inferred: M+E+W) | % of M+E+W | % of M+E+W | 10 % of supplies+M+E | 20 % on material | none | divide by (1 - f) |
| Labour | design, post-proc.; fixed or hourly | outside | after multiplier | after multiplier | prep + post-proc., min x rate | marked up | listed, no formula |
| Supplies | after multiplier ("fijo") | after multiplier | after multiplier ("extras") | inside base (multiplied) | "other costs" | - | - |
| Profit | x3/x4/x5/custom or % | multiplier, x3 | multiplier x2-x5 | x2,3 / x3 / x4 | markup % | markup % | - |
| Commission | % ("Con comisión") | - | ML gross-up | mentioned (13-17 %) | VAT only | - | - |

## 3. Where the calculators disagree, and the recommendation

1. **Wear base.**
   - Options: spare-parts price over useful life (reference, Ezeen3D,
     CalcuPrint); the whole printer price (3dprint-calc, Snapmaker); or a
     payback period (Prusa).
   - **Recommend:** spare-parts price / useful life hours, as in the
     reference.
2. **Error-margin base.**
   - Options: material + electricity + wear (reference layout, Ezeen3D,
     3dprint-calc); material only (Prusa); including supplies (BeMiLo).
   - Method: additive `x (1 + f)` (most) or divide by `(1 − f)`
     (Snapmaker). Dividing is the exact cost of one good part at failure
     rate `f`; adding is slightly lower (15 %: `1.15` vs `1.176`).
   - **Recommend:** additive % on material + electricity + wear, as in
     the reference and the Argentinian tools the owner knows. Supplies are
     bought per good part and are not lost in a failed print.
3. **Labour and the multiplier.**
   - Omni multiplies labour; BeMiLo, 3dprint-calc and Ezeen3D do not.
   - **Recommend:** add labour **after** the multiplier, like D27
     supplies. The maker's hourly rate is already a price, so multiplying
     it by x4 would charge 4x the stated rate.
4. **Profit: multiplier or percentage.**
   - A markup percentage `p` equals the multiplier `1 + p/100` (x4 =
     300 %). A *margin* on price (`price = cost / (1 − m)`) is different,
     as Lere3D points out.
   - **Recommend:** keep the multiplier as the model. A percentage input
     (post-MVP Calculadora tab) is a markup on the production cost,
     converted to `k = 1 + p/100`, labelled so it is not read as a margin.
5. **Commission.**
   - Adding on top (`price x (1 + c)`) under-recovers. With 13 %,
     `10.000 x 1,13 = 11.300`; the marketplace keeps 1.469 and 9.831 is
     left. Grossing up gives `10.000 / 0,87 = 11.494`, and 10.000 is left
     ([Lere3D][lere]; [3dprint-calc][lean] does the same for Mercado
     Libre).
   - **Recommend:** gross up, `price / (1 − c/100)`, with `c < 100`.
     Which one the reference uses is unknown.

## 4. Recommended formula set

`h` = print minutes / 60. Every term is an exact `Decimal`. As today
(`pricing-and-pdf.md` §4.1, PM default 2 of D26), one ceiling is taken
over the production sum.

| # | Term | Inputs | Formula | Scope | Default |
|---|---|---|---|---|---|
| 1 | Material `M` | grams `g_i`, price/kg `p_i` per line | `Σ g_i · p_i / 1000` | price per **filament**; grams per **job line** | as today |
| 2 | Electricity `E` | power `W`, kWh price `K`, `h` | `W / 1000 · h · K` | `W` per **printer**; `K` **global variable** | `K` = current `DEFAULT_KWH_COST` value |
| 3 | Wear `Wr` | spare-parts price `R`, useful life `L` h, `h` | `R / L · h` (`L ≥ 1`) | `R`, `L` per **printer** | `L = 5000` h (reference; [Snapmaker][snap]); `R` from migration (§5) |
| 4 | Error margin `F` | margin % `f` | `(M + E + Wr) · f / 100` | **global variable**, snapshotted per job | see open question 2 |
| 5 | **Production cost** `P` | - | `ceil(M + E + Wr + F)` | per job, stored | - |
| 6 | Supplies `S` | D27 lines | `Σ qty · unit_cost` | per **job** (catalog) | as D27 |
| 7 | Labour `Lb` | design: fixed `D` or `rate_d · h_d`; post-proc.: fixed `Q` or `rate_q · h_q` | `ceil(design + postproc)` | per **job**; default hourly rate a **global variable** | `0` (fields empty); rate: open question 5 |
| 8 | Total costs `C` | - | `P + S + Lb` | per job | - |
| 9 | Price at tier `k` | `k ∈ {2,3,4,5}` (D29) | `round_up_100(P · k + S + Lb)` | per job, stored | as D29 |
| 10 | Profit at tier `k` | - | `price_k − C` (= `P · (k − 1)` before rounding) | display | - |
| 11 | With commission | commission % `c` | `round_up_100(price_k / (1 − c/100))` | **global variable** (later per sales channel) | `0` (no change) |

Notes:

- With `f = 0`, `R / L` equal to today's wear per hour, and no labour,
  rows 1-9 give exactly today's `production_cost` and tiers (plus the D29
  rounding). The migration can therefore keep every stored job unchanged.
- *Ganancia* in the reference is "x4 sobre el costo de producción", which
  row 10 reproduces.
- Pieces from other profiles would be added after the multiplier at their
  final price, like supplies.

## 5. Mapping to printlog-3d

**"Catálogos y variables" (`/catalogs`), variables section (global
defaults).** Each value is snapshotted into a job's production group as
`kWh` is today:

- *Precio del kWh* (moves from the `DEFAULT_KWH_COST` setting to an
  editable value; the `.env` value seeds it on first run);
- *Margen de error (%)*;
- *Vida útil por defecto (h)*: pre-fills a new printer, default `5000`;
- *Tarifa por hora* for design and post-processing: pre-fills the job's
  labour fields;
- *Comisión externa (%)*: default `0`;
- optionally the tier multipliers and the rounding step, if D29 leaves
  them configurable (open question 6).

**Printer catalog.**

- Fields: `power_watts` (*Consumo real (W)*), new *Precio de repuestos*
  (`R`) and *Vida útil (h)* (`L`).
- `wear_per_hour` becomes derived (`R / L`) or is kept as a stored cache.
- Migration without a price change: `L = 5000`, `R = wear_per_hour x
  5000`. This is exact for integer wear, and today's E1 (wear `100`)
  becomes `R = 500.000`.
- The job snapshot should store `R` and `L` (or the exact `R / L`) with
  the production group.

**Filament catalog.** Unchanged (price/kg).

**Per job.**

- As today: filament lines, duration, printer, supply lines (D27).
- New, optional: design and post-processing, each *Monto fijo* or *Por
  hora* (rate + hours).
- The job snapshots `f` (and `c`, if it is used), like `kWh`.
- Refresh (D15, D23) recaptures `kWh`, `f`, `R`, `L`.

**Tiers (D29) and supplies (D27).**

- The multiplier applies only to `P`, so material, electricity, wear and
  the error margin are multiplied.
- Supplies and labour are added after the multiplier, then the D29
  round-up to the hundred.
- This matches the reference (*Insumos (fijo)*, "x4 sobre el costo de
  producción") and Ezeen3D's published formula.
- The tier labels x3/x4/x5 are close to the reference's *Mayorista*,
  *Minorista* and *Llaveros*; naming them is an owner choice.
- `FAILED` jobs: `total_cost = P + S + Lb` is a natural extension of
  D27; whether labour counts on a failed job is open question 7.

**Out of the MVP:**

- the manual **Calculadora** tab;
- the percentage profit mode (it is only a display conversion, `k = 1 +
  p/100`);
- saved calculator *perfiles*, and *Sumar piezas de otros perfiles*;
- 3D-model upload (STL/OBJ/3MF -> grams and time);
- *Cotización rápida* / *Copiar resumen*;
- the community rate hint;
- per-material surcharges (as in 3dprint-calc);
- per-channel commissions (Mercado Libre fee tables).

## 6. Open questions for the owner

1. **Commission:** should the price be grossed up (`price / (1 − c)`,
   recommended) or have the percentage added on top? Should it show in
   the MVP job list or quote, or only in the later Calculadora?
2. **Error margin default:** `15 %` as in the reference, or `0 %` so
   existing jobs keep their prices after the migration? Does a refresh
   then apply the new margin to old jobs?
3. **Error margin method:** additive `(1 + f)` (recommended, as in the
   reference) or divide by `(1 − f)`?
4. **Labour in the MVP:** are design and post-processing per-job fields
   now, or only in the Calculadora tab? Are they added after the
   multiplier (recommended), or multiplied?
5. **Default hourly rate:** one rate for design and post-processing, or
   two? What value? The reference's community hint is ARS 2.000-8.000/h,
   unsourced.
6. **Tiers:** are the multipliers (2-5) and the hundred rounding fixed
   by D29, or editable variables? Should the tiers carry the names
   *Mayorista* / *Minorista* / *Llaveros*?
7. **`FAILED` jobs:** do labour costs count in their `total_cost`?
8. **Wear storage:** derive wear per hour from `R / L`, or keep
   `wear_per_hour` editable with `R` and `L` as an optional helper?

## Sources

[ezeen]: https://ezeen3d.com.ar/calculadora/
[calcuprint]: https://calcuprint.ar/
[bemilo]: https://calculadora.bemilo.com.ar/
[lean]: https://github.com/leanazulyoro/3dprint-calc
[lere]: https://www.lere3d.com.ar/
[c3d]: https://comunidad3d.com/es-ar/calculator
[prusacalc]: https://blog.prusa3d.com/3d-printing-price-calculator_38905/
[prusaart]: https://blog.prusa3d.com/how-to-calculate-printing-costs_38650/
[omni]: https://www.omnicalculator.com/other/3d-printing
[snap]: https://www.snapmaker.com/blog/how-to-calculate-your-3d-printing-costs/

- Ezeen3D, *Calculadora gratuita de costos para tu impresora 3D* (accessed 2026-12-16): <https://ezeen3d.com.ar/calculadora/>
- CalcuPrint, *Calculá el precio final de tus impresiones 3D* (accessed 2026-12-16): <https://calcuprint.ar/>
- BeMiLo, *Calculadora de Costos 3D* (accessed 2026-12-16): <https://calculadora.bemilo.com.ar/>
- leanazulyoro, *3dprint-calc* (GitHub, © 2026): <https://github.com/leanazulyoro/3dprint-calc>
- Lere3D, *Calculadora de costos de impresión 3D* (accessed 2026-12-16): <https://www.lere3d.com.ar/>
- Comunidad3D, *Calculadora de costos de impresión 3D gratis, en pesos argentinos* (accessed 2026-12-16): <https://comunidad3d.com/es-ar/calculator>
- Prusa Research, *3D Printing Price Calculator* (undated): <https://blog.prusa3d.com/3d-printing-price-calculator_38905/>
- Jakub Kočí, *How to calculate 3D printing costs?*, Prusa Research blog, 2020-10-13: <https://blog.prusa3d.com/how-to-calculate-printing-costs_38650/>
- Bogna Szyk, *3D Printing Cost Calculator*, Omni Calculator, updated 2024-05-17: <https://www.omnicalculator.com/other/3d-printing>
- The Snapmaker Team, *How to Calculate Your 3D Printing Costs*, 2025-10-02: <https://www.snapmaker.com/blog/how-to-calculate-your-3d-printing-costs/>
- Owner's reference calculator: two screenshots supplied with #102 (not public; the tool was not identified).
