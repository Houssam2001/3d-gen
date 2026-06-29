# Satellite AI Fusion 3D

Runnable prototype for: location + satellite image -> AI panorama -> depth/heat/object dimensions -> 3D GLB.

## Models

1. **GeospatialDataCollectionModel**: location metadata, metres-per-pixel, optional satellite tiles, optional OSM footprints.
2. **AIPanoramaGenerationModel**: creates a top-down panorama/mosaic and AI-enhanced panorama, with optional pix2pix adapter.
3. **DepthHeatObjectModel**: segmentation, depth map, heat map, width/length/height estimates, optional monodepth adapter.
4. **SceneFusion3DModel**: combines satellite + panorama + enhanced panorama + depth + heat + objects and exports GLB.

## Research Papers & Model References

This prototype integrates several advanced machine learning models and techniques described in the following research papers:

### 1. Google Gemini (Multimodal Large Language Model)
Used for satellite image landmark geolocating, true AI 360-degree panorama generation, and multiclass satellite object detection.
- **Paper**: Gemini Team, Google. (2023). *Gemini: A Family of Highly Capable Multimodal Models*. [arXiv:2312.11805](https://arxiv.org/abs/2312.11805)
- **Paper**: Google. (2024). *Gemini 1.5: Unlocking multimodal understanding across millions of tokens of context*. [arXiv:2403.05530](https://arxiv.org/abs/2403.05530)

### 2. Tencent Hunyuan3D-2.0 / Hunyuan3D-Omni
Used for detailed 3D shape/mesh generation from single images/facades.
- **Paper**: Tencent Hunyuan Team. (2024). *Hunyuan3D-2.0: Scaling up Open-Domain 3D Generation*. [arXiv:2410.15858](https://arxiv.org/abs/2410.15858)
- **Paper**: Tencent Hunyuan Team. (2024). *Hunyuan3D-1.0: A Unified Framework for Text-to-3D and Image-to-3D Generation*. [arXiv:2411.02293](https://arxiv.org/abs/2411.02293)

### 3. Stable Diffusion & SD Turbo
Used for local high-fidelity 360-degree streetview/panorama generation.
- **Paper**: Sauer, A., Lorenz, D., Blattmann, A., & Rombach, R. (2023). *Adversarial Diffusion Distortion*. [arXiv:2311.17042](https://arxiv.org/abs/2311.17042)
- **Paper**: Rombach, R., Blattmann, A., Lorenz, D., Esser, P., & Ommer, B. (2022). *High-Resolution Image Synthesis with Latent Diffusion Models* (CVPR 2022). [arXiv:2112.10752](https://arxiv.org/abs/2112.10752)

### 4. Pix2Pix (Conditional Image Translation)
Used for satellite-to-streetview/enhanced-panorama synthesis and aerial translation.
- **Paper**: Isola, P., Zhu, J. Y., Zhou, T., & Efros, A. A. (2017). *Image-to-Image Translation with Conditional Adversarial Networks* (CVPR 2017). [arXiv:1611.07004](https://arxiv.org/abs/1611.07004)

### 5. Monocular Depth Estimation & Satellite Tools
Used via `monodepth-satellite-toolbox` to construct depth maps and guide building height estimations.
- **Paper (Depth Pro)**: Bochkovskii, A., et al. (2024). *Depth Pro: Sharp Monocular Depth Estimation with Sub-second Latent*. [arXiv:2410.02073](https://arxiv.org/abs/2410.02073)
- **Paper (MiDaS)**: Ranftl, R., Lasinger, K., Hafner, D., Schindler, K., & Koltun, V. (2020). *Towards Robust Monocular Depth Estimation: Mixing Datasets for Zero-Shot Generalization* (IEEE PAMI). [arXiv:1907.01300](https://arxiv.org/abs/1907.01300)
- **Paper (DPT)**: Ranftl, R., Bochkovskii, A., & Koltun, V. (2021). *Vision Transformers for Dense Prediction* (ICCV 2021). [arXiv:2103.13413](https://arxiv.org/abs/2103.13413)

### 6. Segment Anything Model (SAM)
Included as an optional dependency for multiclass semantic segmentation.
- **Paper**: Kirillov, A., et al. (2023). *Segment Anything*. [arXiv:2304.02643](https://arxiv.org/abs/2304.02643)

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

A single satellite image cannot give exact real-world 3D geometry. This creates an approximate scene. Accuracy improves with OSM, real tiles, monodepth, DSM/LiDAR, or drone imagery/DJI Terra.
