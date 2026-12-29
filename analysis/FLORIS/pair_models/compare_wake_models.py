# -*- coding: utf-8 -*-
"""Compare the three wake models: power loss of the downstream turbine against
wind direction, one figure per pair, all models in each figure.

Runs no FLORIS. It reads the results that the three scripts in this folder saved:
    data/processed/floris_pairs/jensen_jimenez_<mode>.csv
    data/processed/floris_pairs/turboparkgauss_<mode>.csv
    data/processed/floris_pairs/gauss_gch_<mode>.csv
so run run_pair_jensen_jimenez.py, run_pair_turboparkgauss.py and
run_pair_gauss_gch.py first, all with the same MODE.

Power loss = 1 - P_B / P_B,free (FLORIS wake loss of the downstream turbine B).

Output: results/figures/draft/floris_pairs/compare_models_<mode>_ws<WS>_<A>_<B>.png

Run from the repository root:
    python analysis/FLORIS/pair_models/compare_wake_models.py
or open it in Spyder and run the cells.
"""

# %% Settings
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from pywes.floris_pairs import FIGURE_DIR, OUT_DIR, PAIRS

PAIRS_TO_PLOT = "all"   # "all", or a list such as ["T11-T14"]
WS = 8.0                # wind speed [m/s]; in sweep mode it must be in the scripts' WIND_SPEEDS
MODE = "sweep"          # same MODE as when the three scripts were run: "sweep" or "scada"
WS_TOL = 0.5            # scada mode only: records with |ws - WS| <= WS_TOL [m/s]
TAGS = ["jensen_jimenez", "turboparkgauss", "gauss_gch"]   # output names of the three scripts
SAVE = True             # save each figure as PNG


# %% Load the saved results of the three wake models
results = {}
for tag in TAGS:
    path = OUT_DIR / f"{tag}_{MODE}.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: run the {tag} script with MODE = '{MODE}' first.")
    results[tag] = pd.read_csv(path)
    print(f"{tag}: {len(results[tag])} rows from {path.name}")

windows = {f"{a}-{b}": (wd, tol) for a, b, wd, tol in PAIRS}
pairs = list(windows) if PAIRS_TO_PLOT == "all" else list(PAIRS_TO_PLOT)


def loss_curve(res: pd.DataFrame, pair: str, wd_c: float):
    """Wind direction [deg] and downstream power loss [%] of one pair at WS."""
    res = res[res["pair"] == pair]
    if MODE == "sweep":
        sel = res[np.isclose(res["ws"], WS)].sort_values("rel_dir")
        x, y = wd_c + sel["rel_dir"].to_numpy(), 100.0 * sel["wake_loss_B"].to_numpy()
    else:                                                   # scada: mean per 1 deg bin
        sel = res[(res["ws"] - WS).abs() <= WS_TOL]
        binned = sel.groupby(sel["rel_dir"].round())["wake_loss_B"].mean()
        x, y = wd_c + binned.index.to_numpy(), 100.0 * binned.to_numpy()
    return x, y, len(sel)


# %% One figure per pair, all wake models in each figure
figs = {}
for pair in pairs:
    if pair not in windows:
        raise ValueError(f"unknown pair {pair!r}; known pairs: {list(windows)}")
    wd_c, tol = windows[pair]
    a, b = pair.split("-")

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.axvspan(wd_c - tol, wd_c + tol, color="0.92", zorder=0)   # direction window
    ax.axvline(wd_c, color="0.4", ls="--", lw=0.8)               # pair alignment
    for tag, res in results.items():
        x, y, n = loss_curve(res, pair, wd_c)
        if n == 0:
            raise ValueError(f"{tag}: no {MODE} results for {pair} at {WS:g} m/s")
        label = res["wake_model"].iloc[0] + (f" (n = {n})" if MODE == "scada" else "")
        style = dict(marker="o", ms=3, lw=1) if MODE == "scada" else dict(lw=1.8)
        ax.plot(x, y, label=label, **style)

    lo, hi = wd_c - 30.0, wd_c + 30.0
    ax.set_xlim(lo, hi)
    ax.set_xticks(np.arange(np.ceil(lo / 30.0) * 30.0, hi + 1e-9, 30.0))             # 30 deg ticks
    ax.set_xticks(np.arange(np.ceil(lo / 10.0) * 10.0, hi + 1e-9, 10.0), minor=True)
    ax.grid(which="major", alpha=0.35)
    ax.grid(which="minor", alpha=0.12)
    ax.set_ylim(bottom=0.0)
    inflow = f"{WS:g} +/- {WS_TOL:g} m/s, SCADA inflow" if MODE == "scada" else f"{WS:g} m/s"
    ax.set(xlabel="Wind direction [deg]", ylabel=f"Power loss of {b} [%]",
           title=f"{a} -> {b}: wake models at {inflow}")
    ax.legend(title="Wake model", fontsize=8)
    fig.tight_layout()

    if SAVE:
        FIGURE_DIR.mkdir(parents=True, exist_ok=True)
        path = FIGURE_DIR / f"compare_models_{MODE}_ws{WS:g}_{a}_{b}.png"
        fig.savefig(path, dpi=150)
        print(f"Saved figure -> {path}")
    figs[pair] = fig
