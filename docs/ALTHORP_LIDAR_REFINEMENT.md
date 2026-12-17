# Althorp roof and height refinement — 7 November 2026

The original 500 m scene is retained as `20261107T110342_343f4234`. The revised scene is `20261107_althorp_lidar`. Both use the same satellite crop, geographic extent and OpenStreetMap footprints. The revised model uses Environment Agency 1 m DSM roof elevations and a matching DTM; procedural roof/facade extras are skipped for these buildings. Terrain is also replaced by DTM samples. This is a LiDAR-assisted refinement, not a result inferred from satellite imagery alone.

## Results

| Building | Before | Raw median roof height | Raw 95th percentile | Raw 99th percentile |
|---|---|---|---|---|
| Althorp | 9 m assumed | 11.60 m | 13.77 m | 14.61 m |
| Stable Block | 9 m assumed | 7.86 m | 11.13 m | 11.95 m |

Heights are DSM minus DTM, computed from finite samples inside a 1 m footprint inset with at least 2 m separation from ground. The stored building height is the 95th percentile, not the eaves or tallest chimney. The roof mesh retains spatial height variation: lower house wings, pitched main ranges and higher stable corners. The stable courtyard remains open. Percentiles come from the source samples, not the subsequently smoothed mesh. Generic facade panels and invented rooftop extras are omitted.

Each roof grid cell is clipped to the mapped footprint and triangulated. At edges, nearest inset roof samples reduce mixed ground/roof pixels. Gaussian smoothing with sigma 0.6 m reduces sampling noise. DTM elevations define wall bottoms and the scene terrain; the model uses a common local vertical datum. Geographic coordinates are transformed with pyproj into EPSG:27700. The exact transformation accuracy and local survey date were not independently established.

## Verification

27 automated tests passed, including pixel-centre georeferencing, rejection of unsupported CRS, missing-coverage failure, sloping roof heights and courtyard triangle coverage. Both exported GLBs loaded in the comparison browser with zero recorded JavaScript errors. The refined GLB has 18 geometry components, finite bounds, and a 500 × 500 m horizontal extent. Saved artifact hashes match their manifest. Functional verification establishes that the export works; it does not establish survey accuracy.

## Limits and interpretation

The new heights have stronger evidence than a uniform 9 m assumption, but no independent reference survey was used to quantify improvement. The LiDAR composite spans surveys from 2000–2022; the local acquisition date is unresolved. Satellite capture date is unknown, and roof/ground imagery may represent different dates. Footprint errors, edge interpolation, vegetation and coordinate transformation can affect results. The mesh remains rough in places and 1 m sampling plus smoothing reduces small dormers/chimneys. Facades are simplified. No overall accuracy percentage is claimed.

Historic England describes the main house's hipped slate roofs and lower additions. Its stable listing describes taller corner pavilions with pyramid roofs. These records support interpretation of the LiDAR; they do not provide the numerical heights above. No manually invented metric heights were taken from the listings.

## Sources

- [Environment Agency 1 m composite DSM](https://environment.data.gov.uk/dataset/9ba4d5ac-d596-445a-9056-dae3ddec0178): surface elevations, including buildings and vegetation.
- [Environment Agency 1 m composite DTM](https://environment.data.gov.uk/dataset/13787b9a-26a4-4775-8523-806d13af58fc): ground elevations.
- [Historic England: Althorp House, 1356626](https://historicengland.org.uk/listing/the-list/list-entry/1356626).
- [Historic England: Althorp stables, 1054034](https://historicengland.org.uk/listing/the-list/list-entry/1054034).
- [OpenStreetMap attribution](https://www.openstreetmap.org/copyright): house `way/93094187`, stable block `relation/10702564`.
- Esri World Imagery and contributors: cached satellite reference crop.

Contains Environment Agency data © Environment Agency and database right 2022, under [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Accessed 7 November 2026.

## Reproduction and evidence

Use the LiDAR commands in [LOCATION_WORKFLOW.md](LOCATION_WORKFLOW.md). `scripts/download_althorp_lidar.py` saves the public WCS subsets and request URLs. Raw TIFFs, service metadata, browser validation, test log and comparison screenshots are in `outputs/althorp_roof_refinement/`. The model run contains source hashes, NPZ mesh intermediates, `lidar_provenance.json`, quality warnings and a manifest. The original baseline remains unchanged.

Interactive comparison: http://127.0.0.1:8010/static/althorp-refined.html
