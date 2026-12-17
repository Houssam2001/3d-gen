# Street View gaps and candidate study places

Reviewed 5 November 2026. Coverage is provider-specific, location-specific and time-dependent. A road panorama near a site can exist while the target facade or internal grounds remain invisible. Missing Google imagery also does not establish missing imagery from every provider.

## Referenced places

| Place or region | Evidence | What can be claimed |
| --- | --- | --- |
| Svalbard coordinate 78.648401, 14.194336 | Google Street View metadata documentation Example 2 returns ZERO_RESULTS [R20] | An official documented missing-panorama example. Current availability has not been checked. |
| Mainland China with proposed sampling points in Guangzhou and Shanghai | Biljecki and Ito 2021 section 3.3 documents a Google coverage gap and discusses Baidu and Tencent [R22] | Historical regional evidence; selected city points are future samples and must be checked individually. Do not claim no street-level imagery from all providers. |
| Morocco with a proposed sampling point in Rabat | Biljecki and Ito 2021 section 3.3 mentions unavailable Google imagery and Carte.ma [R22] | Historical provider-specific evidence, not a current country-wide audit. |
| Singapore | Fan, Feng and Biljecki study building visibility despite road-level coverage [R23] | The studied area had buildings or facades invisible to available imagery. It is not a city without Street View, and the candidate coordinate is not a paper-identified missing building. |
| Parnham House project area in Dorset | Included project image and coordinates | Suitable project case for facade/grounds checks; no absence claim is established by the current evidence. |

[R20]: https://developers.google.com/maps/documentation/streetview/metadata
[R22]: https://ual.sg/publication/2021-land-svi-review/2021-land-svi-review.pdf
[R23]: https://arxiv.org/abs/2409.15386

## Reproducible availability protocol

1. Record exact WGS84 coordinate, UTC time, source filter, radius and target facade. Candidate coordinates in streetview_candidate_sites.json are starting points, not verified missing views.
2. Query the metadata endpoint with source=outdoor and a declared radius such as 50 metres. Record raw API status and returned panorama coordinate, ID and imagery date when available. Store no API key in evidence files.
3. Treat ZERO_RESULTS as no panorama returned within the selected query. Treat REQUEST_DENIED, quota limits, invalid requests and network failures as unknown. A missing key means not_checked.
4. If relevant, repeat with source=default and larger radii, preserving each result. Wider radii may find unrelated roads or indoor/contributed imagery; do not replace an earlier scoped result without keeping its parameters.
5. Manually confirm target facade visibility and continuity. Check alternative providers and capture dates. For dissertation evaluation, obtain consented site photographs or independent survey/LiDAR data where possible.

```bash
.venv/bin/python3 scripts/check_streetview_coverage.py \
  --sites docs/streetview_candidate_sites.json \
  --radius-m 50 --output outputs/my_coverage_snapshot.json
```

Set GOOGLE_MAPS_API_KEY in the environment to enable real metadata requests. No key was available during this review, so all six selected sites are recorded as not_checked in outputs/workflow_review/streetview_coverage.json. The handling of available, absent, denied, quota-limited and failed requests is tested with controlled responses. Those tests are not field observations.

For dissertation wording, use: “The system targets sites with unavailable or insufficient observed street-level views. Candidate gaps were identified from published literature and provider examples. Contemporary point-specific absence must be established using dated coverage checks; generated images are synthetic hypotheses.”
