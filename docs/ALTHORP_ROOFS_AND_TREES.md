# Althorp roof surfaces and 3D trees — 7 November 2026

Run: `20261107_althorp_roofs_trees`. The previous LiDAR model `20261107_althorp_lidar` is preserved for comparison. Geographic extent, imagery, DSM/DTM and building footprints are shared. This update changes the reconstruction method and adds tree proposals; it does not introduce newly acquired survey data.

## Roof refinement

Connected roof facets are fitted with deterministic RANSAC, a 0.35 m inlier tolerance and a maximum plane slope of 1.6. Connected support and spatial spread checks reject narrow accidental fits. Samples that cannot be explained by accepted facets retain lightly filtered source elevations. Nearest inset roof samples extend to footprint edges, followed by 0.35 pixel smoothing. Polygon clipping preserves concavities and the stable courtyard.

| Building | Fitted facets | Trusted sample coverage | Median source difference | 95th percentile source difference |
|---|---:|---:|---:|---:|
| Althorp | 12 | 51.0% | 0.067 m | 0.343 m |
| Stable Block | 13 | 61.1% | 0.049 m | 0.283 m |

These differences measure consistency with the source data used during fitting. They are **not independent accuracy measurements**. Source roof-height percentiles remain 13.77 m for the house and 11.13 m for the stables (95th percentile DSM minus DTM inside a 1 m inset). Some edges, dormers and chimneys remain approximate.

## Trees

The scene contains 63 estimated canopy proposals with cylindrical trunks and lobed ellipsoid crowns. DSM minus DTM identifies elevated regions; satellite green-pixel support classifies candidate vegetation regions while retaining shaded pixels in accepted regions. Local maxima and watershed partition canopy regions. Grass, mapped building buffers, very small fragments and extreme heights are rejected. Crown sizes/orientations come from region covariance and are restricted at scene boundaries and building buffers. Ground elevations and 95th percentile canopy elevations determine height; the inferred trees range from 6.2 to 37.1 m.

This is not an individual-tree inventory. Dense canopy can merge multiple trees, and some shadowed/low trees are missed. Trunks, species, branches and crown volume are inferred. The conservative footprint exclusion may omit real trees near buildings. The ground image still contains photographed tree canopies; added meshes do not remove that texture. Source age and satellite/LiDAR alignment remain limitations.

## Verification

31 automated tests passed. New tests cover pitched roof/ridge preservation, lower-wing height steps, exclusion of grass and buildings from tree proposals, and tree height/ground datum placement. The exported GLB has 20 geometry components, finite bounds and a 500 × 500 m horizontal extent. Artifact hashes match the saved manifest. Browser verification loaded both actual GLBs, exercised overhead views, and confirmed that the tree visibility toggle hides the tree geometry. No JavaScript errors were recorded.

Evidence: `outputs/althorp_roof_refinement/roofs_trees_tests.log`, `roofs_trees_browser_validation.json`, `roofs_trees_artifact_validation.json`, `roofs_trees_comparison.png` and `roofs_trees_overhead.png`. The run contains `trees.json`, per-building fit diagnostics, NPZ roof meshes, source provenance and a manifest.

## Run again

```bash
.venv/bin/python3 src/main.py --lat 52.2800647 --lon -1.0018243 \
  --area-width-m 500 --area-height-m 500 --building-source osm \
  --ai-object-detector none \
  --lidar-dsm outputs/althorp_roof_refinement/dsm.tif \
  --lidar-dtm outputs/althorp_roof_refinement/dtm.tif --lidar-trees \
  --output-dir outputs/runs/20261107_althorp_roofs_trees
```

Use a new output directory for a separate experiment. `scripts/download_althorp_lidar.py` downloads the small public source subsets if needed. Basic generation continues without the optional `--lidar-trees` flag.

Interactive comparison: http://127.0.0.1:8010/static/althorp-trees.html

## Sources

- [Environment Agency 1 m DSM](https://environment.data.gov.uk/dataset/9ba4d5ac-d596-445a-9056-dae3ddec0178) and [1 m DTM](https://environment.data.gov.uk/dataset/13787b9a-26a4-4775-8523-806d13af58fc), 2022 composite with unresolved local acquisition date within 2000–2022.
- [Historic England house listing](https://historicengland.org.uk/listing/the-list/list-entry/1356626) and [stable listing](https://historicengland.org.uk/listing/the-list/list-entry/1054034) for roof interpretation.
- [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) for footprint polygons.
- Esri World Imagery and contributors for the satellite reference and vegetation colour support; capture date unknown.

Contains Environment Agency data © Environment Agency and database right 2022 under [OGL v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). See [the earlier LiDAR assessment](ALTHORP_LIDAR_REFINEMENT.md) for the initial height derivation.
