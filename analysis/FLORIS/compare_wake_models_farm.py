# -*- coding: utf-8 -*-
"""Compare the three wake models with the measured SCADA data for the selected pairs,
with ALL 21 turbines of the wind farm in the FLORIS model.

Same comparison as analysis/FLORIS/pair_models/compare_wake_models.py (same pairs, SCADA
records, filters, bins and figure style). The only difference is the model: there each
pair is modelled on its own, here the wakes of every turbine of the farm are included.

This script runs FLORIS itself (less than a minute). The wake model settings are read from
run_pair_jensen_jimenez.py, run_pair_turboparkgauss.py and run_pair_gauss_gch.py, so farm
runs and pair runs always use the same parameters. The measured records come from
        data/processed/pairs_2023_2025/pair_<A>_<B>_<dir>deg_pm<tol>.csv
    (made by scripts/select_pair_directions_2023_2025.py).

Power loss in this figure = 1 - P_B / P_A, for models and SCADA alike.
  * Models: A and B are two of the 21 turbines. Other turbines can also wake A or B, so
    P_A is not always the free-stream power. Flat ground, all turbines running.
  * SCADA: per direction bin 1 - sum(P_B) / sum(P_A), with a 95 % interval from a
    bootstrap over days (neighbouring 10-min records are not independent).
    Terrain, anemometer and power-curve differences between A and B also change
    P_B / P_A, so the SCADA loss need not be 0 outside the wake (it can be negative).
    The SCADA records are not checked for stopped turbines elsewhere in the farm.

SCADA records used: 2023-2025, power >= 25 kW and downtime = 0 s for A and B
(scripts/filter_scada_2023_2025.py), then the same filters as analysis/pair_selection.py:
  1. power setpoint >= 2300 kW for A and B (no reduced setpoint)
  2. not in an exclusion period (RES curtailment, AeroUp rollout, TuneUp works,
     Dynamic Yaw; see pywes.filtered_scada)
  3. |nacelle_A - nacelle_B| <= 20 deg (both turbines face the same way)
  4. |ws_A - WS| <= WS_TOL (upstream nacelle anemometer, not corrected to free stream)
  5. power_A > 50 kW (avoids dividing by ~0)
  Direction = A's nacelle position (northing corrected), as in pairs_2023_2025.
  Bins with fewer than MIN_N records are not drawn.
Wind speeds: one figure per pair and per wind speed in WS_LIST. The model at exactly WS
is compared with the SCADA records with |ws_A - WS| <= WS_TOL.

Output: results/figures/draft/floris_farm/compare_models_farm_2023_2025_ws<WS>_<A>_<B>.png
        data/processed/floris_farm/<model>_farm_sweep.csv   (FLORIS power of A and B)
        data/processed/floris_farm/compare_models_farm_scada_counts_2023_2025.csv

Run from the repository root:
    python analysis/FLORIS/compare_wake_models_farm.py
or open it in Spyder and run the cells.
"""

# %% Settings
import ast

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from pywes.filtered_scada import PERIOD_TAG, RATED_KW, in_exclusion_period
from pywes.floris_pairs import (PAIR_DATA_DIR, PAIRS, build_model, default_ti, inflow_sweep,
                                load_inputs)
from pywes.pairs import angle_diff
from pywes.paths import FIGURES_DIR, PROCESSED_DIR, ROOT_DIR

PAIRS_TO_PLOT = "all"   # "all", or a list such as ["T11-T14"]
WS_LIST = [8.0, 10.0, 12.0, 14.0, 16.0]   # wind speeds [m/s], one figure each
WS_TOL = 1.0            # SCADA records with |ws_A - WS| <= WS_TOL [m/s]
WD_STEP = 1.0           # FLORIS wind direction step [deg]
TI = None               # ambient TI [-]; None = value in hot_public.yaml
TAGS = ["jensen_jimenez", "turboparkgauss", "gauss_gch"]   # from run_pair_<tag>.py
LINESTYLES = ["-", "--", ":"]                              # one per model (readable without colour)
SAVE = True             # save each figure as PNG

SHOW_SCADA = True       # add the measured "SCADA (real)" curve
BIN_DEG = 2.0           # direction bin width for SCADA [deg]
MIN_N = 5              # min records per bin (as analysis/pair_selection.py)
N_BOOT = 500            # bootstrap samples for the 95 % interval
SEED = 1

# SCADA filters (as analysis/pair_selection.py)
SAME_DIR_TOL = 20.0     # max |nacelle_A - nacelle_B| [deg]
P_A_MIN_KW = 50.0       # min upstream power [kW]

OUT_DIR = PROCESSED_DIR / "floris_farm"
FIGURE_DIR = FIGURES_DIR / "draft" / "floris_farm"        # draft/ is git-ignored
RUN_SCRIPTS = ROOT_DIR / "analysis" / "FLORIS" / "pair_models"


# %% Functions
def read_wake_model(tag: str) -> tuple[str, dict]:
    """LABEL and WAKE of run_pair_<tag>.py, read without running that script."""
    tree = ast.parse((RUN_SCRIPTS / f"run_pair_{tag}.py").read_text(encoding="utf-8"))
    values = {node.targets[0].id: node.value for node in tree.body
              if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
    return ast.literal_eval(values["LABEL"]), ast.literal_eval(values["WAKE"])


def run_farm(tag: str, turbine: dict, layout: pd.DataFrame, ti: float) -> pd.DataFrame:
    """FLORIS run of the whole farm (all turbines in layout) in the window of every pair.

    Returns and saves one row per pair, direction and wind speed: power of A and B [kW]
    and p_ratio = P_B / P_A [-]. rel_dir = wd - window centre [deg].
    """
    label, wake = read_wake_model(tag)
    names = list(layout["Turbine Name"])
    fmodel = build_model(turbine, list(layout["x_utm"]), list(layout["y_utm"]), wake, f"{tag} farm")
    parts = []
    for turb_a, turb_b, wd_c, tol in PAIRS:
        res = inflow_sweep(wd_c, tol, WD_STEP, WS_LIST, ti)
        fmodel.set(wind_directions=res["wd"].to_numpy(), wind_speeds=res["ws"].to_numpy(),
                   turbulence_intensities=res["ti"].to_numpy())
        fmodel.run()
        power = fmodel.get_turbine_powers() / 1000.0          # kW, shape (n, 21)
        res.insert(0, "pair", f"{turb_a}-{turb_b}")
        res.insert(1, "rel_dir", angle_diff(res["wd"], wd_c))
        res["power_A_kW"] = power[:, names.index(turb_a)]
        res["power_B_kW"] = power[:, names.index(turb_b)]
        res["p_ratio"] = res["power_B_kW"] / res["power_A_kW"]
        parts.append(res)
    out = pd.concat(parts, ignore_index=True)
    out.insert(0, "wake_model", label)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_DIR / f"{tag}_farm_sweep.csv", index=False, float_format="%.5f")
    print(f"{label}: {len(out)} cases with {len(names)} turbines run")
    return out


def scada_records(turb_a: str, turb_b: str, wd_c: float, tol: float, ws: float) -> pd.DataFrame:
    """Measured records of the pair that pass the filters above, with the removals printed."""
    path = PAIR_DATA_DIR / f"pair_{turb_a}_{turb_b}_{wd_c:.0f}deg_pm{tol:.0f}.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: run scripts/select_pair_directions_2023_2025.py first.")
    d = pd.read_csv(path, parse_dates=["Timestamp"])
    steps = [
        (f"setpoint >= {RATED_KW:g} kW (A and B)", (d["setpoint_A"] >= RATED_KW) & (d["setpoint_B"] >= RATED_KW)),
        ("not in an exclusion period", ~in_exclusion_period(d["Timestamp"])),
        (f"|nacelle_A - nacelle_B| <= {SAME_DIR_TOL:g} deg",
         angle_diff(d["nacelle_pos_A"], d["nacelle_pos_B"]).abs() <= SAME_DIR_TOL),
        (f"ws_A in {ws:g} +/- {WS_TOL:g} m/s", (d["ws_A"] - ws).abs() <= WS_TOL),
        (f"power_A > {P_A_MIN_KW:g} kW", d["power_A"] > P_A_MIN_KW),
    ]
    keep = np.ones(len(d), dtype=bool)
    print(f"  SCADA {turb_a}-{turb_b}: {len(d)} records in {path.name}")
    for name, mask in steps:
        before = keep.sum()
        keep &= np.asarray(mask, dtype=bool)
        print(f"    {name:36s} {keep.sum():6d}  (removed {before - keep.sum()})")
    return d[keep].copy()


def binned_loss(rel_dir: pd.Series, p_a: pd.Series, p_b: pd.Series, timestamp: pd.Series,
                bootstrap: bool, tol: float) -> pd.DataFrame:
    """1 - sum(P_B) / sum(P_A) per direction bin [%].

    Columns: n, loss, lo, hi (95 % bootstrap interval over days; NaN without bootstrap).
    Index: every bin centre in -tol..+tol relative to the window centre [deg]; a bin
    with fewer than MIN_N records is NaN, so a plotted line breaks there instead of
    joining across it.
    """
    rng = np.random.default_rng(SEED)
    d = pd.DataFrame({"pa": np.asarray(p_a, float), "pb": np.asarray(p_b, float),
                      "day": pd.to_datetime(np.asarray(timestamp)).floor("D") if timestamp is not None else 0})
    d["centre"] = np.floor(np.asarray(rel_dir, float) / BIN_DEG) * BIN_DEG + BIN_DEG / 2.0
    rows = []
    for centre, g in d.groupby("centre"):
        if len(g) < MIN_N:
            continue
        loss = 100.0 * (1.0 - g["pb"].sum() / g["pa"].sum())
        lo = hi = np.nan
        if bootstrap:
            day = g.groupby("day")[["pa", "pb"]].sum().to_numpy()
            boot = day[rng.integers(0, len(day), (N_BOOT, len(day)))].sum(axis=1)
            lo, hi = 100.0 * (1.0 - np.percentile(boot[:, 1] / boot[:, 0], [97.5, 2.5]))
        rows.append((centre, len(g), loss, lo, hi))
    prof = pd.DataFrame(rows, columns=["centre", "n", "loss", "lo", "hi"]).set_index("centre")
    all_centres = np.arange(-tol + BIN_DEG / 2.0, tol, BIN_DEG)
    return prof.reindex(np.union1d(all_centres, prof.index.to_numpy()))


def model_curve(res: pd.DataFrame, pair: str, ws: float):
    """Model wind direction offsets [deg] and power loss 1 - P_B / P_A [%] of one pair at ws."""
    sel = res[(res["pair"] == pair) & np.isclose(res["ws"], ws)].sort_values("rel_dir")
    return sel["rel_dir"].to_numpy(), 100.0 * (1.0 - sel["p_ratio"].to_numpy())


# %% Run the three wake models with the whole farm
turbine, layout = load_inputs()
results = {tag: run_farm(tag, turbine, layout, default_ti() if TI is None else float(TI))
           for tag in TAGS}

windows = {f"{a}-{b}": (wd, tol) for a, b, wd, tol in PAIRS}
pairs = list(windows) if PAIRS_TO_PLOT == "all" else list(PAIRS_TO_PLOT)


# %% One figure per pair and wind speed: three wake models and the SCADA data
figs = {}
counts = []
for ws in WS_LIST:
    for pair in pairs:
        if pair not in windows:
            raise ValueError(f"unknown pair {pair!r}; known pairs: {list(windows)}")
        wd_c, tol = windows[pair]
        a, b = pair.split("-")
        print(f"\n{a} -> {b}, {ws:g} m/s")

        kept = None
        if SHOW_SCADA:
            kept = scada_records(a, b, wd_c, tol, ws)

        fig, ax = plt.subplots(figsize=(7, 4.6), layout="constrained")
        ax.axvspan(wd_c - tol, wd_c + tol, color="0.94", zorder=0)   # direction window
        ax.axvline(wd_c, color="0.5", ls="--", lw=0.8, zorder=1)     # pair alignment
        ax.axhline(0.0, color="0.5", lw=0.8, zorder=1)               # no loss

        for (tag, res), ls in zip(results.items(), LINESTYLES):
            x, y = model_curve(res, pair, ws)
            ax.plot(wd_c + x, y, ls=ls, lw=1.8, label=res["wake_model"].iloc[0], zorder=3)

        n_bins = 0
        if SHOW_SCADA:
            prof = binned_loss(kept["rel_dir"], kept["power_A"], kept["power_B"], kept["Timestamp"],
                               bootstrap=True, tol=tol)
            n_bins = int(prof["loss"].notna().sum())
            if n_bins == 0:
                msg = (f"no SCADA curve: no {BIN_DEG:g} deg bin with n >= {MIN_N}\n"
                       f"({len(kept)} records at {ws:g} +/- {WS_TOL:g} m/s in the window)")
                print("  " + msg.replace("\n", " "))
                ax.text(0.98, 0.95, msg, transform=ax.transAxes, ha="right", va="top", fontsize=8,
                        color="#6B6B6B")
            else:
                x = wd_c + prof.index.to_numpy()
                ax.fill_between(x, prof["lo"], prof["hi"], color="0.2", alpha=0.18, lw=0, zorder=2,
                                label="SCADA 95 % interval (bootstrap over days)")
                ax.plot(x, prof["loss"], color="k", marker="o", ms=4, lw=1, zorder=4,
                        label=f"SCADA (real): {int(prof['n'].sum())} of {len(kept)} records, "
                              f"{n_bins} bins of {BIN_DEG:g} deg with n >= {MIN_N}")
                print(f"  SCADA curve: {n_bins} bins of {BIN_DEG:g} deg with >= {MIN_N} records; "
                      f"max loss {prof['loss'].max():.1f} % at {wd_c + prof['loss'].idxmax():g} deg")
            counts.append({"pair": pair, "ws": ws, "ws_tol": WS_TOL,
                           "records_after_filters": len(kept), "bins_drawn": n_bins,
                           "bins_total": len(prof), "min_n": MIN_N, "bin_deg": BIN_DEG})

        lo_x, hi_x = wd_c - 30.0, wd_c + 30.0
        ax.set_xlim(lo_x, hi_x)
        ax.set_xticks(np.arange(np.ceil(lo_x / 30.0) * 30.0, hi_x + 1e-9, 30.0))             # 30 deg ticks
        ax.set_xticks(np.arange(np.ceil(lo_x / 10.0) * 10.0, hi_x + 1e-9, 10.0), minor=True)
        ax.grid(which="major", alpha=0.35)
        ax.grid(which="minor", alpha=0.12)
        ax.set(xlabel=f"Wind direction (nacelle position of {a}) [deg]",
               ylabel=f"Power loss of {b}, 1 - P_{b} / P_{a} [%]",
               title=f"{a} -> {b}: whole-farm models {ws:g} m/s, SCADA {ws:g} +/- {WS_TOL:g} m/s")
        if ax.get_legend_handles_labels()[0]:
            fig.legend(loc="outside lower center", ncols=2, fontsize=8, frameon=False)

        if SAVE:
            FIGURE_DIR.mkdir(parents=True, exist_ok=True)
            path = FIGURE_DIR / f"compare_models_farm_{PERIOD_TAG}_ws{ws:g}_{a}_{b}.png"
            fig.savefig(path, dpi=150)
            print(f"  saved figure -> {path}")
        figs[(pair, ws)] = fig

# %% SCADA records and drawn bins per pair and wind speed
if counts:
    counts = pd.DataFrame(counts)
    print("\n" + counts.to_string(index=False))
    if SAVE:
        counts_path = OUT_DIR / f"compare_models_farm_scada_counts_{PERIOD_TAG}.csv"
        counts.to_csv(counts_path, index=False)
        print(f"saved -> {counts_path}")
