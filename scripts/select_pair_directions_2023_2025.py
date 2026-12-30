# -*- coding: utf-8 -*-
"""Select the 10-min records of each turbine pair inside its wind-direction window.

Input : data/processed/HillOfTowie_<year>_filtered_SCADA/  (2023, 2024, 2025)
        made by scripts/filter_scada_2023_2025.py: power >= 25 kW, downtime = 0 s
Output: data/processed/pairs_2023_2025/
        pair_<A>_<B>_<dir>deg_pm<tol>.csv        one row per kept 10-min record
        pair_selection_report_2023_2025.csv     records removed by each step, per pair

Steps for every pair (A = upstream, B = downstream):
  1. join A and B on Timestamp; keep timestamps that exist in both files
     (both turbines passed the filters above)
  2. keep records whose wind direction is within dir +/- tol [deg]
     (direction = A's "Nacelle position corrected (deg)" by default, see
     DIRECTION_SOURCE)

Nothing else is filtered here. Records with a reduced power setpoint and records
in an exclusion period (RES curtailment, AeroUp rollout, TuneUp works, Dynamic Yaw)
are still in the output; analysis scripts remove them. The script prints how many.

Directions: meteorological convention, deg, from north.
Run from the repo root:  python scripts/select_pair_directions_2023_2025.py
"""

import numpy as np
import pandas as pd

from pywes.filtered_scada import PERIOD_TAG, RATED_KW, in_exclusion_period, load_turbine
from pywes.pairs import angle_diff, sequential_filter
from pywes.paths import PROCESSED_DIR, SAMPLE_DIR

# %% Settings
OUT_DIR = PROCESSED_DIR / f"pairs_{PERIOD_TAG}"

# (upstream A, downstream B, wake direction [deg], half-width [deg])
PAIRS = [
    ("T11", "T14", 238.0, 20.0),
    ("T03", "T07", 209.0, 20.0),
    ("T06", "T10", 184.0, 20.0),
]

# Which wind direction decides the window:
#   "upstream"   - nacelle position of A (free stream; default)
#   "downstream" - nacelle position of B
#   "mean"       - circular mean of A and B
DIRECTION_SOURCE = "upstream"


# %% Functions
def pair_direction(df: pd.DataFrame, source: str) -> pd.Series:
    """Wind direction [deg, 0-360) used for the window."""
    if source == "upstream":
        return df["nacelle_pos_A"] % 360.0
    if source == "downstream":
        return df["nacelle_pos_B"] % 360.0
    if source == "mean":
        a, b = np.radians(df["nacelle_pos_A"]), np.radians(df["nacelle_pos_B"])
        return np.degrees(np.arctan2(np.sin(a) + np.sin(b), np.cos(a) + np.cos(b))) % 360.0
    raise ValueError(f"unknown DIRECTION_SOURCE: {source!r}")


def select_pair(turb_a: str, turb_b: str, wd_deg: float, tol_deg: float,
                source: str = DIRECTION_SOURCE) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Records of the pair inside wd_deg +/- tol_deg, and the report of removed records.

    Columns: <signal>_A, <signal>_B (as pywes.pairs), wd_pair [deg] (direction
    used for the window) and rel_dir = wd_pair - wd_deg [deg, -180..180).
    """
    a = load_turbine(turb_a).add_suffix("_A")
    b = load_turbine(turb_b).add_suffix("_B")
    df = a.join(b, how="outer")
    df.index.name = "Timestamp"

    both = df["power_A"].notna() & df["power_B"].notna()
    df["wd_pair"] = pair_direction(df, source)
    df["rel_dir"] = angle_diff(df["wd_pair"], wd_deg)

    steps = [
        ("timestamp in both turbine files", both),
        (f"{source} direction in {wd_deg:g} +/- {tol_deg:g} deg", df["rel_dir"].abs() <= tol_deg),
    ]
    keep, report = sequential_filter(steps, len(df))
    report.insert(0, "pair", f"{turb_a}-{turb_b}")
    return df[keep].copy(), report


def layout_bearing(turb_a: str, turb_b: str) -> float:
    """Wind direction [deg] that puts B straight behind A, from the turbine metadata."""
    meta = pd.read_csv(SAMPLE_DIR / "Hill_of_Towie_turbine_metadata.csv",
                       encoding="utf-8-sig").set_index("Turbine Name")
    lat0 = np.radians(meta["Latitude"].mean())
    dx = np.radians(meta.loc[turb_a, "Longitude"] - meta.loc[turb_b, "Longitude"]) * np.cos(lat0)
    dy = np.radians(meta.loc[turb_a, "Latitude"] - meta.loc[turb_b, "Latitude"])
    return float(np.degrees(np.arctan2(dx, dy)) % 360.0)


def flag_counts(df: pd.DataFrame) -> dict:
    """How many kept records carry each flag (for information; nothing is removed)."""
    out = {}
    for tag in ("A", "B"):
        out[f"setpoint_{tag} < {RATED_KW:g} kW"] = int((df[f"setpoint_{tag}"] < RATED_KW).sum())
    out["in an exclusion period"] = int(in_exclusion_period(df.index).sum())
    return out


# %% Run
if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    reports = []
    for turb_a, turb_b, wd_deg, tol_deg in PAIRS:
        sel, report = select_pair(turb_a, turb_b, wd_deg, tol_deg)
        reports.append(report)

        out_path = OUT_DIR / f"pair_{turb_a}_{turb_b}_{wd_deg:.0f}deg_pm{tol_deg:.0f}.csv"
        sel.to_csv(out_path, float_format="%.4f")

        print(f"\n=== {turb_a} -> {turb_b}: {wd_deg:g} +/- {tol_deg:g} deg "
              f"(layout bearing {layout_bearing(turb_a, turb_b):.1f} deg)")
        print(report[["step", "filter", "removed", "remaining"]].to_string(index=False))
        print(f"kept {len(sel)} records, {sel.index.min()} to {sel.index.max()} -> {out_path.name}")
        print("flags in kept records (not removed):", flag_counts(sel))

    report_all = pd.concat(reports, ignore_index=True)
    report_all.to_csv(OUT_DIR / f"pair_selection_report_{PERIOD_TAG}.csv", index=False, float_format="%.2f")
    print(f"\nReport: {OUT_DIR / f'pair_selection_report_{PERIOD_TAG}.csv'}")
