# CLAUDE.md

## Project Context
- **Name and purpose:** PyWES_Project — team term paper for *Python for Wind Energy Systems*, Hochschule Flensburg, WiSe 2026/27. Working title: "Validation of Wake Modelling with SCADA Data: Hill of Towie Case". We compare analytical wake models against cleaned SCADA data of the Hill of Towie wind farm, using isolated upstream–downstream turbine pairs, and check how the agreement changes with season and time of day. It is a course project, not a publication: reusing published methods is fine when cited.
- **Tech stack:** Python ≥ 3.10, NumPy, Pandas, SciPy, xarray/netCDF4, Matplotlib, FLORIS v4 (main wake-model library; the wake models themselves are not selected yet), cdsapi (ERA5 download). IDE: Spyder. Optional: PyWake, OpenOA, scikit-learn. No database. Full list in `requirements.txt`.
- **Repository structure:**
  - `src/pywes/` — reusable project code (installed as package `pywes`); paths in `src/pywes/paths.py`
  - `scripts/` — download and processing scripts
  - `analysis/` — analysis scripts with Spyder cells (`# %%`)
  - `data/raw/`, `data/processed/` — local only, git-ignored; `data/sample/` — small tracked files; sources and attribution in `data/README.md`
  - `results/figures/` — final figures for the paper (`draft/` is ignored)
  - `docs/` — notes, course profile, paper drafts

## Workflow (4 steps — keep this in focus)
1. **Choose suitable time periods** for the wake analysis (criteria and current candidate in `docs/ROADMAP.md` §2).
2. **Clean and filter the SCADA data** (`src/pywes/scada_cleaning.py`; report removed samples per filter).
3. **Find turbine pairs:** upstream–downstream pairs with no wake interaction from any other turbine.
4. **Compare wake models against SCADA:** power per turbine, power per pair, AEP and turbulence intensity (TI); overall, per season (winter, spring, summer, fall) and per hour of day. Wake models are **not selected yet** (open decision; candidate list in `docs/ROADMAP.md`).

Anything outside these 4 steps (e.g. stability classes, shear classes, wake steering, forecasting) is out of scope unless the team decides otherwise — ask first.

## Commands (Windows first; run from repo root)
```powershell
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pip install -e .                  # makes `import pywes` work everywhere
python scripts/<script_name>.py   # run a pipeline step
python -c "import floris, pywes; print(floris.__version__)"   # quick environment check
```
- **Tests:** no test suite yet. When `tests/` exists, run `pytest`. Check new functions on simple cases with known answers (e.g. a single turbine, or zero yaw).
- **Linting/formatting:** no linter is configured. Follow the style of the existing code; do not add tooling without asking.

## Coding conventions
- Use paths from `pywes.paths` (`RAW_DIR`, `PROCESSED_DIR`, `FIGURES_DIR`); never hard-code absolute paths like `D:\...` and don't rely on the current working directory (Spyder may change it).
- Use FLORIS v4 API (`FlorisModel`, `fmodel.set(...)`, `fmodel.run()`). Check the current docs before using an API you are unsure of: https://natlabrockies.github.io/floris/
- Put reusable logic in `src/pywes/`; keep analysis scripts thin (load → call functions → plot).
- Write analysis code as `.py` files split into `# %%` cells for Spyder, not `.ipynb` notebooks.
- Write short docstrings with units (m/s, deg, kW). Keep wind directions in meteorological convention (deg, from north).
- Raw data is read-only: write cleaned output to `data/processed/`.
- Comments and docs in simple, clear English.

## Boundaries
**Never:**
- Commit or stage anything from `data/raw/`, `data/processed/`, large data files (`.nc`, `.grib`, `.parquet`, `.zip`) or credentials (`.env`, `.cdsapirc`, API keys). See `.gitignore`.
- Invent references, dataset details, numbers or results. If something can't be verified, say so.
- Modify or delete raw data files.
- Hide failing steps or silently drop data; report filters and how many samples they removed.

**Ask before:**
- Adding, removing or upgrading dependencies (`requirements.txt`, `pyproject.toml`).
- Starting large downloads or ERA5 requests (time and CDS quota).
- Committing, pushing, creating branches, or any history rewrite (`rebase`, `reset --hard`, force push).
- Changing `LICENSE`, `README.md` structure, data attribution in `data/README.md`, or the folder layout.
- Expanding scope beyond the 4-step workflow (stability/shear classes, wake steering, ML forecasting, extra wind farms), or fixing the wake-model choice before the team decides.
- Deleting or overwriting files in `results/figures/` or `docs/`.

## Physics sanity checks
- Wake losses must be ≥ 0 for the downstream turbine in a pair aligned with the wind direction; check sign conventions and northing if not.
- Wake loss is largest at the pair's alignment direction and decreases above rated wind speed.
- Wakes should be stronger at night and in winter (more stable) and recover faster by day and in summer (more unstable); ambient TI should be higher by day.
- Compare seasons and hours in the same wind-speed bins.

## Planned later
- The Spyder installation/setup steps (choosing the `.venv` interpreter, installing `spyder-kernels`) were removed from `README.md` for now. When the project is close to its end (final cleanup before submission), remind Mirza to decide whether to add them back.

## Workflow
- Work on feature branches; merge to `main` through a pull request reviewed by a teammate.
- Don't commit Spyder project settings (`.spyproject/` is git-ignored).
- Cite sources for methods and data in code comments or `docs/`.

## Roadmap
- `docs/ROADMAP.md` holds the 4-step workflow with details and TBD items, current status, verified data facts, sanity checks and decisions. Read it at the start of project work.
- Claude may update `docs/ROADMAP.md` without asking whenever it is useful (step finished, decision made, new fact or risk). Follow the update rules at the top of that file and tell Mirza in one line what changed.
