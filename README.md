# Satellite Image to 3D Scene Reconstruction

Approximate scene reconstruction using satellite imagery, mapped building footprints, optional elevation rasters and procedural geometry. The historical software name is **Satellite AI Fusion 3D**. The evaluated default workflow uses computational geometry and procedural reconstruction; trained AI adapters remain optional and separately unverified.

- [Latest revised dissertation report](docs/reports/Satellite_Image_to_3D_Reconstruction_Revised_Report.docx)
- [Report, evaluation records and reproduction instructions](docs/REPORT.md)
- [Current location workflow](docs/LOCATION_WORKFLOW.md)

The report includes comparative methods, roof and vegetation algorithms, parameter rationale, quantitative evaluation and the supplied supervisor meeting records. Independent site accuracy and participant evaluation remain outstanding.

## Current reconstruction features

Current roof geometry: source alignment checks, supported local roof surfaces and explicit crease meshing now change the actual 3D roofs. The viewer includes a texture-free geometry inspection mode. See [roof reconstruction and verification](docs/ROOF_GEOMETRY_RECONSTRUCTION.md).

Current overhead rendering: original satellite pixels are registered onto reconstructed roofs, with synchronized north-up comparison and roof inspection. See [the overhead appearance update](docs/OVERHEAD_BUILDING_APPEARANCE.md).

Current building reconstruction: mapped building parts retain separate heights, roof attributes guide shape, and supplied LiDAR can preserve compact raised roof features. See [building structure improvements and verification](docs/BUILDING_STRUCTURE_RECONSTRUCTION.md).

Current tree renderer: detected canopy regions now place realistic, textured CC0 Poly Haven tree models. The viewer can overlay canopy outlines and placement points. See [tree detection and reference-model placement](docs/REALISTIC_TREE_PLACEMENT.md).

## Default enhancement for future images

New CLI and dashboard runs now use general facade materials/details and locally bundled CC0 3D tree assets. No Althorp profile is required. Tree display height defaults to 18 m and can be adjusted in the dashboard or with `--max-tree-height-m`; original height estimates are preserved. RGB-only roofs, facades and tree proposals remain approximations.

See [the reusable enhancement guide and verification](docs/GENERAL_SCENE_ENHANCEMENT.md) for input requirements, controls, asset licences and examples.

## Generate a scene for a place

See the [current location workflow](docs/LOCATION_WORKFLOW.md) for the dashboard, supported inputs, limits and verification results. Paste a full Google Maps URL, search a place name or enter coordinates; Street View is not required.

```bash
.venv/bin/python3 src/main.py --location 'Althorp House, Northamptonshire, UK' \
  --area-width-m 500 --area-height-m 500 --output-dir outputs/althorp
PYTHONPATH=src .venv/bin/python3 -m uvicorn server:app --host 127.0.0.1 --port 8010
```

The default path uses correctly cropped satellite imagery, mapped building footprints when available, terrain elevation and procedural meshes. Generated scenes are approximate; missing heights and unseen surfaces remain explicitly inferred. Trained image-generation adapters, panorama synthesis and image-only raised ground features are optional.

## Models

1. **GeospatialDataCollectionModel**: location metadata, metres-per-pixel, optional satellite tiles, optional OSM footprints.
2. **AIPanoramaGenerationModel**: creates a top-down panorama/mosaic and AI-enhanced panorama, with optional pix2pix adapter.
3. **DepthHeatObjectModel**: segmentation, depth map, heat map, width/length/height estimates, optional monodepth adapter.
4. **SceneFusion3DModel**: combines satellite + panorama + enhanced panorama + depth + heat + objects and exports GLB.

## Research Papers & Model References

These references motivated the prototype or its optional adapters. They do not establish that the trained models were integrated or tested. The verified default path uses image filters, heuristic segmentation and depth, and procedural meshes. See [source provenance](docs/SOURCES.md) and [workflow documentation](docs/WORKFLOW.md) for the implementation status and test evidence.

### 1. Google Gemini (Multimodal Large Language Model)
Optional API adapters for landmark geolocation, synthetic image generation and object proposals; not verified in the review runs. Generated images are hypotheses, not observed Street View.
- **Paper**: Gemini Team, Google. (2023). *Gemini: A Family of Highly Capable Multimodal Models*. [arXiv:2312.11805](https://arxiv.org/abs/2312.11805)
- **Paper**: Google. (2024). *Gemini 1.5: Unlocking multimodal understanding across millions of tokens of context*. [arXiv:2403.05530](https://arxiv.org/abs/2403.05530)

### 2. Tencent Hunyuan3D-2.0 / Hunyuan3D-Omni / HY-World-2.0
Background for optional detailed asset-generation adapters. These models did not generate the evaluated default scenes.
- **Paper**: Tencent Hunyuan Team. (2025). *Hunyuan3D 2.0: Scaling Diffusion Models for High Resolution Textured 3D Assets Generation*. [arXiv:2501.12202](https://arxiv.org/abs/2501.12202)
- **Paper**: Tencent Hunyuan Team. (2024). *Hunyuan3D-1.0: A Unified Framework for Text-to-3D and Image-to-3D Generation*. [arXiv:2411.02293](https://arxiv.org/abs/2411.02293)
- **Model Card**: Tencent Hunyuan Team. (2026). *HY-World-2.0: A Multi-Modal World Model for Reconstructing, Generating and Simulating 3D Worlds*. [Hugging Face](https://huggingface.co/tencent/HY-World-2.0)


### 3. Stable Diffusion & SD Turbo
Background for optional local synthetic panorama generation. Evaluated fallbacks remain labelled synthetic.
- **Paper**: Sauer, A., Lorenz, D., Blattmann, A., & Rombach, R. (2023). *Adversarial Diffusion Distillation*. [arXiv:2311.17042](https://arxiv.org/abs/2311.17042)
- **Paper**: Rombach, R., Blattmann, A., Lorenz, D., Esser, P., & Ommer, B. (2022). *High-Resolution Image Synthesis with Latent Diffusion Models* (CVPR 2022). [arXiv:2112.10752](https://arxiv.org/abs/2112.10752)

### 4. Pix2Pix (Conditional Image Translation)
Background for an optional image-translation adapter. No trained pix2pix checkpoint ran in the evaluated default workflow.
- **Paper**: Isola, P., Zhu, J. Y., Zhou, T., & Efros, A. A. (2017). *Image-to-Image Translation with Conditional Adversarial Networks* (CVPR 2017). [arXiv:1611.07004](https://arxiv.org/abs/1611.07004)

### 5. Monocular Depth Estimation & Satellite Tools
Background for optional depth adapters. The evaluated heuristic depth image is not validated metric height estimation.
- **Paper (Depth Pro)**: Bochkovskii, A., et al. (2024). *Depth Pro: Sharp Monocular Metric Depth in Less Than a Second*. [arXiv:2410.02073](https://arxiv.org/abs/2410.02073)
- **Paper (MiDaS)**: Ranftl, R., Lasinger, K., Hafner, D., Schindler, K., & Koltun, V. (2020). *Towards Robust Monocular Depth Estimation: Mixing Datasets for Zero-Shot Cross-Dataset Transfer* (IEEE PAMI). [arXiv:1907.01341](https://arxiv.org/abs/1907.01341)
- **Paper (DPT)**: Ranftl, R., Bochkovskii, A., & Koltun, V. (2021). *Vision Transformers for Dense Prediction* (ICCV 2021). [arXiv:2103.13413](https://arxiv.org/abs/2103.13413)

### 6. Segment Anything Model (SAM)
Included as an optional dependency for multiclass semantic segmentation.
- **Paper**: Kirillov, A., et al. (2023). *Segment Anything*. [arXiv:2304.02643](https://arxiv.org/abs/2304.02643)

### 7. Sat2City (Cascaded Latent Diffusion & Sparse Voxel Grids)
Conceptual reference for an optional procedural height-map and roof approximation. No trained Sat2City VAE or cascaded diffusion model is loaded. Disabled by default; enable with --use-sat2city for experiments.
- **Paper**: *Sat2City: 3D City Generation from A Single Satellite Image with Cascaded Latent Diffusion*. [arXiv:2507.04403](https://arxiv.org/abs/2507.04403)

### 8. SSRecon (RPC-to-Pinhole Approximation & Iterative RGB-D Completion)
Conceptual reference for optional local image filtering and rotated texture views. The implementation does not fit RPC coefficients or perform the paper's diffusion-driven RGB-D completion. Disabled by default; enable with --use-ssrecon for experiments.
- **Paper**: Hu, Z., Liu, X., Wan, Y., Zheng, Z., Huang, X., Gao, Z., & Zhang, Y. (2026). *Three-Dimensional Reconstruction From a Single Satellite Image via Iterative RGB-D Completion*. IEEE Journal of Selected Topics in Applied Earth Observations and Remote Sensing (IEEE JSTARS), Vol. 19. [IEEE Xplore: 11493928](https://ieeexplore.ieee.org/document/11493928)

## Install

Use `python3`, not `python`.

```bash
cd satellite_ai_fusion_3d
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
```

## Run included Parnham House test

```bash
python3 src/main.py \
  --image examples/parnham_satellite.png \
  --lat 50.800689 \
  --lon -2.7451297 \
  --area-width-m 1000 \
  --area-height-m 717 \
  --tile-grid 3 \
  --output outputs/parnham_scene.glb
```

## Run with real satellite tile download

Default tile provider is ESRI World Imagery.

```bash
python3 src/main.py \
  --image examples/parnham_satellite.png \
  --lat 50.800689 \
  --lon -2.7451297 \
  --area-width-m 1000 \
  --area-height-m 717 \
  --download-tiles \
  --tile-grid 5 \
  --zoom 18 \
  --output outputs/parnham_scene.glb
```

## Run with OSM footprints

```bash
python3 -m pip install -r requirements-optional.txt
python3 src/main.py \
  --image examples/parnham_satellite.png \
  --lat 50.800689 \
  --lon -2.7451297 \
  --area-width-m 1000 \
  --area-height-m 717 \
  --use-osm \
  --output outputs/parnham_scene.glb
```

## Run with monodepth-satellite-toolbox

```bash
git clone https://github.com/aliaksandr960/monodepth-satellite-toolbox ../monodepth-satellite-toolbox
python3 src/main.py \
  --image examples/parnham_satellite.png \
  --lat 50.800689 \
  --lon -2.7451297 \
  --area-width-m 1000 \
  --area-height-m 717 \
  --monodepth-repo ../monodepth-satellite-toolbox \
  --output outputs/parnham_scene.glb
```

## Run with pix2pix

```bash
git clone https://github.com/hrithickcodes/pix2pix ../pix2pix
python3 src/main.py \
  --image examples/parnham_satellite.png \
  --lat 50.800689 \
  --lon -2.7451297 \
  --area-width-m 1000 \
  --area-height-m 717 \
  --use-pix2pix \
  --pix2pix-repo ../pix2pix \
  --output outputs/parnham_scene.glb
```

## Run with Tencent HY-World-2.0 / Hunyuan3D Options

Hunyuan3D is disabled by default. Add `--use-hunyuan3d` to request its optional hosted adapter, whose default Space is `tencent/Hunyuan3D-2`. You can customize the Hugging Face Space name (online hosted mode) or model ID (local pipeline mode) to use the new Tencent HY-World-2.0 model:

```bash
# Using a custom hosted Space for HY-World-2.0 (e.g. tencent/HunyuanWorld-Mirror or community demos)
python3 src/main.py \
  --image examples/parnham_satellite.png \
  --lat 50.800689 \
  --lon -2.7451297 \
  --area-width-m 1000 \
  --area-height-m 717 \
  --use-hunyuan3d \
  --hunyuan3d-space-name tencent/HunyuanWorld-Mirror \
  --output outputs/parnham_scene.glb

# Using local pipeline mode with tencent/HY-World-2.0 model
python3 src/main.py \
  --image examples/parnham_satellite.png \
  --lat 50.800689 \
  --lon -2.7451297 \
  --area-width-m 1000 \
  --area-height-m 717 \
  --use-hunyuan3d \
  --use-local-hunyuan3d \
  --hunyuan3d-model-id tencent/HY-World-2.0 \
  --output outputs/parnham_scene.glb
```

## Outputs

- `panorama_stitched.png`
- `panorama_enhanced.png`
- `segmentation_preview.png`
- `depth_map.png`
- `heat_map.png`
- `objects.json`
- `dimensions.json`
- `scene_metadata.json`
- `scene.glb`

## Note

A single satellite image cannot establish exact real-world geometry. Additional mapped or elevation observations can constrain reconstruction, but accuracy still needs independent evaluation. Generic facade details and tree shapes remain inferred.


## Reproducible review and dissertation documentation

- [Initial audit](docs/INITIAL_WORKFLOW_AUDIT.md)
- [Workflow and test commands](docs/WORKFLOW.md)
- [Sources and implementation status](docs/SOURCES.md)
- [Street View gaps and candidate places](docs/STREETVIEW_COVERAGE.md)
- [Revised dissertation report and retained evaluation evidence](docs/REPORT.md)

Run the supplied image without network or provider credentials:

```bash
.venv/bin/python3 src/main.py --offline \
  --image examples/parnham_satellite.png \
  --lat 50.800689 --lon -2.7451297 \
  --area-width-m 1000 --area-height-m 717 \
  --max-point-panoramas 2 --output-dir outputs/my_offline_experiment
.venv/bin/python3 -m unittest discover -s tests -v
.venv/bin/python3 scripts/validate_workflow.py
```

Use a fresh output directory for each experiment. The default GLB follows `--output-dir`.
`run_manifest.json` records hashes, package versions, parameters without credentials, generation methods and limitations. Supplied georeferencing is preserved unless `--calibrate-scale` is explicitly selected. Generated panoramas remain synthetic and the heat map is not measured temperature.
