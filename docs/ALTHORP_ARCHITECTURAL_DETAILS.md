# Althorp architectural detail pass — 9 November 2026

New run: `20261109_althorp_architecture`. Comparison baseline: `20261107_althorp_roofs_trees`. The existing LiDAR roof vertex arrays are unchanged. The 63 inferred tree canopies/trunks, terrain and building footprints are retained.

## Added visual details

The house has a pale grey coursed material inspired by its mathematical-tile facing, stone-coloured surrounds, dark sash glazing with glazing bars, sills, a plinth, floor bands, stepped cornices, corner pilasters and a central south-front pediment. The stable block has a warmer stone material and framed windows. Roofs have a repeating procedural slate material. The house also receives ten approximate dormers and six approximate chimney stacks with pots; these are visual additions, not newly detected or surveyed features.

The generated facade pattern places 171 windows on the complete mapped house/service-wing perimeter and 108 on the stable inner/outer perimeter. These are algorithmic counts, **not observed window inventories**. Repeated windows and structural details are constrained by local wall height and segment length. Exact bay spacing, decorative orders and ornament are not reconstructed faithfully. The stable porticos, carriage arches, clock and all other small heritage features are not reconstructed in this pass.

Reference evidence supports feature types and appearance. Parameter choices, counts, dimensions and placements remain authored approximations. Roof details can project above the LiDAR surface; stored source-height percentiles do not include these additions. The source roof mesh remains rough in places and has no independent measured accuracy assessment.

## References and treatment

- [Althorp Estate official website](https://althorp.com/), header photograph inspected in a browser on 9 November 2026. It informed facade appearance, tall sash proportions, trim, dormers and chimney stacks. The reference-page screenshot is `outputs/althorp_roof_refinement/official_reference_page.png`. The photograph is not projected onto or bundled as a model texture.
- [Historic England: Althorp House, 1356626](https://historicengland.org.uk/listing/the-list/list-entry/1356626), including facing materials, sash windows, pediment, cornice and roof descriptions.
- [Historic England: Althorp stables, 1054034](https://historicengland.org.uk/listing/the-list/list-entry/1054034), including masonry, slate and window descriptions.
- The previous [LiDAR roof/tree assessment](ALTHORP_ROOFS_AND_TREES.md) records Environment Agency DSM/DTM, Esri imagery and OpenStreetMap footprint sources and their limitations.

All material patterns are authored procedural textures. No source photograph is used as a facade texture. The architectural profile is explicitly scoped to house `way/93094187` and stable block `relation/10702564`; other places do not inherit this style.

## Verification

33 automated tests passed. New tests verify deterministic material patterns, finite texture coordinates, source-roof preservation, detail limits and exclusion of unmatched building IDs. The exported GLB loads with finite bounds; all artifact hashes match. Browser verification loaded both actual GLBs, exercised the overhead view, house/estate camera controls and tree visibility toggle. No JavaScript errors were recorded. The close-up screenshot was inspected visually.

The GLB contains 26 geometry components and is approximately 5.6 MB. Tests confirm functional export, not architectural accuracy or photorealism.

## Reproduction

```bash
.venv/bin/python3 src/main.py --lat 52.2800647 --lon -1.0018243 \
  --area-width-m 500 --area-height-m 500 --building-source osm \
  --ai-object-detector none --lidar-trees \
  --lidar-dsm outputs/althorp_roof_refinement/dsm.tif \
  --lidar-dtm outputs/althorp_roof_refinement/dtm.tif \
  --architectural-profile profiles/althorp_architecture.json \
  --output-dir outputs/runs/20261109_althorp_architecture
```

Use a new output directory for separate experiments. Profile input hashes, generated material PNGs, detail statistics and source data are preserved with the run. Browser verification can be rerun with `scripts/validate_althorp_architecture.cjs` and a locally installed Playwright or `PLAYWRIGHT_MODULE` path.

Comparison: http://127.0.0.1:8010/static/althorp-architecture.html

Evidence: `outputs/althorp_roof_refinement/architecture_tests.log`, `architecture_browser_validation.json`, `architecture_artifact_validation.json`, `architecture_comparison.png`, `architecture_visual.png`, `architecture_overhead.png` and `architecture_estate.png`.
