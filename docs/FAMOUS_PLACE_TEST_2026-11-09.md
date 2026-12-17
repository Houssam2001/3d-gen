# New-place test: Ditchley Park and Jam — 9 November 2026

The current shared pipeline was tested on new sites using enhanced rendering and bundled CC0 tree assets. No Althorp architectural profile or special facade code was supplied.

## Street View check

Google Maps was opened with the Street View overlay enabled. No visible Street View routes or panorama dots appeared in the inspected Ditchley house/grounds view at 51.8879, -1.4344, zoom 17, or the Jam view at 34.3964, 64.5158, zoom 18. A Westminster London positive control displayed connected routes and panorama dots. This is a geographically scoped visual observation; it does not prove that no panorama exists anywhere nearby or at another zoom.

Screenshots, timestamps, URLs, layer-open indicators and the visual classification are under `outputs/famous_place_test_2026-11-09/`: `ditchley.png`, `jam.png`, `london_control.png` and `coverage_assessment.json`.

## Ditchley Park — main comparison

Ditchley is a Grade I listed Georgian country house in Oxfordshire. A 500 × 500 m RGB/default run (`20261109_ditchley_general`) produced five mapped buildings, each with the fallback 9 m height, and 117 image-only tree proposals. An additional run (`20261109_ditchley_lidar`) used public Environment Agency 1 m DSM/DTM subsets for this area, through the existing reusable LiDAR input path.

The LiDAR run produced five buildings with generic facade materials, windows, cornices and source-based roof surfaces. The main house's raw 95th-percentile DSM-minus-DTM roof-height estimate is 17.066 m. The other building estimates are 11.627, 10.969, 13.986 and 8.665 m. Percentiles describe source samples, not a certified total building height or independently measured eaves height.

116 estimated canopy regions are rendered with the downloaded Quaternius tree models, normalized and fitted to the canopy footprint. Display height is capped at 18 m; source height estimates remain separate. This is not a verified tree inventory, and species/branches/crown shapes are illustrative. Fine heritage facade details remain generic rather than an accurate architectural survey.

The public WCS capabilities request initially returned HTTP 503. Direct coverage requests using the previously verified service coverage identifiers succeeded. Download URLs, TIFFs and source hashes are saved; the model does not reuse Althorp elevation data. Both new raster subsets have their own Ditchley EPSG:27700 extent.

Comparison: http://127.0.0.1:8010/static/scene-review.html?run=20261109_ditchley_lidar

Use **Inspect buildings** for a facade close-up, **Inspect a tree** for the imported branching/foliage mesh, and the tree visibility button to compare with the underlying image. The satellite panel and overhead view share the same 500 m extent.

## Jam — additional test and limitation

Run `20261109_jam_general` used the same defaults over 500 × 500 m. It exported two mapped building objects and 214 RGB-derived tree proposals. The minaret retained its source-tagged 65 m height, but its extrusion and generic facade pattern do not faithfully reproduce the taper, balconies or historic ornament. This is a functional export success and an architectural-fidelity limitation, not an accurate reconstruction of the monument. Tree proposals in rocky/shadowed terrain also need independent checking; their count and image-only height assumptions are not established measurements.

Comparison: http://127.0.0.1:8010/static/scene-review.html?run=20261109_jam_general

## Verification

All three exported GLBs reloaded with finite geometry and the requested 500 m horizontal extent. Saved artifact hashes match; tree display heights respect the configured cap. The actual GLBs loaded in Chrome, download endpoints returned valid GLB data, and tree visibility and detail-camera controls worked. Browser errors and checks are recorded in `browser_validation.json`; model checks are in `artifact_validation.json`.

This test did not change generation algorithms or add a site-specific reconstruction. Existing unit tests were not rerun for the scene review controls. The earlier shared upgrade's 40 passing regression tests are recorded separately.

## Sources

- [The Ditchley Foundation: home at Ditchley Park](https://www.ditchley.com/our-home-at-ditchley-park).
- [Historic England: Ditchley House including flanking pavilions, 1251422](https://historicengland.org.uk/listing/the-list/list-entry/1251422).
- [UNESCO: Minaret and Archaeological Remains of Jam](https://whc.unesco.org/en/list/211/).
- [Environment Agency 1 m DSM](https://environment.data.gov.uk/dataset/9ba4d5ac-d596-445a-9056-dae3ddec0178) and [1 m DTM](https://environment.data.gov.uk/dataset/13787b9a-26a4-4775-8523-806d13af58fc), 2022 composite; exact local survey date unresolved.
- [Quaternius Stylized Nature MegaKit](https://quaternius.com/packs/stylizednaturemegakit.html), CC0 tree assets; individual sources/hashes in `assets/trees/manifest.json`.
- Esri World Imagery and contributors for the satellite reference, OpenStreetMap contributors for footprints, and Google Maps for the separately inspected Street View coverage layer.

Street View imagery was not used in generation. The satellite capture date is unknown. Contains Environment Agency data © Environment Agency and database right 2022, OGL v3.0. No independent accuracy percentage is claimed.
