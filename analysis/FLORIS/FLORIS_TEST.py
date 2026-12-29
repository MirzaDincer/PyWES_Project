# -*- coding: utf-8 -*-
"""
Created on Mon Dec 14 19:47:26 2026

@author: dince

FLORIS lessons for the PyWES project (Hill of Towie).
Turbine: generic SWT-2.3-82 from the RES public FLORIS model
(data/sample/floris_inputs/, BSD-3, see the README there).
"""

# %% Setup: imports and settings
import copy

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from floris import FlorisModel, TimeSeries
from floris.utilities import load_yaml
import floris.flow_visualization as flowviz
import floris.layout_visualization as layoutviz

from pywes.paths import SAMPLE_DIR

USE_TERRAIN = False          # True: terrain-corrected hub heights (sensitivity case only)
REF_MODEL = "Gauss / GCH"    # wake model for the single-model cells below
WS = 8.0                     # m/s, sweep wind speed
TI = 0.08                    # -, sweep ambient turbulence intensity

# %% Layout, RES turbine and elevations
meta = pd.read_csv(SAMPLE_DIR / "Hill_of_Towie_turbine_metadata.csv", encoding="utf-8-sig")
names = meta["Turbine Name"].tolist()

# Local x (east) / y (north) in m; a flat projection is fine for a ~3 km farm
R = 6_371_000.0
lat0, lon0 = meta["Latitude"].mean(), meta["Longitude"].mean()
x = np.radians(meta["Longitude"] - lon0) * R * np.cos(np.radians(lat0))
y = np.radians(meta["Latitude"] - lat0) * R

FLORIS_INPUTS = SAMPLE_DIR / "floris_inputs"
res_farm = load_yaml(FLORIS_INPUTS / "hot_public.yaml")     # resolves the !include of the turbine file
swt = res_farm["farm"]["turbine_type"][0]                    # SWT-2.3-82: D = 82 m, hub height 59 m
elev = pd.read_csv(FLORIS_INPUTS / "Hill of Towie_elevations.csv", index_col="Name")["Elevation"]  # m a.s.l.

# Hub height per turbine [m]: 59 m flat, or 59 m + ground elevation above the lowest turbine
dz = (elev.loc[names] - elev.min()).to_numpy() if USE_TERRAIN else np.zeros(len(names))
hub_h = swt["hub_height"] + dz


def build_base_config(use_terrain=USE_TERRAIN):
    """FLORIS default config with the Hill of Towie layout and the RES SWT-2.3-82 turbine.

    With use_terrain=True every turbine gets its own definition with a terrain-corrected
    hub height, and wind shear is set to 0: otherwise the shear profile applied to the
    raised heights creates false speed-ups.
    """
    cfg = copy.deepcopy(FlorisModel.get_defaults())
    cfg["farm"]["layout_x"] = x.tolist()
    cfg["farm"]["layout_y"] = y.tolist()
    if use_terrain:
        turbines = []
        for name, h in zip(names, hub_h):
            t = copy.deepcopy(swt)
            t["turbine_type"] = f"SWT-2.3-82_{name}"   # FLORIS needs a unique name per definition
            t["hub_height"] = float(h)
            turbines.append(t)
        cfg["farm"]["turbine_type"] = turbines
        cfg["flow_field"]["wind_shear"] = 0.0
        cfg["flow_field"]["reference_wind_height"] = float(swt["hub_height"])
    else:
        cfg["farm"]["turbine_type"] = [copy.deepcopy(swt)]
    return cfg


base_cfg = build_base_config()

# %% Wake models selected for the project (ROADMAP Step 4, decided 2026-12-28)
# FLORIS splits a wake model into 4 sub-models. For our non-yawed SCADA case the
# velocity model is the main choice; deflection only matters with yaw.
# 1. Jensen + Jimenez  - simple baseline: top-hat deficit, one parameter (we)
# 2. TurbOPark Gauss   - more advanced Park-family model: Gaussian shape,
#                        wake spread driven by turbulence along the wake (A)
# 3. Gauss / GCH       - different approach: self-similar Gaussian wake,
#                        spread grows with local TI (ka*TI + kb)
WAKE_MODELS = {
    "Jensen + Jimenez": dict(velocity_model="jensen", deflection_model="jimenez",
                             turbulence_model="crespo_hernandez", combination_model="sosfs"),
    "TurbOPark Gauss":  dict(velocity_model="turboparkgauss", deflection_model="gauss",
                             turbulence_model="crespo_hernandez", combination_model="sosfs"),
    "Gauss / GCH":      dict(velocity_model="gauss", deflection_model="gauss",
                             turbulence_model="crespo_hernandez", combination_model="sosfs"),
}
# GCH add-ons (they only matter with yaw); switched on only for Gauss / GCH
GCH_FLAGS = ("enable_secondary_steering", "enable_yaw_added_recovery", "enable_transverse_velocities")
USE_GCH_FLAGS = {"Gauss / GCH": True}


def make_model(label, base=None):
    """FlorisModel for one entry of WAKE_MODELS; layout and turbine from `base` (default: base_cfg)."""
    cfg = copy.deepcopy(base if base is not None else base_cfg)
    cfg["wake"]["model_strings"] = dict(WAKE_MODELS[label])
    for flag in GCH_FLAGS:
        cfg["wake"][flag] = USE_GCH_FLAGS.get(label, False)
    return FlorisModel(cfg)


def wake_loss_sweep(fm, wind_data):
    """Wake loss per turbine [-] (rows: cases, columns: turbines) and free-stream power [W]."""
    fm.set(wind_data=wind_data)
    fm.run()
    p_wake = fm.get_turbine_powers()                  # W, shape (n_cases, n_turbines)
    fm.run_no_wake()
    p_free = fm.get_turbine_powers()
    return 1 - p_wake / p_free, p_free


# %% FLORIS direction sweep: wake loss per turbine vs wind direction
wd = np.arange(0.0, 360.0, 1.0)                       # deg, from north
ts = TimeSeries(wind_directions=wd,
                wind_speeds=np.full_like(wd, WS),
                turbulence_intensities=np.full_like(wd, TI))

fmodel = make_model(REF_MODEL)
loss_arr, p_free = wake_loss_sweep(fmodel, ts)
loss = pd.DataFrame(loss_arr, index=wd, columns=names)

print(f"Terrain: {USE_TERRAIN}, model: {REF_MODEL}, {WS} m/s, TI {TI:.2f}")
print(f"T14 wake loss at 238 deg: {loss.loc[238.0, 'T14']:.3f}")
print(f"Free-stream power T11 / T14 at 238 deg: "
      f"{p_free[238, names.index('T11')] / 1e3:.0f} / {p_free[238, names.index('T14')] / 1e3:.0f} kW")

# %% Wake loss vs wind direction (30 deg ticks)
fig, ax = plt.subplots(figsize=(8, 4))
loss[["T11", "T14"]].plot(ax=ax)
ax.axvline(238, color="grey", ls="--", lw=1)          # T11 -> T14 alignment
ax.set_xticks(np.arange(0, 361, 30))
ax.set_xlim(0, 360)
ax.set(xlabel="Wind direction [deg]", ylabel="Wake loss [-]",
       title=f"SWT-2.3-82, {REF_MODEL}, {WS:.0f} m/s, TI {TI:.0%}, terrain {USE_TERRAIN}")
ax.grid(alpha=0.3)

# %% Which turbines wake T14? Switch off one turbine at a time
# disable_turbines only works with an operation model that follows power setpoints
# ("mixed"); with the default cosine-loss model it silently does nothing.
# reset_operation() before each case, because set() keeps earlier setpoints.
TARGET = "T14"
WD_WINDOW = (200.0, 270.0)                            # deg

fm_src = make_model(REF_MODEL)
base_loss, p_free_src = wake_loss_sweep(fm_src, ts)
i_t = names.index(TARGET)
contrib = {}
for k, name in enumerate(names):
    if name == TARGET:
        continue
    fm_src.reset_operation()
    fm_src.set_operation_model("mixed")
    disabled = np.zeros((len(wd), len(names)), dtype=bool)
    disabled[:, k] = True
    fm_src.set(disable_turbines=disabled)
    fm_src.run()
    loss_without = 1 - fm_src.get_turbine_powers()[:, i_t] / p_free_src[:, i_t]
    contrib[name] = base_loss[:, i_t] - loss_without   # part of TARGET's loss caused by `name`

contrib = pd.DataFrame(contrib, index=wd).loc[WD_WINDOW[0]:WD_WINDOW[1]]
contrib = contrib.loc[:, contrib.max() > 0.01]        # keep turbines that matter (> 1 % loss)
print(f"\nPart of {TARGET}'s wake loss caused by each turbine (only > 0.01 shown):")
print(contrib.loc[[220.0, 225.0, 228.0, 230.0, 235.0, 238.0, 245.0, 250.0, 255.0]].round(3))

fig, ax = plt.subplots(figsize=(8, 4))
contrib.plot(ax=ax)
ax.set_xticks(np.arange(210, 271, 30))
ax.set_xlim(*WD_WINDOW)
ax.set(xlabel="Wind direction [deg]", ylabel=f"{TARGET} wake loss caused by turbine [-]")
ax.grid(alpha=0.3)

# %% Top-down view of the wake field at one wind direction
# Note: calculate_horizontal_plane reduces fmodel to one case; re-run the sweep cell
# before using fmodel again.
wd_viz = 238.0                                        # deg, T11 -> T14 aligned
findex = int(np.argmin(np.abs(fmodel.wind_directions - wd_viz)))

plane = fmodel.calculate_horizontal_plane(
    height=float(hub_h[names.index("T14")]),          # T14 hub height [m]
    x_resolution=300, y_resolution=300,
    findex_for_viz=findex,
)

fig, ax = plt.subplots(figsize=(8, 8))
flowviz.visualize_cut_plane(plane, ax=ax, cmap="coolwarm",
                            levels=np.arange(3.0, 8.51, 0.25), color_bar=True,
                            title=f"Wind speed at T14 hub height, wd = {wd_viz:.0f} deg, {WS:.0f} m/s")
layoutviz.plot_turbine_rotors(fmodel, ax=ax, wd=wd_viz)
layoutviz.plot_turbine_labels(fmodel, ax=ax, turbine_names=names, show_bbox=True)
ax.set(xlabel="x, east [m]", ylabel="y, north [m]", aspect="equal",
       xlim=(x.min() - 500, x.max() + 500), ylim=(y.min() - 500, y.max() + 500))

# %% Same direction sweep for every selected model
loss_by_model = {}
for label in WAKE_MODELS:
    loss_m, _ = wake_loss_sweep(make_model(label), ts)
    loss_by_model[label] = pd.DataFrame(loss_m, index=wd, columns=names)
    print(f"{label:17s} T14 loss at 238 deg: {loss_by_model[label].loc[238.0, 'T14']:.3f}")

# %% Plot T14 wake loss for all models
fig, ax = plt.subplots(figsize=(9, 4))
for label, loss_m in loss_by_model.items():
    ax.plot(wd, loss_m["T14"], label=label)
ax.axvline(238, color="grey", ls="--", lw=1)          # T11 -> T14 alignment
ax.set_xticks(np.arange(0, 361, 30))
ax.set_xlim(0, 360)
ax.set(xlabel="Wind direction [deg]", ylabel="T14 wake loss [-]",
       title=f"T14, {WS:.0f} m/s, TI {TI:.0%}, terrain {USE_TERRAIN}")
ax.grid(alpha=0.3)
ax.legend(fontsize=8)

# %% Check: does the model respond to ambient TI?
# One case per run: 238 deg, 8 m/s, low and high ambient TI.
ti_values = [0.05, 0.12]
i14 = names.index("T14")
rows = []
for label in WAKE_MODELS:
    row = {"model": label}
    for ti in ti_values:
        fm = make_model(label)
        loss_ti, _ = wake_loss_sweep(
            fm, TimeSeries(wind_directions=np.array([238.0]), wind_speeds=np.array([WS]),
                           turbulence_intensities=np.array([ti])))
        row[f"T14 loss, TI={ti:.2f}"] = loss_ti[0, i14]
    rows.append(row)

ti_check = pd.DataFrame(rows).set_index("model")
print(ti_check.round(3))
