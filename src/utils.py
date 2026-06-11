from pathlib import Path
import json
import math
import re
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

def get_image_gps(img_path):
    """
    Extract latitude and longitude from image EXIF metadata if present.
    """
    try:
        from PIL.ExifTags import TAGS, GPSTAGS
        img = Image.open(img_path)
        exif = img._getexif()
        if not exif:
            return None
        
        gps_info = {}
        for key, val in exif.items():
            tag = TAGS.get(key, key)
            if tag == "GPSInfo":
                for gps_key, gps_val in val.items():
                    gps_tag = GPSTAGS.get(gps_key, gps_key)
                    gps_info[gps_tag] = gps_val
        
        if "GPSLatitude" in gps_info and "GPSLongitude" in gps_info:
            def to_decimal(coords, ref):
                # Handle rational tuple formats in PIL EXIF
                d = float(coords[0])
                m = float(coords[1])
                s = float(coords[2])
                dec = d + m / 60.0 + s / 3600.0
                if ref in ['S', 'W']:
                    dec = -dec
                return dec
            
            lat = to_decimal(gps_info["GPSLatitude"], gps_info.get("GPSLatitudeRef", "N"))
            lon = to_decimal(gps_info["GPSLongitude"], gps_info.get("GPSLongitudeRef", "E"))
            return lat, lon
    except Exception as e:
        print(f"Error reading EXIF GPS: {e}")
    return None

def geocode_nominatim(query):
    """
    Geocode a place name query to latitude, longitude, and approximate bounding box dimensions in meters.
    """
    import requests
    url = "https://nominatim.openstreetmap.org/search"
    headers = {"User-Agent": "satellite-ai-fusion-3d/0.1"}
    params = {"q": query, "format": "json", "limit": 1}
    try:
        r = requests.get(url, headers=headers, params=params, timeout=15)
        if r.status_code == 200 and r.json():
            res = r.json()[0]
            lat = float(res["lat"])
            lon = float(res["lon"])
            bbox = [float(x) for x in res.get("boundingbox", [])]
            
            area_width_m = 500.0
            area_height_m = 500.0
            if len(bbox) == 4:
                dy = (bbox[1] - bbox[0]) * 111320.0
                dx = (bbox[3] - bbox[2]) * (111320.0 * math.cos(math.radians((bbox[0] + bbox[1]) / 2.0)))
                # Provide a padding buffer to ensure surroundings are captured
                area_width_m = max(dx * 1.5, 300.0)
                area_height_m = max(dy * 1.5, 300.0)
                
            return {
                "lat": lat,
                "lon": lon,
                "area_width_m": area_width_m,
                "area_height_m": area_height_m,
                "display_name": res.get("display_name")
            }
    except Exception as e:
        print(f"Geocoding API error for '{query}': {e}")
    return None

def clean_filename_for_search(img_path):
    """
    Clean filename of the satellite image to prepare it as a location query.
    """
    name = Path(img_path).stem
    # Remove standard image suffixes
    name_clean = re.sub(r'(_|-)(satellite|sat|aerial|map|scene|image|capture|topdown|ortho|orthophoto)', '', name, flags=re.IGNORECASE)
    name_clean = name_clean.replace('_', ' ').replace('-', ' ').strip()
    return name_clean

def estimate_meters_per_pixel(lat, zoom=18):
    """
    Estimate the physical scale resolution (meters per pixel) at a given latitude and Web Mercator zoom level.
    """
    C = 40075016.686  # Earth circumference in meters
    return C * math.cos(math.radians(lat)) / (256 * (2 ** zoom))

def calculate_dist_m(lat1, lon1, lat2, lon2):
    """
    Compute approximate metric distance between two coordinates.
    """
    dy_m = (lat2 - lat1) * 111320.0
    dx_m = (lon2 - lon1) * (111320.0 * math.cos(math.radians((lat1 + lat2) / 2.0)))
    return math.sqrt(dx_m**2 + dy_m**2)
