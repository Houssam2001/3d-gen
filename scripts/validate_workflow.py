"""Execute the CLI with network connections blocked and independently inspect artifacts."""
import contextlib
import hashlib
import io
import json
import os
import runpy
import socket
import sys
import time
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
import trimesh

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))

def main():
    os.chdir(ROOT)
    out=Path(os.environ.get('WORKFLOW_VALIDATION_OUTPUT',str(ROOT/'outputs/location_upgrade/offline_verified')))
    out.mkdir(parents=True,exist_ok=True)
    args=['src/main.py','--image','examples/parnham_satellite.png','--lat','50.800689','--lon','-2.7451297','--area-width-m','1000','--area-height-m','717','--offline','--point-grid-rows','1','--point-grid-cols','1','--max-point-panoramas','2','--output-dir',str(out)]
    started=time.perf_counter()
    with (out/'execution.log').open('w') as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log), patch.object(sys,'argv',args), patch.object(socket.socket,'connect',side_effect=AssertionError('Offline workflow attempted a network connection')) as connect, patch.dict(os.environ,{'GEMINI_API_KEY':'disabled-test-value','HF_TOKEN':'disabled-test-value'}):
        runpy.run_path(str(ROOT/'src/main.py'),run_name='__main__')
    assert connect.call_count == 0, 'Offline workflow attempted network access'
    summary=json.loads((out/'run_summary.json').read_text())
    manifest=json.loads((out/'run_manifest.json').read_text())
    points=summary['panorama']['point_panoramas']
    assert len(points)==2
    assert len({p['panorama_360'] for p in points})==2
    assert len({p['point_index'] for p in points})==2
    for point in points:
        assert point['lat'] is not None and point['lon'] is not None
        assert not point['ai_generation']['is_observed_streetview']
        assert Image.open(point['panorama_360']).size==(1024,512)
        meta=json.loads(Path(point['panorama_360_metadata']).read_text())
        assert (meta['pixel_x'],meta['pixel_y'])==(point['pixel_x'],point['pixel_y'])
    assert 'disabled-test-value' not in json.dumps(manifest)
    assert manifest['sources']['streetview_coverage']=='not_checked'
    assert not (out/'height_map_cascaded.npy').exists()
    for item in manifest['artifacts']:
        assert hashlib.sha256(Path(item['path']).read_bytes()).hexdigest()==item['sha256']
    scene=trimesh.load(summary['scene']['scene_glb'],force='scene')
    assert len(scene.geometry)>0
    assert np.isfinite(scene.bounds).all()
    for mesh in scene.geometry.values():
        assert np.isfinite(mesh.vertices).all()
        assert len(mesh.faces)>0
    metrics={'status':'passed','network_connect_attempts':connect.call_count,
             'elapsed_including_validation_seconds':round(time.perf_counter()-started,3),
             'pipeline_elapsed_seconds':manifest['elapsed_seconds'],
             'objects':summary['object_count'],'point_panoramas':len(points),
             'unique_panorama_paths':len({p['panorama_360'] for p in points}),
             'glb_bytes':Path(summary['scene']['scene_glb']).stat().st_size,
             'loaded_geometries':len(scene.geometry),
             'loaded_faces':sum(len(m.faces) for m in scene.geometry.values()),
             'bounds_m':scene.bounds.tolist(),'hashed_artifacts':len(manifest['artifacts']),
             'assertions':['network blocked','environment credentials ignored','unique points and paths','point metadata matches','panorama dimensions','GLB reload and finite vertices','artifact hashes match','disabled approximation absent'],
             'accuracy_metrics':None}
    (out/'validation.json').write_text(json.dumps(metrics,indent=2))
    print(json.dumps(metrics,indent=2))

if __name__=='__main__':
    main()
