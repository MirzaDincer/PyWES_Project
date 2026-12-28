# PyWES_Project

**_Claude Generated Text, might contain wrong information. Will be updated later_**

**Validation of Wake Modelling with SCADA Data: Hill of Towie Case**
Term paper for *Python for Wind Energy Systems (PyWES)*, Hochschule Flensburg, WiSe 2026/27.

Team: Mirza Dincer, Alfin Jose, Alan Anil Abraham

## About

Wind turbine wakes reduce the power of downstream turbines. In this project we compare analytical wake models
against measured SCADA data of the Hill of Towie wind farm (Scotland).

Workflow:

1. **Choose suitable time periods** for the wake analysis.
2. **Clean and filter the SCADA data.**
3. **Find turbine pairs:** upstream–downstream pairs with no wake interaction from any other turbine.
4. **Compare wake models against SCADA:** power per turbine, power per pair, Annual Energy Production (AEP)
   and turbulence intensity (TI) — overall, per season (winter, spring, summer, fall) and per hour of day.
   The wake models are not selected yet.

Details, open decisions and status: [`docs/ROADMAP.md`](docs/ROADMAP.md).

## Repository structure

```
PyWES_Project/
├── data/
│   ├── raw/          # downloaded SCADA / ERA5 files (not tracked by git)
│   ├── processed/    # cleaned, merged data (not tracked by git)
│   ├── sample/       # small example files that are tracked
│   └── README.md     # data sources, download steps, attribution
├── analysis/         # analysis scripts with Spyder cells (# %%)
├── scripts/          # download and processing scripts
├── src/pywes/        # reusable project code
├── results/figures/  # final figures for the paper
├── docs/             # notes, profile, term paper drafts
├── requirements.txt
└── LICENSE
```

## Setup

```bash
# create and activate a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

# install dependencies and this project (editable)
pip install -r requirements.txt
pip install -e .
```

To download ERA5 data you need a free Copernicus Climate Data Store (CDS) account and an API key.
Keep the key in your home folder (`.cdsapirc`) — **never commit it**.

## Data

The raw data is **not** stored in this repository. See [`data/README.md`](data/README.md) for sources,
download steps and the required attribution.

## Main tools

- [FLORIS](https://github.com/NatLabRockies/floris) — engineering wake models (model selection TBD)
- [PyWake](https://topfarm.pages.windenergy.dtu.dk/PyWake/) — optional cross-check of wake models
- [OpenOA](https://openoa.readthedocs.io) — optional, SCADA-based wake loss analysis
- NumPy, Pandas, xarray, Matplotlib

## Workflow notes

- Work on a branch, open a pull request, and let one teammate review before merging to `main`.
- Prefer `.py` scripts with `# %%` cells over Jupyter notebooks — they give clean diffs and run directly in Spyder.
- Use the paths from `pywes.paths` (e.g. `RAW_DIR`, `FIGURES_DIR`) instead of typing folder paths by hand.
- Save only final figures in `results/figures/`; put drafts in `results/figures/draft/` (ignored).

## License

Code: [MIT License](LICENSE).
Data: belongs to the original providers and is used under their licenses — see [`data/README.md`](data/README.md).
