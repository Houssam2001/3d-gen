"""Live cross-location CLI checks. Saves inputs, outputs, source status and GLB validation."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import numpy as np
import trimesh
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'outputs/location_upgrade/live_cases'
CASES=[
 {'id':'sydney','location':'Sydney Opera House, Sydney, Australia','width':350,'height':350},
 {'id':'new_york','lat':40.7484,'lon':-73.9857,'width':350,'height':350},
 {'id':'jam','lat':34.3964,'lon':64.5158,'width':300,'height':300},
 {'id':'kailash','lat':31.0675,'lon':81.3119,'width':800,'height':800,'building_source':'osm'},
]

def run(case):
    out=BASE/case['id'];out.mkdir(parents=True,exist_ok=True)
    cmd=[sys.executable,'-u',str(ROOT/'src/main.py'),'--output-dir',str(out),'--area-width-m',str(case['width']),'--area-height-m',str(case['height']),'--building-source',case.get('building_source','auto')]
    if case.get('location'):cmd+=['--location',case['location']]
    else:cmd+=['--lat',str(case['lat']),'--lon',str(case['lon'])]
    with (out/'execution.log').open('w') as log:
        try:result=subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=150)
        except subprocess.TimeoutExpired:return {**case,'status':'failed','reason':'150 second generation timeout'}
    if result.returncode:return {**case,'status':'failed','reason':(out/'execution.log').read_text()[-1000:]}
    summary=json.loads((out/'run_summary.json').read_text());manifest=json.loads((out/'run_manifest.json').read_text());geo=json.loads((out/'geo_context.json').read_text())
    scene=trimesh.load(out/'scene.glb',force='scene')
    assert np.isfinite(scene.bounds).all()
    assert abs(scene.extents[0]-case['width'])<0.25,(case['id'],scene.extents)
    assert abs(scene.extents[2]-case['height'])<0.25,(case['id'],scene.extents)
    assert all(np.isfinite(mesh.vertices).all() for mesh in scene.geometry.values())
    for item in manifest['artifacts']:assert hashlib.sha256(Path(item['path']).read_bytes()).hexdigest()==item['sha256'],item['path']
    objects=json.loads((out/'objects.json').read_text())['objects']
    record={**case,'status':'passed','resolved_lat':geo['lat'],'resolved_lon':geo['lon'],
        'objects':summary['object_count'],'geometry_count':len(scene.geometry),'glb_bytes':(out/'scene.glb').stat().st_size,
        'elapsed_seconds':summary['elapsed_seconds'],'scene_extents_m':scene.extents.tolist(),'horizontal_extent_tolerance_m':0.25,
        'source_status':geo['source_status'],'max_building_height_m':max((obj['height_m'] for obj in objects),default=0),
        'quality':summary['quality'],'output_dir':str(out)}
    (out/'validation.json').write_text(json.dumps(record,indent=2));print(json.dumps({k:record[k] for k in ['id','status','objects','elapsed_seconds','max_building_height_m']}),flush=True)
    return record

if __name__=='__main__':
    BASE.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:records=list(pool.map(run,CASES))
    (BASE/'results.json').write_text(json.dumps(records,indent=2))
    if any(r['status']!='passed' for r in records):print(json.dumps(records,indent=2));sys.exit(1)
