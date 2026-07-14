-- ============================================================
-- Smart Energy Consumption Dashboard — Star Schema
-- Target: PostgreSQL 13+ (works with minor tweaks on SQL Server too)
-- Source data: UCI "Individual Household Electric Power Consumption"
--              https://archive.ics.uci.edu/dataset/235
-- ============================================================

-- Drop in dependency order (safe to re-run during development)
DROP TABLE IF EXISTS fact_energy_readings CASCADE;
DROP TABLE IF EXISTS dim_date CASCADE;
DROP TABLE IF EXISTS dim_time CASCADE;
DROP TABLE IF EXISTS dim_appliance CASCADE;
DROP TABLE IF EXISTS dim_tariff CASCADE;

-- ------------------------------------------------------------
-- DIM: Date
-- ------------------------------------------------------------
CREATE TABLE dim_date (
    date_id         INT PRIMARY KEY,          -- YYYYMMDD
    full_date       DATE NOT NULL UNIQUE,
    day             SMALLINT NOT NULL,
    month           SMALLINT NOT NULL,
    month_name      VARCHAR(10) NOT NULL,
    quarter         SMALLINT NOT NULL,
    year            SMALLINT NOT NULL,
    day_of_week     VARCHAR(10) NOT NULL,
    is_weekend      BOOLEAN NOT NULL,
    season          VARCHAR(10) NOT NULL       -- Winter/Spring/Summer/Autumn
);

-- ------------------------------------------------------------
-- DIM: Time (one row per hour, reused across all dates)
-- ------------------------------------------------------------
CREATE TABLE dim_time (
    time_id             SMALLINT PRIMARY KEY,  -- 0-23
    hour_24             SMALLINT NOT NULL,
    hour_label          VARCHAR(10) NOT NULL,  -- '14:00'
    time_of_day_bucket  VARCHAR(15) NOT NULL   -- Night/Off-Peak/Peak
);

-- ------------------------------------------------------------
-- DIM: Appliance / sub-meter category
-- Maps directly to the UCI dataset's 3 sub-metering channels
-- ------------------------------------------------------------
CREATE TABLE dim_appliance (
    appliance_id    SMALLINT PRIMARY KEY,
    appliance_name  VARCHAR(50) NOT NULL,
    category        VARCHAR(30) NOT NULL,
    source_column   VARCHAR(30) NOT NULL       -- original dataset column
);

-- ------------------------------------------------------------
-- DIM: Tariff slabs (edit rates to match your local utility)
-- ------------------------------------------------------------
CREATE TABLE dim_tariff (
    tariff_id       SMALLINT PRIMARY KEY,
    slab_name       VARCHAR(30) NOT NULL,
    min_kwh         NUMERIC(10,2) NOT NULL,
    max_kwh         NUMERIC(10,2),             -- NULL = no upper bound
    rate_per_kwh    NUMERIC(10,4) NOT NULL,
    currency        VARCHAR(5) NOT NULL DEFAULT 'INR',
    effective_date  DATE NOT NULL
);

-- ------------------------------------------------------------
-- FACT: Energy readings (grain = one hour, one appliance channel)
-- ------------------------------------------------------------
CREATE TABLE fact_energy_readings (
    reading_id              BIGSERIAL PRIMARY KEY,
    date_id                 INT NOT NULL REFERENCES dim_date(date_id),
    time_id                 SMALLINT NOT NULL REFERENCES dim_time(time_id),
    appliance_id            SMALLINT NOT NULL REFERENCES dim_appliance(appliance_id),
    reading_timestamp       TIMESTAMP NOT NULL,
    kwh_consumed             NUMERIC(10,4) NOT NULL,
    global_active_power     NUMERIC(10,4),     -- kW, whole-house
    global_reactive_power   NUMERIC(10,4),
    voltage                 NUMERIC(6,2),
    global_intensity        NUMERIC(6,2),      -- amps
    is_anomaly               BOOLEAN DEFAULT FALSE
);

-- Indexes for the query patterns Power BI / dashboards will hammer
CREATE INDEX idx_fact_date        ON fact_energy_readings(date_id);
CREATE INDEX idx_fact_time        ON fact_energy_readings(time_id);
CREATE INDEX idx_fact_appliance   ON fact_energy_readings(appliance_id);
CREATE INDEX idx_fact_timestamp   ON fact_energy_readings(reading_timestamp);

-- ------------------------------------------------------------
-- Seed: dim_appliance (fixed — matches UCI sub-metering channels)
-- ------------------------------------------------------------
INSERT INTO dim_appliance (appliance_id, appliance_name, category, source_column) VALUES
    (1, 'Kitchen',              'Kitchen',       'Sub_metering_1'),
    (2, 'Laundry Room',         'Laundry',       'Sub_metering_2'),
    (3, 'Water Heater & AC',    'Climate/Water', 'Sub_metering_3'),
    (4, 'Other (Unmetered)',    'Other',         'Derived');
    -- 'Other' = Global_active_power converted to Wh minus sub-meters 1-3

-- ------------------------------------------------------------
-- Seed: dim_tariff (example Indian domestic slab rates — edit as needed)
-- ------------------------------------------------------------
INSERT INTO dim_tariff (tariff_id, slab_name, min_kwh, max_kwh, rate_per_kwh, currency, effective_date) VALUES
    (1, 'Slab 1 (0-100)',    0,   100,  3.50, 'INR', '2026-01-01'),
    (2, 'Slab 2 (101-200)',  100, 200,  4.50, 'INR', '2026-01-01'),
    (3, 'Slab 3 (201-300)',  200, 300,  6.00, 'INR', '2026-01-01'),
    (4, 'Slab 4 (300+)',     300, NULL, 7.50, 'INR', '2026-01-01');

-- ------------------------------------------------------------
-- Seed: dim_time (24 hourly buckets)
-- ------------------------------------------------------------
INSERT INTO dim_time (time_id, hour_24, hour_label, time_of_day_bucket)
SELECT
    h,
    h,
    LPAD(h::TEXT, 2, '0') || ':00',
    CASE
        WHEN h BETWEEN 0 AND 5   THEN 'Night'
        WHEN h BETWEEN 6 AND 8   THEN 'Off-Peak'
        WHEN h BETWEEN 9 AND 11  THEN 'Peak'
        WHEN h BETWEEN 12 AND 16 THEN 'Off-Peak'
        WHEN h BETWEEN 17 AND 21 THEN 'Peak'
        ELSE 'Night'
    END
FROM generate_series(0, 23) AS h;

-- dim_date is populated programmatically by the ETL script (etl.py)
-- since it depends on the actual date range present in the source data.
