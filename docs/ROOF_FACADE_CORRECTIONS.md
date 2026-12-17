# Shared roof and facade corrections — 9 November 2026

The shared reconstruction code now uses supported roof-plane completion and consistent facade levels. These corrections apply to future enhanced runs; they are not a Ditchley-only model edit or a landmark-specific profile. The earlier Ditchley export is preserved as a baseline.

## Cause and correction

The former roof fitter retained most unmatched raw DSM elevations. Low mixed edge/facade/ground returns then became roof vertices between higher fitted roof patches, creating steep craters and jagged strips. The fitter now completes unsupported samples from connected supported planes, retaining substantial separate planes such as lower wings. Transitions between facets receive a small blend. A curved/poorly supported surface uses robust median filtering and adaptive smoothing rather than mostly raw unmatched returns. Very sparse roofs (under 30 trusted samples) use a bounded-slope robust plane and are explicitly labelled as approximations.

This can omit small unsupported roof details. It is a regularized reconstruction, not a claim that every rejected return was an erroneous measurement. True small terraces, chimneys, dormers or strongly curved surfaces may require higher resolution data or an explicit architectural model. The raw DSM-minus-DTM height statistics remain stored separately.

Facades formerly used a nearby ground/roof sample independently for each window and cornice section. Window rows and facade bands now share a building floor datum; cornices follow a representative level for each wall edge. Mapped building levels guide storey height when usable. The window budget is shared around the perimeter instead of filling the first elevation and leaving later ones bare. Masonry UV coordinates now continue along wall quads instead of restarting every metre. Ground clearance, roof clearance, courtyard boundaries and scene clipping remain enforced. Facade patterns and floor spacing remain inferred unless independently supplied.

## Ditchley verification

Baseline run: `20261109_ditchley_lidar`. Corrected run: `20261109_ditchley_smooth`.

The house's 99th-percentile roof mesh-edge slope decreased from approximately 6.15 to 0.26; the 95th percentile decreased from 3.39 to 0.19. This measures removal of mesh spikes, **not survey accuracy**. Its stored source-height 95th percentile remains 17.066 m. The two smallest structures had only 12 and 13 trusted source samples and use the labelled low-support plane approximation.

Five mapped buildings and 116 tree asset instances remain in the corrected 500 × 500 m scene. The new GLB has finite geometry, the expected horizontal extent, valid artifact hashes and tree display heights within the configured 18 m limit. Browser checks loaded both actual GLBs, verified synchronized comparison cameras, exercised tree visibility and downloaded the corrected GLB successfully. No JavaScript errors were recorded.

44 regression tests passed, including isolated low-return suppression, pitched-ridge preservation, separate lower-wing heights, sparse-data fallback, window-row alignment over sloped ground, continuous wall UVs, windows on all four elevations, source-input preservation, courtyard holes and scene bounds. Updated Sydney, New York and image-only Althorp runs also passed functional export/hash/extent checks. These runs do not validate the architectural fidelity of iconic roofs or unobserved facades.

## Code and reproduction

- `src/roof_surfaces.py`: shared roof fitting and completion.
- `src/lidar_refinement.py`: accurate regularization metadata for saved outputs.
- `src/architectural_details.py`: common floor datums, representative cornices, perimeter budget and continuous masonry mapping.
- `tests/test_roof_facade_consistency.py`: targeted regression cases.
- `src/static/scene-review.html`: optional `before=RUN_ID` comparison with synchronized cameras.

```bash
.venv/bin/python3 src/main.py --lat 51.8879 --lon -1.4344 \
  --area-width-m 500 --area-height-m 500 --building-source osm \
  --ai-object-detector none \
  --lidar-dsm outputs/famous_place_test_2026-11-09/lidar/dsm.tif \
  --lidar-dtm outputs/famous_place_test_2026-11-09/lidar/dtm.tif \
  --output-dir outputs/runs/20261109_ditchley_smooth
```

Use a new directory for a separate experiment. Source data and licences are unchanged from [the new-place assessment](FAMOUS_PLACE_TEST_2026-11-09.md): Environment Agency DSM/DTM, Esri imagery, OpenStreetMap footprints and Quaternius CC0 tree assets. The earlier Street View coverage check remains a scoped visual observation, not an exhaustive absence claim.

Evidence: `outputs/roof_facade_fix/tests.log`, `roof_metrics.json`, `artifact_validation.json`, `browser_validation.json`, `live_cases/results.json`, `ditchley_before_after.png` and `ditchley_full_page.png`.

Comparison: http://127.0.0.1:8010/static/scene-review.html?run=20261109_ditchley_smooth&before=20261109_ditchley_lidar
