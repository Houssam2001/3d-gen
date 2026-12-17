"""Evidence records for repeatable experiments; credentials are never serialized."""
import hashlib
import importlib.metadata
import platform
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


def file_record(path):
    path = Path(path)
    return {'path': str(path), 'bytes': path.stat().st_size,
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def build_run_manifest(args, geo, panorama, understanding, scene, elapsed):
    params = {k: v for k, v in vars(args).items() if k not in {'gemini_api_key', 'hf_token', 'tile_provider_url'}}
    # Custom provider URLs can carry query-string API credentials.
    params['custom_tile_provider'] = bool(args.tile_provider_url)
    versions = {}
    for name in ['numpy', 'opencv-python', 'Pillow', 'shapely', 'trimesh', 'scikit-image', 'requests', 'scipy', 'pyproj', 'fastapi', 'uvicorn']:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = 'not installed'
    artifacts = []
    for path in sorted(Path(args.output_dir).glob('*')):
        if path.is_file() and path.suffix in {'.png', '.json', '.npy', '.npz', '.tif', '.glb', '.graphml', '.gpl'} and path.name not in {'run_manifest.json', 'run_summary.json', 'validation.json'}:
            artifacts.append(file_record(path))
    glb_path = Path(scene['scene_glb'])
    if str(glb_path) not in {f['path'] for f in artifacts}:
        artifacts.append(file_record(glb_path))
    points = panorama.get('point_panoramas', [])
    return {
        'schema_version': 1, 'status': 'success',
        'completed_at_utc': datetime.now(timezone.utc).isoformat(),
        'elapsed_seconds': round(elapsed, 3), 'python': platform.python_version(),
        'platform': platform.platform(), 'packages': versions, 'parameters': params,
        'input_image': file_record(args.image or geo.tile_mosaic_path),
        'source_code': [file_record(path) for path in sorted(Path(__file__).parent.glob('*.py'))],
        'sources': {
            'satellite': 'supplied_image' if args.image else 'downloaded_tiles',
            'input_image_capture_date': None,
            'osm_buildings': len(geo.osm_buildings or []),
            'elevation_available': geo.elevation_data is not None,
            'reference_photos': len(geo.scraped_images or []),
            'streetview_coverage': 'not_checked',
            'geographic_sources': geo.source_status,
            'imagery_georeferencing': geo.imagery_metadata,
            'depth_method': understanding['depth_method'],
            'panorama_providers': dict(Counter(p['ai_generation']['provider'] for p in points))
        },
        'limitations': [
            'Generated panoramas are synthetic hypotheses, not observed Street View.',
            'Metric dimensions depend on supplied georeferencing; no ground-truth accuracy was measured.',
            'Heat map is a visualization score, not measured temperature.',
            'Optional Sat2City and SSRecon modes are procedural approximations, not trained paper implementations.',
            'Use a new output directory per experiment to avoid retaining old optional artifacts.'
        ],
        'artifacts': artifacts
    }
