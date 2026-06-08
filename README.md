# Satellite AI Fusion 3D

Runnable prototype for: location + satellite image -> AI panorama -> depth/heat/object dimensions -> 3D GLB.

## Models

1. **GeospatialDataCollectionModel**: location metadata, metres-per-pixel, optional satellite tiles, optional OSM footprints.
2. **AIPanoramaGenerationModel**: creates a top-down panorama/mosaic and AI-enhanced panorama, with optional pix2pix adapter.
3. **DepthHeatObjectModel**: segmentation, depth map, heat map, width/length/height estimates, optional monodepth adapter.
4. **SceneFusion3DModel**: combines satellite + panorama + enhanced panorama + depth + heat + objects and exports GLB.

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
