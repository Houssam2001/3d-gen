# Initial workflow audit

Review date: 5 November 2026. Checkout: Desktop/hvn-labs/satellite_ai_fusion_3d. The previously configured Downloads path no longer exists. Existing uncommitted changes were present before this review and must be retained.

## Baseline evidence

The unmodified workflow was run on examples/parnham_satellite.png with explicit coordinates 50.800689, -2.7451297 and extent 1000 by 717 metres. Tile downloads and OSM were disabled, the internet-image limit was zero, local diffusion and internet detection were disabled, and both research approximation flags were disabled. A one-point limit and one-by-one survey grid were selected. See outputs/workflow_review/baseline/execution.log and run_summary.json for results.

The pipeline completed and exported a GLB, but reported TWO panoramas with the SAME point index and SAME panorama/composite paths, despite a one-point limit. The first point was the survey centre and the second was a detected building. A local fallback was subsequently described by the log as an existing AI panorama. A cascaded height map was produced despite --no-sat2city. Reverse geocoding and elevation requests still occurred.

## Initial code findings

- main.py invokes point panorama generation twice; numbering restarts and files collide.
- Panorama cache acceptance checks provider/status or file existence without input identity.
- Unresolved user locations silently use Parnham House coordinates.
- No genuine offline mode exists; disabling tiles and OSM still allows elevation and reference retrieval.
- No-image collection can fabricate a solid-colour placeholder, while main.py later passes a missing mosaic to the panorama stage.
- The resolved HF_TOKEN environment value is not passed to the panorama model.
- CLI output-dir does not move the default GLB output with the other artifacts.
- The server reserves work only after scheduling a task, permitting duplicate submissions before subprocess startup.
- README misidentifies the Hunyuan3D 2.0 paper: arXiv 2410.15858 is an unrelated adapter-placement paper. The correct identifier is 2501.12202.
- Sat2City-like height maps use image filtering and mask arithmetic; no trained VAE or cascaded diffusion model is loaded. SSRecon-like facade views use 2D rotations and edge enhancement. RPC2PinholeCamera consumes no RPC coefficients. These are procedural approximations, not reproduced research pipelines.

These are software and provenance findings, not measurements of reconstruction accuracy. Source verification and the revised workflow are documented separately.
