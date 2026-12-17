# Building roofs from above — 10 November 2026

The default enhanced renderer now projects the original, registered satellite image onto each reconstructed roof. This replaces the repeated generic slate texture when the source crop contains enough pixels. It applies to future images and locations through both the LiDAR and image-only building paths.

## What changed

`src/roof_textures.py` converts scene XY coordinates into source-image pixel positions, extracts a local crop and supplies continuous texture coordinates. East/west and north/south orientation, independent horizontal scales, and registration across detached building parts are preserved. It uses the original image, rather than an AI panorama or enhancement. Crops are cached for the current reference image and saved as `building_NNN_roof_observed.png`. A missing or too-small crop retains the procedural material.

`src/architectural_details.py` uses those crops on the actual roof mesh. Building source heights, roof facets, mapped courtyards and raised features remain geometry from the existing reconstruction. Appearance provenance, crop bounds and limitations are in each object's `details.roof_appearance` in `scene_metadata.json`; the run manifest hashes the source image, code and exported crops/GLB.

`src/static/scene-review.html` supports a north-up overhead comparison. “Inspect roofs” zooms to the main building. Both model cameras and the satellite reference zoom together. Top-view pan/zoom works with or without a baseline. The normal perspective view is retained.

Inputs still need a north-up image, centre and physical extent. The code cannot georeference an arbitrary rotated or uncalibrated screenshot automatically.

## What the image does and does not establish

Visible roof colours, seams, roof furniture and surface patterns are now carried by observed image pixels. They are **appearance**, not newly reconstructed 3D details. A skylight or chimney visible in the texture does not acquire measured height merely by being textured. The module leaves the roof and wall vertex coordinates unchanged.

Capture lighting, shadows and tree occlusion remain baked into the image. Off-nadir building displacement and imperfect footprints can project some facade or ground pixels onto roof edges. No automatic image-to-roof registration correction or occluded-roof reconstruction is claimed. Dark image patches and near-ground LiDAR returns are not automatically converted into courtyard holes: glass stair roofs and other surfaces can also produce ambiguous returns.

## Ditchley comparison

New run: `outputs/runs/20261109_ditchley_overhead`.

Baseline: `outputs/runs/20261109_ditchley_structure`.

Both use a 500 × 500 m crop, five building objects, the supplied DSM/DTM, four source-supported raised roof features, and 541 estimated tree proposals with the realistic Poly Haven model. The new run contains five observed roof crops. Direct array comparisons confirm that all five source roof/wall meshes are unchanged. Earlier runs remain available.

Open:

`http://127.0.0.1:8010/static/scene-review.html?run=20261109_ditchley_overhead&before=20261109_ditchley_structure&view=top`

Evidence under `outputs/overhead_building_upgrade`:

- `ditchley_above_detail.png`: satellite, previous grey roof and observed roof appearance at the same zoom.
- `ditchley_above_full.png`: full-scene overhead comparison.
- `ditchley_oblique.png`: regular 3D viewer after the update.
- `tests.log`: 57 unit/regression tests, including geographic UV orientation, independent axis scales, shared-vertex/part registration, tiny-source fallback and actual GLB texture export/reload.
- `artifact_validation.json`: finite geometry, unchanged source roof/wall arrays, hashes and exact 500 × 500 m horizontal extent.
- `browser_validation.json`: both GLBs load, five observed roof maps render, overhead cameras/reference zoom synchronize, north is up, source provenance and GLB download succeed, and top mode without a baseline and normal 3D mode work.
- `live_cases/results.json`: default image-only runs passed for Sydney (97 observed roof crops), New York (55) and Althorp (2), with finite exported geometry, valid hashes and the requested extents. These are functional checks, not independent accuracy benchmarks.

## Verification report

**Story:** choosing an overhead run and pressing “Inspect roofs” flows from the review page through `/api/runs/{run_id}/{file}` to saved source imagery, metadata and the GLB, then displays a synchronized satellite/before/after view.

| Boundary | Status | Evidence |
|---|---|---|
| Source → mesh | Passed | 57 tests; unchanged source roof/wall arrays; observed crop records |
| UI → API | Passed | Browser validation and successful local GET requests in `server.log` |
| API → files | Passed | Completed-run check and safe file serving; metadata and GLB returned |
| Files → response | Passed | Valid GLB header, artifact hashes and five roof appearance records |
| Response → UI | Passed | Actual textured GLB rendering, north-up synchronized zoom and screenshots; no page errors or failed requests |

Initial finding: the previous local viewer service was no longer listening (`curl` returned `000`). Restarting the local server on port 8010 restored file serving; subsequent browser checks passed. This flow uses local generated files and bundled tree assets and requires no new account, credential or external service at viewing time.

## Sources and related work

- Satellite appearance: original input image; this Ditchley run uses Esri World Imagery and contributors. Source collection, geographic bounds and artifact hashes are retained by the run manifest.
- Mapped geometry: [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). See [building structure reconstruction](BUILDING_STRUCTURE_RECONSTRUCTION.md) for mapped parts, roof tags and elevation provenance.
- [Historic England: Ditchley House and flanking pavilions](https://historicengland.org.uk/listing/the-list/list-entry/1251422) is an architectural reference. It describes complex main-house massing and hipped pavilion roofs with cupolas; this image-texturing change does not claim to recover their full geometry.
- [Realistic tree workflow and asset attribution](REALISTIC_TREE_PLACEMENT.md) remains unchanged.
