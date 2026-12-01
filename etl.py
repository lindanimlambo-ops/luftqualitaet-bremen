"""
ETL pipeline: Air quality (UBA) + weather (DWD) for Bremen -> SQLite database

Extract   : download daily means from the UBA Air Data API (raw JSON is saved to data/raw/)
            and read a DWD daily climate file (CSV you download once)
Transform : clean values, fix types, remove duplicates, report data quality
Load      : write everything into luftqualitaet.db using schema.sql

Usage (Colab or terminal):
    python etl.py

Before the first run:
    1. Put the real Bremen station codes in STATIONS (look them up on
       https://luftdaten.umweltbundesamt.de -> Stations, filter by Bremen).
    2. Run `python etl.py --list-components` once and check the ID for PM2.5.
    3. Download the DWD daily climate file for Bremen (see WEATHER_FILE below)
       or set WEATHER_FILE = None to skip weather for now.
"""

import argparse
import json
import sqlite3
from datetime import date
from pathlib import Path

import pandas as pd
import requests

# ---------------------------------------------------------------- configuration
BASE_URL = "https://luftdaten.umweltbundesamt.de/api-proxy"

STATIONS = ["DEHB001", "DEHB002"]          # TODO: replace with the real Bremen station codes
COMPONENTS = {1: "PM10", 5: "NO2"}         # from the UBA API documentation; add PM2.5 after --list-components
SCOPES = {1: "Daily mean", 2: "Hourly mean"}
SCOPE_TO_LOAD = 1                          # 1 = daily mean
YEARS = range(2016, date.today().year + 1) # UBA data starts in 2016

# DWD daily climate data ("tageswerte_KL"), Bremen station 00691.
# Download from https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/daily/kl/
# (historical/ and recent/ folders), unzip, and point to the produkt_klima_tag_*.txt file.
WEATHER_FILE = Path("data/dwd/produkt_klima_tag_bremen.txt")
DWD_STATION_ID = 691

DB_FILE = Path("luftqualitaet.db")
SCHEMA_FILE = Path("schema.sql")
RAW_DIR = Path("data/raw")


# ---------------------------------------------------------------- extract
def fetch_json(endpoint: str, params: dict | None = None) -> dict:
    """Call the UBA API and return the JSON response."""
    response = requests.get(f"{BASE_URL}/{endpoint}", params=params, timeout=60)
    response.raise_for_status()
    return response.json()


def extract_measures(station: str, component_id: int, scope_id: int, year: int) -> dict:
    """Download one year of measurements for one station and pollutant.
    The raw response is saved so you can always see what the API sent."""
    params = {
        "date_from": f"{year}-01-01",
        "date_to": f"{year}-12-31",
        "time_from": 1,
        "time_to": 24,
        "station": station,
        "component": component_id,
        "scope": scope_id,
    }
    raw = fetch_json("measures/json", params)

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    raw_path = RAW_DIR / f"measures_{station}_{component_id}_{scope_id}_{year}.json"
    raw_path.write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    return raw


# ---------------------------------------------------------------- transform
def transform_measures(raw: dict, station_code: str) -> pd.DataFrame:
    """Turn the nested UBA JSON into a flat table.

    Expected shape (check one file in data/raw/ after the first run):
        {"indices": {"data": {"station id": {"date start": ["component id", "scope id",
                                                            "value", "date end", "index"]}}},
         "data": {"<station id>": {"<date start>": [1, 1, 23, "<date end>", "1"], ...}}}
    The field order is read from "indices" when the API provides it.
    """
    data = raw.get("data") or {}
    if not data:
        return pd.DataFrame()   # unknown station or pollutant not measured there

    # Work out the field order from the API's own description, if present
    fields = ["component_id", "scope_id", "value", "date_end", "index"]
    try:
        described = next(iter(next(iter(raw["indices"]["data"].values())).values()))
        mapping = {"component id": "component_id", "scope id": "scope_id",
                   "value": "value", "date end": "date_end", "index": "index"}
        fields = [mapping.get(name, name) for name in described]
    except (KeyError, StopIteration, AttributeError, TypeError):
        pass  # keep the default order

    rows = []
    for _station_key, by_date in data.items():
        for date_start, values in by_date.items():
            record = dict(zip(fields, values))
            record["date_start"] = date_start
            record["station_code"] = station_code
            rows.append(record)

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    df["value"] = pd.to_numeric(df["value"], errors="coerce")   # text/empty -> NaN
    df["component_id"] = pd.to_numeric(df["component_id"], errors="coerce").astype("Int64")
    df["scope_id"] = pd.to_numeric(df["scope_id"], errors="coerce").astype("Int64")
    df["value"] = df["value"].where(df["value"] >= 0)            # negative concentrations are invalid
    df = df.drop_duplicates(subset=["station_code", "component_id", "scope_id", "date_start"])

    return df[["station_code", "component_id", "scope_id", "date_start", "date_end", "value"]]


def transform_weather(path: Path) -> pd.DataFrame:
    """Read a DWD daily climate file (';'-separated, -999 = missing)."""
    df = pd.read_csv(path, sep=";", na_values=[-999, "-999"], skipinitialspace=True)
    df.columns = df.columns.str.strip()
    df = df.rename(columns={"STATIONS_ID": "dwd_id", "MESS_DATUM": "date",
                            "TMK": "temp_mean_c", "FM": "wind_mean_ms", "RSK": "precip_mm"})
    df["date"] = pd.to_datetime(df["date"].astype(str), format="%Y%m%d").dt.strftime("%Y-%m-%d")
    df = df[df["date"] >= "2016-01-01"]
    return df[["dwd_id", "date", "temp_mean_c", "wind_mean_ms", "precip_mm"]].drop_duplicates(["dwd_id", "date"])


def report_quality(name: str, df: pd.DataFrame, value_cols: list[str]) -> None:
    """Print a short data quality summary for the documentation."""
    print(f"\n--- Data quality: {name} ---")
    print(f"rows: {len(df)}")
    for col in value_cols:
        missing = df[col].isna().mean() * 100
        print(f"{col}: {missing:.1f}% missing, min {df[col].min()}, max {df[col].max()}")


# ---------------------------------------------------------------- load
def create_database(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.executemany("INSERT OR IGNORE INTO component (component_id, code) VALUES (?, ?)",
                     COMPONENTS.items())
    conn.executemany("INSERT OR IGNORE INTO scope (scope_id, name) VALUES (?, ?)",
                     SCOPES.items())
    conn.executemany("INSERT OR IGNORE INTO station (station_code, city) VALUES (?, 'Bremen')",
                     [(s,) for s in STATIONS])
    conn.execute("INSERT OR IGNORE INTO weather_station (dwd_id, name) VALUES (?, 'Bremen')",
                 (DWD_STATION_ID,))
    conn.commit()


def load(conn: sqlite3.Connection, table: str, df: pd.DataFrame) -> None:
    """Insert rows; re-running the pipeline replaces existing rows instead of duplicating them."""
    if df.empty:
        return
    cols = ", ".join(df.columns)
    placeholders = ", ".join("?" for _ in df.columns)
    records = df.astype(object).where(df.notna(), None).itertuples(index=False, name=None)
    conn.executemany(f"INSERT OR REPLACE INTO {table} ({cols}) VALUES ({placeholders})", records)
    conn.commit()


# ---------------------------------------------------------------- main
def main() -> None:
    parser = argparse.ArgumentParser(description="UBA + DWD ETL for Bremen")
    parser.add_argument("--list-components", action="store_true",
                        help="print the pollutants the API offers and exit")
    args = parser.parse_args()

    if args.list_components:
        print(json.dumps(fetch_json("components/json"), ensure_ascii=False, indent=1))
        return

    conn = sqlite3.connect(DB_FILE)
    create_database(conn)

    all_measures = []
    for station in STATIONS:
        for component_id in COMPONENTS:
            for year in YEARS:
                print(f"Extracting {station} / {COMPONENTS[component_id]} / {year} ...")
                try:
                    raw = extract_measures(station, component_id, SCOPE_TO_LOAD, year)
                except requests.RequestException as error:
                    print(f"  skipped: {error}")
                    continue
                df = transform_measures(raw, station)
                if df.empty:
                    print("  no data (station may not measure this pollutant)")
                    continue
                load(conn, "measurement", df)
                all_measures.append(df)

    if all_measures:
        report_quality("air quality", pd.concat(all_measures), ["value"])

    if WEATHER_FILE and WEATHER_FILE.exists():
        weather = transform_weather(WEATHER_FILE)
        load(conn, "weather_daily", weather)
        report_quality("weather", weather, ["temp_mean_c", "wind_mean_ms", "precip_mm"])
    else:
        print(f"\nWeather file not found ({WEATHER_FILE}); skipped.")

    conn.close()
    print(f"\nDone. Database: {DB_FILE.resolve()}")


if __name__ == "__main__":
    main()
