"""FLORIS runs of isolated upstream-downstream turbine pairs (Step 4).

Shared code for the three scripts in analysis/FLORIS/pair_models/. Each pair
is modelled ON ITS OWN: the FLORIS layout holds only the two turbines of the
pair, never the rest of the wind farm.

Repository inputs (nothing is typed in by hand):
* Turbine: data/sample/floris_inputs/swt_2_3_82_generic.yaml, loaded through
  hot_public.yaml (RES, BSD-3). Checked against the Zenodo turbine metadata
  (hub height, rotor diameter, rated power).
* Layout: data/processed/turbine_layout_utm.csv (UTM zone 30N, made by
  analysis/site_map.py from the metadata lat/lon). Checked against the metadata.
* Solver and flow-field settings (air density, wind shear, reference height,
  default TI): data/sample/floris_inputs/hot_public.yaml.
* Wake model: given by each run script (FLORIS v4 parameter blocks).

Plots (draft figures: results/figures/draft/floris_pairs/), one figure per pair:
* plot_wake_loss_vs_direction(): power loss of the downstream turbine against
  wind direction at one wind speed
* plot_pair_flow_fields(): FLORIS top-down view (hub-height wind speed) at a
  chosen wind speed and direction

Conventions: wind direction in deg, meteorological (from north); wind speed
m/s; power kW (FLORIS returns W). Hub height 59 m for both turbines (flat
case): terrain-corrected hub heights are not used (ROADMAP: TBD).
"""

from __future__ import annotations

import copy

import numpy as np
import pandas as pd

import floris
from floris import FlorisModel, TimeSeries
from floris.core.wake import MODEL_MAP
from floris.utilities import load_yaml

from pywes.filtered_scada import PERIOD_TAG
from pywes.pairs import angle_diff, pair_geometry
from pywes.paths import FIGURES_DIR, PROCESSED_DIR, SAMPLE_DIR

# ----------------------------------------------------------------------------
# Inputs and outputs
# ----------------------------------------------------------------------------
FLORIS_INPUTS = SAMPLE_DIR / "floris_inputs"
FARM_YAML = FLORIS_INPUTS / "hot_public.yaml"          # pulls in swt_2_3_82_generic.yaml
METADATA_CSV = SAMPLE_DIR / "Hill_of_Towie_turbine_metadata.csv"
LAYOUT_CSV = PROCESSED_DIR / "turbine_layout_utm.csv"   # analysis/site_map.py
PAIR_DATA_DIR = PROCESSED_DIR / f"pairs_{PERIOD_TAG}"    # scripts/select_pair_directions_2023_2025.py
OUT_DIR = PROCESSED_DIR / "floris_pairs"
FIGURE_DIR = FIGURES_DIR / "draft" / "floris_pairs"   # draft/ is git-ignored

# (upstream A, downstream B, wake direction [deg], half-width [deg]);
# same windows as scripts/select_pair_directions_2023_2025.py
PAIRS = [
    ("T11", "T14", 238.0, 20.0),
    ("T03", "T07", 209.0, 20.0),
    ("T06", "T10", 184.0, 20.0),
]

ALIGN_TOL_DEG = 1.0   # max |pair direction - layout bearing| before a warning [deg]


# ----------------------------------------------------------------------------
# Checks and repository inputs
# ----------------------------------------------------------------------------
def check_floris(wake: dict) -> None:
    """Print the FLORIS version; stop if it does not know the wake sub-models."""
    print(f"FLORIS {floris.__version__}")
    for kind, name in wake["model_strings"].items():
        if name.lower() not in MODEL_MAP[kind]:
            raise RuntimeError(
                f"This FLORIS version ({floris.__version__}) has no {kind} '{name}'. "
                "turboparkgauss needs FLORIS >= 4.2; requirements.txt only asks for floris>=4.0."
            )


def load_metadata() -> pd.DataFrame:
    """Zenodo turbine metadata, index = turbine name."""
    return pd.read_csv(METADATA_CSV, encoding="utf-8-sig").set_index("Turbine Name")


def load_turbine(meta: pd.DataFrame) -> dict:
    """SWT-2.3-82 turbine dict from the RES FLORIS input; checked against the metadata."""
    turbine = load_yaml(FARM_YAML)["farm"]["turbine_type"][0]
    checks = {
        "Hub Height (m)": turbine["hub_height"],
        "Rotor Diameter (m)": turbine["rotor_diameter"],
        "Rated power (kW)": max(turbine["power_thrust_table"]["power"]),   # FLORIS v4 table in kW
    }
    for column, value in checks.items():
        meta_values = meta[column].unique()
        if len(meta_values) != 1 or not np.isclose(meta_values[0], value):
            raise ValueError(f"turbine file {column} = {value}, metadata has {meta_values}")
    return turbine


def load_layout(meta: pd.DataFrame) -> pd.DataFrame:
    """UTM layout [m]; checked to have the same turbines and lat/lon as the metadata."""
    if not LAYOUT_CSV.exists():
        raise FileNotFoundError(f"{LAYOUT_CSV} not found: run analysis/site_map.py first.")
    layout = pd.read_csv(LAYOUT_CSV)
    lay = layout.set_index("Turbine Name")
    if set(lay.index) != set(meta.index):
        raise ValueError("layout and metadata list different turbines")
    for col in ("Latitude", "Longitude"):
        if not np.allclose(lay.loc[meta.index, col], meta[col], rtol=0.0, atol=1e-9):
            raise ValueError(f"{col} in {LAYOUT_CSV.name} differs from the metadata")
    return layout


def load_inputs() -> tuple[dict, pd.DataFrame]:
    """Turbine dict and UTM layout, both checked against the metadata."""
    meta = load_metadata()
    return load_turbine(meta), load_layout(meta)


def pair_layout(layout: pd.DataFrame, turb_a: str, turb_b: str, wd_deg: float,
                rotor_d: float) -> tuple[list[float], list[float], dict]:
    """Two-turbine layout: A at (0, 0), B at its UTM offset from A [m]."""
    lay = layout.set_index("Turbine Name")
    dx = float(lay.loc[turb_b, "x_utm"] - lay.loc[turb_a, "x_utm"])
    dy = float(lay.loc[turb_b, "y_utm"] - lay.loc[turb_a, "y_utm"])
    geo = pair_geometry(layout, turb_a, turb_b, rotor_d)
    geo.update(dx_m=dx, dy_m=dy)
    if abs(angle_diff(geo["align_dir_deg"], wd_deg)) > ALIGN_TOL_DEG:
        print(f"WARNING: {turb_a}-{turb_b} window centre {wd_deg:g} deg differs from the "
              f"layout bearing {geo['align_dir_deg']:.2f} deg by more than {ALIGN_TOL_DEG:g} deg")
    return [0.0, dx], [0.0, dy], geo


def build_model(turbine: dict, layout_x: list[float], layout_y: list[float],
                wake: dict, name: str) -> FlorisModel:
    """FlorisModel for one pair: solver and flow field from hot_public.yaml, given wake model."""
    hot = load_yaml(FARM_YAML)
    config = {
        "name": name,
        "description": "Isolated turbine pair, Hill of Towie (PyWES)",
        "floris_version": "v4",
        "logging": copy.deepcopy(hot["logging"]),
        "solver": copy.deepcopy(hot["solver"]),
        "farm": {
            "layout_x": list(layout_x),
            "layout_y": list(layout_y),
            "turbine_type": [copy.deepcopy(turbine)],
        },
        "flow_field": copy.deepcopy(hot["flow_field"]),
        "wake": copy.deepcopy(wake),
    }
    return FlorisModel(config)


def default_ti() -> float:
    """Ambient turbulence intensity [-] given in hot_public.yaml."""
    return float(load_yaml(FARM_YAML)["flow_field"]["turbulence_intensities"][0])


# ----------------------------------------------------------------------------
# Inflow
# ----------------------------------------------------------------------------
def inflow_sweep(wd_deg: float, tol_deg: float, wd_step: float,
                 wind_speeds: np.ndarray, ti: float) -> pd.DataFrame:
    """Every combination of direction (wd_deg +/- tol_deg) and wind speed."""
    wd = np.arange(wd_deg - tol_deg, wd_deg + tol_deg + wd_step / 2, wd_step) % 360.0
    wd_grid, ws_grid = np.meshgrid(wd, np.asarray(wind_speeds, dtype=float), indexing="ij")
    return pd.DataFrame({"wd": wd_grid.ravel(), "ws": ws_grid.ravel(), "ti": ti})


def inflow_scada(turb_a: str, turb_b: str, wd_deg: float, tol_deg: float,
                 ti: float) -> pd.DataFrame:
    """Inflow from the selected SCADA records of the pair: ws = ws_A, wd = wd_pair.

    Reads data/processed/pairs_2023_2025/pair_<A>_<B>_<dir>deg_pm<tol>.csv. Its
    Timestamp is kept as in the file (START of the 10-min period, see
    analysis/pair_selection.py). Records with a missing value or ws_A <= 0 m/s
    are left out, and their number is printed. No other filter is applied: records
    with a reduced setpoint or in an exclusion period are removed later, in
    compare_wake_models.py.
    """
    path = PAIR_DATA_DIR / f"pair_{turb_a}_{turb_b}_{wd_deg:.0f}deg_pm{tol_deg:.0f}.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: run scripts/select_pair_directions_2023_2025.py first.")
    scada = pd.read_csv(path, parse_dates=["Timestamp"])
    usable = scada["ws_A"].notna() & scada["wd_pair"].notna() & (scada["ws_A"] > 0)
    print(f"  SCADA inflow: {usable.sum()} of {len(scada)} records used "
          f"({(~usable).sum()} left out: missing value or ws_A <= 0 m/s)")
    scada = scada[usable].reset_index(drop=True)
    inflow = pd.DataFrame({"wd": scada["wd_pair"], "ws": scada["ws_A"], "ti": ti})
    inflow.insert(0, "Timestamp", scada["Timestamp"])
    inflow["power_A_scada_kW"] = scada["power_A"]
    inflow["power_B_scada_kW"] = scada["power_B"]
    return inflow


# ----------------------------------------------------------------------------
# Run
# ----------------------------------------------------------------------------
def run_pair(fmodel: FlorisModel, inflow: pd.DataFrame) -> pd.DataFrame:
    """Waked and wake-free power of both turbines for every inflow row [kW]."""
    fmodel.set(wind_data=TimeSeries(
        wind_directions=inflow["wd"].to_numpy(dtype=float),
        wind_speeds=inflow["ws"].to_numpy(dtype=float),
        turbulence_intensities=inflow["ti"].to_numpy(dtype=float),
    ))
    fmodel.run()
    p_wake = fmodel.get_turbine_powers() / 1000.0        # kW, shape (n, 2)
    fmodel.run_no_wake()
    p_free = fmodel.get_turbine_powers() / 1000.0
    out = inflow.copy()
    out["power_A_kW"] = p_wake[:, 0]
    out["power_B_kW"] = p_wake[:, 1]
    out["power_B_free_kW"] = p_free[:, 1]
    out["p_ratio"] = out["power_B_kW"] / out["power_A_kW"]                  # P_B / P_A [-]
    out["wake_loss_B"] = 1.0 - out["power_B_kW"] / out["power_B_free_kW"]   # [-]
    return out


def run_all_pairs(label: str, tag: str, wake: dict, mode: str = "sweep",
                  wind_speeds=None, wd_step: float = 1.0, ti: float | None = None) -> pd.DataFrame:
    """Run every pair in PAIRS with one wake model and save one CSV.

    label : wake model name for printing
    tag   : short name used in the output file name
    wake  : FLORIS v4 "wake" block (model_strings, enable_* flags, parameters)
    mode  : "sweep" (direction x wind-speed grid) or "scada" (selected SCADA records)
    wind_speeds : wind speeds for the sweep [m/s]
    wd_step     : direction step for the sweep [deg]
    ti    : ambient TI [-]; None = value in hot_public.yaml
    Output: data/processed/floris_pairs/<tag>_<mode>.csv
    """
    if mode not in ("sweep", "scada"):
        raise ValueError(f"mode must be 'sweep' or 'scada', not {mode!r}")
    if mode == "sweep" and wind_speeds is None:
        raise ValueError("give wind_speeds for mode='sweep'")
    check_floris(wake)
    ti = default_ti() if ti is None else float(ti)

    turbine, layout = load_inputs()
    rotor_d = float(turbine["rotor_diameter"])
    print(f"Wake model: {label} | mode: {mode} | TI = {ti:.3f} | turbine {turbine['turbine_type']}, "
          f"D = {rotor_d:g} m, hub height = {turbine['hub_height']:g} m")

    results = []
    for turb_a, turb_b, wd_deg, tol_deg in PAIRS:
        layout_x, layout_y, geo = pair_layout(layout, turb_a, turb_b, wd_deg, rotor_d)
        print(f"\n{turb_a} -> {turb_b}: B at dx = {geo['dx_m']:.1f} m, dy = {geo['dy_m']:.1f} m "
              f"from A; spacing {geo['spacing_m']:.1f} m = {geo['spacing_D']:.2f} D; "
              f"layout bearing {geo['align_dir_deg']:.2f} deg; window {wd_deg:g} +/- {tol_deg:g} deg")

        if mode == "sweep":
            inflow = inflow_sweep(wd_deg, tol_deg, wd_step, wind_speeds, ti)
        else:
            inflow = inflow_scada(turb_a, turb_b, wd_deg, tol_deg, ti)

        fmodel = build_model(turbine, layout_x, layout_y, wake, name=f"{tag} {turb_a}-{turb_b}")
        res = run_pair(fmodel, inflow)
        res.insert(0, "pair", f"{turb_a}-{turb_b}")
        res.insert(1, "rel_dir", angle_diff(res["wd"], wd_deg))
        res["spacing_D"] = geo["spacing_D"]
        results.append(res)
        print(f"  {len(res)} cases run")

    out = pd.concat(results, ignore_index=True)
    out.insert(0, "wake_model", label)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"{tag}_{mode}.csv"
    out.to_csv(out_path, index=False, float_format="%.5f")
    print(f"\nSaved {len(out)} rows -> {out_path}")
    return out


# ----------------------------------------------------------------------------
# Plots (one figure per pair)
# ----------------------------------------------------------------------------
def _save(fig, name: str | None) -> None:
    if name:
        FIGURE_DIR.mkdir(parents=True, exist_ok=True)
        path = FIGURE_DIR / f"{name}.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        print(f"Saved figure -> {path}")


def _direction_ticks(ax, wd_c: float, half_width: float = 30.0) -> None:
    """x axis centre +/- half_width [deg], major ticks every 30 deg, minor every 10 deg."""
    lo, hi = wd_c - half_width, wd_c + half_width
    ax.set_xlim(lo, hi)
    ax.set_xticks(np.arange(np.ceil(lo / 30.0) * 30.0, hi + 1e-9, 30.0))
    ax.set_xticks(np.arange(np.ceil(lo / 10.0) * 10.0, hi + 1e-9, 10.0), minor=True)
    ax.grid(which="major", alpha=0.35)
    ax.grid(which="minor", alpha=0.12)


def plot_wake_loss_vs_direction(results: pd.DataFrame, ws: float, label: str,
                                ws_tol: float = 0.5, save_prefix: str | None = None) -> dict:
    """Power loss of the downstream turbine [%] against wind direction [deg] at one
    wind speed; one figure per pair.

    results : output of run_all_pairs
    ws      : wind speed [m/s]
              sweep results: the cases at exactly this wind speed
              SCADA results: records with |ws_A - ws| <= ws_tol, mean per 1 deg bin
    Power loss = 1 - P_B / P_B,free (FLORIS wake loss of turbine B).
    The shaded band is the pair's direction window; the dashed line its centre.
    Saves FIGURE_DIR/<save_prefix>_<A>_<B>.png when save_prefix is given.
    Returns {pair: figure}.
    """
    import matplotlib.pyplot as plt

    scada_mode = "Timestamp" in results.columns
    windows = {f"{a}-{b}": (wd, tol) for a, b, wd, tol in PAIRS}
    figs = {}
    for pair, res in results.groupby("pair", sort=False):
        wd_c, tol = windows[pair]
        if scada_mode:
            sel = res[(res["ws"] - ws).abs() <= ws_tol]
            if sel.empty:
                print(f"  {pair}: no SCADA records at {ws:g} +/- {ws_tol:g} m/s, no figure")
                continue
            binned = sel.groupby(sel["rel_dir"].round())["wake_loss_B"].mean()
            x = wd_c + binned.index.to_numpy()            # continuous across 0/360 deg
            y = 100.0 * binned.to_numpy()
            style = dict(marker="o", ms=3, lw=1)
            inflow = f"{ws:g} +/- {ws_tol:g} m/s, SCADA inflow, n = {len(sel)}"
        else:
            sel = res[np.isclose(res["ws"], ws)].sort_values("rel_dir")
            if sel.empty:
                raise ValueError(f"no sweep cases at {ws:g} m/s; run the sweep with this wind "
                                 f"speed (available: {sorted(float(v) for v in results['ws'].unique())})")
            x = wd_c + sel["rel_dir"].to_numpy()
            y = 100.0 * sel["wake_loss_B"].to_numpy()
            style = dict(lw=1.8)
            inflow = f"{ws:g} m/s"

        fig, ax = plt.subplots(figsize=(7, 4))
        ax.axvspan(wd_c - tol, wd_c + tol, color="0.92", zorder=0)   # direction window
        ax.axvline(wd_c, color="0.4", ls="--", lw=0.8)               # window centre (alignment)
        ax.plot(x, y, color="C0", **style)
        _direction_ticks(ax, wd_c)
        ax.set_ylim(bottom=0.0)
        a, b = pair.split("-")
        ax.set(xlabel="Wind direction [deg]", ylabel=f"Power loss of {b} [%]",
               title=f"{label}: {a} -> {b}, power loss at {inflow}")
        fig.tight_layout()
        _save(fig, f"{save_prefix}_{a}_{b}" if save_prefix else None)
        figs[pair] = fig
    return figs


def plot_pair_flow_fields(label: str, tag: str, wake: dict, ws: float, wd: dict,
                          ti: float | None = None, resolution: int = 200,
                          save: bool = True) -> dict:
    """FLORIS top-down view of each pair: hub-height wind speed, one figure per pair.

    ws  : wind speed [m/s]
    wd  : wind direction per pair [deg], e.g. {"T11-T14": 238.0, ...};
          a pair missing from the dict uses its window centre
    ti  : ambient TI [-]; None = value in hot_public.yaml
    resolution : grid points along x and y of the plane
    Only the two turbines of the pair are in the model. Coordinates: A at (0, 0).
    Saves FIGURE_DIR/<tag>_flow_<A>_<B>_ws<ws>_wd<wd>.png when save is True.
    Returns {pair: figure}.
    """
    import matplotlib.pyplot as plt
    import floris.flow_visualization as flowviz
    import floris.layout_visualization as layoutviz

    check_floris(wake)
    ti = default_ti() if ti is None else float(ti)
    turbine, layout = load_inputs()
    rotor_d = float(turbine["rotor_diameter"])
    hub_height = float(turbine["hub_height"])

    figs = {}
    for turb_a, turb_b, wd_c, _ in PAIRS:
        pair = f"{turb_a}-{turb_b}"
        wd_pair = float(wd.get(pair, wd_c))
        layout_x, layout_y, geo = pair_layout(layout, turb_a, turb_b, wd_c, rotor_d)
        fmodel = build_model(turbine, layout_x, layout_y, wake, name=f"{tag} {pair}")
        fmodel.set(wind_directions=np.array([wd_pair]), wind_speeds=np.array([float(ws)]),
                   turbulence_intensities=np.array([ti]))
        plane = fmodel.calculate_horizontal_plane(
            height=hub_height, x_resolution=resolution, y_resolution=resolution,
        )

        fig, ax = plt.subplots(figsize=(7, 6))
        flowviz.visualize_cut_plane(
            plane, ax=ax, cmap="coolwarm", color_bar=True,
            levels=np.linspace(0.25 * ws, 1.05 * ws, 33),
            title=(f"{label}: {turb_a} -> {turb_b}, wd = {wd_pair:g} deg, ws = {ws:g} m/s, "
                   f"TI = {ti:.2f}\nhub height {hub_height:g} m, spacing {geo['spacing_D']:.2f} D"),
        )
        layoutviz.plot_turbine_rotors(fmodel, ax=ax, wd=wd_pair)
        layoutviz.plot_turbine_labels(fmodel, ax=ax, turbine_names=[turb_a, turb_b], show_bbox=True)
        ax.set(xlabel=f"x, east of {turb_a} [m]", ylabel=f"y, north of {turb_a} [m]", aspect="equal")
        fig.tight_layout()
        if save:
            _save(fig, f"{tag}_flow_{turb_a}_{turb_b}_ws{ws:g}_wd{wd_pair:g}")
        figs[pair] = fig
    return figs
