"""
ETL: UCI Household Power Consumption -> Star Schema (PostgreSQL)

Source dataset:
  https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption
  File: household_power_consumption.txt (semicolon-separated, minute-level,
  Dec 2006 - Nov 2010, ~2M rows)

What this script does:
  1. Loads the raw txt file (or generates synthetic sample data if you don't
     have it yet — use --generate-sample to test the pipeline immediately).
  2. Cleans missing values ('?' in the source file).
  3. Resamples minute-level readings to hourly grain (dashboard-friendly volume).
  4. Reshapes the 3 sub-metering columns into appliance rows (melts wide -> long)
     plus a derived "Other" appliance bucket.
  5. Populates dim_date and loads the fact table.

Usage:
  python etl.py --source household_power_consumption.txt --db-url postgresql://user:pass@localhost:5432/energy_db
  python etl.py --generate-sample --days 90 --db-url postgresql://user:pass@localhost:5432/energy_db

Requires: pandas, sqlalchemy, psycopg2-binary
  pip install pandas sqlalchemy psycopg2-binary --break-system-packages
"""

import argparse
import sys
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import create_engine


# ------------------------------------------------------------------
# Step 1: Load raw data
# ------------------------------------------------------------------
def load_raw(source_path: str) -> pd.DataFrame:
    """Load the UCI dataset's raw semicolon-separated txt file."""
    print(f"Loading raw data from {source_path} ...")
    df = pd.read_csv(
        source_path,
        sep=";",
        na_values=["?"],
        low_memory=False,
    )
    df["timestamp"] = pd.to_datetime(
        df["Date"] + " " + df["Time"], format="%d/%m/%Y %H:%M:%S"
    )
    df = df.drop(columns=["Date", "Time"])
    return df


def generate_sample(days: int = 90) -> pd.DataFrame:
    """Generate synthetic minute-level data matching the UCI schema, so the
    pipeline can be tested end-to-end before downloading the real dataset."""
    print(f"Generating {days} days of synthetic sample data ...")
    rng = pd.date_range(
        start=datetime.now() - timedelta(days=days), periods=days * 24 * 60, freq="min"
    )
    n = len(rng)
    hour = rng.hour.values

    # Rough daily usage curve: low at night, peaks morning + evening
    base_load = 0.3 + 0.4 * np.sin((hour - 6) / 24 * 2 * np.pi) ** 2
    noise = np.random.normal(0, 0.05, n)
    global_active_power = np.clip(base_load + noise, 0.05, None)

    sub1 = np.clip(np.random.normal(1.0, 0.5, n) * (np.isin(hour, range(6, 9))), 0, None)  # kitchen
    sub2 = np.clip(np.random.normal(0.8, 0.4, n) * (np.isin(hour, range(18, 21))), 0, None)  # laundry
    sub3 = np.clip(np.random.normal(2.0, 1.0, n) * (np.isin(hour, list(range(0, 6)) + list(range(19, 23)))), 0, None)  # water heater/AC

    df = pd.DataFrame({
        "timestamp": rng,
        "Global_active_power": global_active_power,
        "Global_reactive_power": np.random.normal(0.1, 0.02, n).clip(0),
        "Voltage": np.random.normal(240, 3, n),
        "Global_intensity": (global_active_power * 1000 / 240),
        "Sub_metering_1": sub1,
        "Sub_metering_2": sub2,
        "Sub_metering_3": sub3,
    })
    return df


# ------------------------------------------------------------------
# Step 2: Clean + resample to hourly grain
# ------------------------------------------------------------------
def clean_and_resample(df: pd.DataFrame) -> pd.DataFrame:
    print("Cleaning and resampling to hourly grain ...")
    df = df.dropna(subset=["Global_active_power"])
    df = df.set_index("timestamp")

    hourly = df.resample("h").agg({
        "Global_active_power": "mean",
        "Global_reactive_power": "mean",
        "Voltage": "mean",
        "Global_intensity": "mean",
        "Sub_metering_1": "sum",   # Wh per minute -> summed across the hour
        "Sub_metering_2": "sum",
        "Sub_metering_3": "sum",
    }).dropna()

    hourly = hourly.reset_index()
    return hourly


# ------------------------------------------------------------------
# Step 3: Reshape into long/star-schema-friendly format
# ------------------------------------------------------------------
def reshape_to_fact(hourly: pd.DataFrame) -> pd.DataFrame:
    print("Reshaping into appliance-level fact rows ...")

    # Sub-metering values in the source are Watt-hours; convert to kWh
    hourly["kwh_sub1"] = hourly["Sub_metering_1"] / 1000.0
    hourly["kwh_sub2"] = hourly["Sub_metering_2"] / 1000.0
    hourly["kwh_sub3"] = hourly["Sub_metering_3"] / 1000.0

    # Whole-house consumption for the hour, derived from active power (kW * 1h)
    hourly["kwh_total"] = hourly["Global_active_power"]  # already hourly mean kW ~= kWh for the hour
    hourly["kwh_other"] = (
        hourly["kwh_total"] - hourly["kwh_sub1"] - hourly["kwh_sub2"] - hourly["kwh_sub3"]
    ).clip(lower=0)

    records = []
    appliance_map = {1: "kwh_sub1", 2: "kwh_sub2", 3: "kwh_sub3", 4: "kwh_other"}
    for appliance_id, col in appliance_map.items():
        chunk = hourly[[
            "timestamp", col, "Global_active_power", "Global_reactive_power",
            "Voltage", "Global_intensity"
        ]].copy()
        chunk = chunk.rename(columns={col: "kwh_consumed"})
        chunk["appliance_id"] = appliance_id
        records.append(chunk)

    fact = pd.concat(records, ignore_index=True)

    fact["date_id"] = fact["timestamp"].dt.strftime("%Y%m%d").astype(int)
    fact["time_id"] = fact["timestamp"].dt.hour

    fact = fact.rename(columns={
        "timestamp": "reading_timestamp",
        "Global_active_power": "global_active_power",
        "Global_reactive_power": "global_reactive_power",
        "Voltage": "voltage",
        "Global_intensity": "global_intensity",
    })

    # Simple anomaly flag: hourly total consumption > 3 std-dev above the mean
    threshold = fact["kwh_consumed"].mean() + 3 * fact["kwh_consumed"].std()
    fact["is_anomaly"] = fact["kwh_consumed"] > threshold

    cols = [
        "date_id", "time_id", "appliance_id", "reading_timestamp",
        "kwh_consumed", "global_active_power", "global_reactive_power",
        "voltage", "global_intensity", "is_anomaly",
    ]
    return fact[cols]


# ------------------------------------------------------------------
# Step 4: Build dim_date rows for the date range present in the data
# ------------------------------------------------------------------
def build_dim_date(fact: pd.DataFrame) -> pd.DataFrame:
    print("Building dim_date ...")
    dates = pd.to_datetime(fact["reading_timestamp"].dt.date.unique())
    dim = pd.DataFrame({"full_date": dates})
    dim["date_id"] = dim["full_date"].dt.strftime("%Y%m%d").astype(int)
    dim["day"] = dim["full_date"].dt.day
    dim["month"] = dim["full_date"].dt.month
    dim["month_name"] = dim["full_date"].dt.strftime("%B")
    dim["quarter"] = dim["full_date"].dt.quarter
    dim["year"] = dim["full_date"].dt.year
    dim["day_of_week"] = dim["full_date"].dt.strftime("%A")
    dim["is_weekend"] = dim["full_date"].dt.dayofweek >= 5

    def season(month):
        return {12: "Winter", 1: "Winter", 2: "Winter",
                3: "Spring", 4: "Spring", 5: "Spring",
                6: "Summer", 7: "Summer", 8: "Summer",
                9: "Autumn", 10: "Autumn", 11: "Autumn"}[month]

    dim["season"] = dim["month"].apply(season)
    cols = ["date_id", "full_date", "day", "month", "month_name",
            "quarter", "year", "day_of_week", "is_weekend", "season"]
    return dim[cols]


# ------------------------------------------------------------------
# Step 5: Load into PostgreSQL
# ------------------------------------------------------------------
def load_to_db(dim_date: pd.DataFrame, fact: pd.DataFrame, db_url: str):
    print(f"Connecting to database ...")
    engine = create_engine(db_url)

    print(f"Loading dim_date ({len(dim_date)} rows) ...")
    dim_date.to_sql("dim_date", engine, if_exists="append", index=False, method="multi", chunksize=500)

    print(f"Loading fact_energy_readings ({len(fact)} rows) ...")
    fact.to_sql("fact_energy_readings", engine, if_exists="append", index=False,
                method="multi", chunksize=2000)

    print("Done.")


# ------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="ETL for Smart Energy Dashboard")
    parser.add_argument("--source", help="Path to household_power_consumption.txt")
    parser.add_argument("--generate-sample", action="store_true",
                         help="Generate synthetic data instead of reading a source file")
    parser.add_argument("--days", type=int, default=90, help="Days of sample data to generate")
    parser.add_argument("--db-url", required=True,
                         help="SQLAlchemy DB URL, e.g. postgresql://user:pass@localhost:5432/energy_db")
    parser.add_argument("--dry-run", action="store_true",
                         help="Run the full pipeline and print summaries without writing to the DB")
    args = parser.parse_args()

    if not args.source and not args.generate_sample:
        print("Error: provide --source <file> or use --generate-sample", file=sys.stderr)
        sys.exit(1)

    raw = generate_sample(args.days) if args.generate_sample else load_raw(args.source)
    hourly = clean_and_resample(raw)
    fact = reshape_to_fact(hourly)
    dim_date = build_dim_date(fact)

    print(f"\nSummary: {len(dim_date)} dates, {len(fact)} fact rows, "
          f"{fact['is_anomaly'].sum()} flagged anomalies\n")

    if args.dry_run:
        print(fact.head(10).to_string())
        return

    load_to_db(dim_date, fact, args.db_url)


if __name__ == "__main__":
    main()
