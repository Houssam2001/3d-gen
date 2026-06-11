import sys
from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS
import requests

def get_gps_metadata(img_path):
    try:
        img = Image.open(img_path)
        exif = img._getexif()
        if not exif:
            print("No EXIF data found in image.")
            return None
        
        gps_info = {}
        for key, val in exif.items():
            tag = TAGS.get(key, key)
            if tag == "GPSInfo":
                for gps_key, gps_val in val.items():
                    gps_tag = GPSTAGS.get(gps_key, gps_key)
                    gps_info[gps_tag] = gps_val
        return gps_info
    except Exception as e:
        print(f"Error reading EXIF: {e}")
        return None

def geocode_location(location_name):
    url = "https://nominatim.openstreetmap.org/search"
    headers = {"User-Agent": "satellite-ai-fusion-3d/0.1"}
    params = {"q": location_name, "format": "json", "limit": 1}
    try:
        r = requests.get(url, headers=headers, params=params, timeout=15)
        if r.status_code == 200 and r.json():
            return r.json()[0]
        else:
            print(f"Geocoding failed for {location_name}: {r.status_code} {r.text}")
    except Exception as e:
        print(f"Error calling Nominatim: {e}")
    return None

if __name__ == '__main__':
    img_path = 'examples/parnham_satellite.png'
    print(f"Checking {img_path} EXIF metadata:")
    gps = get_gps_metadata(img_path)
    print("GPS info:", gps)
    
    print("\nTesting geocoding for 'Parnham House':")
    res = geocode_location("Parnham House")
    print("Geocoding result:", res)
