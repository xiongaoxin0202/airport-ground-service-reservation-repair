# Airport ground-service reservation repair

Code, derived data and reproduction materials for:

**Completion-triggered suffix repair of airport ground-service reservations: verified simulation and a six-day Tianjin workload**  
Aoxin Xiong and Wei Zhang  
*Simulation Modelling Practice and Theory* (submission version)

## Repository contents

- `runtime/` — Configuration A discrete-event apron model and completion-conditioned suffix-repair engine.
- `compiler/` — source-geometry layer compiler, Configuration B execution code, configurations and numerical scenes.
- `experiments_M20/` — retained-study, policy-bound, release-key, boundary, resource-hold, horizon and cost runners; per-run rows and analysis outputs.
- `experiments_M21/` — repair-enabled scaling runner, 320 audited raw exports, per-run rows and summaries.
- `tianjin_M26/` — six-day Tianjin reconstruction and paired-simulation package: reconstruction and simulation code, derived movement and turn tables, frozen public inputs (OpenStreetMap, METAR and airport-website snapshots), model inputs, per-run rows/turns/audits, figure source data, λ = 1.5/1.9 sensitivity results, M26 Figs. 14–17 and SHA-256 manifests. See `tianjin_M26/README_M26.md`.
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

The six-day Tianjin reconstruction and paired simulation can be rerun from the archived inputs as follows:

```bash
cd tianjin_M26
python -B -X utf8 run_reconstruction.py --jobs 4 --replicates 3
python -B -X utf8 summarize_reconstruction.py
```

The frozen per-run rows, turns and audit outputs are also included, so the reported quantities can be checked without rerunning the simulations. Scripts in `tianjin_M26/scripts_m26/` are archived from the analysis workspace; adjust their top-level path constant from the frozen M25 directory to the repository `tianjin_M26/` directory before rerunning those auxiliary scripts.

## Data statement

The controlled-study records in `runtime/`, `compiler/`, `experiments_M20/` and `experiments_M21/` are synthetic; no confidential airport operating records are used there. The repository includes per-run rows for the retained and sensitivity studies. The 320 repair-enabled scaling raw exports are provided as the GitHub Release asset `M21_Corrected_Raw_M21.zip` (tag `m21-data-v1`). The 557 MB legacy raw archive is not included because of size; its structure and audit scope are documented in `docs/REPRODUCIBILITY.md`.

The Tianjin case in `tianjin_M26/` is a rule-based reconstruction and simulation stress test based on author-supplied movement records for 7–9 August and 6–8 October 2025 and public OpenStreetMap, METAR and airport-website information. It is not an operational validation, an airport-certified capacity/layout model or a field performance claim. The source workbook `flights.xlsx` is not redistributed. The compact reconstruction package in `tianjin_M26/` contains the code, derived movement and turn tables, frozen public-source snapshots, model inputs, results, audits and figure source data; the twelve compressed raw simulation exports are provided as the GitHub Release asset `Tianjin_Raw_Exports_M26.zip` under tag `m26-tianjin-data-v1`.

## Model assets and third-party materials

Converted GPL-licensed aircraft and GSE meshes are **not redistributed** in this repository because the corresponding original source directories and conversion scripts are not bundled. The exact source repositories, commits and license files are listed in `assets/README.md`. Numerical scene configurations, source manifests and the code required to compile geometry are included.

OpenStreetMap data are © OpenStreetMap contributors and available under the ODbL. The retained Overpass snapshot timestamp, download time and query SHA-256 are recorded in the manuscript and `docs/M21_external_checks.md`.

## Citation

Please cite the associated manuscript and the archived release when using these materials. Release assets: `M21_Corrected_Raw_M21.zip` (tag `m21-data-v1`) and `Tianjin_Raw_Exports_M26.zip` (tag `m26-tianjin-data-v1`). Third-party assets retain their original licenses; see `assets/licenses/` and `assets/README.md`.

## Contact

Aoxin Xiong and Wei Zhang  
Civil Aviation University of China  
Corresponding author: weizhang@cauc.edu.cn
