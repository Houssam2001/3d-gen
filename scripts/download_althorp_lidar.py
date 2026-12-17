"""Download small public EA DSM/DTM subsets for the Althorp comparison."""
import requests,concurrent.futures,xml.etree.ElementTree as E,json,math
from pathlib import Path
from pyproj import Transformer
from PIL import Image
import numpy as np
p=Path(__file__).resolve().parents[1]/'outputs/althorp_roof_refinement';p.mkdir(parents=True,exist_ok=True);t=Transformer.from_crs(4326,27700,always_xy=True);x,y=t.transform(-1.0018243,52.2800647);bounds=[math.floor(x-290),math.floor(y-290),math.ceil(x+290),math.ceil(y+290)];print('bounds',bounds,flush=True)
def get(kind):
 u='https://environment.data.gov.uk/spatialdata/lidar-composite-digital-'+('surface-model-last-return-dsm' if kind=='dsm' else 'terrain-model-dtm')+'-1m/wcs'
 capabilities=requests.get(u,params={'service':'WCS','request':'GetCapabilities','version':'2.0.1'},timeout=25);capabilities.raise_for_status();(p/(kind+'_capabilities.xml')).write_text(capabilities.text)
 tree=E.fromstring(capabilities.text);cid=next(e.text for e in tree.iter() if e.tag.endswith('CoverageId'))
 params=[('service','WCS'),('version','2.0.1'),('request','GetCoverage'),('coverageId',cid),('subset',f'E({bounds[0]},{bounds[2]})'),('subset',f'N({bounds[1]},{bounds[3]})'),('format','image/tiff')]
 r=requests.get(u,params=params,timeout=55);r.raise_for_status();f=p/(kind+'.tif');f.write_bytes(r.content)
 try:
  im=Image.open(f);a=np.array(im);print(kind,len(r.content),im.size,np.percentile(a,[0,50,99,100]),dict(im.tag_v2),flush=True)
 except Exception:print(r.text[:1600]);raise
 return {'kind':kind,'url':r.url,'bytes':len(r.content),'coverage_id':cid,'bounds_epsg27700':bounds}
with concurrent.futures.ThreadPoolExecutor() as pool:metadata=list(pool.map(get,['dsm','dtm']))
(p/'lidar_downloads.json').write_text(json.dumps(metadata,indent=2))
