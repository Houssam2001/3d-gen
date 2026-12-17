# Location to 3D workflow

Updated 6 November 2026. This is the current operating guide; the dissertation report and earlier audit describe the preceding version.

## Run the dashboard

```bash
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements-tested.txt
PYTHONPATH=src .venv/bin/python3 -m uvicorn server:app --host 127.0.0.1 --port 8010
```

Open http://127.0.0.1:8010. Port 8000 was already occupied during development, so the revised dashboard was verified on 8010 without stopping the existing service.

Choose Search Location and enter a specific place name, latitude/longitude pair, or full Google Maps URL. Click the search button to position the map, then Generate 3D Scene. You can also enter coordinates directly or move the map. The displayed extent is the requested reconstruction area. Download 3D model exports the displayed run's GLB.

Example inputs:

- `Althorp House, Northamptonshire, UK`
- `52.2800647,-1.0018243`
- `https://www.google.com/maps/@52.2800647,-1.0018243,148m/data=!3m1!1e3`
- `Sydney Opera House, Sydney, Australia`

Full Google Maps URLs are decoded locally. A place coordinate embedded in the URL takes precedence over a viewport coordinate. Shortened maps.app.goo.gl links are not currently expanded; use the full URL from the browser. Ordinary names use Nominatim. No Google Maps API key is needed for this workflow, and Street View is not an input requirement.

## Command line

```bash
.venv/bin/python3 src/main.py \
  --location 'Althorp House, Northamptonshire, UK' \
  --area-width-m 500 --area-height-m 500 \
  --output-dir outputs/my_althorp_run
```

Coordinates work without geocoding:

```bash
.venv/bin/python3 src/main.py \
  --lat 34.3964 --lon 64.5158 \
  --area-width-m 300 --area-height-m 300 \
  --output-dir outputs/my_jam_run
```

Each axis supports 1 to 10000 metres. Latitude must remain within the Web Mercator range, approximately 85.05 degrees north/south, and the entire area must fit inside that range. Large regions must be reconstructed in sections. Longitude wraps at the date line for imagery and geographic inputs. These limits describe local scenes, not whole-country reconstruction.

## Data and geometry

Satellite imagery is downloaded as XYZ tiles and cropped at fractional pixel coordinates to the requested geographic bounds. Zoom is reduced when needed to keep the download within 49 tiles and the crop within 1536 pixels per axis. The centre is not snapped to a tile centre, and a fixed grid is not stretched to an arbitrary physical area. Tile caches are separated by provider. Missing tiles cause a lower-zoom retry; incomplete mosaics are not reported as successful imagery.

Mapped geometry comes first from the main OpenStreetMap map API, with Overpass endpoints and dated local snapshots as fallbacks. Complete polygon relations retain courtyards; member ways are not duplicated. Geometry is clipped to the selected area. The image and map inputs may have different capture dates and alignment errors.

Open-Meteo supplies a 5 by 5 terrain grid from Copernicus DEM GLO-90. It is approximately 90 metre source data, not building-scale LiDAR. Incomplete or unavailable terrain is replaced by a flat ground plane with an explicit quality warning.

The default building source is `auto`: use mapped footprints when any suitable ones exist; otherwise use unverified image proposals. `--building-source osm` disables image-only proposals and can produce terrain without buildings. `hybrid` combines both; `heuristic` uses image proposals. Mapped height tags support metric and feet units and tall buildings. Levels imply three metres per level; absent height tags use the declared default. These are source-reported or assumed heights, not independently measured heights.

Courtyards remain open. Flat and gabled roof branches are mutually exclusive. Roads and water are clipped and draped on the terrain. Extra raised image-mask patches are disabled by default because they can turn grass and shadows into false geometry; `--image-ground-features` enables that experimental layer. Internal geometry is Z-up; exported GLBs use X east, Y up and Z south, in metres.

Synthetic point panoramas, reference scraping and automatic local diffusion are off by default. They remain optional CLI features. Standard reconstruction does not need cloud generation credentials or model downloads. A generated view never establishes observed facade geometry.

## Runs and outputs

Dashboard runs are isolated under `outputs/runs/RUN_ID`. Each has its own source crop, log, geometry, dimensions, manifest and quality report. A second request is rejected while work is active. Cancellation works before and after subprocess startup. The browser reloads the new run rather than retaining the previous model. Stable `/api/runs/RUN_ID/scene.glb` links allow earlier completed runs to be downloaded separately.

Important files are:

- `satellite_crop.png` for location-only requests
- `geographic_sources.json` and `geo_context.json`
- `dimensions.json` and `objects.json`
- `scene.glb` and `scene_metadata.json`
- `quality_report.json`, `run_manifest.json` and `run_summary.json`
- `execution.log` and `job.json` for dashboard runs

For CLI experiments, use a new output directory. Manifests record input, code and artifact hashes. Default successes mean that a scene was generated; quality warnings and `geometry_is_validated: false` remain explicit. No model can promise exact unseen facades, survey accuracy or a faithful iconic roof from a single overhead image.

## Verification

```bash
.venv/bin/python3 -m unittest discover -s tests -v
.venv/bin/python3 scripts/validate_workflow.py
.venv/bin/python3 scripts/validate_dashboard.py
.venv/bin/python3 scripts/validate_locations.py
```

The live suite covers Sydney, the Empire State Building area, Jam and Kailash. It checks complete exports, finite geometry, artifact hashes, orientation and horizontal extents, allowing 0.25 metres for facade decorations. It is a functional test, not a ground-truth accuracy benchmark. New York retained the mapped 443.2 metre Empire State Building height, Jam retained a mapped 65 metre tower height, and the strict mapped-footprint Kailash case produced terrain with zero buildings.

Browser verification also exercised the search button, a full Google Maps link, coordinate input, actual generation, WebGL GLB loading, detections, download links and two successive runs. Results and screenshots are under `outputs/location_upgrade`. Exact direct dependency versions are recorded in requirements-tested.txt; transitives and platform differences can still affect replication.

## Data references

- [XYZ tile mathematics](https://wiki.openstreetmap.org/wiki/Slippy_map_tilenames)
- [OpenStreetMap map API](https://wiki.openstreetmap.org/wiki/API_v0.6#Retrieving_map_data_by_bounding_box:_GET_/api/0.6/map)
- [OpenStreetMap attribution](https://www.openstreetmap.org/copyright)
- [Esri World Imagery service metadata](https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer?f=pjson)
- [Open-Meteo Elevation API and Copernicus attribution](https://open-meteo.com/en/docs/elevation-api)
- [glTF coordinate system and units](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#coordinate-system-and-units)

The browser's Three.js 0.160.0, Leaflet 1.9.4 and Lucide 0.468.0 scripts are served locally with their upstream licences under `src/static/vendor`. Map backgrounds and optional fonts can still use online services.


## Optional LiDAR roofs and heights

The 7 November Althorp refinement accepts an aligned DSM/DTM pair via `--lidar-dsm` and `--lidar-dtm`. Current support is single-band, north-up, pixel-area EPSG:27700 GeoTIFFs with elevations in metres and identical grids. Invalid CRS, missing coverage and insufficient roof samples fail explicitly. This is an optional local data workflow, not an automatic global LiDAR service.

```bash
.venv/bin/python3 scripts/download_althorp_lidar.py
.venv/bin/python3 src/main.py --lat 52.2800647 --lon -1.0018243 \
  --area-width-m 500 --area-height-m 500 --building-source osm \
  --ai-object-detector none \
  --lidar-dsm outputs/althorp_roof_refinement/dsm.tif \
  --lidar-dtm outputs/althorp_roof_refinement/dtm.tif \
  --output-dir outputs/runs/20261107_althorp_lidar
```

The DSM roof surface replaces procedural roof geometry; the DTM replaces coarse terrain. Roof triangles are clipped to building polygons, retaining courtyard holes. Heights report the 95th percentile DSM minus DTM inside a 1 m footprint inset. Mesh edges extend nearest inset roof samples, with 0.6 m Gaussian smoothing. Raw source percentiles are retained separately from the smoothed mesh. These are LiDAR-derived estimates, not independently validated measurements. Source hashes and mesh artifacts are included in provenance.

See [ALTHORP_LIDAR_REFINEMENT.md](ALTHORP_LIDAR_REFINEMENT.md) for results and sources. The interactive comparison is `/static/althorp-refined.html` on the local dashboard.


### Roof facets and 3D tree proposals

LiDAR runs now fit connected roof facets with a conservative source-elevation fallback. Add `--lidar-trees` alongside both raster paths to infer tree crowns and trunks from canopy elevations and satellite vegetation. It is an optional local-data feature. Tree identities/counts and crown shapes remain unverified. See [ALTHORP_ROOFS_AND_TREES.md](ALTHORP_ROOFS_AND_TREES.md) for reproduction, diagnostics and limitations. Open `/static/althorp-trees.html` for the current Althorp comparison.


### Optional reference-based architectural details

`--architectural-profile profiles/althorp_architecture.json` adds Althorp-specific authored materials and facade/roof ornaments to a LiDAR run. It requires both raster inputs and matches explicit OSM IDs. Counts, dimensions and placement are approximate. The profile improves visual detail; it does not establish additional metric accuracy. See [ALTHORP_ARCHITECTURAL_DETAILS.md](ALTHORP_ARCHITECTURAL_DETAILS.md) for sources, reproduction and limitations. The current comparison is `/static/althorp-architecture.html`.


## Default enhancements for every new run

The default CLI/API/dashboard now uses `--scene-detail enhanced --trees auto --max-tree-height-m 18`. Generic facade materials, clipped roof approximations and downloaded CC0 tree models apply without an Althorp profile. RGB-only tree heights and facade details are inferred. See [GENERAL_SCENE_ENHANCEMENT.md](GENERAL_SCENE_ENHANCEMENT.md) for controls, source licences, reproducibility and limitations.


### Roof spike and facade alignment corrections

The shared LiDAR roof fitter now completes gaps from supported roof planes, uses robust smoothing for insufficient support, and labels very sparse roofs as approximate planes. Facades share level datums, use representative cornices, distribute window budgets around the perimeter and keep continuous masonry UVs. These changes apply to future runs. See [ROOF_FACADE_CORRECTIONS.md](ROOF_FACADE_CORRECTIONS.md) for diagnostics, regression tests and the updated Ditchley comparison.


### Canopy detection and realistic tree assets

The current default renderer selects the realistic Poly Haven reference tree, with full leaf shapes and masked foliage textures. Canopy outlines and supported interior placement points are saved and can be overlaid in the scene viewer. `--lidar-canopy-dsm` optionally supplies a first-return DSM for tree detection, separately from the roof DSM. Image-only trees remain heuristic proposals. See [REALISTIC_TREE_PLACEMENT.md](REALISTIC_TREE_PLACEMENT.md) for data requirements, asset sources, reproduction and limitations.

### Building structure and roof projections

The shared enhanced renderer now respects mapped building parts, elevated bases and more roof dimensions/material tags. Supplied LiDAR can retain compact raised roof clusters without restoring the earlier roof spikes. See [the implementation, Ditchley comparison, source references and verification](BUILDING_STRUCTURE_RECONSTRUCTION.md). Shapes unsupported by source data remain inferred.

### Observed roof appearance from above

The enhanced renderer now registers original-image crops onto roof meshes. The top-view comparison supports synchronized model/reference zoom and roof inspection. See [the overhead workflow and evidence](OVERHEAD_BUILDING_APPEARANCE.md). Image texture adds visible appearance, not measured roof height or newly recovered openings.

### Actual roof geometry

LiDAR roof reconstruction now checks consistent source/footprint alignment and preserves supported local slopes/valleys. Mapped gable/gambrel roofs receive explicit crease lines. Roof normals are exported and the review page can hide roof imagery for geometry inspection. See [roof reconstruction, Ditchley comparisons and limits](ROOF_GEOMETRY_RECONSTRUCTION.md).
