# Revised report and evaluation evidence

The [revised project report](reports/Satellite_Image_to_3D_Reconstruction_Revised_Report.docx) presents **Satellite Image to 3D Scene Reconstruction**, using computational geometry and procedural reconstruction. Satellite AI Fusion 3D remains the historical software name.

The repository copy preserves the latest local Word document byte for byte. Its checksum is in [report_manifest.json](reports/report_manifest.json). It incorporates the supplied supervisor meeting records and institutional ethics-record link. The submission acknowledgement and formal approval status are distinguished in the report.

## Research revisions

The report clarifies the research gap and method selection, compares existing approaches, diagrams roof reconstruction and vegetation proposals, explains parameter choices, separates project contributions from dependencies, and consolidates geographic results.

The evaluated default path uses mapped geometry, optional raster evidence, robust fitting and procedural meshes. Optional AI adapters and cited papers do not establish that trained models produced these evaluated scenes.

## Retained quantitative evidence

Records under [evaluation/2026-12-11](evaluation/2026-12-11) include:

- [Numeric results and protocol](evaluation/2026-12-11/evaluation_results.json): 20 analytic roof trials with 2,000 new evaluation coordinates per trial, historical site residuals and a tree-cap sweep.
- [Original evaluation script](evaluation/2026-12-11/evaluation_script_20261211.py): unchanged historical script matching the hash in the archived results. Its original paths require the local experiment archive.
- [Regression log](evaluation/2026-12-11/tests.log): 62 passing tests recorded on 11 December.
- [Historical geometry checks](evaluation/2026-12-11/artifact_validation.json) and [browser checks](evaluation/2026-12-11/browser_validation.json).
- [Location records](evaluation/2026-12-11/location_results.json) and [541 canopy proposals](evaluation/2026-12-11/trees.json).

These experiments use idealised roof families and historical construction sources. Correct pitched roof family and bay count occur in 10 of 15 pitched trials. The 18 m display cap additionally affects 19 of 541 placements after crown-size scaling. These results do not establish independent site accuracy or tree detection precision and recall. ISPRS and WHU remain proposed external benchmarks.

## Reproduce the component evaluation

The [17 December verification](TEST_RESULTS.md) reruns the 62-test suite and reproduces the archived numeric experiment results using the repository-ready evidence paths.

From the repository root, install the dependencies and use the bundled tree assets:

```bash
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python3 -m unittest discover -s tests -v
.venv/bin/python3 scripts/evaluate_dissertation_20261211.py
```

The current script reads the committed evidence by default and writes a new dated directory under `outputs/evaluation_runs`. Use `--evidence-dir` or `--output-dir` to select different paths. The destination must not already exist so a repeat run cannot replace the archived results. The numeric method is unchanged from the original experiment; timestamps, source hashes and environment-dependent floating-point values can differ.

## Scene reproduction and archived report builders

See [LOCATION_WORKFLOW.md](LOCATION_WORKFLOW.md) for scene generation and [ROOF_GEOMETRY_RECONSTRUCTION.md](ROOF_GEOMETRY_RECONSTRUCTION.md) for the roof method. Tree source and licensing records are in [assets/trees](../assets/trees).

Historical report builders and browser validators refer to local experiment outputs, original screenshots and, in some cases, machine-specific paths. The full generated-output archive and elevation rasters are not committed. The Word report is self-contained, while rebuilding every historical report or visual comparison requires those archived inputs and document-authoring dependencies. The component evaluation above uses the committed evidence and does not require the full archive.
