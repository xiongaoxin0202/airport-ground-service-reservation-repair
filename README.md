# Airport ground-service reservation repair

Code, derived data and reproduction materials for:

**Completion-triggered repair of airport ground-service reservations**  
Aoxin Xiong and Wei Zhang  
*Simulation Modelling Practice and Theory* (submission version)

## Repository contents

- `runtime/` — Configuration A discrete-event apron model and completion-conditioned suffix-repair engine.
- `compiler/` — source-geometry layer compiler, Configuration B execution code, configurations and numerical scenes.
- `experiments_M20/` — retained-study, policy-bound, release-key, boundary, resource-hold, horizon and cost runners; per-run rows and analysis outputs.
- `experiments_M21/` — repair-enabled scaling runner, 320 audited raw exports, per-run rows and summaries.
- `scripts/` — figure builders and the retained-run reanalysis script used for Table 8 and Section 6.9.
- `source/` — manuscript Markdown, table sidecars and DOCX/MathType builders.
- `figures/` — final vector figures (PDF/SVG).
- `assets/licenses/` — license files for third-party geometry and web libraries.
- `docs/` — provenance, external reference checks and editorial verification records.

## Reproduction environment

Tested with Python 3.12 on Windows.

```bash
python -m pip install -r requirements.txt
```

The code uses NumPy, SciPy, Shapely, trimesh, Matplotlib, python-docx, openpyxl, lxml, Pillow, PyMuPDF and latex2mathml. Microsoft Word and MathType are required only for rebuilding the submission DOCX; they are not required for the simulation analyses.

## Reproduce the principal analyses

From the repository root:

```bash
python experiments_M20/run_studies_m20.py --study B --workers 12 --clean
python experiments_M20/run_studies_m20.py --study D --workers 12 --clean
python experiments_M20/run_studies_m20.py --study E --workers 12 --clean
python experiments_M20/run_studies_m20.py --study G --workers 12 --clean
python experiments_M20/run_studies_m20.py --study H --workers 12 --clean
python experiments_M20/run_cost_m20.py --repeat 3
python experiments_M20/analyze_m20.py
python experiments_M21/run_scaling_m21.py --workers 12 --clean
python experiments_M21/make_tables_m21.py
python experiments_M21/assemble_manuscript_m21.py
```

`scripts/reanalyze_retained.py` recomputes the resource-hold arm means and matched scaling summaries from this repository:

```bash
python scripts/reanalyze_retained.py .
```

## Data statement

All flight, task, vehicle, crew and outage records in this repository are synthetic. No confidential airport operating records were used. The supplied Tianjin network SVG and flight workbook were inspected but lack an operational source system, extraction audit and airport authorization; they are not treated as real-airport calibration data.

The repository includes per-run rows for the retained and sensitivity studies. The 320 repair-enabled scaling raw exports are provided as the GitHub Release asset `M21_Corrected_Raw_M21.zip`. The 557 MB legacy raw archive is not included because of size; its structure and audit scope are documented in `docs/REPRODUCIBILITY.md`.

## Model assets and third-party materials

Converted GPL-licensed aircraft and GSE meshes are **not redistributed** in this repository because the corresponding original source directories and conversion scripts are not bundled. The exact source repositories, commits and license files are listed in `assets/README.md`. Numerical scene configurations, source manifests and the code required to compile geometry are included.

OpenStreetMap data are © OpenStreetMap contributors and available under the ODbL. The retained Overpass snapshot timestamp, download time and query SHA-256 are recorded in the manuscript and `docs/M21_external_checks.md`.

## Citation

Please cite the associated manuscript and the archived release when using these materials. Third-party assets retain their original licenses; see `assets/licenses/` and `assets/README.md`.

## Contact

Aoxin Xiong and Wei Zhang  
Civil Aviation University of China  
Corresponding author: weizhang@cauc.edu.cn
