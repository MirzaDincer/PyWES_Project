"""Load the filtered Hill of Towie SCADA files (2023-2025) for the analysis scripts.

The files are made by scripts/filter_scada_2023_2025.py:
    data/processed/HillOfTowie_<year>_filtered_SCADA/<Txx>_<year>_filtered_SCADA.csv
Records with a missing signal, power < 25 kW or downtime > 0 s are already removed.

Still inside the files, so the analysis scripts have to remove them:
  * records with a reduced power setpoint (setpoint < 2300 kW)
  * the exclusion periods below (use in_exclusion_period)

Conventions: Timestamp = START of the 10-min period (UTC); power and setpoint in
kW; wind speed in m/s; nacelle position in deg, true north (northing corrected).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pywes.paths import PROCESSED_DIR, SAMPLE_DIR
from pywes.scada_cleaning import DYNAMIC_YAW_FIRST, TUNEUP_WORKS, load_res_exclusion_periods

# ----------------------------------------------------------------------------
# Settings (shared by all analysis scripts)
# ----------------------------------------------------------------------------
YEARS = (2023, 2024, 2025)
PERIOD_TAG = f"{YEARS[0]}_{YEARS[-1]}"       # used in output names, "2023_2025"
RATED_KW = 2300.0                            # normal power setpoint [kW]

# AeroUp retrofit: the last turbines were finished on 2023-05-26. Before that day
# the two turbines of a pair can have different blades (T06, T07, T10 and T11 were
# still being worked on in 2023), which changes P_B / P_A.
# False = also use the records from before 2023-05-27.
EXCLUDE_AEROUP_ROLLOUT = True
AEROUP_FINISHED = "2023-05-27 00:00:00"      # first day with all 21 turbines finished

COLUMNS = {                                  # file column -> short name
    "Power(kW)": "power",                                 # kW
    "Wind speed(m/s)": "ws",                              # m/s
    "Nacelle position corrected (deg)": "nacelle_pos",    # deg, true north
    "Power setpoint[kW]": "setpoint",                     # kW
    "Downtime in interval[s of 600]": "downtime_s",       # s per 600 s
    "Curtailed": "curtailed",                             # setpoint < 2300 kW
}


# ----------------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------------
def load_turbine(turbine: str, years=YEARS) -> pd.DataFrame:
    """Filtered records of one turbine, all years. Index = Timestamp (period START)."""
    parts = []
    for year in years:
        path = (PROCESSED_DIR / f"HillOfTowie_{year}_filtered_SCADA"
                / f"{turbine}_{year}_filtered_SCADA.csv")
        if not path.exists():
            raise FileNotFoundError(f"{path} not found: run scripts/filter_scada_2023_2025.py first.")
        parts.append(pd.read_csv(path))
    df = pd.concat(parts, ignore_index=True)
    df["Timestamp"] = pd.to_datetime(df["Timestamp"], format="%d-%m-%Y %H:%M")
    if df["Timestamp"].duplicated().any():
        raise ValueError(f"{turbine}: duplicated timestamps")
    return df.set_index("Timestamp").rename(columns=COLUMNS)[list(COLUMNS.values())]


def load_pair(turb_a: str, turb_b: str, start: str, end: str) -> pd.DataFrame:
    """Two turbines on one full 10-min time index, for analysis/turbine_comparison.py.

    Same layout as pywes.pairs.load_pair: the index "time" is the period END (UTC,
    start <= time <= end), columns ws, nacelle_pos (TRUE north), power and keep with
    suffix _A / _B. keep = 1 if the record is in the filtered file, has the full
    power setpoint and is not in an exclusion period; otherwise the signals are NaN.
    """
    grid = pd.date_range(start, end, freq="10min", name="time")
    frames = []
    for turb, tag in ((turb_a, "A"), (turb_b, "B")):
        d = load_turbine(turb)
        d = d[(d["setpoint"] >= RATED_KW) & ~in_exclusion_period(d.index)]
        d.index = d.index + pd.Timedelta("10min")            # period START -> END
        d = d[["ws", "nacelle_pos", "power"]].reindex(grid)
        d["keep"] = d["power"].notna().astype(int)
        frames.append(d.add_suffix(f"_{tag}"))
    df = pd.concat(frames, axis=1)
    df.attrs.update(turbine_A=turb_a, turbine_B=turb_b)
    return df


# ----------------------------------------------------------------------------
# Exclusion periods
# ----------------------------------------------------------------------------
def exclusion_periods() -> list[tuple[str, pd.Timestamp, pd.Timestamp]]:
    """(reason, start, end) of the periods to leave out, all turbines, 2023-2025.

    Times are the period START in UTC, end excluded. Sources: RES
    HOT_DY_exclusion_periods.yaml (curtailment), RES TuneUp configs, AeroUp dates.
    """
    first, last = f"{YEARS[0]}-01-01 00:00:00", f"{YEARS[-1] + 1}-01-01 00:00:00"
    periods = [("RES curtailment", p["start"], p["end"])
               for p in load_res_exclusion_periods(SAMPLE_DIR / "HOT_DY_exclusion_periods.yaml",
                                                   first, last)
               if p["group"] == "res_curtailment"]
    if EXCLUDE_AEROUP_ROLLOUT:
        periods.append(("AeroUp rollout", first, AEROUP_FINISHED))
    periods.append(("TuneUp works", *TUNEUP_WORKS))
    periods.append(("Dynamic Yaw", DYNAMIC_YAW_FIRST, last))
    return [(name, pd.Timestamp(start), pd.Timestamp(end)) for name, start, end in periods]


def in_exclusion_period(start_times) -> np.ndarray:
    """True for every record whose period START is inside an exclusion period."""
    t = pd.DatetimeIndex(start_times)
    out = np.zeros(len(t), dtype=bool)
    for _, start, end in exclusion_periods():
        out |= (t >= start) & (t < end)
    return out
