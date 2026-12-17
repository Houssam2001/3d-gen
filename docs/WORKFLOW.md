# Workflow and reproducibility

For the revised 6 November 2026 implementation, use [Location to 3D workflow](LOCATION_WORKFLOW.md). The notes below describe the earlier dissertation audit.

Reviewed 5 November 2026. Read INITIAL_WORKFLOW_AUDIT.md for the pre-change evidence and SOURCES.md for paper and data provenance.

## Installation and execution

From the repository root, create a Python virtual environment and install requirements.txt. The reviewed environment runs Python 3.13.2. The existing .venv configuration contains stale 3.14 metadata from before the directory move, so use the interpreter version recorded in each run manifest. A fresh environment is preferable for replication.

```bash
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements.txt
.venv/bin/python3 src/main.py --offline \
  --image examples/parnham_satellite.png \
  --lat 50.800689 --lon -2.7451297 \
  --area-width-m 1000 --area-height-m 717 \
  --max-point-panoramas 2 --output-dir outputs/new_experiment
```

Offline mode requires explicit coordinates and extents, disables downloads, OSM, elevation, scraping, automatic diffusion and environment credentials, and rejects external adapters. Satellite input is essential; no substitute image or location is fabricated. --max-point-panoramas 0 disables point imagery. Explicit --output overrides the default GLB location inside --output-dir.

## Processing stages

1. Resolve and validate image, coordinate and physical extent inputs. Failed geolocation raises an error. Width and height must be positive, latitude and longitude finite, and the tile grid odd. Optional scale matching requires --calibrate-scale because matching the largest detected blob to the largest OSM footprint is not verified correspondence.
2. Collect optional satellite tiles, OSM ways, coarse elevation and Commons photographs. Use --no-scrape-images, --no-elevation, --no-use-osm and --no-download-tiles to control individual sources. A zero reference-image limit skips reverse place lookup. Commons retrieval now keeps file-page URL, download URL and available licence metadata in the image-analysis records.
3. Preserve the input image geometry while applying local contrast, sharpness and median filtering. The existing panorama_stitched and panorama_enhanced filenames are legacy names for top-down images, not observed ground panoramas.
4. Compute segmentation masks, pseudo-depth, a visualization heat score and object dimensions. External depth input is converted to grayscale by the existing adapter, so a calibrated metric-depth ingestion path remains future work. Width and length use metres per pixel; heuristic heights are not survey measurements.
5. Merge reference points, detected-object centres and survey-grid points once. Apply one global point limit and generate each panorama once. Numbered files are regenerated instead of accepting unrelated cached imagery. All output metadata marks these images as synthetic and unvalidated.
6. Build procedural terrain, buildings and ground features; export GLB and scene-graph files. Optional --use-sat2city and --use-ssrecon enable procedural approximations only. Both are disabled by default.
7. Save summary and run_manifest.json with sanitized parameters, package versions, elapsed time, input/code/output SHA256 hashes and source availability. Hashes establish identity; they do not prove geometric accuracy.

## Live-data case

```bash
.venv/bin/python3 src/main.py \
  --image examples/parnham_satellite.png \
  --lat 50.800689 --lon -2.7451297 \
  --area-width-m 1000 --area-height-m 717 \
  --tile-grid 1 --max-internet-images 0 --max-point-panoramas 1 \
  --use-local-sd false --ai-object-detector none \
  --use-sat2city --use-ssrecon --output-dir outputs/live_experiment
```

This uses live tiles, OSM and elevation when reachable. The supplied image remains the processing base; downloading a tile does not imply the tile replaces it. Requests may fall back or fail, so inspect geo_context.json and the manifest rather than inferring data availability from a zero exit status. When no input image is supplied, mosaic extent and centre need additional georeferencing validation before measurement use.

## Verification commands

```bash
.venv/bin/python3 -m unittest discover -s tests -v
.venv/bin/python3 scripts/validate_workflow.py
.venv/bin/python3 scripts/validate_dashboard.py
.venv/bin/python3 scripts/check_streetview_coverage.py
```

The first command tests input rejection, missing imagery, failed geolocation, point limits, stale imagery, disabled approximations, API reservation and Street View status semantics. validate_workflow.py executes the real CLI with socket connections blocked and fake environment credentials, then checks unique panorama paths, image sizes, metadata, hashes and GLB geometry. validate_dashboard.py uses actual HTTP routes through FastAPI TestClient and the real pipeline subprocess. It does not test browser rendering or interaction. httpx is needed for this development check.

The Street View coverage command uses GOOGLE_MAPS_API_KEY when supplied and otherwise writes not_checked. It retrieves metadata, not imagery. See STREETVIEW_COVERAGE.md for interpretation.

## Evidence and limitations

Use a fresh output directory per experiment. The CLI removes a previous success summary at startup but does not delete old optional artifacts. The dashboard currently writes to its configured outputs folder and supports one process at a time. Its output buttons are hidden until the current process succeeds; additional per-run dashboard isolation is future work.

Only the included Parnham example was reconstructed in this review. No model was trained, no held-out geographic dataset was evaluated, and no ground-truth depth, footprint or facade comparison was made. GLB reload, finite vertices and correct file references show software integrity, not accuracy. Current neural-provider adapters, Commons image analysis, cancellation timing, browser controls and model download paths remain outside the verified cases.
