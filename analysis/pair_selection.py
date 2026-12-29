"""Step 3: find isolated turbine pairs and count the usable 2025 records per pair.

Input : data/processed/HillOfTowie_2025_cleaned_SCADA/TXX_2025_cleaned_SCADA.csv
        data/processed/turbine_layout_utm.csv
Output: results/figures/draft/pair_selection/
            pair_availability_2025.csv   one row per isolated pair (<= MAX_PAIR_D)
            pair_power_ratio_2025.png    P_B / P_A against wind direction

Notes on the input files
- "Timestamp" is the START of the 10-min period (UTC). The raw SCADA and
  scada_clean_core_2024_2025.nc use the END: add 10 min before joining them.
- The files still hold downtime, idling, reduced-setpoint and Dynamic Yaw
  records. They are removed here.
- The "Curtailed" column is NOT used: it is True for normal operation above
  about 12.2 m/s and False for most records with a reduced power setpoint.
"""

# %% Imports and settings
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from pywes.pairs import angle_diff, pair_geometry
from pywes.paths import FIGURES_DIR, PROCESSED_DIR

SCADA_DIR = PROCESSED_DIR / "HillOfTowie_2025_cleaned_SCADA"
LAYOUT_CSV = PROCESSED_DIR / "turbine_layout_utm.csv"
OUT_DIR = FIGURES_DIR / "draft" / "pair_selection"

ROTOR_D = 82.0             # [m]
RATED_KW = 2300            # normal power setpoint [kW]
MAX_PAIR_D = 8.0           # longest pair spacing [D]
MAX_WAKE_D = 20.0          # wakes older than this are ignored (IEC 61400-12-1) [D]
DIR_TOL = 10.0             # direction window around the alignment [deg]
SAME_DIR_TOL = 20.0        # max |nacelle_A - nacelle_B| [deg]
WS_COUNT = (4.0, 12.0)     # wind speed range for the counts [m/s]
WS_RATIO = (5.0, 11.0)     # wind speed range for the power ratio [m/s]
MIN_N = 20                 # min records per direction bin in the plot

# Period START, UTC, end excluded (RES HOT_DY_exclusion_periods.yaml, ROADMAP section 3)
EXCLUDE = [("2025-05-26 00:00", "2025-05-27 00:00"),      # RES curtailment
           ("2025-06-03 00:00", "2025-06-05 00:00"),      # RES curtailment
           ("2025-10-28 13:00", "2026-01-01 00:00")]      # Dynamic Yaw tests

SEASON = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
          6: "summer", 7: "summer", 8: "summer", 9: "fall", 10: "fall", 11: "fall"}

# Pairs in the figure: (A upstream, B downstream, note, colour)
PLOT_PAIRS = [("T11", "T14", "selected", "#1F5FA8"), ("T03", "T07", "selected", "#1F5FA8"),
              ("T06", "T10", "selected", "#1F5FA8"), ("T02", "T05", "backup", "#6B6B6B"),
              ("T03", "T04", "backup", "#6B6B6B"), ("T16", "T17", "not usable", "#B5482A")]

# %% Load and filter
layout = pd.read_csv(LAYOUT_CSV)
turbines = list(layout["Turbine Name"])

frames = []
for t in turbines:
    d = pd.read_csv(SCADA_DIR / f"{t}_2025_cleaned_SCADA.csv")
    d.columns = ["time", "power", "ws", "nacelle", "setpoint", "downtime", "curtailed_flag"]
    d["time"] = pd.to_datetime(d["time"], format="%d-%m-%Y %H:%M")
    frames.append(d.assign(turbine=t))
scada = pd.concat(frames, ignore_index=True)

excluded = np.zeros(len(scada), bool)
for start, end in EXCLUDE:
    excluded |= ((scada["time"] >= start) & (scada["time"] < end)).to_numpy()

keep = np.ones(len(scada), bool)
print(f"{'records in the files':42s} {len(scada):9d}")
for name, mask in [("downtime = 0 s", scada["downtime"] == 0),
                   (f"power setpoint >= {RATED_KW} kW", scada["setpoint"] >= RATED_KW),
                   ("power > 0 kW", scada["power"] > 0),
                   ("not in an exclusion period", ~excluded)]:
    before = keep.sum()
    keep &= np.asarray(mask)
    print(f"{name:42s} {keep.sum():9d}  (removed {before - keep.sum()})")
scada["keep"] = keep

wide = {c: scada.pivot(index="time", columns="turbine", values=c) for c in ("power", "ws", "nacelle", "keep")}
wide["keep"] = wide["keep"].fillna(False).astype(bool)


# %% Third-turbine check
def disturbed_half_width(dist_d):
    """Half width [deg] of the disturbed sector behind a turbine, IEC 61400-12-1 Annex A."""
    return (1.3 * np.degrees(np.arctan(2.5 / dist_d + 0.15)) + 10.0) / 2.0


def free_window(a, b):
    """Directions [deg, relative to the alignment] where neither A nor B stands in the
    disturbed sector of a third turbine. (nan, nan) if the alignment itself is disturbed."""
    align = pair_geometry(layout, a, b, ROTOR_D)["align_dir_deg"]
    lo, hi = -90.0, 90.0
    for target in (a, b):
        for other in turbines:
            if other in (a, b):
                continue
            geo = pair_geometry(layout, other, target, ROTOR_D)
            if geo["spacing_D"] > MAX_WAKE_D:
                continue
            rel = angle_diff(geo["align_dir_deg"], align)
            half = disturbed_half_width(geo["spacing_D"])
            if abs(rel) <= half:
                return np.nan, np.nan
            if rel > 0:
                hi = min(hi, rel - half)
            else:
                lo = max(lo, rel + half)
    return lo, hi


# %% Usable records per pair
def both_ok(a, b, ws_range):
    """Both turbines kept, facing the same way, and A inside the wind speed range."""
    return (wide["keep"][a] & wide["keep"][b] & wide["ws"][a].between(*ws_range)
            & (angle_diff(wide["nacelle"][a], wide["nacelle"][b]).abs() <= SAME_DIR_TOL))


rows = []
for a in turbines:
    for b in turbines:
        if a == b:
            continue
        geo = pair_geometry(layout, a, b, ROTOR_D)
        lo, hi = free_window(a, b)
        asked = (a, b) in [(p[0], p[1]) for p in PLOT_PAIRS]
        if geo["spacing_D"] > MAX_PAIR_D or (np.isnan(lo) and not asked):
            continue
        aligned = angle_diff(wide["nacelle"][a], geo["align_dir_deg"]).abs() <= DIR_TOL
        t = wide["ws"].index[both_ok(a, b, WS_COUNT) & aligned]
        season = pd.Series(t.month).map(SEASON).value_counts()
        hour = pd.Series(t.hour).value_counts().reindex(range(24), fill_value=0)
        rows.append({"pair": f"{a}-{b}", "align_dir_deg": round(geo["align_dir_deg"], 1),
                     "spacing_D": round(geo["spacing_D"], 1), "dz_hub_m": round(geo["dz_hub_m"], 1),
                     "free_from_deg": round(lo, 1), "free_to_deg": round(hi, 1),
                     "n_both_usable": int((wide["keep"][a] & wide["keep"][b]).sum()),
                     "n_aligned": len(t),
                     **{f"n_{s}": int(season.get(s, 0)) for s in ("winter", "spring", "summer", "fall")},
                     "n_hour_min": int(hour.min()), "n_hour_max": int(hour.max())})
table = pd.DataFrame(rows).sort_values("n_aligned", ascending=False)
OUT_DIR.mkdir(parents=True, exist_ok=True)
table.to_csv(OUT_DIR / "pair_availability_2025.csv", index=False)
print(table.to_string(index=False))


# %% Power ratio against direction
def ratio_profile(a, b, width=5.0, n_boot=500, seed=1):
    """Sum(P_B) / Sum(P_A) per direction bin with a 95 % interval (bootstrap over days,
    because neighbouring 10-min records are not independent)."""
    rng = np.random.default_rng(seed)
    ok = both_ok(a, b, WS_RATIO) & (wide["power"][a] > 50)
    d = pd.DataFrame({"dir": wide["nacelle"][a][ok] % 360, "pa": wide["power"][a][ok],
                      "pb": wide["power"][b][ok]})
    d["centre"] = np.floor(d["dir"] / width) * width + width / 2
    out = []
    for centre, g in d.groupby("centre"):
        if len(g) < MIN_N:
            continue
        day = g.groupby(g.index.floor("D"))[["pa", "pb"]].sum().to_numpy()
        boot = day[rng.integers(0, len(day), (n_boot, len(day)))].sum(axis=1)
        q = np.percentile(boot[:, 1] / boot[:, 0], [2.5, 97.5])
        out.append((centre, len(g), day[:, 1].sum() / day[:, 0].sum(), *q))
    prof = pd.DataFrame(out, columns=["dir", "n", "ratio", "lo", "hi"]).set_index("dir")
    return prof.reindex(np.arange(width / 2, 360, width))


plt.rcParams.update({"font.size": 11, "axes.titlesize": 11, "axes.labelsize": 11,
                     "xtick.labelsize": 9, "ytick.labelsize": 9,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.titlelocation": "left"})
fig, axes = plt.subplots(2, 3, figsize=(11, 6), sharex=True, sharey=True, layout="constrained")
for ax, (a, b, note, colour) in zip(axes.flat, PLOT_PAIRS):
    prof = ratio_profile(a, b)
    align = pair_geometry(layout, a, b, ROTOR_D)["align_dir_deg"]
    ax.axvspan(align - DIR_TOL, align + DIR_TOL, color="#F2D9A0", lw=0)
    ax.axhline(1, color="#9A9A9A", lw=0.8)
    ax.fill_between(prof.index, prof["lo"], prof["hi"], color=colour, alpha=0.25, lw=0)
    ax.plot(prof.index, prof["ratio"], color=colour, lw=1.4, marker="o", ms=2.5)
    ax.set_title(f"{a} → {b}, {align:.0f}° ({note})")
    ax.set(xlim=(0, 360), ylim=(0.35, 2.6), xticks=range(0, 361, 30))
    ax.tick_params(axis="x", rotation=90)
    ax.grid(axis="y", color="#E6E6E6", lw=0.6)
    ax.set_axisbelow(True)
fig.supxlabel("Wind direction from the nacelle position of A (deg, true north)", fontsize=11)
fig.supylabel("Power ratio B / A", fontsize=11)
fig.savefig(OUT_DIR / "pair_power_ratio_2025.png", dpi=200)
