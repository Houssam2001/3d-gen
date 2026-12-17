# Shared building structure reconstruction — 9 November 2026

The default enhanced CLI and dashboard now use mapped building parts and retain more roof attributes. These changes apply to future locations; Ditchley is a verification case, not a hardcoded building profile. Existing realistic tree placement remains enabled.

## Geometry changes

- OSM collection includes `building:part` ways and relations. Contained parts replace the parent outline, avoiding a full-height parent block that fills the lower wings. Each part keeps its own height or level count. Missing appearance attributes can inherit from the smallest containing parent; an inherited height is labelled separately. Unusable geometry is skipped, and invalid polygons are repaired where possible.
- Preserve `min_height`, roof shape, height, direction, orientation, angle and level count, building/roof material and colour, and building classification. Elevated sections start at `min_height` while their top retains the total height. Metres and feet are accepted.
- Image-only roof construction uses the mapped shape and available dimensions. Explicit roof height takes priority over roof levels, angle and a bounded default rise. Roof direction is interpreted as the direction of descent. Courtyards remain open. Roofs with missing attributes remain approximations; gambrel and onion forms currently use simplified gabled and rounded envelopes.
- LiDAR roof smoothing still rejects downward craters and unsupported spikes. A separate detector retains compact, positive raised clusters inside the roof. It excludes mapped-footprint edges and vegetation-coloured pixels, rejects broad shallow clusters, and skips roofs with too few supporting samples. The accepted feature locations/heights come from raster returns; their body and cap shapes are inferred envelopes, not independently classified chimneys or cupolas.
- Source colours/materials guide the facade preset. A mapped stately-home classification can use an inferred basement/principal-floor/attic window rhythm when explicit floor counts are absent. Tower classifications suppress generic residential windows. These visual presets do not establish the positions or appearance of actual windows.

Implementation: `src/building_structure.py`, `src/osm_context.py`, `src/building_footprints.py`, `src/general_enhancement.py`, `src/lidar_refinement.py`, `src/architectural_details.py` and `src/model4_scene_fusion.py`. There is no new required runtime dependency.

## Ditchley result

Run: `outputs/runs/20261109_ditchley_structure`. It uses the same 500 × 500 m extent, source DSM/DTM, first-return canopy raster and realistic tree asset as `20261109_ditchley_real_trees`.

Five mapped building objects and 541 estimated canopy proposals are retained. Four raised roof features passed the conservative detector: one on the main house, one on one pavilion and two on the other. Their supporting clusters contain only 3–7 one-metre raster pixels, so fine outlines and ornament cannot be recovered reliably. Heights above the regularized local roof are approximately 2.96, 6.23, 6.05 and 2.60 m. Main building source-height statistics remain unchanged; roof projections are recorded separately in each object's `details.roof_projections`.

The listing describes pavilion cupolas and differentiated building massing, providing a useful architectural check. This is not a claim that the automatically rendered projections reproduce those cupolas accurately. Ditchley has no mapped building parts in this source snapshot, so the parts upgrade does not itself subdivide the main house. Unmapped courtyards, porticos, parapets and hidden walls remain unresolved. LiDAR dates and the satellite capture date may differ.

Open the comparison with synchronized cameras:

`http://127.0.0.1:8010/static/scene-review.html?run=20261109_ditchley_structure&before=20261109_ditchley_real_trees`

The review page also provides **View from above** and **View in 3D** links. Add `&view=top` to the comparison URL for north-up orthographic before/after models at the same extent as the satellite image. Panning and zooming stay synchronized between the two models. The verified top-down screenshot is `outputs/building_structure_upgrade/ditchley_top_down.png`; browser evidence is `top_down_validation.json`.

Evidence: `outputs/building_structure_upgrade/ditchley_before_after.png` (facade), `ditchley_roof_structure.png` (roof and pavilion view), `browser_validation.json`, `artifact_validation.json`, `tests.log`, and `live_cases/results.json`. Earlier runs remain unchanged.

## Verification

52 unit/regression tests passed. Added checks cover parent/part height precedence, attribute retention, invalid source geometry, unit parsing, elevated bases, roof descent direction and exact top height, compact roof feature acceptance, vegetation/crater/broad-slope rejection, and projection mesh elevation bounds.

Fresh functional runs passed on Sydney, New York and Althorp without supplied LiDAR or a reference profile. Sydney contains 97 mapped objects/parts, New York 55 and Althorp 2 in the selected extents. The maximum tagged New York height remains 443.2 m. Exported meshes have finite coordinates, matching artifact hashes and horizontal extents within 0.25 m of the requested crop. Ditchley's exported horizontal extent is exactly 500 × 500 m. Browser checks verified both real GLBs, synchronized comparison cameras, tree visibility and the downloadable GLB, with no JavaScript errors.

These checks establish functioning reconstruction and output consistency. They do not measure surveyed geometric accuracy, recover complex roofs such as the Opera House shells, or prove the number of individual trees. Better fidelity requires sufficiently detailed footprints/parts, georeferenced elevation data or multiple calibrated photographs; a single satellite image does not observe the hidden facade.

## Sources

1. [OpenStreetMap: Simple 3D Buildings](https://wiki.openstreetmap.org/wiki/Simple_3D_Buildings) — outline/part rendering and height/roof conventions.
2. [OpenStreetMap: building:part](https://wiki.openstreetmap.org/wiki/Key:building:part) — mapped sections with different building attributes.
3. [OpenStreetMap: roof:direction](https://wiki.openstreetmap.org/wiki/Key:roof:direction) and [roof:orientation](https://wiki.openstreetmap.org/wiki/Key:roof:orientation) — slope bearing and ridge orientation.
4. [Historic England: Ditchley Park, entry 1251422](https://historicengland.org.uk/listing/the-list/list-entry/1251422) — architectural description, storeys, pavilion roofs and cupolas. This supports interpretation, not automatic facade measurement.
5. [Ditchley Foundation: Our home at Ditchley Park](https://www.ditchley.com/our-home-at-ditchley-park) — contextual reference for the estate.
6. [Existing LiDAR source assessment](ALTHORP_LIDAR_REFINEMENT.md) and [Ditchley source/test record](FAMOUS_PLACE_TEST_2026-11-09.md) — raster acquisition and local provenance. Ditchley's supplied Environment Agency DSM/DTM and first-return canopy files remain recorded with the run.
7. [Realistic tree workflow](REALISTIC_TREE_PLACEMENT.md) — unchanged Poly Haven CC0 tree source, asset preparation and canopy placement limitations.

Mapped data: [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Satellite reference: Esri World Imagery and contributors. Source URLs and artifact hashes are retained by the run manifests and existing acquisition records.
