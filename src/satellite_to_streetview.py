from pathlib import Path
import json
import numpy as np
import cv2
from utils import ensure_dir

def polar_transform(img_path, output_path, out_shape=(512, 1024)):
    """
    Warp a top-down Cartesian satellite image into a polar 360-degree street-view layout
    as described in Toker et al. (CVPR 2021) "Coming Down to Earth".
    """
    img = cv2.imread(str(img_path))
    if img is None:
        print(f"Error: Could not read image at {img_path}")
        return False
        
    h, w, c = img.shape
    cx, cy = w / 2.0, h / 2.0
    # The maximum radius we map to the horizon (outer edge of top-down circle)
    max_radius = min(cx, cy)
    
    out_h, out_w = out_shape
    map_x = np.zeros((out_h, out_w), dtype=np.float32)
    map_y = np.zeros((out_h, out_w), dtype=np.float32)
    
    # Fill mapping grid
    for r_idx in range(out_h):
        # Radial distance maps to vertical column:
        # Bottom of output image (r_idx = out_h - 1) is near the center (r = 0, close to camera).
        # Top of output image (r_idx = 0) is the outer edge (r = max_radius, horizon).
        r = (1.0 - float(r_idx) / max_radius) * max_radius
        # Clamp r to prevent negative radius mapping
        r = max(0.0, r)
        
        for c_idx in range(out_w):
            # Angular distance maps to horizontal row:
            # 0 to 2*pi around the center representing 360 degrees sweep
            theta = (float(c_idx) / out_w) * 2.0 * np.pi
            
            # Convert polar (r, theta) coordinates back to Cartesian (x, y)
            x = cx + r * np.cos(theta)
            y = cy + r * np.sin(theta)
            
            map_x[r_idx, c_idx] = x
            map_y[r_idx, c_idx] = y
            
    # Remap Cartesian image to Polar using linear interpolation
    polar_img = cv2.remap(img, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    cv2.imwrite(str(output_path), polar_img)
    return True

def main():
    metadata_path = Path('outputs/multiple_panoramas_metadata.json')
    if not metadata_path.exists():
        print("Error: outputs/multiple_panoramas_metadata.json not found! Please run the multiple panoramas generator first.")
        return
        
    with open(metadata_path, 'r') as f:
        metadata = json.load(f)
        
    outputs_dir = Path('outputs')
    ensure_dir(outputs_dir)
    
    places_updated = []
    
    for place in metadata.get('places', []):
        idx = place['place_id']
        name = place['name']
        ptype = place['type']
        
        # We prefer using the enhanced satellite panorama for clean geometry warping
        sat_path = Path(place.get('panorama_enhanced') or place.get('panorama_raw'))
        if not sat_path.exists():
            print(f"Warning: Satellite image not found for {name} at {sat_path}")
            continue
            
        geom_name = f"streetview_geometry_place_{idx}.png"
        geom_path = outputs_dir / geom_name
        
        print(f"Warping satellite panorama for {name} to street-view perspective...")
        success = polar_transform(sat_path, geom_path)
        
        if success:
            print(f"Saved warped layout to {geom_path}")
            place['streetview_geometry'] = str(geom_path)
        
        # Check if we generated a matching synthetic streetview image
        synth_name = f"streetview_synthesized_{ptype}.png" # Wait, earlier copied as streetview_synthesized_place_{idx}.png
        synth_path_direct = outputs_dir / f"streetview_synthesized_place_{idx}.png"
        if synth_path_direct.exists():
            place['streetview_synthesized'] = str(synth_path_direct)
            
        places_updated.append(place)
        
    # Save updated metadata
    with open(outputs_dir / 'multiple_panoramas_metadata.json', 'w') as f:
        json.dump({'places': places_updated}, f, indent=2)
        
    print("\nSatellite-to-Street View geometry warping successfully completed!")

if __name__ == '__main__':
    main()
