"""Exercise the actual FastAPI routes and subprocess through an HTTP test client."""
import json
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from fastapi.testclient import TestClient
import server

root=Path(__file__).resolve().parents[1]
out=root/'outputs/location_upgrade/dashboard_verified'
out.mkdir(parents=True,exist_ok=True)
server.OUTPUTS_DIR=out
server.LOG_FILE=out/'execution.log'
payload={'image':str(root/'examples/parnham_satellite.png'),'offline':True,'lat':50.800689,'lon':-2.7451297,'area_width_m':1000,'area_height_m':717,'max_point_panoramas':2}
with TestClient(server.app) as client:
    assert client.get('/').status_code==200
    assert client.get('/static/index.js').status_code==200
    assert client.post('/api/run',json={'lat':95,'lon':0}).status_code==422
    assert client.post('/api/run',json=payload).status_code==200
    assert client.post('/api/run',json=payload).status_code==400
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        data=client.get('/api/status').json()
        if data['status'] in {'failed','success'}: break
        time.sleep(0.25)
    assert data['status']=='success',data
    assert data['outputs']['glb'] and data['outputs']['dimensions']
    assert client.get('/api/outputs/run_manifest.json').status_code==200
    response=client.get('/api/outputs/scene.glb')
    assert response.status_code==200 and response.content[:4]==b'glTF'
    run_dir=server.run_directory()
    record={'status':'passed','checks':['dashboard HTML and JS served','invalid geometry HTTP 422','offline run submitted via HTTP','duplicate run HTTP 400','real subprocess completed','current run outputs exposed','manifest downloaded','GLB downloaded with glTF magic'], 'pipeline':json.loads((run_dir/'run_manifest.json').read_text())['elapsed_seconds'], 'glb_bytes':len(response.content),'browser_interaction_tested':False}
    (out/'validation.json').write_text(json.dumps(record,indent=2))
    print(json.dumps(record,indent=2))
