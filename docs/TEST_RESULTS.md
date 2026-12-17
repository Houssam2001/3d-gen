# Workflow test results

## Repository update verification on 17 December 2026

The complete unit/regression suite passes all 62 tests. The component-evaluation script also reproduces all archived synthetic trial metrics, tree-cap sensitivity values and historical result summaries exactly in the existing project environment.

- [Current regression log](evaluation/2026-12-17/tests.log)
- [Current component evaluation](evaluation/2026-12-17/evaluation_results.json)
- [Original experiment protocol and records](evaluation/2026-12-11/evaluation_results.json)
- [Revised report and reproduction instructions](REPORT.md)

These results verify specified software behaviour and reproducibility of the component experiment. Independent real-world geometric accuracy, tree detection precision/recall and participant usability remain unmeasured.

## Initial workflow audit

Executed on 5 November 2026 in the existing Python 3.13.2 project environment.

| Verification | Result | Evidence |
| --- | --- | --- |
| Regression suite | 9 tests passed | outputs/workflow_review/regression_tests.log |
| Offline real CLI with socket guard | Passed; 0 network attempts | outputs/workflow_review/offline_verified/validation.json |
| Panorama identity | 2 records, 2 distinct paths, matching point metadata | offline_verified/points_panoramas_metadata.json |
| Artifact integrity | 27 SHA256 checks passed | offline_verified/run_manifest.json |
| GLB independent reload | 543 geometries, 36710 faces, finite vertices | offline_verified/validation.json |
| Actual HTTP routes and subprocess | Passed | dashboard_verified/validation.json |
| Live tiles and OSM | 1 tile, 9 building records; 36 proposals | live_data/geo_context.json and run_summary.json |
| Elevation | Unavailable in live case | live_data/geo_context.json |
| Street View field checks | Not performed; key unavailable | streetview_coverage.json |

The offline pipeline took 12.551 seconds; the live case took 31.388 seconds; the API-submitted offline pipeline took 12.546 seconds. These single timings are not a benchmark or controlled comparison. No ground-truth accuracy metric was computed. Browser interaction and trained neural-model inference were not verified.

The baseline exceeded a one-point cap and reused panorama files. The revised one-point run returned one record. The offline and HTTP validators demonstrate a two-point run with distinct files. Exact commands and verification boundaries appear in WORKFLOW.md. Validation-result files are excluded from pipeline artifact hashes because the test harness writes them after the pipeline completes.
