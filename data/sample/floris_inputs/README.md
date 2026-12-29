# FLORIS inputs for Hill of Towie (from RES)

Copied unchanged from the RES repository
https://github.com/resgroup/hill-of-towie-open-source-analysis
(commit 8ae7b293cb028f71b1ae27825d294191c5cf5353, 2026-12-16).
License: BSD-3-Clause, see `../LICENSE_RES_hill-of-towie-open-source-analysis.txt`.

| File | Source path in the RES repo | Content |
|---|---|---|
| `hot_public.yaml` | `scripts/wake_model_challenge_2026/floris_inputs/` | Public FLORIS v4 farm model of Hill of Towie (Empirical Gauss, FLORIS default parameters, wind shear 0.12). The layout in the file is a placeholder: set it from the turbine metadata. Loads `swt_2_3_82_generic.yaml` with `!include`, so keep both files in this folder. |
| `swt_2_3_82_generic.yaml` | `scripts/wake_model_challenge_2026/floris_inputs/` | Generic SWT-2.3-82 turbine (D = 82 m, hub height 59 m, cosine-loss). Curves from PyWake `GenericWindTurbine`, **not** manufacturer data. |
| `Hill of Towie_elevations.csv` | `scripts/wfc_analysis_2026/` | Ground elevation per turbine (T01–T21), m. |

Notes for our project:
- Check the generic power curve against the SCADA power curve before comparing absolute powers (TuneUp turbines change from 2024-03-14).
- Terrain-corrected hub heights (59 m + elevation above the lowest turbine) are only a sensitivity case; use `wind_shear = 0` with them, otherwise the shear profile creates false speed-ups.
