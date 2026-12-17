# Location workflow upgrade — verification record

Verified on 6 November 2026. This record covers the current upgrade; the earlier dissertation report describes its earlier audited implementation.

## Delivered behavior

The dashboard accepts place names, coordinate pairs and full Google Maps links, then produces an isolated run with a downloadable GLB. Correct geographic cropping aligns imagery and mapped footprints. Building polygons retain courtyards, reported heights can exceed the old 80 metre cap, terrain is included when available, and roads/water stay inside the selected region. Roof branches no longer duplicate flat and pitched roofs. Successive runs replace the displayed model and preserve earlier download links.

Source attribution, assumed heights, missing data and unvalidated geometry are visible in output metadata. Basic generation requires no Street View imagery, cloud AI credentials or automatic diffusion downloads. Network services remain necessary for a new location unless source data are already available locally.

## Recorded checks

- 23 automated tests passed, including mapped polygon holes, unit conversions, coordinate handling, clipping and cancellation before/after subprocess startup.
- Offline workflow and HTTP-to-subprocess dashboard validation passed.
- Live location exports passed geometry, orientation, extent and artifact checks.
- Browser search → generation → GLB loading → detections → download checks passed.
- Two successive browser runs loaded distinct models: Sydney (22 objects) and Althorp (2 objects), with no recorded browser errors.
- Althorp's details panel displayed a real OSM identifier, dimensions and imagery/map/terrain credits.

| Live CLI scene | Requested extent | Building objects | Result |
|---|---|---:|---|
| Sydney Opera House, Sydney, Australia | 350 × 350 m | 17 | passed |
| new_york | 350 × 350 m | 133 | passed |
| jam | 300 × 300 m | 2 | passed |
| kailash | 800 × 800 m | 0 | passed |

The Empire State Building retained its mapped 443.2 m height, and the Minaret of Jam retained a mapped 65 m height. Those are source tags, not independent measurements. Kailash used strict mapped-footprint mode and produced terrain with zero buildings. Browser Sydney used a different 500 m extent, so its object count differs from the CLI case.

Evidence: `outputs/location_upgrade/tests.log`, `live_cases/results.json`, `browser_validation.json`, `browser_multirun_validation.json`, `browser_details_validation.json`, and `althorp_browser_final.png`. Per-run manifests preserve the code and input hashes used at execution. Timings include cached data and are not performance benchmarks.

## Practical limits

This is approximate scene generation, not a guarantee of exact reconstruction at every location. Unseen facades, iconic roof shapes and absent building heights cannot be recovered reliably from a single satellite image. Image-only proposals remain experimental. Missing terrain falls back to a flat ground plane with a warning. Supported extents are 1–10000 m per axis within the Web Mercator latitude range (about ±85.05°); shortened Maps links must be expanded first. External service outages may prevent generation.

See [LOCATION_WORKFLOW.md](LOCATION_WORKFLOW.md) for operation, reproducibility commands, source references and data limitations.
