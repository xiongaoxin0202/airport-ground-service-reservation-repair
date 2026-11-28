# M21 reproducibility archive

This archive supports “Completion-triggered repair of airport ground-service reservations” (Aoxin Xiong and Wei Zhang, Civil Aviation University of China).

## Contents

- `paper_M21/`: the final single manuscript with Appendices A–J, front matter, portal text, Markdown source, builders, table sidecars, figure scripts, review reports and verification records. Duplicate appendix result tables and replay panels have been removed; there is no separate supplementary document.
- `paper_M21/experiments_M20/`: corrected policy-bound, release-key, boundary, resource-hold, horizon and cost runners, rows, analysis, compiler reports, fault tests and raw-audit summaries.
- `paper_M21/experiments_M21/`: repair-enabled N=8/16/32/64 scaling runner, 320-run summary, diagnostics validation, calibration tables and representative raw exports.
- `paper_M21/runtime/`: Configuration A simulation and repair engine with low-overhead scaling diagnostics.
- `paper_M21/compiler/`: scalar and batched source-layer compiler, Configuration B engine, benchmark and integration scripts.
- `paper_M21/03_图表/`: PNG sources used by the document builders. The complete 60-file vector/raster figure set is in `paper_M21/Submission_Figures_M21/`.
- `paper_M21/source/equation_donor_m21.docx`: genuine desktop-MathType objects used by the transplant script.
- `archive_manifest.json`: sizes and SHA-256 values for every compact-archive member except the manifest itself.

## Separate large files

- `Raw_Exports_Full_M21.zip`: 3,200 legacy retained/transfer/new raw exports, retained as provenance. Eighty superseded M19 zone-hold files retain the documented cross-view mismatch and are not used for M21 conclusions.
- `M20_Corrected_Raw_M21.zip`: 1,760 corrected M20 quality raw exports.
- `M21_Corrected_Raw_M21.zip`: 320 repair-enabled scaling raw exports; all seven audits pass.
- `Source_Assets_M21.zip`: licensed source meshes, textures, conversion sources and license files.

The separate files are not duplicated inside the compact archive. Their sizes and SHA-256 values are listed in `separate_files_manifest.json` in the submission package.

## Run recipe

Use Windows with Python 3.12 and install `paper_M21/requirements_M21.txt`. The bundled Shapely directories may be added to PYTHONPATH if the default DLL search path is too long. Visible Microsoft Word is required only for PDF export. Desktop MathType 7 is required only to edit existing equation objects; rebuilding uses the included genuine donor document.

1. Set the extracted archive root as the working directory.
2. Rebuild the M20 corrected studies with `python paper_M21/experiments_M20/run_studies_m20.py --study B --workers 12 --clean`, then D, E, G and H; run `run_cost_m20.py --repeat 3` and `analyze_m20.py`.
3. Rebuild the M21 scaling study with `python paper_M21/experiments_M21/run_scaling_m21.py --workers 12 --clean`.
4. Run `make_tables_m21.py` and `assemble_manuscript_m21.py` from `paper_M21/experiments_M21/`.
5. Rebuild figures with `paper_M21/scripts/`, including `make_fig1.py`, `make_figs_data_m21.py`, `make_fig11_m21.py` and `make_fig_scaling_m21.py`.
6. Build the base DOCX with `build_simpat_template_m21.py`, run `transplant_mathtype_donor_m21.py`, export the PDF with `export_m21_pdf.py`, build front matter, package figures, build the workbook and stage metadata.
7. Run `python paper_M21/source/verify_polish_m21.py` to confirm preservation of numerical evidence, citations, display equations and object counts after the full-text editorial pass.
8. Run `fault_injection_m20.py`, `audit_m20_results_m20.py`, `audit_full_raw_m20.py` and the M21 scaling audits; then run `python paper_M21/source/verify_final_package_m21.py --require-archive`.

The final MathType recipe uses OOXML transplantation from genuine desktop-MathType objects and formula-level semantic anchors. It does not call the defective MathType COM conversion interface. The public repository DOI remains an author action after deposit.
