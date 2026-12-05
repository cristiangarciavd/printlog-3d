Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F5. Pricing & snapshots — §4.1–§4.3

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-PRC-01 | M3.1, M3.3a | Printer `Bambu Lab A1` 150 W / wear 100; filament `PLA Negro (Grilon3)` 20000/kg; `DEFAULT_KWH_COST=150` | Create OK job, `27.19` g, `56` min | Grams `27.2`; snapshots `"Bambu Lab A1"`, `"PLA Negro (Grilon3)"`, `20000`, `150`, `100`, `150`; `production_cost 659`; tiers `1318 / 1977 / 2636` | §4.2, §4.3 |
| AC-PRC-02 | M3.1 | Printer wear `0`, filament price `0`, `DEFAULT_KWH_COST=0` | Create OK job | `production_cost 0`, tiers `0`; save succeeds | §4.1 |
| AC-PRC-03 | M3.1 | Every input at its maximum (5000 g, 20160 min, 10000 W, 100000/h, 2000000/kg, kWh 10000) | Compute | `price_4x` ≈ `308.800.000` < `2147483647` | §1.3 |
| AC-PRC-04 | M3.1 | Same inputs as AC-PRC-01 | Create with `FAILED` + reason | `production_cost 659`; `price_2x/3x/4x` are `None` | §4.2 |
| AC-PRC-05 *(r6)* | M3.1 | `services/pricing.py` | Build `JobState(grams_used=Decimal("27.2"), print_time_minutes=56, status="OK", printer_id=1, filament_id=1)`; try to assign one of its fields; pass it with AC-PRC-01's printer, filament and `kwh_cost=150` to `compute_job_costs(job_state, None, …)` | The assignment raises `dataclasses.FrozenInstanceError`; `pricing.py` imports nothing from `pydantic` or `printlog.schemas`; the result equals AC-PRC-01 (`659`, `1318 / 1977 / 2636`, six snapshots) | M3.1, §4.2 |
