from pathlib import Path
import json, math
import numpy as np
from PIL import Image

def ensure_dir(path):
    p=Path(path); p.mkdir(parents=True, exist_ok=True); return p

def save_json(path,data):
    path=Path(path); ensure_dir(path.parent); path.write_text(json.dumps(data, indent=2, default=str))

def save_image(path, arr):
    path=Path(path); ensure_dir(path.parent); Image.fromarray(np.clip(arr,0,255).astype(np.uint8)).save(path)

def lonlat_to_tile(lon, lat, zoom):
    lat_rad=math.radians(lat); n=2.0**zoom
    x=int((lon+180.0)/360.0*n)
    y=int((1.0-math.asinh(math.tan(lat_rad))/math.pi)/2.0*n)
    return x,y
