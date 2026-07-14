# Architecture

## Data flow

```
Raw meter data (UCI dataset, minute-level, or synthetic generator)
        │
        ▼
   Python ETL (etl/etl.py)
   1. Load raw data
   2. Clean missing values
   3. Resample minute → hourly grain
   4. Reshape wide → long (one row per hour per appliance)
   5. Flag anomalies (>3 std-dev above mean)
   6. Build dim_date rows for the observed date range
        │
        ▼
 PostgreSQL — star schema (sql/schema.sql)
        │
        ▼
   Power BI (DAX measures in dax/dax_measures.md)
```

## Why a star schema

A star schema (one fact table + surrounding dimension tables) was chosen over
a single flat table because:
- It maps directly onto how Power BI expects relational models — dimensions
  become filter/slicer fields, the fact table drives aggregations.
- It keeps repeated attributes (date properties, appliance names, tariff
  rates) out of the fact table, keeping it narrow and fast to aggregate.
- It generalizes cleanly if a second data source (e.g. a real smart meter
  feed) is added later — it just becomes another loader into the same fact
  table.

## Schema

```
dim_date ───┐
dim_time ───┼──> fact_energy_readings <── dim_appliance
dim_tariff ─┘     (grain: 1 hour × 1 appliance channel)
```

| Table | Grain / Purpose |
|---|---|
| `dim_date` | One row per calendar date present in the data |
| `dim_time` | One row per hour (0-23), reused across all dates |
| `dim_appliance` | 4 rows: Kitchen, Laundry, Water Heater & AC, Other |
| `dim_tariff` | Slab-based tariff rates (editable — defaults are placeholders) |
| `fact_energy_readings` | One row per hour per appliance channel |

## Design decisions worth noting

- **Hourly grain, not minute-level**: the source dataset is minute-level
  (~2M rows for 4 years). Resampling to hourly keeps row counts manageable
  for Power BI Import mode while still supporting all the planned KPIs
  (peak-hour analysis, load factor, etc.). If finer granularity is needed
  later, `etl.py`'s `resample("h")` call can be changed to `"15min"`.
- **"Other" appliance bucket**: the UCI dataset's 3 sub-meters don't cover
  100% of whole-house consumption. Rather than dropping the unmetered
  portion, it's captured as a derived 4th appliance category so
  `Total kWh` reconciles with `Global_active_power`.
- **Anomaly flag computed in ETL, not DAX**: flagging happens once at load
  time (`is_anomaly` column) rather than recalculated on every dashboard
  interaction — cheaper for Power BI, and keeps the "what counts as an
  anomaly" logic in one testable place.
- **Progressive slab billing in DAX**: `Estimated Cost` applies each tariff
  slab's rate only to the portion of usage within that band, matching how
  real utility bills are calculated, rather than applying one flat rate to
  all consumption.

## Extending this architecture

- **Real-time ingestion**: swap the ETL's static file read for a streaming
  source (AWS IoT Core / Kinesis) feeding the same `fact_energy_readings`
  schema — no schema changes needed.
- **Forecasting**: `Projected Month-End Cost` currently uses a straight-line
  daily average. A proper forecast (Prophet/ARIMA) could feed a new
  `forecast_kwh` table joined to `dim_date`.
- **Multi-home support**: add a `dim_home` table and a `home_id` foreign key
  on the fact table.
