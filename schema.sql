-- Data model: Air quality and weather in Bremen
-- Database: SQLite (works the same way in MySQL with small type changes)

-- ---------- Dimension tables ----------

-- UBA air quality monitoring stations
CREATE TABLE IF NOT EXISTS station (
    station_code   TEXT PRIMARY KEY,     -- e.g. 'DEHB001' (look up exact codes in the UBA portal)
    name           TEXT,
    city           TEXT,
    station_type   TEXT,                 -- e.g. traffic, background, industrial
    latitude       REAL,
    longitude      REAL
);

-- Pollutants (UBA calls them "components"), e.g. 1 = PM10, 5 = NO2
CREATE TABLE IF NOT EXISTS component (
    component_id   INTEGER PRIMARY KEY,
    code           TEXT,                 -- e.g. 'PM10', 'NO2'
    name           TEXT,
    unit           TEXT                  -- e.g. 'µg/m³'
);

-- Type of evaluation (UBA calls them "scopes"), e.g. 1 = daily mean, 2 = hourly mean
CREATE TABLE IF NOT EXISTS scope (
    scope_id       INTEGER PRIMARY KEY,
    code           TEXT,
    name           TEXT
);

-- DWD weather station
CREATE TABLE IF NOT EXISTS weather_station (
    dwd_id         INTEGER PRIMARY KEY,  -- e.g. 691 = Bremen (check in the DWD station list)
    name           TEXT,
    latitude       REAL,
    longitude      REAL
);

-- ---------- Fact tables ----------

-- One row per station, pollutant, evaluation type and time period
CREATE TABLE IF NOT EXISTS measurement (
    station_code   TEXT    NOT NULL REFERENCES station(station_code),
    component_id   INTEGER NOT NULL REFERENCES component(component_id),
    scope_id       INTEGER NOT NULL REFERENCES scope(scope_id),
    date_start     TEXT    NOT NULL,     -- 'YYYY-MM-DD HH:MM:SS' (UBA JSON is in CET, no daylight saving)
    date_end       TEXT,
    value          REAL,                 -- NULL if missing
    PRIMARY KEY (station_code, component_id, scope_id, date_start)
);

-- One row per weather station and day
CREATE TABLE IF NOT EXISTS weather_daily (
    dwd_id         INTEGER NOT NULL REFERENCES weather_station(dwd_id),
    date           TEXT    NOT NULL,     -- 'YYYY-MM-DD'
    temp_mean_c    REAL,                 -- DWD TMK
    wind_mean_ms   REAL,                 -- DWD FM
    precip_mm      REAL,                 -- DWD RSK
    PRIMARY KEY (dwd_id, date)
);

-- ---------- Indexes for faster analysis ----------
CREATE INDEX IF NOT EXISTS idx_measurement_date ON measurement (date_start);
CREATE INDEX IF NOT EXISTS idx_weather_date     ON weather_daily (date);

-- ---------- Analysis view ----------
-- Daily pollution values joined with daily weather, plus weekday.
-- This is the table you load into pandas for plots and models.
CREATE VIEW IF NOT EXISTS daily_air_weather AS
SELECT
    m.station_code,
    c.code                          AS pollutant,
    DATE(m.date_start)              AS date,
    CAST(STRFTIME('%w', m.date_start) AS INTEGER) AS weekday,   -- 0 = Sunday
    m.value,
    w.temp_mean_c,
    w.wind_mean_ms,
    w.precip_mm
FROM measurement m
JOIN component c     ON c.component_id = m.component_id
LEFT JOIN weather_daily w ON w.date = DATE(m.date_start)
WHERE m.scope_id = 1;   -- daily means only
