# ROADMAP.md — PyWES term paper

> **For Claude:** read this file (together with `CLAUDE.md`) at the start of
> project work. It holds the 4-step workflow, the current status, verified data
> facts, sanity checks and decisions. Rules: stay inside the 4-step workflow,
> never invent numbers or results, report every filter with the number of
> samples it removes. Anything not decided is marked **TBD**.
>
> **Keeping it up to date:** Mirza allows Claude to update this file **without
> asking** whenever it is useful (step finished, decision made, new fact
> verified, new risk). Rules for updates:
> - Change only what changed; don't rewrite or reorder sections for style.
> - Only verified facts and the team's own decisions — mark anything uncertain.
> - Never delete a decision silently: mark it "replaced by …" with the date (§8).
> - Update the "Last updated" date and add one line to the change log (§11).
> - Tell Mirza in one line what was changed.
>
> Last updated: 2026-12-30 (whole-farm FLORIS check of the selected pairs).

---

## 1. Goal and workflow

**Working title:** "Validation of Wake Modelling with SCADA Data: Hill of Towie Case"

**Big question:** How well do analytical wake models reproduce the wake effects
measured in the Hill of Towie SCADA data — per turbine, per turbine pair, in AEP
and in turbulence intensity — and how does the agreement change with season and
time of day?

Course term paper, not a publication: reuse published methods, but cite them.

### The 4 steps (this is the whole workflow)

| Step | What | Output |
|---|---|---|
| 1 | **Choose suitable time periods** for the wake analysis | Analysis period(s) + list of excluded periods with reasons |
| 2 | **Clean and filter the SCADA data** | Cleaned 10-min data in `data/processed/` + filter report (removed samples per filter) |
| 3 | **Find turbine pairs**: upstream–downstream pairs with **no wake interaction from any other turbine** | Pair list with direction sector, spacing, and the check that proves no third-turbine wake |
| 4 | **Compare wake models against SCADA** | Comparison plots + error table for power per turbine, power per pair, AEP, TI — overall, per season, per time of day |

---

## 2. Step details

### Step 1 — Time periods

Criteria from the verified facts (§3):
- Use only periods with **one turbine configuration**: all post-AeroUp
  (AeroUp finished 2023-05-26) and do not pool across the pitch TuneUp
  (2024-03-14) for **power** comparisons of the 9 TuneUp test turbines.
- **Exclude yaw-control campaigns:** Dynamic Yaw testing from
  **2025-10-28 13:00 UTC** onward (pre-campaign tests, then the Jan–Apr 2026
  campaign). Current baseline end in the scripts: `END = "2025-10-28 00:00"`.
- **Exclude farm-wide curtailment periods** listed by RES (§3).
- **Mark or exclude data gaps** (e.g. Sep 2025: only 55.7 % of expected records).
- The period must cover **all four seasons and all hours of the day** with enough
  samples, because Step 4 compares seasons and daily cycles.

Decided (2026-12-11):
- **Seasons:** winter, spring, summer, fall (4 classes).
- **Daily analysis:** bins by **hour of day**.

Current candidate: **2024-01-01 – 2025-10-28 00:00** (data on disk).
Optional extra: 2019-10-14 – 2021-09-22 (best pre-2024 period, §3) — needs a
download and `wd` made optional in the cleaning (ask first).

TBD:
- Final analysis period(s) — team decision.
- Minimum number of samples per season / per hour-of-day bin.
- Month boundaries of the four seasons (e.g. meteorological DJF/MAM/JJA/SON).
- Hour of day in UTC (as in the data) or local time (UK: GMT/BST).
- How to handle the TuneUp step (split the period at 2024-03-14, or exclude the
  9 test turbines from power comparisons).

### Step 2 — Clean and filter SCADA

Existing pipeline: `src/pywes/scada_cleaning.py` + `scripts/clean_scada_2024_2025.py`.
Rules already in the pipeline:
- Single-turbine filters only (no power-curve outlier filter, no wake filters).
- Keep only records with downtime = 0 s:
  `ShutdownDuration` (official, **only to 2024-08**; start-of-period timestamps →
  shift 10 min) and the proxy `600 s − wtc_ScReToOp_timeon` after 2024-08.
- Remove idling and reduced power setpoint records.
- Step 16 = exclusion periods: RES curtailment, TuneUp deployment
  (2024-03-14 07:00–18:00, all turbines), Dynamic Yaw (from 2025-10-28 13:00).
- Apply northing corrections → `wd_true`, `nacelle_pos_true`:
  true = (turbine-north value + correction) mod 360.
- Marker column `post_tuneup`.
- Outputs: raw-schema CSVs, flags Parquet, CF NetCDF; before/after plots in
  `analysis/scada_cleaning_before_after.py`.
- Report every filter with the number of removed samples.

Basic filter script (Mirza, 2026-12-30): `scripts/filter_scada_2023_2025.py` → `data/processed/HillOfTowie_<year>_filtered_SCADA/`,
same columns as Alfin's 2025 files (which are **no longer used**). Filters: missing signals, power < 25 kW, downtime > 0 s.
Kept: 775,434 of 1,098,543 (2023), 822,929 of 1,102,942 (2024), 788,256 of 1,059,467 (2025); per turbine in `filter_report_2023_2025.csv`.
Not filtered: reduced setpoint, RES curtailment, Dynamic Yaw, AeroUp rollout. `Curtailed` there = setpoint < 2300 kW.
Shared loader: `src/pywes/filtered_scada.py` (years, exclusion periods, `load_turbine`, `load_pair`). The analysis
scripts remove reduced setpoint and the exclusion periods: RES curtailment, TuneUp works, Dynamic Yaw, and
**AeroUp rollout until 2023-05-26** (default in the code, `EXCLUDE_AEROUP_ROLLOUT`; team to confirm).

TBD:
- Power-curve outlier / icing-like outlier filter: keep "not applied" or add?
- What to do with T16 and T17 (reduced setpoint, few records left after cleaning).
- Full 2024–2025 re-run with the new exclusions + northing (still to do on Mirza's PC).

### Step 3 — Turbine pairs

Rule: upstream turbine A and downstream turbine B, aligned with the wind
direction, and **no wake from any other turbine** on A or B in that direction
sector.

Existing code: `src/pywes/pairs.py` + `analysis/turbine_comparison.py`
(ERA5 direction window, nacelle same-direction check, speed and power deficit).

**Turbine pairs: selected (Mirza, 2026-12-28)** — T11 → T14, T03 → T07 and
T06 → T10. Wind directions 238°, 209° and 184°, two spacings (about 5 D and 7 D). Script:
`analysis/pair_selection.py`, output in `results/figures/draft/pair_selection/`.
Data: Alfin's 2025 files after filtering, to 2025-10-28 13:00. "Free window" =
directions relative to the alignment with no third turbine's disturbed sector
(IEC 61400-12-1 Annex A, turbines up to 20 D) on A or B. N = both turbines
usable, nacelle of A within ±10° of the alignment, nacelles within 20° of each
other, 4–12 m/s at A.
| Pair | Alignment, spacing | Free window | N 2025 | Remark |
|---|---|---|---|---|
| **T11 → T14** | 238°, 4.9 D | −1.5° … +63° | 4156 | **selected**; T09's sector touches T14 below 236.6° |
| **T03 → T07** | 209°, 4.7 D | −3° … +90° | 1347 | **selected**; T03 is a TuneUp turbine; measured dip centre about 205° (2.5° bins), T01's wake on T07 at about 181° |
| **T06 → T10** | 184°, 7.0 D | −20° … +9° | 1948 | **selected**; T06 is a TuneUp turbine; lowest ratio at 187.5° (5° bins) |
| T03 → T04 | 272°, 5.0 D | −23° … +30° | 2199 | backup; T03 is a TuneUp turbine |
| T02 → T05 | 224°, 5.0 D | −90° … +26° | 1490 | backup; T02 is a TuneUp turbine |
| T01 → T04 | 222°, 5.1 D | −17° … +23° | 1481 | backup; shallow dip, lowest ratio 5° below the alignment |
| T16 → T17 | 244°, 4.5 D | none | 262 | not usable: T06 lies in line upstream (14.7 D), reduced setpoint in this sector |

TBD:
- Confirm the "no other wake" method: the IEC 61400-12-1 check above is a proposal.
- Direction sector width per pair (counts above use ±10°; free window of T06 → T10 ends at +9°).
  For T03 → T07 the strict window (from −3°) cuts off the measured dip centre: decide whether to centre the
  sector on the measured dip (about 205°).
- Pairs with one TuneUp test turbine and one reference turbine: split at
  2024-03-14 or exclude. Applies to T03 → T07 and T06 → T10 if 2024 data are used.

**N with the filtered 2023–2025 data** (same filters as the table above, from 2023-05-27; `pair_availability_2023_2025.csv`):
| Pair | N aligned | winter / spring / summer / fall |
|---|---|---|
| T11 → T14 | 10851 | 3407 / 1428 / 3108 / 2908 |
| T03 → T07 | 3330 | 744 / 581 / 981 / 1024 |
| T06 → T10 | 4396 | 889 / 909 / 1364 / 1234 |

TuneUp effect outside the wake (5–11 m/s, nacelle > 40° from the alignment), P_B/P_A before → after 2024-03-14:
T03 → T07 1.131 → 1.139, T06 → T10 1.097 → 1.011 (own check, 2026-12-30; no uncertainty calculated).

**Check with the whole farm in FLORIS** (`analysis/FLORIS/compare_wake_models_farm.py`, 21 turbines, same pairs and SCADA
records; 8 m/s, 2026-12-30): at the alignment all three models give the same loss as the isolated pair, and the upstream
turbine is never waked inside the ±20° windows. Other turbines change the loss by more than 2 percentage points only at the lower
edge: T11 → T14 below about 226°, T03 → T07 below about 194°; T06 → T10 only at the 204° edge (Gauss/GCH, 2.2).

Older count with 2024 added (pipeline NetCDF, 2024-01-01 – 2025-10-28, same filters):
| Pair | All | After the TuneUp works (2024-03-14 18:00) |
|---|---|---|
| T11 → T14 | 8530 | 7304 |
| T03 → T07 | 2634 | 2393 |
| T06 → T10 | 3681 | 3332 |

### Step 4 — Wake models vs SCADA

**Wake models: selected (Mirza, 2026-12-28)** — three FLORIS v4 models:
| Role | FLORIS `velocity_model` | Why |
|---|---|---|
| Simple baseline | Jensen + Jiménez (`jensen`) | Top-hat deficit, one parameter (`we`); used in the WES preprint 2026-120 |
| More advanced, same (Park) family | TurbOPark Gauss (`turboparkgauss`) | Gaussian shape, spread driven by turbulence along the wake (`A`); used in the WES preprint 2026-120 |
| Different approach | Gauss/GCH (`gauss`) | Self-similar Gaussian, spread = ka·TI + kb; FLORIS default |

Not selected: Empirical Gaussian (ignores ambient TI with default
`atmospheric_ti_gain` = 0), Cumulative Curl (its multi-wake summation matters
little for isolated pairs). Code: `analysis/floris/FLORIS_TEST.py` (`WAKE_MODELS`).

Ambient-TI check (T14, 238°, 8 m/s, TI 0.05 → 0.12, FLORIS defaults,
**placeholder NREL 5 MW turbine** — repeat with SWT-2.3-82): T14 wake loss
Jensen 0.673 → 0.673, TurbOPark Gauss 0.753 → 0.746, Gauss 0.828 → 0.727.
With default parameters, Jensen cannot show a season/hour difference through TI;
tuning `we` per bin (as in WindEurope 2024 poster PO210) is an option — TBD.

Former candidate list (kept for reference):
- FLORIS v4: Empirical Gaussian (`emgauss`), Gauss/GCH, Cumulative Curl,
  TurbOPark Gauss (`turboparkgauss`), Jensen + Jiménez (naive baseline).
- PyWake (optional cross-check): Niayifar/Zong Gaussian, TurboGaussian, Fuga,
  Blondel Super-Gaussian, Bastankhah/IEA37, NOJ.
- Starting point: RES public FLORIS v4 model of Hill of Towie
  (`hot_public.yaml` + `swt_2_3_82_generic.yaml`, FLORIS v4 default wake
  parameters; cite RES, BSD-3). Copied to `data/sample/floris_inputs/` with the
  RES turbine elevations (2026-12-28; source commit in the folder's README).
  The SWT-2.3-82 curves are generic (PyWake `GenericWindTurbine`), not
  manufacturer data — check against the SCADA power curve.
- Terrain: FLORIS has no terrain model. Option: terrain-corrected hub heights
  (59 m + elevation above the lowest turbine, 270–369 m a.s.l.) as a
  sensitivity case, with `wind_shear = 0`. Include or not — TBD (team).

Metrics:
| Metric | SCADA side | Model side |
|---|---|---|
| Power per turbine | cleaned `wtc_ActPower` | model turbine power |
| Power per pair | power ratio B/A (and/or deficit) per direction/speed bin | same ratio from the model |
| AEP | method TBD | method TBD |
| TI | method TBD (see below) | e.g. FLORIS `get_turbine_TIs()` |

Temporal comparisons: **seasonal** (winter, spring, summer, fall) and **daily** (hour of day).

TBD:
- Which models (and whether PyWake is used at all).
- Model inputs per time step: wind speed/direction source (upstream SCADA,
  ERA5 100 m, or LiDAR), ambient TI source, shear.
- Tune model parameters or use defaults?
- AEP method (e.g. measured-period energy vs. long-term wind distribution;
  how to handle filtered gaps).
- SCADA TI: needs a wind-speed standard deviation. The data dictionary says
  10-min fields carry `_stddev` suffixes depending on aggregation — check that
  `wtc_AcWindSp_stddev` (or similar) exists in our files. Nacelle anemometers
  sit behind the rotor → TI bias to check; ZX300 LiDAR TI (2025-08-21 onward)
  could be a free-stream reference.
- Error metrics (e.g. bias, RMSE) and the minimum samples per bin.

---

## 3. Verified facts (from the dataset docs in `data/sample/` and own checks)

| Item | Value | Source |
|---|---|---|
| Turbines | 21 × Siemens SWT-2.3-VS-82, 2.3 MW, hub 59 m, rotor 82 m (rotor layer ~18–100 m) | `README_HillofTowie.md` |
| Turbine metadata | `Hill_of_Towie_turbine_metadata.csv`: name, station ID, lat/lon, model, hub height, rotor diameter, COD | `README_HillofTowie.md` |
| Timestamps | **All UTC**. SCADA `TimeStamp` = **end** of 10-min period | data dictionary |
| Directions | Meteorological (from north, clockwise) | data dictionary |
| Turbine directions | **Turbine north** → northing correction needed before any directional analysis; corrections can change in time | data dictionary |
| Northing files | In `data/sample/`: `optimized_northing_corrections.yaml` (window 2016-01 – 2024-08) and `HOT_DY_Design_northing.yaml` (entries from 2019-10-14, covers 2024–2026). Entry `[turbine, start_utc, correction_deg]` valid until the next entry. **true = (turbine-north value + correction) mod 360**. 2025 changes: T02 2025-02-09 (+14.7°) and 2025-03-18 (+8.3°); T03 2025-08-07 (−177.5°); T12 2025-08-27 (+140.6°); T07 2025-08-29 (+39.4°) | RES companion repo, 2026-11-16 |
| Northing files agree | Where both are valid (2019-10-15 – 2024-09-01): median difference ≤ 0.8° for all turbines | `pywes.northing.compare_tables`, 2026-11-16 |
| Northing effect T11/T14 | nacelle T11 − T14: +9.8° → +0.5° after correction; nacelle − ERA5 wd100: T11 −1.3°, T14 −1.2° | own check, 2026-11-16 |
| AeroUp | Retrofit on all 21 turbines finished **2023-05-26** (T13 first, 2021-09) → 2024–2026 all post-AeroUp | `Hill_of_Towie_AeroUp_install_dates.csv` |
| TuneUp | **Pitch** TuneUp, deployed **2024-03-14** (works 07:00–18:00 UTC). Test turbines: T02, T03, T06, T08, T09, T13, T16, T20, T21. One-time change | RES configs, PEAK25 poster |
| Dynamic Yaw | Wake steering + collective yaw controller. Pre-campaign testing from **2025-10-28 13:00 UTC**; campaign Jan–Apr 2026 (13 turbines, 50 min ON / 50 min OFF). ON/OFF flag only in fastlog | RES presentation, `HOT_DY_exclusion_periods.yaml` |
| RES curtailment periods | 2024-01-28 – 02-01, 2024-04-09 – 04-13, 2024-06-28 – 06-29, **2024-08-09 – 09-28**, 2025-05-26 – 05-27, 2025-06-03 – 06-05 | `data/sample/HOT_DY_exclusion_periods.yaml` |
| `ShutdownDuration.csv` | Columns `TimeStamp_StartFormat`, `TurbineName`, `ShutdownDuration` (s per 10 min). Timestamp = **start** of period. Ends 2024-09-01 00:00 | file check, 2026-11-13 |
| Downtime proxy | `600 s − wtc_ScReToOp_timeon` equals `ShutdownDuration` in 99.1 % of 734,754 rows (Jan–Aug 2024) | own check, 2026-11-15 |
| Raw file overlap | Monthly files hold month-start 00:00 **and** next month-start 00:00 → duplicate keys across files | file heads, 2026-11-15 |
| Odd timestamps | `tblSCTurbine_2024_07` (18 rows) and `tblSCTurFlag_2025_12` (5 rows) write midnight without the time (`2024-08-01`) → parse the time before joining tables | file scan 2023–2025, 2026-12-30 |
| Sep 2025 gap | `tblSCTurbine_2025_09`: 50,506 of 90,720 expected records (55.7 %) | test run, 2026-11-15 |
| T16/T17 setpoint | T16 runs mostly at `wtc_PowerRef_endvalue` 1993 or 2116 kW; T16 + T17 cause ~77 % of `power_setpoint_reduced` removals. Cause unknown | test run, 2026-11-16 |
| T16/T17 setpoint depends on direction | 2025: T16 below 2300 kW in 69–89 % of records with nacelle at 200–250°, but ≤ 9 % at 255–295°; T17 67–83 % at 200–245°. Cause not documented | own check, 2026-12-28 |
| Alfin's 2025 files | `data/processed/HillOfTowie_2025_cleaned_SCADA/`: `Timestamp` = **start** of period (raw/NetCDF use the end). Still contain downtime, idling, reduced setpoint and Dynamic Yaw records. `Curtailed` is True for all normal operation above ~12.2 m/s and False for most reduced-setpoint records → do not filter with it. After filtering, they contain all but 1 of the 585,489 records the pipeline NetCDF keeps for 2025 | own check, 2026-12-28 |
| Alfin's 2025 files vs raw | Power, wind speed (`wtc_AcWindSp_mean`) and setpoint equal the raw values; only rows with missing signals were dropped (T11: 12 of 50,274; exception: 2 complete T05 rows). Downtime = `600 − wtc_ScReToOp_timeon`. Direction = `wtc_NacelPos_mean` + northing, **not** `wtc_ActualWindDirection`; the offsets fit `optimized_northing_corrections.yaml` plus the 2025 jumps of `HOT_DY_Design_northing.yaml`, so they differ from the pipeline (T11 0.30°, largest T05 1.58°) | own check, all 21 turbines, 2026-12-30 |
| `Curtailed` in Alfin's 2025 files | Behaves as a wind-speed threshold that rises with the setpoint (2300 kW: 12.194 m/s; 1993 kW: 11.40 m/s), always False above 25 m/s; no exception in 1,059,388 rows. Probably "reference power curve ≥ setpoint"; script not seen | own check, 2026-12-30 |
| Cleaning result (old run) | 1,500,507 of 2,162,931 records kept (idling −21.8 %, reduced setpoint −5.1 %, downtime −3.5 %); T16 27,712, T17 46,943 records. **Old run, before exclusions + northing** | 2026-11-16 |
| `wtc_ActualWindDirection` | In 10-min SCADA only from 2022-04 | CHANGELOG 2.1.0 / data dictionary |
| 10-min aggregates | Some circular signals may be aggregated without circular math | data dictionary |
| ZX300 LiDAR (2428) | Ground profiler ~280 m north of T11; 10-min 2025-08-21 – 2026-04-30; gives wind speed std. dev. and TI per height | data dictionary, README |
| ZXTM LiDAR (5060) | Nacelle LiDAR on T07; 10-min 2025-12-12 – 2026-04-30 (inside the Dynamic Yaw period) | data dictionary, README |
| Dataset DOI | Concept 10.5281/zenodo.14870021; v2.1.0 = 10.5281/zenodo.22662930 | CHANGELOG |

### Years before 2024 (checked 2026-11-16, nothing on disk)

| Period | Verdict | Why |
|---|---|---|
| 2016-01 – 2019-10-13 | usable with care | Only the v1 northing file, many large jumps |
| **2019-10-14 – 2021-09-22** | **best extra period** | Pre-AeroUp for all turbines, both northing files agree, no RES farm-wide exclusion |
| 2021-09-23 – 2023-05-26 | avoid for power | AeroUp rollout; RES curtailment 2022-09-03 – 2023-02-12 |
| 2023-05-27 – 2024-03-13 | usable | Post-AeroUp, pre-TuneUp; remove RES curtailment days in 2023 and T11 northing change 2023-12-06 |

Data on disk (`data/raw/`): SCADA **2023-01 – 2026-04** (2023 added, seen 2026-12-30), ERA5 2024-01 – 2026-04,
LiDAR 2428 + 5060, ShutdownDuration.

---

## 4. Status (2026-12-10)

**Done (useful for the 4 steps)**
- Repo, `src/pywes` package, `pip install -e .`, Spyder `# %%` workflow.
- Step 2: cleaning module + script, exclusion periods, northing (`src/pywes/northing.py`),
  before/after plots (tested on 2 months).
- Step 3: pair script tested on T11 → T14 (results not reviewed); three pairs selected (2026-12-28).

**Next**
- Step 1: team decides the final analysis period(s) and the season month boundaries.
- Step 2: full 2024–2025 re-run of the cleaning (new exclusions + northing).
- Step 3: confirm the "no other wake" check and the direction sector width.
- Step 4: define AEP and TI methods; decide default vs tuned wake parameters.

**Existing work outside the 4-step workflow** (kept in the repo, not part of the
current plan; use only if the team decides so — TBD):
ERA5 stability (`src/pywes/stability.py`, `scripts/download_era5.py`,
`analysis/stability_by_sector.py`), LiDAR loader/shear (`src/pywes/lidar.py`).

---

## 5. Sanity checks (run them, print OK / NOT OK)

**SCADA / pairs**
- Power ratio B/A < 1 (wake loss ≥ 0) for the downstream turbine in an aligned
  pair; if not → check sign conventions and northing.
- Wake loss maximum at the pair's alignment direction, roughly symmetric around it.
- Wake losses decrease above rated wind speed.
- Upstream turbine A behaves like a free-stream turbine (power curve close to
  the farm's free-stream turbines) — otherwise the "no other wake" check failed.

**Temporal**
- Wakes stronger and longer at night and in winter (more stable conditions);
  faster recovery by day and in summer (more unstable).
- Ambient TI higher by day, lower at night.
- Compare seasons/hours **in the same wind-speed bins** (mean wind speed differs
  between seasons and hours).

**Models**
- Single turbine, no wake → expected power/thrust curve.
- Model TI at a waked turbine > ambient TI.
- Model wake loss → 0 outside the pair's direction sector.

---

## 6. Known risks
- SCADA direction/yaw bias (northing) — biggest error source for pair binning.
- Some season × hour × direction × speed bins may have too few samples.
- No `ShutdownDuration` after 2024-08 → downtime filtering depends on the proxy.
- TuneUp (2024-03-14) changes power curves of 9 turbines → bias in power ratios.
- Nacelle-anemometer TI is affected by the rotor.
- Scope creep.

## 7. Open questions for the team
- Keep the AeroUp rollout (2023-01-01 – 2023-05-26) excluded? T06, T07, T10 and T11 still had AeroUp works in 2023.
- ERA5 2023 is not on disk: `analysis/turbine_comparison.py` uses no 2023 record until it is downloaded.
- Final analysis period(s); add a pre-2024 period?
- Season month boundaries, UTC vs local hour, minimum samples per bin.
- "No other wake" criterion (IEC-based check proposed).
- Tune or default wake parameters (e.g. Jensen `we` per season/TI bin); PyWake yes/no.
- Model input source for wind speed/direction/TI (SCADA, ERA5, LiDAR).
- AEP method; SCADA TI method.
- Keep "turbine pairs vs whole farm" and "parametric sensitivity" (from the
  previous simplified scope, Dec 2026)? Not in the 4-step workflow → TBD.
- Use the companion package `hot-open` for loading? New dependency → ask.

---

## 8. Decisions log
- Dataset: Hill of Towie open data (CC-BY-4.0).
- Workflow: the 4 steps in §1 (2026-12-10).
- Working title: "Validation of Wake Modelling with SCADA Data: Hill of Towie Case" (2026-12-11).
- Temporal bins: 4 seasons (winter, spring, summer, fall); daily analysis by hour of day (2026-12-11).
- Wake models: Jensen + Jiménez, TurbOPark Gauss, Gauss/GCH in FLORIS v4 (Mirza, 2026-12-28).
- Turbine pairs: T11 → T14, T03 → T07, T06 → T10 (Mirza, 2026-12-28); backups T03 → T04, T02 → T05; T16 → T17 dropped.
- Replaced 2026-12-28 (same day, correction by Mirza): pair T03 → T04 → now T03 → T07.
- Main library: FLORIS v4; PyWake only as optional cross-check (earlier decision,
  still valid unless the model selection changes it).
- Steady-state models for 10-min data; dynamic models (OFF/FLORIDyn) = outlook only.
- IDE: Spyder, `.py` files with `# %%` cells in `analysis/`.
- Replaced 2026-12-10: "FLORIS model order emgauss → Gauss/GCH → Cumulative Curl
  → TurbOPark → Jensen + Jiménez" → now only a **candidate list**; model
  selection is open (§2 Step 4).
- Replaced 2026-12-10: stability classes from ERA5 Obukhov length (after Tuna,
  Bingöl & Sofuoğlu 2026), shear classes, per-class FLORIS tuning, wake steering,
  forecasting → not part of the workflow (seasonal/daily comparison instead).
- Replaced 2026-12-10: LiDAR to check ERA5 stability/shear → not in the workflow;
  LiDAR only as a possible TI/wind reference (TBD).

## 9. References to build on (cite in the paper)
- Hill of Towie dataset: concept DOI 10.5281/zenodo.14870021; v2.1.0 DOI 10.5281/zenodo.22662930.
- RES companion repo (northing, exclusions, public FLORIS model, BSD-3):
  https://github.com/resgroup/hill-of-towie-open-source-analysis
- RES (Clerc, Torner et al.), Dynamic Yaw presentation, WindEurope Technology Workshop 2026:
  https://www.res-group.com/alex-clerc-dynamic-yaw-wind-europe-tech-presentation
- RES (Clerc), PEAK25 poster — AeroUp + TuneUp: https://www.res-group.com/wp-content/uploads/2026/05/PEAK25_Poster_Alex_Clerc.pdf
- FLORIS docs: https://natlabrockies.github.io/floris/
- WES preprint 2026-120 — SCADA calibration of Jensen/TurbOPark.
- BrightWind poster, WindEurope Tech Workshop 2025 (PO077) — SCADA wake losses (Kelmarsh/Penmanshiel).
- WindEurope 2024 poster PO210 — condition-dependent wake decay coefficient.
- TU Delft thesis (Lillgrund) — FLORIS calibrated on SCADA.
- Becker et al. (2025), WES 10, 1055 — OFF / FLORIDyn (outlook).
- Tuna, Bingöl & Sofuoğlu (2026), J. Wind Eng. Ind. Aerodyn. 272, 106396; Tuna & Bingöl (2020),
  Energies 13, 89 — background for seasonal/diurnal wake behaviour (stability), if used.

---

## 10. End-of-project checklist
- [ ] Decide whether to add the Spyder setup steps back to `README.md`.
- [ ] Fill attribution, citation and DOI in `data/README.md`; remove the "Claude generated" warning after checking.
- [ ] Final figures in `results/figures/`, no data or credentials committed.
- [ ] Every filter in the paper has a removed-samples count.

---

## 11. Change log
- 2026-11-10 – 2026-11-16: first roadmap (stability-aware wake modelling and steering);
  data facts verified in that period are kept in §3. Full old version: git history.
- 2026-12-10: File recreated for the new 4-step workflow (time periods → SCADA
  cleaning → isolated turbine pairs → wake models vs SCADA). Stability, shear,
  steering and forecasting phases removed; old decisions marked "replaced" in §8;
  wake model selection open.
- 2026-12-11: Working title set; Step 1 decisions: 4 seasons (winter, spring, summer, fall) and hour-of-day bins.
- 2026-12-28: Step 4 wake models selected (Jensen + Jiménez, TurbOPark Gauss, Gauss/GCH); ambient-TI check added.
- 2026-12-28: RES FLORIS inputs (SWT-2.3-82, farm model) and turbine elevations copied to `data/sample/floris_inputs/`; terrain option noted in Step 4.
- 2026-12-28: Step 3 pair candidates and the T16/T17 result added (`analysis/pair_selection.py`); facts on Alfin's 2025 files added to §3.
- 2026-12-28: Step 3 pairs selected (T11 → T14, T03 → T04, T06 → T10); record counts with 2024 added.
- 2026-12-28: Step 3 pair corrected by Mirza: T03 → T07 instead of T03 → T04; counts and direction note updated.
- 2026-12-30: §3: Alfin's 2025 files compared with the raw data (northing source, downtime proxy, `Curtailed` rule).
- 2026-12-30: Step 2: basic filter script for 2023–2025 added, Alfin's 2025 files no longer used; §3: odd timestamps, 2023 data on disk.
- 2026-12-30: All analysis scripts switched to the filtered 2023–2025 data (`pywes.filtered_scada`); `select_pair_directions_2025.py` renamed to `select_pair_directions_2023_2025.py`; new pair counts in Step 3.
- 2026-12-30: `analysis/FLORIS/compare_wake_models_farm.py` added (all 21 turbines in FLORIS, same three pairs); result in Step 3.
