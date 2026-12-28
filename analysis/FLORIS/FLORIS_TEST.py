# -*- coding: utf-8 -*-
"""
Created on Mon Dec 14 19:47:26 2026

@author: dince
"""

# %% FLORIS direction sweep: wake loss per turbine vs wind direction
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from floris import FlorisModel, TimeSeries
import floris.flow_visualization as flowviz
import floris.layout_visualization as layoutviz

import copy
from pywes.paths import SAMPLE_DIR




meta = pd.read_csv(SAMPLE_DIR / "Hill_of_Towie_turbine_metadata.csv", encoding="utf-8-sig")
names = meta["Turbine Name"].tolist()

# Local x (east) / y (north) in m; a flat projection is fine for a ~3 km farm
R = 6_371_000.0
lat0, lon0 = meta["Latitude"].mean(), meta["Longitude"].mean()
x = np.radians(meta["Longitude"] - lon0) * R * np.cos(np.radians(lat0))
y = np.radians(meta["Latitude"] - lat0) * R

# Placeholder: default config (NREL 5 MW, D = 126 m) until we load the RES SWT-2.3-82 model
fmodel = FlorisModel(FlorisModel.get_defaults())

wd = np.arange(0.0, 360.0, 1.0)                       # deg, from north
ts = TimeSeries(wind_directions=wd,
                wind_speeds=np.full_like(wd, 8.0),    # m/s
                turbulence_intensities=np.full_like(wd, 0.08))
fmodel.set(layout_x=x.to_numpy(), layout_y=y.to_numpy(), wind_data=ts)

fmodel.run()
p_wake = fmodel.get_turbine_powers()                  # W, shape (n_wd, n_turbines)
fmodel.run_no_wake()
p_free = fmodel.get_turbine_powers()

loss = pd.DataFrame(1 - p_wake / p_free, index=wd, columns=names)   # wake loss [-]

# %% Wake loss vs wind direction (30 deg ticks)
fig, ax = plt.subplots(figsize=(8, 4))
loss[["T11", "T14"]].plot(ax=ax)
ax.axvline(238, color="grey", ls="--", lw=1)          # T11 -> T14 alignment
ax.set_xticks(np.arange(0, 361, 30))
ax.set_xlim(0, 360)
ax.set(xlabel="Wind direction [deg]", ylabel="Wake loss [-]")
ax.grid(alpha=0.3)

# %% Top-down view of the wake field at one wind direction
wd_viz = 238.0                                        # deg, T11 -> T14 aligned
findex = int(np.argmin(np.abs(fmodel.wind_directions - wd_viz)))

plane = fmodel.calculate_horizontal_plane(
    height=fmodel.reference_wind_height,              # hub height of the model turbine [m]
    x_resolution=300, y_resolution=300,
    findex_for_viz=findex,
)

fig, ax = plt.subplots(figsize=(8, 8))
flowviz.visualize_cut_plane(plane, ax=ax, cmap="coolwarm",
                            levels=np.arange(3.0, 8.51, 0.25), color_bar=True,
                            title=f"Hub-height wind speed, wd = {wd_viz:.0f} deg, 8 m/s")
layoutviz.plot_turbine_rotors(fmodel, ax=ax, wd=wd_viz)
layoutviz.plot_turbine_labels(fmodel, ax=ax, turbine_names=names, show_bbox=True)
ax.set(xlabel="x, east [m]", ylabel="y, north [m]", aspect="equal",
       xlim=(x.min() - 500, x.max() + 500), ylim=(y.min() - 500, y.max() + 500))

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


def make_model(model_strings, gch_flags=False, base=None):
    """FlorisModel with the given wake sub-models; other settings from `base` (default config).

    Later `base` will be the RES Hill of Towie config (SWT-2.3-82), so the wake
    choice stays separate from the turbine definition.
    """
    cfg = copy.deepcopy(base if base is not None else FlorisModel.get_defaults())
    cfg["wake"]["model_strings"] = dict(model_strings)
    for flag in GCH_FLAGS:
        cfg["wake"][flag] = gch_flags
    return FlorisModel(cfg)


# %% Same direction sweep (8 m/s, TI 8 %) for every selected model
loss_by_model = {}
for label, strings in WAKE_MODELS.items():
    fm = make_model(strings, gch_flags=USE_GCH_FLAGS.get(label, False))
    fm.set(layout_x=x.to_numpy(), layout_y=y.to_numpy(), wind_data=ts)
    fm.run()
    p_wake_m = fm.get_turbine_powers()                # W
    fm.run_no_wake()
    p_free_m = fm.get_turbine_powers()
    loss_by_model[label] = pd.DataFrame(1 - p_wake_m / p_free_m, index=wd, columns=names)
    print(f"{label:17s} T14 loss at 238 deg: {loss_by_model[label].loc[238.0, 'T14']:.3f}")

# %% Plot T14 wake loss for all models
fig, ax = plt.subplots(figsize=(9, 4))
for label, loss_m in loss_by_model.items():
    ax.plot(wd, loss_m["T14"], label=label)
ax.axvline(238, color="grey", ls="--", lw=1)          # T11 -> T14 alignment
ax.set_xticks(np.arange(0, 361, 30))
ax.set_xlim(0, 360)
ax.set(xlabel="Wind direction [deg]", ylabel="T14 wake loss [-]", title="T14, 8 m/s, TI 8 %")
ax.grid(alpha=0.3)
ax.legend(fontsize=8)

# %% Check: does the model respond to ambient TI?
# One case per run: 238 deg, 8 m/s, low and high ambient TI.
ti_values = [0.05, 0.12]
i14 = names.index("T14")
rows = []
for label, strings in WAKE_MODELS.items():
    row = {"model": label}
    for ti in ti_values:
        fm = make_model(strings, gch_flags=USE_GCH_FLAGS.get(label, False))
        fm.set(layout_x=x.to_numpy(), layout_y=y.to_numpy(),
               wind_directions=[238.0], wind_speeds=[8.0], turbulence_intensities=[ti])
        fm.run()
        p_w = fm.get_turbine_powers()[0, i14]
        fm.run_no_wake()
        p_f = fm.get_turbine_powers()[0, i14]
        row[f"T14 loss, TI={ti:.2f}"] = 1 - p_w / p_f
    rows.append(row)

ti_check = pd.DataFrame(rows).set_index("model")
print(ti_check.round(3))
