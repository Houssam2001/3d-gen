from pathlib import Path
import json,requests,concurrent.futures,hashlib
root=Path(__file__).resolve().parents[1];out=root/'outputs/tree_realism/source';out.mkdir(parents=True,exist_ok=True)
response=requests.get('https://api.polyhaven.com/files/tree_small_02',timeout=20);response.raise_for_status();files=response.json();(root/'outputs/tree_realism/polyhaven_files.json').write_text(json.dumps(files,indent=2));info=files['gltf']['1k']['gltf'];items=[('tree_small_02.gltf',info),*info['include'].items(),('textures/tree_small_02_leaves_alpha_1k.png',files['leaves_alpha']['1k']['png'])]
def get(item):
 name,record=item;p=out/name;p.parent.mkdir(exist_ok=True,parents=True)
 if p.exists() and hashlib.md5(p.read_bytes()).hexdigest()==record['md5']:return name
 r=requests.get(record['url'],timeout=90);r.raise_for_status();assert hashlib.md5(r.content).hexdigest()==record['md5'];p.write_bytes(r.content);print(name,len(r.content),flush=True);return name
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(get,items))
