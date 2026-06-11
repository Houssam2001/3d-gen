import json
import math
import numpy as np

def locate_parnham_house():
    # Target GPS coordinates
    target_lat = 50.7987858
    target_lon = -2.742879
    
    # Load geo_context for coordinates mapping
    with open('outputs/geo_context.json') as f:
        geo = json.load(f)
    
    center_lat = geo['lat']
    center_lon = geo['lon']
    area_width_m = geo['area_width_m']
    area_height_m = geo['area_height_m']
    image_width_px = geo['image_width_px']
    image_height_px = geo['image_height_px']
    
    # Load objects
    with open('outputs/objects.json') as f:
        data = json.load(f)
    objects = data.get('objects', [])
    
    print(f"Total objects loaded: {len(objects)}")
    
    # Find the object closest to target_lat, target_lon
    closest_obj = None
    min_dist = float('inf')
    
    for obj in objects:
        bx, by, bw, bh = obj['bbox_px']
        # Convert bbox center to metric offsets from center
        bcx = ((bx + bw / 2) / image_width_px - 0.5) * area_width_m
        bcy = (0.5 - (by + bh / 2) / image_height_px) * area_height_m
        
        # Convert metric offsets to GPS
        lat_offset = bcy / 111320.0
        lon_offset = bcx / (111320.0 * math.cos(math.radians(center_lat)))
        obj_lat = center_lat + lat_offset
        obj_lon = center_lon + lon_offset
        
        # Distance to target GPS in meters
        dist_m = math.sqrt(((obj_lat - target_lat) * 111320.0)**2 + 
                           ((obj_lon - target_lon) * 111320.0 * math.cos(math.radians(target_lat)))**2)
                           
        if dist_m < min_dist:
            min_dist = dist_m
            closest_obj = (obj, dist_m, obj_lat, obj_lon)
            
    if closest_obj:
        obj, dist, lat, lon = closest_obj
        print(f"Closest building to Parnham House GPS: {obj['object_id']}")
        print(f"Distance: {dist:.2f} meters")
        print(f"BBox: {obj['bbox_px']}")
        print(f"Current Estimated Height: {obj['height_m']:.2f}m")
        print(f"Contour length (points): {len(obj['contour_px'])}")
        print(f"Method used: {obj['method']}")
    else:
        print("No closest building found.")

if __name__ == '__main__':
    locate_parnham_house()
