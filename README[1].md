# ⚡ Smart Energy Consumption Dashboard

A full-stack data analytics project that turns raw household electricity meter
readings into an interactive BI dashboard — consumption trends, cost estimates,
peak-usage patterns, and anomaly detection, built on a proper star-schema data
warehouse.

<!-- Replace this with an actual screenshot once the dashboard is built -->
<!-- ![Dashboard Overview](powerbi/screenshots/overview.png) -->

![SQL](https://img.shields.io/badge/SQL-PostgreSQL-336791?logo=postgresql&logoColor=white)
![Python](https://img.shields.io/badge/Python-Pandas%20%7C%20SQLAlchemy-3776AB?logo=python&logoColor=white)
![Power BI](https://img.shields.io/badge/BI-Power%20BI-F2C811?logo=powerbi&logoColor=black)
![License](https://img.shields.io/badge/License-MIT-green)

---

## 📌 Overview

This project simulates a real home smart-meter pipeline: minute-level power
readings are cleaned, aggregated, and reshaped into a relational data
warehouse, then visualized in Power BI with a full KPI layer (consumption,
cost, and anomaly metrics) built in DAX.

Built to demonstrate the full path from raw data → data warehouse → BI
dashboard, end to end.

## 🏗️ Architecture

```
Raw meter data (UCI dataset / synthetic generator)
        │
        ▼
   Python ETL (pandas)
   - clean & resample to hourly grain
   - reshape into appliance-level rows
   - flag anomalies
        │
        ▼
 PostgreSQL — star schema
        │
        ├── dim_date
        ├── dim_time
        ├── dim_appliance
        ├── dim_tariff
        └── fact_energy_readings
        │
        ▼
   Power BI (DAX measures + dashboard)
```

See [`docs/architecture.md`](docs/architecture.md) for the full schema diagram
and design rationale.

## 🧰 Tech Stack

| Layer | Tool |
|---|---|
| Data warehouse | PostgreSQL (star schema) |
| ETL | Python — pandas, SQLAlchemy |
| Visualization | Power BI — DAX measures |
| Source data | [UCI Individual Household Electric Power Consumption](https://archive.ics.uci.edu/dataset/235) |

## 📊 Features

- **Star-schema data warehouse** — fact table at hourly × appliance grain, 4 dimension tables
- **ETL pipeline** — cleans, resamples, and reshapes raw minute-level data; includes a synthetic
  data generator so the whole pipeline can be tested without downloading anything
- **16 DAX measures** across three KPI tiers:
  - **Consumption**: Total kWh, Load Factor, Peak Demand, per-appliance share
  - **Cost**: slab-aware estimated cost, cost per appliance, month-end projection
  - **Efficiency/Anomaly**: anomaly detection, phantom/standby load, MoM/WoW change, carbon footprint
- **5-page Power BI dashboard**: Overview, Appliance Breakdown, Peak/Off-Peak Heatmap, Anomalies & Alerts, Cost & Forecast

## 📁 Repo Structure

```
smart-energy-dashboard/
├── sql/schema.sql              # Star schema DDL + seed data
├── etl/etl.py                  # Python ETL pipeline
├── etl/requirements.txt        # Python dependencies
├── dax/dax_measures.md         # All DAX measures, organized by KPI tier
├── powerbi/                    # .pbix file + dashboard screenshots
├── data/                       # dataset info / small samples
└── docs/architecture.md        # Schema diagram + design notes
```

## 🚀 Getting Started

### 1. Set up the database
```bash
createdb energy_db
psql -d energy_db -f sql/schema.sql
```

### 2. Install dependencies
```bash
pip install -r etl/requirements.txt
```

### 3. Run the ETL

Test immediately with synthetic data (no download needed):
```bash
python etl/etl.py --generate-sample --days 90 \
  --db-url "postgresql://USER:PASSWORD@localhost:5432/energy_db"
```

Or use the real dataset — download it from the
[UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption),
then:
```bash
python etl/etl.py --source household_power_consumption.txt \
  --db-url "postgresql://USER:PASSWORD@localhost:5432/energy_db"
```

### 4. Open the dashboard
Open `powerbi/energy_dashboard.pbix` in Power BI Desktop and point the data
source at your `energy_db` database.

## 📈 Sample KPIs

| KPI | Definition |
|---|---|
| Load Factor | Average load ÷ peak load — measures how "flat" vs "spiky" usage is |
| Estimated Cost | Slab-aware billing calculation across tariff tiers |
| Anomaly Rate | % of hourly readings flagged >3 std-dev above the mean |
| Phantom Load | Average night-time baseline consumption (standby devices) |

Full measure definitions in [`dax/dax_measures.md`](dax/dax_measures.md).

## 🔭 Possible Extensions

- Swap the static dataset for a live feed from a real smart plug / ESP32 sensor
- Replace the straight-line cost projection with a proper time-series forecast (Prophet/ARIMA)
- Deploy the pipeline on AWS (Lambda + Timestream) for real-time ingestion
- Add a Cognito-backed multi-home/multi-user version

## 📄 License

MIT — see [LICENSE](LICENSE).

---

*Built as a personal energy-analytics project — combining data engineering, SQL
data modeling, and BI dashboard design.*
