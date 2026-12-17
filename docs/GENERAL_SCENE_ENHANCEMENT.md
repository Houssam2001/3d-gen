> Tree rendering has since been upgraded to the realistic Poly Haven model, supported interior canopy placement and optional first-return canopy input. See [the current tree workflow](REALISTIC_TREE_PLACEMENT.md). The Quaternius results below document the preceding version.

# Reusable scene enhancement — 9 November 2026

Enhanced rendering is now the default shared CLI/API/dashboard path. Future runs do not require the Althorp reference profile. This update improves rendering and asset reuse; it does not turn arbitrary RGB imagery into independently accurate 3D reconstruction.

## Default behavior

- `--scene-detail enhanced` adds generic facade materials, sash-style glazing/frames, sills, floor bands and cornices. Source footprints and courtyards are retained. Decoration is clipped at scene boundaries. `--scene-detail basic` keeps the simpler geometry path.
- Supplied LiDAR retains the regularized source roof surface and its height estimates. Without LiDAR, source heights and mapped roof tags guide a clipped approximation. No roof height is claimed to be recovered from RGB texture alone. Iconic roof shapes such as the Sydney Opera House shells remain unresolved when only a single mapped footprint and overhead image are available.
- `--trees auto` uses supplied LiDAR canopy proposals when available and conservative RGB vegetation/texture proposals otherwise. Image-only heights are canopy-size assumptions. Uniform bright grass is rejected. Tree identification and species remain unverified; dense crowns, lawns and shadows can still produce misses or false positives.
- Rendered trees use three downloaded, textured CC0 assets by Quaternius. The old ellipsoid/cylinder tree constructor is replaced even in its compatibility entry point. Shared geometry and textures are instanced rather than duplicating each model for every tree.
- Asset axes are normalized from Y-up to Z-up, origins are grounded, and native dimensions are normalized. Uniform scaling fits each asset within the proposed canopy and preserves its proportions. Display height defaults to a maximum of 18 m, adjustable with `--max-tree-height-m 12` or the dashboard field. Original source-height estimates are retained separately in `tree_asset_usage.json`.
- Assets are bundled under `assets/trees`, with CC0 notices, source URLs and SHA-256 hashes. Runtime import checks hashes and uses local assets; it performs no asset downloads. `scripts/download_tree_assets.py` reproduces the acquisition if needed.

The Althorp architectural profile remains an optional explicit override for that particular building. Generic presets do not copy its pediment, chimney/dormer guesses or heritage style onto unrelated places. Generic facade detail is appearance, not an observation of unseen walls.

## Use with a future satellite image

Supply a north-up image with its centre and physical extent:

```bash
.venv/bin/python3 src/main.py --image /absolute/path/satellite.png \
  --lat 51.5 --lon -0.1 --area-width-m 400 --area-height-m 400 \
  --output-dir outputs/my_new_scene
```

A place name, coordinates or full Google Maps link also works through the dashboard. The image needs valid scale/georeferencing; an uncalibrated or rotated screenshot cannot establish metre accuracy. Use `--offline` with an input image, coordinates and both extents to disable external data collection. The bundled tree assets work offline. Use `--trees off` to suppress tree proposals.

Both LiDAR raster paths can still be supplied for better source-backed roofs and trees. Current raster ingestion expects aligned, north-up EPSG:27700 DSM/DTM GeoTIFFs in metres; it does not automatically find LiDAR worldwide. Generic image rendering itself does not require these UK rasters or any site-specific profile.

## Verification

40 unit/regression tests passed. They cover general defaults in both CLI and API, unrelated building IDs, roof-height limits, deterministic materials, scene-boundary clipping, grass rejection, imported mesh textures and normalization, tree instancing and scale limits, source-height preservation and existing workflow behavior.

Real default-enhanced CLI runs passed for Sydney, New York and Althorp without LiDAR. A separate Althorp run used LiDAR without a reference profile. GLBs had finite geometry, valid output hashes and the requested horizontal extent. These are functional checks, not accuracy benchmarks.

| Scene | Tree proposals | Maximum displayed tree height | Export checks |
|---|---:|---:|---|
| 20261109_general_althorp | 63 | 18.0 m | passed |
| new_york | 58 | 10.0 m | passed |
| althorp_image_only | 113 | 10.0 m | passed |
| sydney | 3 | 8.7 m | passed |

The Althorp LiDAR scene retains 63 proposals; display sizes are approximately 4.5–18 m. Raw source estimates reached about 37 m and remain recorded. Size limiting is a visualization choice, not a correction to the survey.

Browser verification loaded all four actual GLBs, exercised imported-tree visibility, then generated a new Sydney scene from the dashboard with a 12 m cap. The parameter reached the API and generated asset report; no tree exceeded the configured cap. No JavaScript errors were recorded. Offline verification passed with zero network connection attempts. Cached live-run timings are not benchmarks.

Evidence is under `outputs/general_upgrade`: `tests.log`, `live_cases/results.json`, `artifact_validation.json`, `browser_validation.json`, `offline_verification.log`, `dashboard.png` and example screenshots. The review page uses aliases under `outputs/runs` for the live-case artifacts. Earlier Althorp model versions remain available.

## Assets and sources

- [Quaternius: Stylized Nature MegaKit](https://quaternius.com/packs/stylizednaturemegakit.html), published by the creator under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
- Individual free model pages: [tree QVOop92WmG](https://poly.pizza/m/QVOop92WmG), [tree YWjGDJ9F7g](https://poly.pizza/m/YWjGDJ9F7g), [tree aVOxaHRPWe](https://poly.pizza/m/aVOxaHRPWe). Original GLB download URLs and hashes are in `assets/trees/manifest.json`.
- Satellite imagery: Esri World Imagery and contributors. Footprints: [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Optional terrain: Copernicus DEM via Open-Meteo, or the supplied Environment Agency DSM/DTM pair documented in [the LiDAR assessment](ALTHORP_LIDAR_REFINEMENT.md).

These are stylized authored 3D trees with branching and textured foliage, not scans of the individual trees in each image. Attribution is retained even though CC0 does not require it.

Review examples: http://127.0.0.1:8010/static/scene-review.html?run=20261109_general_althorp
