# -*- coding: utf-8 -*-
"""Compare the three wake models with each other and with the measured SCADA data:
power loss of the downstream turbine against wind direction, one figure per pair.

Runs no FLORIS. It reads
  * the results that the three scripts in this folder saved:
        data/processed/floris_pairs/jensen_jimenez_<mode>.csv
        data/processed/floris_pairs/turboparkgauss_<mode>.csv
        data/processed/floris_pairs/gauss_gch_<mode>.csv
    (run run_pair_jensen_jimenez.py, run_pair_turboparkgauss.py and
    run_pair_gauss_gch.py first, all with the same MODE);
  * the measured records of each pair, for the "SCADA (real)" curve:
        data/processed/pairs_2025/pair_<A>_<B>_<dir>deg_pm<tol>.csv
    (made by scripts/select_pair_directions_2025.py).

Power loss in this figure = 1 - P_B / P_A, for models and SCADA alike.
  * Models: in the flat two-turbine model A gets the free stream, so P_A equals
    P_B,free and this is the same as 1 - P_B / P_B,free in the run scripts' plots.
  * SCADA: there is no measured "free" B, so the upstream turbine A is the
    reference. Per direction bin: 1 - sum(P_B) / sum(P_A) (ratio of sums, as
    ratio_profile in analysis/pair_selection.py), with a 95 % interval from a
    bootstrap over days (neighbouring 10-min records are not independent).
    Terrain, anemometer and power-curve differences between A and B also change
    P_B / P_A, so the SCADA loss need not be 0 outside the wake (it can be
    negative); the models assume identical turbines on flat ground.

SCADA records used (same filters as analysis/pair_selection.py, Step 3):
  1. downtime = 0 s for A and B
  2. power setpoint >= 2300 kW for A and B (no reduced setpoint)
  3. power > 0 kW for A and B (no idling)
  4. not in an exclusion period (RES curtailment days, Dynamic Yaw tests)
  5. |nacelle_A - nacelle_B| <= 20 deg (both turbines face the same way)
  6. |ws_A - WS| <= WS_TOL (upstream nacelle anemometer, not corrected to free stream)
  7. power_A > 50 kW (avoids dividing by ~0)
  Direction = A's nacelle position (northing corrected), as in pairs_2025.
  Bins with fewer than MIN_N records are not drawn.
With MODE = "scada" the model curves use exactly the same records and bins.

Wind speeds: one figure per pair and per wind speed in WS_LIST. The model at
WS (sweep: exactly WS; scada: the same records as SCADA) is compared with the
SCADA records with |ws_A - WS| <= WS_TOL. Where no direction bin has MIN_N
records, the figure says so and has no SCADA curve (few records at high wind:
see data/processed/floris_pairs/compare_models_scada_counts_<mode>.csv).
Above rated wind (about 13 m/s) both turbines often run at 2300 kW, so the
loss falls towards 0.

Output: results/figures/draft/floris_pairs/compare_models_<mode>_ws<WS>_<A>_<B>.png
        data/processed/floris_pairs/compare_models_scada_counts_<mode>.csv

Run from the repository root:
    python analysis/FLORIS/pair_models/compare_wake_models.py
or open it in Spyder and run the cells.
"""

# %% Settings
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from pywes.floris_pairs import FIGURE_DIR, OUT_DIR, PAIR_DATA_DIR, PAIRS
from pywes.pairs import angle_diff

PAIRS_TO_PLOT = "all"   # "all", or a list such as ["T11-T14"]
WS_LIST = [6.0, 8.0, 10.0, 12.0, 14.0]   # wind speeds [m/s], one figure each;
                                          # in sweep mode each must be in the scripts' WIND_SPEEDS
WS_TOL = 1.0            # SCADA records (and scada-mode model rows) with |ws_A - WS| <= WS_TOL [m/s]
MODE = "sweep"          # same MODE as when the three scripts were run: "sweep" or "scada"
TAGS = ["jensen_jimenez", "turboparkgauss", "gauss_gch"]   # output names of the three scripts
LINESTYLES = ["-", "--", ":"]                              # one per model (readable without colour)
SAVE = True             # save each figure as PNG

SHOW_SCADA = True       # add the measured "SCADA (real)" curve
BIN_DEG = 2.0           # direction bin width for SCADA (and scada-mode models) [deg]
MIN_N = 20              # min records per bin (as analysis/pair_selection.py)
N_BOOT = 500            # bootstrap samples for the 95 % interval
SEED = 1

# SCADA filters (as analysis/pair_selection.py)
RATED_KW = 2300.0       # normal power setpoint [kW]
SAME_DIR_TOL = 20.0     # max |nacelle_A - nacelle_B| [deg]
P_A_MIN_KW = 50.0       # min upstream power [kW]
# Period START, UTC, end excluded (RES HOT_DY_exclusion_periods.yaml, ROADMAP section 3);
# the Timestamp in pairs_2025 is the START of the 10-min period.
EXCLUDE = [("2025-05-26 00:00", "2025-05-27 00:00"),      # RES curtailment
           ("2025-06-03 00:00", "2025-06-05 00:00"),      # RES curtailment
           ("2025-10-28 13:00", "2026-01-01 00:00")]      # Dynamic Yaw tests


# %% Functions
def scada_records(turb_a: str, turb_b: str, wd_c: float, tol: float, ws: float) -> pd.DataFrame:
    """Measured records of the pair that pass the filters above, with the removals printed."""
    path = PAIR_DATA_DIR / f"pair_{turb_a}_{turb_b}_{wd_c:.0f}deg_pm{tol:.0f}.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: run scripts/select_pair_directions_2025.py first.")
    d = pd.read_csv(path, parse_dates=["Timestamp"])
    excluded = np.zeros(len(d), dtype=bool)
    for start, end in EXCLUDE:
        excluded |= ((d["Timestamp"] >= start) & (d["Timestamp"] < end)).to_numpy()
    steps = [
        ("downtime = 0 s (A and B)", (d["downtime_s_A"] == 0) & (d["downtime_s_B"] == 0)),
        (f"setpoint >= {RATED_KW:g} kW (A and B)", (d["setpoint_A"] >= RATED_KW) & (d["setpoint_B"] >= RATED_KW)),
        ("power > 0 kW (A and B)", (d["power_A"] > 0) & (d["power_B"] > 0)),
        ("not in an exclusion period", ~excluded),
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


def model_curve(res: pd.DataFrame, pair: str, kept: pd.DataFrame | None, tol: float, ws: float):
    """Model wind direction offsets [deg] and power loss 1 - P_B / P_A [%] of one pair at ws."""
    res = res[res["pair"] == pair]
    if MODE == "sweep":
        sel = res[np.isclose(res["ws"], ws)].sort_values("rel_dir")
        if sel.empty:
            return None, None, 0
        return sel["rel_dir"].to_numpy(), 100.0 * (1.0 - sel["p_ratio"].to_numpy()), len(sel)
    # scada mode: the same records as the SCADA curve (matched on Timestamp), same bins
    sel = res.merge(kept[["Timestamp"]], on="Timestamp", how="inner")
    if len(sel) != len(kept):
        print(f"    note: {len(kept) - len(sel)} SCADA records have no model row")
    prof = binned_loss(sel["rel_dir"], sel["power_A_kW"], sel["power_B_kW"], None, bootstrap=False, tol=tol)
    return prof.index.to_numpy(), prof["loss"].to_numpy(), len(sel)


# %% Load the saved results of the three wake models
results = {}
for tag in TAGS:
    path = OUT_DIR / f"{tag}_{MODE}.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: run the {tag} script with MODE = '{MODE}' first.")
    results[tag] = pd.read_csv(path, parse_dates=["Timestamp"]) if MODE == "scada" else pd.read_csv(path)
    print(f"{tag}: {len(results[tag])} rows from {path.name}")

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
        if SHOW_SCADA or MODE == "scada":
            kept = scada_records(a, b, wd_c, tol, ws)

        fig, ax = plt.subplots(figsize=(7, 4.6), layout="constrained")
        ax.axvspan(wd_c - tol, wd_c + tol, color="0.94", zorder=0)   # direction window
        ax.axvline(wd_c, color="0.5", ls="--", lw=0.8, zorder=1)     # pair alignment
        ax.axhline(0.0, color="0.5", lw=0.8, zorder=1)               # no loss

        for (tag, res), ls in zip(results.items(), LINESTYLES):
            x, y, n = model_curve(res, pair, kept, tol, ws)
            if n == 0:
                if MODE == "sweep":
                    raise ValueError(f"{tag}: no sweep results for {pair} at {ws:g} m/s; add it to "
                                     f"WIND_SPEEDS in the run script and run it again")
                print(f"  {tag}: no model rows on the SCADA records at {ws:g} m/s")
                continue
            label = res["wake_model"].iloc[0]
            marker = "." if MODE == "scada" else None   # scada: a lone bin stays visible
            ax.plot(wd_c + x, y, ls=ls, lw=1.8, marker=marker, label=label, zorder=3)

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
        inflow = (f"model {ws:g} m/s, SCADA {ws:g} +/- {WS_TOL:g} m/s" if MODE == "sweep"
                  else f"{ws:g} +/- {WS_TOL:g} m/s, model on the SCADA records")
        ax.set(xlabel=f"Wind direction (nacelle position of {a}) [deg]",
               ylabel=f"Power loss of {b}, 1 - P_{b} / P_{a} [%]",
               title=f"{a} -> {b}: wake models vs SCADA, {inflow}")
        if ax.get_legend_handles_labels()[0]:
            fig.legend(loc="outside lower center", ncols=2, fontsize=8, frameon=False)

        if SAVE:
            FIGURE_DIR.mkdir(parents=True, exist_ok=True)
            path = FIGURE_DIR / f"compare_models_{MODE}_ws{ws:g}_{a}_{b}.png"
            fig.savefig(path, dpi=150)
            print(f"  saved figure -> {path}")
        figs[(pair, ws)] = fig

# %% SCADA records and drawn bins per pair and wind speed
if counts:
    counts = pd.DataFrame(counts)
    print("\n" + counts.to_string(index=False))
    if SAVE:
        counts_path = OUT_DIR / f"compare_models_scada_counts_{MODE}.csv"
        counts.to_csv(counts_path, index=False)
        print(f"saved -> {counts_path}")
