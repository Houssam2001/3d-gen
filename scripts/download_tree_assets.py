"""Fetch three public CC0 tree assets by Quaternius, with license and hashes."""
import json,hashlib
from pathlib import Path
import requests
OUT=Path(__file__).resolve().parents[1]/'assets/trees'
IDS=['QVOop92WmG','YWjGDJ9F7g','aVOxaHRPWe']
def main():
 OUT.mkdir(parents=True,exist_ok=True);assets=[]
 for public in IDS:
  page='https://poly.pizza/m/'+public;r=requests.get(page,timeout=20);r.raise_for_status()
  model=json.JSONDecoder().raw_decode(r.text.split('window.__SERVER_APP_STATE__ =',1)[1].lstrip())[0]['initialData']['model']
  if model['Licence']!='CC0 1.0':raise ValueError('Unexpected license')
  url='https://static.poly.pizza/'+model['ResourceID']+'.glb';r=requests.get(url,timeout=30);r.raise_for_status()
  if r.content[:4]!=b'glTF':raise ValueError('Not a GLB')
  name=public+'.glb';(OUT/name).write_bytes(r.content)
  assets.append({'file':name,'creator':model['Creator']['Username'],'license':'CC0-1.0','page':page,'download':url,'sha256':hashlib.sha256(r.content).hexdigest(),'triangles':model['Tris']});print(name,len(r.content))
 old=json.loads((OUT/'manifest.json').read_text()).get('assets',[]) if (OUT/'manifest.json').exists() else []
 names={a['file'] for a in assets};assets.extend(a for a in old if a['file'] not in names)
 (OUT/'manifest.json').write_text(json.dumps({'assets':assets,'pack':'https://quaternius.com/packs/stylizednaturemegakit.html','license_url':'https://creativecommons.org/publicdomain/zero/1.0/'},indent=2))
 if not (OUT/'LICENSE.txt').exists():(OUT/'LICENSE.txt').write_text('Tree models by Quaternius — Stylized Nature MegaKit\nReleased by the creator under CC0 1.0 Universal (public domain dedication).\nhttps://creativecommons.org/publicdomain/zero/1.0/\nhttps://quaternius.com/packs/stylizednaturemegakit.html\nIndividual model source URLs and SHA-256 hashes are in manifest.json.\n')
if __name__=='__main__':main()
