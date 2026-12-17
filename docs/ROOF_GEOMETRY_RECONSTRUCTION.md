# Actual roof geometry — 10 November 2026

This update changes roof vertex elevations and mesh construction in the shared renderer. It is separate from the earlier satellite-texture update. No Ditchley building IDs or site-specific roof dimensions are embedded in the new algorithms.

## Shared reconstruction changes

1. **Check roof-return alignment.** When at least three substantial mapped roofs independently support a consistent translation, the LiDAR path applies a bounded offset to roof sampling. The estimator compares footprint/raised-return overlap, requires a material improvement and strong overlap, rejects inconsistent votes and limits the accepted translation to seven metres. Terrain, mapped outlines and tree proposals remain in their existing positions. The inferred offset and individual votes are recorded in source/object metadata. It is a relative alignment hypothesis, not a surveyed CRS correction.
2. **Retain smaller supported facets.** Connected, spatially two-dimensional source patches can now support narrower roof sections. Unsupported isolated returns still do not become roof vertices.
3. **Preserve complex roof surfaces.** Where the retained planes explain less than 65% of sufficiently numerous samples, a robust local surface preserves coherent slopes and internal valleys. Compact raised outliers are separated, isolated deviations are rejected, and smoothing is bounded by source-grid slope checks. This avoids extending a few nearly flat patches over the entire roof. Low-support roofs keep their explicit approximate fallback.
4. **Select explicit roofs only with evidence.** Rectangular roofs can be fitted with single or repeated gable/hip models. A model must substantially improve on a tilted plane, fit at least 70% of samples within 0.65 m and meet residual/rise checks. Ditchley's pavilion data did not meet these strict model criteria, so the renderer retained supported local surfaces rather than forcing an idealized hip model onto them.
5. **Mesh the creases.** A line network splits roof cells at explicit ridges, hips and bay valleys before triangulation. Junctions are polygonized together, so a triangle cannot bridge a ridge/hip junction. The image-only path also inserts explicit mapped gable/gambrel creases and gives gambrel roofs distinct lower and upper pitches. Missing shape/height information remains a bounded assumption.
6. **Export usable roof normals.** Duplicate roof vertices are welded for shading, significant creases are separated, and normal vectors are exported with the GLB. This suppresses the scratched appearance from independently shaded small triangles without moving their coordinates. Broad planar roof patches retain their form. Tests compare actual triangle surfaces despite vertex welding/reordering.

Implementation: `src/roof_geometry.py`, `src/roof_surfaces.py`, `src/lidar_refinement.py`, `src/general_enhancement.py` and `src/architectural_details.py`.

## Ditchley verification

New run: `outputs/runs/20261110_ditchley_roof_geometry`.

Baseline: `outputs/runs/20261109_ditchley_overhead`.

The same 500 × 500 m source extent, supplied DSM/DTM and first-return canopy input were used. Five buildings and 541 estimated tree proposals remain. Three larger roofs supported the inferred sampling offset of −5 m east / −1 m north. This makes a consequential difference to which raster returns fall inside each mapped roof; the metadata retains that assumption.

Direct comparison of source mesh elevations at matching XY locations confirms geometry changed in all five buildings. The main house has a median absolute elevation change of about 0.44 m. The pavilion changes are about 1.26 m and 1.51 m, with 95th-percentile changes about 3.25 m and 3.54 m. These are changes from the preceding model, not measured errors against the real building.

The pavilion source-fit median absolute residuals decreased from about 0.89/0.56 m to 0.15/0.15 m. This measures agreement with the same data used to construct the roofs, not independent accuracy. The main roof remains predominantly shallow because the source supports broad, nearly horizontal facets; a large invented pitch would not be justified. Small links and projections remain limited by one-metre sampling and sparse returns.

## Inspect the real geometry

The review page has a **Show roof geometry / Show roof imagery** switch. Geometry mode removes roof image maps and uses neutral material so height changes cannot be mistaken for texture detail. It leaves the exported mesh positions unchanged.

- Above: `http://127.0.0.1:8010/static/scene-review.html?run=20261110_ditchley_roof_geometry&before=20261109_ditchley_overhead&view=top&geometry=1`
- At an angle: `http://127.0.0.1:8010/static/scene-review.html?run=20261110_ditchley_roof_geometry&before=20261109_ditchley_overhead&geometry=1`

Each comparison shows satellite / preceding model / updated model. Cameras are synchronized. The overhead reference follows the model zoom. “Inspect roofs” focuses the main building; drag or pan to inspect the pavilions.

Evidence under `outputs/roof_geometry_upgrade` includes `ditchley_above_geometry.png`, `ditchley_angle_geometry.png`, `pavilion_geometry.png`, `ditchley_angle_textured.png`, `artifact_validation.json`, `browser_validation.json`, `tests.log`, `pipeline.log`, and `live_cases/results.json`.

## Tests and limits

62 unit/regression tests pass. New tests cover multi-building alignment acceptance/rejection, recovery of a rotated synthetic hip roof, planar triangulation across hip/ridge junctions, preservation of a repeated-bay valley, rejection of unsupported roof models, and an off-grid mapped ridge reaching its specified height. Existing roof-crater, sparse-support, courtyard, facade, imagery, texture/export and tree checks remain included.

Default image-only runs for Sydney, New York and Althorp pass geometry, extent and artifact checks. Browser checks load the actual before/after GLBs, render both camera modes, synchronize the cameras and verify that switching roof imagery off and back on works. Export checks verify finite coordinates, hashes, changed vertex elevations and roof normal attributes.

A single RGB image does not establish arbitrary roof heights or hidden geometry. Future RGB-only runs benefit from mapped roof attributes, exact crease meshing and improved shading; recovering additional measured roof form needs suitable elevation data or other calibrated observations. The current LiDAR ingestion still expects the documented aligned north-up EPSG:27700 DSM/DTM inputs. It does not automatically find suitable LiDAR worldwide.

See [the building-source documentation](BUILDING_STRUCTURE_RECONSTRUCTION.md), [satellite appearance and its limitations](OVERHEAD_BUILDING_APPEARANCE.md), and [the tree workflow](REALISTIC_TREE_PLACEMENT.md) for source URLs, licences and the preceding stages. Roof colours still come from the original image when imagery mode is enabled; shadows, occlusion and off-nadir image displacement remain visible appearance limitations.
