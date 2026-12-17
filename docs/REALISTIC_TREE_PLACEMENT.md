# Tree detection and realistic reference-tree placement — 9 November 2026

The default tree renderer now uses the CC0 Poly Haven Tree Small 02 model by Rico Cilliers, with bark, normal/roughness maps and masked leaf textures. The previous stylized Quaternius assets remain available for historical provenance but are not selected by the default renderer while realistic assets are present. This is an improvement in reference-model appearance, not a scan of each detected tree.

## Detection and placement

LiDAR runs segment elevated vegetation regions using DSM minus DTM and satellite colour support. Canopy centres now select a supported interior location using crown interior distance and smoothed canopy height. This avoids placing a tree at the arithmetic centroid of a concave region, which can fall in a gap. Actual canopy-region outlines and centre positions are saved in `trees.json`.

An optional `--lidar-canopy-dsm` accepts an aligned first-return DSM specifically for trees, while the existing DSM continues to drive roofs. Ditchley's example uses Environment Agency first-return canopy data with the original last-return roof DSM and DTM. All grids must align. Image-only runs use conservative RGB vegetation/texture proposals, stronger excess-green checks, supported interior centres and saved proposal outlines. Their height estimates remain assumptions.

Rendered tree roots are anchored to the displayed terrain surface. Source ground elevations and source-height estimates are retained separately. Native model proportions are normalized and fitted to each proposed canopy; display height remains capped at 18 m by default. The source data does not establish the actual trunk location, species or individual identity.

## Realistic asset preparation

The original public GLTF contains roughly two million triangles. A global simplification trial removed too much foliage and was rejected after visual review. The final asset uses simplified branch/trunk geometry and retopologized whole leaves with original UVs and alpha masks, retaining approximately 80% of the original geometric leaf area. This is a web LOD adapted from the source model; it is not the unmodified full-resolution model.

The bundled model has 58,884 triangles. The foliage LOD retains 9,016 whole-leaf components. This area retention is an asset-preparation diagnostic, not a measure of forest reconstruction accuracy. Geometry/textures are shared between instances. Runtime loading verifies the bundled asset checksum and performs no model downloads.

## Ditchley result and checks

Run: `20261109_ditchley_real_trees`.

The 500 × 500 m scene contains five building objects and 541 proposed canopy regions. The count increased from the earlier last-return example because the first-return input describes more upper-canopy vegetation; this does not prove a more accurate individual-tree inventory. Dense woodland regions can merge multiple trees, and false positives/misses remain possible.

The viewer has a **Show detected canopy outlines and placement points** checkbox and an **Inspect a tree** button. The screenshot shows the actual exported model. Original satellite imagery is retained; unseen ground beneath canopies has not been reconstructed.

47 unit/regression tests passed, including concave-region placement, empty-region handling, realistic asset selection, preserved foliage area, masked leaf textures, normalization, tree scale limits and existing roof/facade checks. Browser checks loaded the GLB, displayed detection overlays, moved the detail camera and toggled tree geometry without JavaScript errors. Artifacts have valid hashes and finite geometry, with 500 m horizontal extents and display tree heights within the cap. Offline generation passed with zero network connection attempts. Updated Sydney, New York and image-only Althorp runs also completed successfully.

## Reproduce

The default asset change is automatic in future CLI/API/dashboard runs. No Ditchley-specific tree positions or profile are required. With suitable local elevation inputs:

```bash
.venv/bin/python3 src/main.py --lat 51.8879 --lon -1.4344 \
  --area-width-m 500 --area-height-m 500 --building-source osm \
  --ai-object-detector none \
  --lidar-dsm outputs/famous_place_test_2026-11-09/lidar/dsm.tif \
  --lidar-dtm outputs/famous_place_test_2026-11-09/lidar/dtm.tif \
  --lidar-canopy-dsm outputs/tree_realism/ditchley_canopy_dsm.tif \
  --output-dir outputs/runs/20261109_ditchley_real_trees
```

Use a new output directory for a separate experiment. Without LiDAR paths, ordinary satellite-image runs use the RGB proposal path. Supplied imagery still needs correct north-up georeferencing and physical extent.

To rebuild the bundled asset, install `requirements-assets.txt`, run `scripts/download_realistic_tree.py` and then `scripts/prepare_realistic_tree.py`. These are optional preparation tools, not runtime dependencies. The download uses the publisher's public file API and verifies source MD5s; the prepared GLB is recorded with SHA-256 in `assets/trees/manifest.json`. Model licences are bundled in `assets/trees/LICENSE.txt`.

## Sources and limitations

- [Poly Haven Tree Small 02](https://polyhaven.com/a/tree_small_02), authored by Rico Cilliers. [Poly Haven CC0 asset licence](https://polyhaven.com/license). The source and adapted asset remain CC0; the creator and modifications are credited in the local manifest.
- [Environment Agency first-return 1 m DSM](https://environment.data.gov.uk/dataset/df4e3ec3-315e-48aa-aaaf-b5ae74d7b2bb). Source request/coverage identifier in `outputs/tree_realism/canopy_download.json`. Exact local acquisition date is unresolved within the composite. Contains Environment Agency data © Environment Agency and database right 2022, OGL v3.0.
- Last-return DSM, DTM, Esri satellite imagery and OpenStreetMap footprints are documented in [the Ditchley assessment](FAMOUS_PLACE_TEST_2026-11-09.md). Satellite capture date is unknown.

Tree positions, crown boundaries, heights and species are not independently validated. The detailed mesh is a shared reference model scaled/rotated to proposals; it does not recover the branches or species of the actual trees. More realistic asset appearance does not establish geographic or botanical accuracy.

Evidence: `outputs/tree_realism/tests.log`, `preparation.json`, `artifact_validation.json`, `browser_validation.json`, `offline_verified/validation.json`, `live_cases/results.json`, `detections_and_scene.png`, `detections_and_tree.png` and `real_tree_closeup.png`.

Viewer: http://127.0.0.1:8010/static/scene-review.html?run=20261109_ditchley_real_trees&detections=1
