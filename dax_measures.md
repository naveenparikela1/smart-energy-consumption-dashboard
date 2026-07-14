# DAX Measures — Smart Energy Dashboard

Paste these into Power BI as new measures (Model view → right-click `fact_energy_readings` →
New Measure). Assumes relationships: `dim_date[date_id]` → `fact_energy_readings[date_id]`,
`dim_time[time_id]` → `fact_energy_readings[time_id]`, `dim_appliance[appliance_id]` →
`fact_energy_readings[appliance_id]`, plus a standalone `dim_tariff` table.

---

## 1. Consumption KPIs

```dax
Total kWh =
SUM(fact_energy_readings[kwh_consumed])
```

```dax
Total kWh (Previous Period) =
CALCULATE(
    [Total kWh],
    DATEADD(dim_date[full_date], -1, MONTH)
)
```

```dax
Avg Hourly kWh =
AVERAGE(fact_energy_readings[kwh_consumed])
```

```dax
Peak Demand (kW) =
MAX(fact_energy_readings[global_active_power])
```

```dax
Peak Hour =
CALCULATE(
    SELECTEDVALUE(dim_time[hour_label]),
    TOPN(1, ALL(dim_time), [Total kWh], DESC)
)
```

```dax
Load Factor =
DIVIDE(
    AVERAGE(fact_energy_readings[global_active_power]),
    MAX(fact_energy_readings[global_active_power])
)
```
*Interpretation: closer to 1 = flatter, more efficient usage. Closer to 0 = spiky, peaky usage.*

```dax
% Share by Appliance =
DIVIDE(
    [Total kWh],
    CALCULATE([Total kWh], ALL(dim_appliance))
)
```
*Use on a visual sliced by `dim_appliance[appliance_name]` for the breakdown donut/bar.*

---

## 2. Cost KPIs

First, a helper measure to find the applicable tariff rate based on current cumulative usage:

```dax
Applicable Rate =
VAR CurrentUsage = [Total kWh]
RETURN
CALCULATE(
    SELECTEDVALUE(dim_tariff[rate_per_kwh]),
    FILTER(
        dim_tariff,
        CurrentUsage >= dim_tariff[min_kwh]
            && (ISBLANK(dim_tariff[max_kwh]) || CurrentUsage < dim_tariff[max_kwh])
    )
)
```

```dax
Estimated Cost =
SUMX(
    dim_tariff,
    VAR SlabUsage =
        MAX(0,
            MIN([Total kWh], COALESCE(dim_tariff[max_kwh], [Total kWh]))
            - dim_tariff[min_kwh]
        )
    RETURN SlabUsage * dim_tariff[rate_per_kwh]
)
```
*This version applies each slab's rate only to the portion of usage that falls within it
(proper progressive-slab billing) rather than one flat rate for all units.*

```dax
Cost per Appliance =
[Estimated Cost] * [% Share by Appliance]
```

```dax
Projected Month-End Cost =
VAR DaysElapsed = DISTINCTCOUNT(dim_date[full_date])
VAR DaysInMonth = DAY(EOMONTH(MAX(dim_date[full_date]), 0))
VAR DailyAvgCost = DIVIDE([Estimated Cost], DaysElapsed)
RETURN DailyAvgCost * DaysInMonth
```

---

## 3. Efficiency / Anomaly KPIs

```dax
Anomaly Count =
CALCULATE(
    COUNTROWS(fact_energy_readings),
    fact_energy_readings[is_anomaly] = TRUE
)
```

```dax
Anomaly Rate % =
DIVIDE(
    [Anomaly Count],
    COUNTROWS(fact_energy_readings)
)
```

```dax
Phantom Load (Night Avg kWh) =
CALCULATE(
    AVERAGE(fact_energy_readings[kwh_consumed]),
    dim_time[time_of_day_bucket] = "Night"
)
```
*Baseline "always-on" consumption — standby devices, fridge, etc.*

```dax
MoM % Change =
VAR CurrentMonth = [Total kWh]
VAR PriorMonth = [Total kWh (Previous Period)]
RETURN DIVIDE(CurrentMonth - PriorMonth, PriorMonth)
```

```dax
WoW % Change =
VAR CurrentWeek = [Total kWh]
VAR PriorWeek =
    CALCULATE([Total kWh], DATEADD(dim_date[full_date], -7, DAY))
RETURN DIVIDE(CurrentWeek - PriorWeek, PriorWeek)
```

```dax
Carbon Footprint (kg CO2) =
[Total kWh] * 0.82
```
*0.82 kg CO2/kWh is a placeholder grid emission factor — replace with your local grid's
actual factor (varies significantly by country/region).*

---

## 4. Formatting notes

- Format `Estimated Cost`, `Projected Month-End Cost`, `Cost per Appliance` as Currency (₹).
- Format `Load Factor`, `Anomaly Rate %`, `MoM % Change`, `WoW % Change`, `% Share by Appliance`
  as Percentage.
- Add conditional formatting (red/amber/green) on `Anomaly Count` and `Load Factor` cards for
  visual impact on the Overview page.
- `Peak Hour` and `Applicable Rate` are useful in tooltips/cards rather than as axis fields.

## 5. Suggested visuals per measure

| Page | Visual | Measures |
|---|---|---|
| Overview | KPI cards | Total kWh, Estimated Cost, Load Factor, Anomaly Count |
| Overview | Line chart (by date) | Total kWh, MoM % Change |
| Appliance Breakdown | Donut/stacked bar | % Share by Appliance, Cost per Appliance |
| Peak/Off-Peak | Matrix/heatmap (hour × day) | Avg Hourly kWh |
| Anomalies | Table + card | Anomaly Count, Anomaly Rate %, filtered table where is_anomaly = TRUE |
| Cost & Forecast | Card + gauge | Estimated Cost, Projected Month-End Cost, Applicable Rate |
