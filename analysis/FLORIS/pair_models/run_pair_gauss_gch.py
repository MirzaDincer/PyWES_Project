# -*- coding: utf-8 -*-
"""FLORIS pair runs - Gauss / GCH.

Models the three isolated pairs T11 -> T14, T03 -> T07 and T06 -> T10, each on
its own (two-turbine layout, no other turbines of the farm). Turbine, layout,
solver and flow-field settings come from the repository (see
src/pywes/floris_pairs.py); this file only sets the wake model and the inflow.

Wake model: velocity deficit Gauss, deflection Gauss, turbulence
            Crespo-Hernandez, combination sosfs, with the GCH add-ons
            (secondary steering, yaw-added recovery, transverse velocities).
Parameters: FLORIS v4 defaults, as in FLORIS examples/inputs/gch.yaml (FLORIS 4.7).
The GCH add-ons only change results with yaw; all yaw angles are 0 here.

Run from the repository root (after `pip install -e .`):
    python analysis/FLORIS/pair_models/run_pair_gauss_gch.py
or open it in Spyder and run the cells.

Output: data/processed/floris_pairs/gauss_gch_<mode>.csv, one row per case with
    pair, rel_dir, wd [deg], ws [m/s], ti [-], power_A_kW, power_B_kW,
    power_B_free_kW, p_ratio = P_B / P_A [-], wake_loss_B = 1 - P_B / P_B,free [-]
    (mode "scada" also: Timestamp, power_A_scada_kW, power_B_scada_kW).
Figures (one per pair) -> results/figures/draft/floris_pairs/:
    power loss of the downstream turbine against wind direction at PLOT_WS;
    FLORIS top-down view of the hub-height wind speed at VIZ_WS and VIZ_WD.
"""

# %% Settings
import numpy as np

from pywes.floris_pairs import plot_pair_flow_fields, plot_wake_loss_vs_direction, run_all_pairs

PLOT_WS = 8.0         # wind speed for the plot [m/s]; change it here
PLOT_WS_TOL = 0.5     # mode "scada" only: records with |ws - PLOT_WS| <= PLOT_WS_TOL [m/s]

VIZ_WS = 8.0          # wind speed for the top-down views [m/s]
VIZ_WD = {            # wind direction for each pair's top-down view [deg]
    "T11-T14": 238.0, # default: window centre (pair alignment)
    "T03-T07": 209.0,
    "T06-T10": 184.0,
}

MODE = "sweep"        # "sweep": direction x wind-speed grid in each pair's window
                      # "scada": inflow from data/processed/pairs_2023_2025 (ws_A, wd_pair)
WIND_SPEEDS = np.union1d(np.arange(4.0, 24.0 + 0.5, 1.0), [PLOT_WS])
                      # sweep wind speeds [m/s]: 4-24 m/s in 1 m/s steps, plus PLOT_WS
                      # (covers compare_wake_models.py WS_LIST: 8, 12, 16, 20, 24 m/s)
WD_STEP = 1.0         # sweep direction step [deg]
TI = None             # ambient TI [-]; None = value in hot_public.yaml

# %% Wake model: Gauss / GCH
LABEL = "Gauss / GCH"
TAG = "gauss_gch"
WAKE = {
    "model_strings": {
        "velocity_model": "gauss",
        "deflection_model": "gauss",
        "turbulence_model": "crespo_hernandez",
        "combination_model": "sosfs",
    },
    "enable_secondary_steering": True,
    "enable_yaw_added_recovery": True,
    "enable_transverse_velocities": True,
    "enable_active_wake_mixing": False,
    "wake_velocity_parameters": {
        "gauss": {"alpha": 0.58, "beta": 0.077, "ka": 0.38, "kb": 0.004},  # spread = ka*TI + kb
    },
    "wake_deflection_parameters": {
        "gauss": {"ad": 0.0, "alpha": 0.58, "bd": 0.0, "beta": 0.077, "dm": 1.0,
                  "ka": 0.38, "kb": 0.004},
    },
    "wake_turbulence_parameters": {
        "crespo_hernandez": {"initial": 0.1, "constant": 0.5, "ai": 0.8, "downstream": -0.32},
    },
}

# %% Run all three pairs
results = run_all_pairs(
    label=LABEL, tag=TAG, wake=WAKE, mode=MODE,
    wind_speeds=WIND_SPEEDS, wd_step=WD_STEP, ti=TI,
)

# %% Plot: power loss of the downstream turbine vs wind direction, one figure per pair
# To plot another wind speed after a sweep, change PLOT_WS and rerun only this
# cell if the speed is in WIND_SPEEDS (4-24 m/s in 1 m/s steps); otherwise
# rerun the whole script.
loss_figs = plot_wake_loss_vs_direction(
    results, ws=PLOT_WS, label=LABEL, ws_tol=PLOT_WS_TOL,
    save_prefix=f"{TAG}_{MODE}_ws{PLOT_WS:g}",
)

# %% Top-down flow field, one figure per pair (change VIZ_WS / VIZ_WD and rerun this cell)
flow_figs = plot_pair_flow_fields(
    label=LABEL, tag=TAG, wake=WAKE, ws=VIZ_WS, wd=VIZ_WD, ti=TI,
)
