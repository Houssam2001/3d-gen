# Source provenance and references

Reviewed 5 November 2026. Entries labelled existing_readme or existing_code were recorded in the project before this review. This establishes project provenance, not proof that the author read or implemented every paper. Entries labelled added_review were added for this audit. Corrected identifiers preserve the intended source while removing bibliographic errors.

## Implementation status

The verified baseline uses image filters, local segmentation, pseudo-depth, procedural geometry and synthetic image remapping. Optional provider adapters exist for Gemini, local diffusion, Hugging Face, Hunyuan3D, pix2pix and a monodepth repository; their trained-model inference was not verified in this review. SAM is listed as a dependency but is not executed in the reviewed path. Sat2City and SSRecon named options are local procedural approximations, now opt-in.

## Bibliography

### R01 Gemini A Family of Highly Capable Multimodal Models

Gemini Team (2023). [Gemini A Family of Highly Capable Multimodal Models](https://arxiv.org/abs/2312.11805). Accessed 5 November 2026.

Provenance: existing_readme. Role: Optional Gemini adapter background; not used in this review.

### R02 Gemini 1.5 Unlocking multimodal understanding across millions of tokens of context

Gemini Team (2024). [Gemini 1.5 Unlocking multimodal understanding across millions of tokens of context](https://arxiv.org/abs/2403.05530). Accessed 5 November 2026.

Provenance: existing_readme. Role: Background only; current adapter names later API models.

### R03 Hunyuan3D 2.0 Scaling Diffusion Models for High Resolution Textured 3D Assets Generation

Zhao Z et al (2025). [Hunyuan3D 2.0 Scaling Diffusion Models for High Resolution Textured 3D Assets Generation](https://arxiv.org/abs/2501.12202). Accessed 5 November 2026.

Provenance: existing_readme_corrected. Role: Corrects unrelated arXiv 2410.15858; optional Hunyuan adapter untested.

### R04 Hunyuan3D 1.0 A Unified Framework for Text to 3D and Image to 3D Generation

Yang X et al (2024). [Hunyuan3D 1.0 A Unified Framework for Text to 3D and Image to 3D Generation](https://arxiv.org/abs/2411.02293). Accessed 5 November 2026.

Provenance: existing_readme. Role: Background; not a tested model.

### R05 HY World 2.0 A Multi Modal World Model for Reconstructing Generating and Simulating 3D Worlds

Tencent Hunyuan (2026). [HY World 2.0 A Multi Modal World Model for Reconstructing Generating and Simulating 3D Worlds](https://huggingface.co/tencent/HY-World-2.0). Accessed 5 November 2026.

Provenance: existing_readme. Role: Model card exists; changing a model ID does not establish API compatibility.

### R06 Adversarial Diffusion Distillation

Sauer A Lorenz D Blattmann A and Rombach R (2023). [Adversarial Diffusion Distillation](https://arxiv.org/abs/2311.17042). Accessed 5 November 2026.

Provenance: existing_readme_corrected. Role: Corrects Distortion to Distillation; optional local diffusion untested.

### R07 High Resolution Image Synthesis with Latent Diffusion Models

Rombach R Blattmann A Lorenz D Esser P and Ommer B (2022). [High Resolution Image Synthesis with Latent Diffusion Models](https://arxiv.org/abs/2112.10752). Accessed 5 November 2026.

Provenance: existing_readme. Role: CVPR paper; optional diffusion background.

### R08 Image to Image Translation with Conditional Adversarial Networks

Isola P Zhu J Y Zhou T and Efros A A (2017). [Image to Image Translation with Conditional Adversarial Networks](https://arxiv.org/abs/1611.07004). Accessed 5 November 2026.

Provenance: existing_readme. Role: CVPR paper; pix2pix adapter untested.

### R09 Depth Pro Sharp Monocular Metric Depth in Less Than a Second

Bochkovskii A et al (2024). [Depth Pro Sharp Monocular Metric Depth in Less Than a Second](https://arxiv.org/abs/2410.02073). Accessed 5 November 2026.

Provenance: existing_readme_corrected. Role: Corrected title; no verified Depth Pro inference in this workflow.

### R10 Towards Robust Monocular Depth Estimation Mixing Datasets for Zero shot Cross dataset Transfer

Ranftl R Lasinger K Hafner D Schindler K and Koltun V (2019). [Towards Robust Monocular Depth Estimation Mixing Datasets for Zero shot Cross dataset Transfer](https://arxiv.org/abs/1907.01341). Accessed 5 November 2026.

Provenance: existing_readme_corrected. Role: Corrects unrelated arXiv 1907.01300; preprint year used.

### R11 Vision Transformers for Dense Prediction

Ranftl R Bochkovskiy A and Koltun V (2021). [Vision Transformers for Dense Prediction](https://arxiv.org/abs/2103.13413). Accessed 5 November 2026.

Provenance: existing_readme. Role: ICCV paper; not executed.

### R12 Segment Anything

Kirillov A et al (2023). [Segment Anything](https://arxiv.org/abs/2304.02643). Accessed 5 November 2026.

Provenance: existing_readme. Role: Optional dependency only; no SAM checkpoint loaded in reviewed runs.

### R13 Sat2City 3D City Generation from A Single Satellite Image with Cascaded Latent Diffusion

Hua T Jiang L Chen Y C and Zhao W (2025). [Sat2City 3D City Generation from A Single Satellite Image with Cascaded Latent Diffusion](https://arxiv.org/abs/2507.04403). Accessed 5 November 2026.

Provenance: existing_readme. Role: Procedural height and roof approximations only; not the trained paper model.

### R14 Three Dimensional Reconstruction From a Single Satellite Image via Iterative RGB D Completion

Hu Z Liu X Wan Y Zheng Z Huang X Gao Z and Zhang Y (2026). [Three Dimensional Reconstruction From a Single Satellite Image via Iterative RGB D Completion](https://doi.org/10.1109/JSTARS.2026.3687046). Accessed 5 November 2026.

Provenance: existing_readme. Role: JSTARS 19 14820 to 14833; publisher access was blocked; author manuscript and institutional listing corroborated identity. Local rotations are not RGB D completion.

### R15 monodepth satellite toolbox

aliaksandr960 (n.d.). [monodepth satellite toolbox](https://github.com/aliaksandr960/monodepth-satellite-toolbox). Accessed 5 November 2026.

Provenance: existing_readme. Role: Explicit source repository; adapter compatibility untested.

### R16 pix2pix repository

hrithickcodes (n.d.). [pix2pix repository](https://github.com/hrithickcodes/pix2pix). Accessed 5 November 2026.

Provenance: existing_readme. Role: Explicit source repository; adapter compatibility untested.

### R17 World Imagery service metadata

Esri (n.d.). [World Imagery service metadata](https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer?f=pjson). Accessed 5 November 2026.

Provenance: existing_code. Role: Tile provider. Included example image provider and acquisition date are not established.

### R18 Copyright and License

OpenStreetMap contributors (n.d.). [Copyright and License](https://www.openstreetmap.org/copyright). Accessed 5 November 2026.

Provenance: existing_code. Role: OSM data attribution and licence reference.

### R19 Open Elevation API documentation

Open Elevation contributors (n.d.). [Open Elevation API documentation](https://github.com/Jorl17/open-elevation/blob/master/docs/api.md). Accessed 5 November 2026.

Provenance: existing_code. Role: Elevation lookup; coarse terrain support, not building-height truth.

### R20 Street View Image Metadata

Google (n.d.). [Street View Image Metadata](https://developers.google.com/maps/documentation/streetview/metadata). Accessed 5 November 2026.

Provenance: added_review. Role: Point-specific coverage status; documentation Example 2 supplies a missing-panorama coordinate.

### R21 Streetview request and response

Google (n.d.). [Streetview request and response](https://developers.google.com/maps/documentation/streetview/request-streetview). Accessed 5 November 2026.

Provenance: added_review. Role: Radius and source controls; nearby panoramas do not prove facade visibility.

### R22 Street view imagery in urban analytics and GIS A review

Biljecki F and Ito K (2021). [Street view imagery in urban analytics and GIS A review](https://ual.sg/publication/2021-land-svi-review/2021-land-svi-review.pdf). Accessed 5 November 2026.

Provenance: added_review. Role: Landscape and Urban Planning 215 104217; historical China and Morocco gaps and alternative services.

### R23 Coverage and bias of street view imagery in mapping the urban environment

Fan Z Feng C C and Biljecki F (2024). [Coverage and bias of street view imagery in mapping the urban environment](https://arxiv.org/abs/2409.15386). Accessed 5 November 2026.

Provenance: added_review. Role: Preprint revised 2025; Singapore building and facade visibility evidence.

### R24 How Street View works and where we will collect images next

Google (n.d.). [How Street View works and where we will collect images next](https://www.google.com/streetview/how-it-works/). Accessed 5 November 2026.

Provenance: added_review. Role: Coverage evolves and imagery can be Google captured or contributed.
