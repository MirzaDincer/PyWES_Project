# -*- coding: utf-8 -*-
"""Filter the raw 10-min Hill of Towie SCADA data, one CSV file per turbine and year.

Input : data/raw/<year>/tblSCTurbine_*.csv, tblSCTurGrid_*.csv, tblSCTurFlag_*.csv
Output: data/processed/HillOfTowie_<year>_filtered_SCADA/<Txx>_<year>_filtered_SCADA.csv
        data/processed/filter_report_2023_2025.csv   (removed records per filter)

Steps:
  1. remove records with a missing signal
  2. remove records with power < 25 kW
  3. remove records with downtime > 0 s

NOT filtered here: reduced power setpoint, RES curtailment periods, Dynamic Yaw
tests (from 2025-10-28 13:00), AeroUp and TuneUp changes, wakes.

Output columns:
  Timestamp       START of the 10-min period, UTC (raw TimeStamp is the END)
  Nacelle position corrected (deg)   true north, RES northing correction
  Downtime        600 s - "ready to operate" time (no official file after 2024-08)
  Curtailed       TRUE if the power setpoint is below 2300 kW

Run from the repo root:  python scripts/filter_scada_2023_2025.py
"""

import pandas as pd

from pywes import northing
from pywes.paths import PROCESSED_DIR, RAW_DIR

# %% Settings
YEARS = [2023, 2024, 2025]
MIN_POWER_KW = 25.0        # keep power >= this [kW]
MAX_DOWNTIME_S = 0.0       # keep downtime <= this [s of 600 s]
RATED_KW = 2300.0          # rated power [kW], only for the "Curtailed" column

KEY = ["TimeStamp", "StationId"]
RAW_COLUMNS = {            # raw table -> raw columns we need
    "tblSCTurbine": ["wtc_AcWindSp_mean", "wtc_NacelPos_mean", "wtc_PowerRef_endvalue"],
    "tblSCTurGrid": ["wtc_ActPower_mean"],
    "tblSCTurFlag": ["wtc_ScReToOp_timeon"],
}


# %% Functions
def load_table(table):
    """Read all monthly files of one raw table. Month borders are in two files -> keep one."""
    parts = []
    for year in YEARS:
        for month in range(1, 13):
            path = RAW_DIR / str(year) / f"{table}_{year}_{month:02d}.csv"
            parts.append(pd.read_csv(path, usecols=KEY + RAW_COLUMNS[table]))
    df = pd.concat(parts, ignore_index=True)
    # Parse the time first: two raw files write midnight without "00:00:00"
    df["TimeStamp"] = pd.to_datetime(df["TimeStamp"], format="ISO8601")
    return df.drop_duplicates(KEY)


def load_raw():
    """Join the three raw tables and calculate the output columns (nothing filtered yet)."""
    df = load_table("tblSCTurbine")
    for table in ["tblSCTurGrid", "tblSCTurFlag"]:
        df = df.merge(load_table(table), on=KEY, how="left")

    df["turbine"] = "T" + (df["StationId"] - 2304509).astype(str).str.zfill(2)
    df["start"] = df["TimeStamp"] - pd.Timedelta("10min")

    df["Power(kW)"] = df["wtc_ActPower_mean"]
    df["Wind speed(m/s)"] = df["wtc_AcWindSp_mean"]
    df["Nacelle position corrected (deg)"] = northing.to_true_north(
        df["wtc_NacelPos_mean"], df["turbine"], df["start"], northing.load_northing_table())
    df["Power setpoint[kW]"] = df["wtc_PowerRef_endvalue"]
    df["Downtime in interval[s of 600]"] = 600.0 - df["wtc_ScReToOp_timeon"]
    return df.sort_values(["turbine", "start"])


SIGNALS = ["Power(kW)", "Wind speed(m/s)", "Nacelle position corrected (deg)",
           "Power setpoint[kW]", "Downtime in interval[s of 600]"]


def filter_data(df):
    """Apply the filters one after the other. Returns kept records and removed counts."""
    counts = {"raw": len(df)}

    n = len(df)
    df = df.dropna(subset=SIGNALS)
    counts["removed_missing_signal"] = n - len(df)

    n = len(df)
    df = df[df["Power(kW)"] >= MIN_POWER_KW]
    counts["removed_power_below_25kW"] = n - len(df)

    n = len(df)
    df = df[df["Downtime in interval[s of 600]"] <= MAX_DOWNTIME_S]
    counts["removed_downtime"] = n - len(df)

    counts["kept"] = len(df)
    return df, counts


def save_csv(df, path):
    """Write one file, same columns and time format as the 2025 cleaned files."""
    out = df[SIGNALS].copy()
    start = df["start"].dt
    out.insert(0, "Timestamp", start.strftime("%d-%m-%Y ") + start.hour.astype(str)
               + start.strftime(":%M"))                       # e.g. 01-01-2025 0:10
    whole = ["Power setpoint[kW]", "Downtime in interval[s of 600]"]
    out[whole] = out[whole].round().astype(int)
    out["Curtailed"] = (df["Power setpoint[kW]"] < RATED_KW).map({True: "TRUE", False: "FALSE"})
    out.to_csv(path, index=False, float_format="%.6f")


# %% Run
if __name__ == "__main__":
    print("Loading raw data (takes a few minutes) ...")
    raw = load_raw()

    report = []
    for year in YEARS:
        folder = PROCESSED_DIR / f"HillOfTowie_{year}_filtered_SCADA"
        folder.mkdir(parents=True, exist_ok=True)
        for turbine, data in raw[raw["start"].dt.year == year].groupby("turbine"):
            kept, counts = filter_data(data)
            save_csv(kept, folder / f"{turbine}_{year}_filtered_SCADA.csv")
            report.append({"year": year, "turbine": turbine, **counts})

    report = pd.DataFrame(report)
    report["kept_pct"] = (100 * report["kept"] / report["raw"]).round(1)
    report.to_csv(PROCESSED_DIR / "filter_report_2023_2025.csv", index=False)
    print(report.to_string(index=False))
    print(report.drop(columns=["turbine", "kept_pct"]).groupby("year").sum().to_string())
