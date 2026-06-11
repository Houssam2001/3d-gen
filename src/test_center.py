import json
import cv2
import numpy as np

def analyze_center_building():
    # Load objects
    with open('outputs/objects.json') as f:
        data = json.load(f)
    objects = data.get('objects', [])
    
    # Image size is 2048 x 1469. Center is (1024, 734.5)
    cx, cy = 1024, 734.5
    
    # Find closest building to center
    closest_obj = None
    min_dist = float('inf')
    for obj in objects:
        bx, by, bw, bh = obj['bbox_px']
        bcx = bx + bw / 2
        bcy = by + bh / 2
        dist = np.sqrt((bcx - cx)**2 + (bcy - cy)**2)
        if dist < min_dist:
            min_dist = dist
            closest_obj = obj
            
    if not closest_obj:
        print("No building found.")
        return
        
    print(f"Closest building to center: {closest_obj['object_id']}")
    print(f"BBox: {closest_obj['bbox_px']}")
    print(f"Estimated Height currently: {closest_obj['height_m']:.2f}m")
    
    # Let's inspect the pixels around the building bbox to find the shadow
    bgr = cv2.imread('examples/parnham_satellite.png')
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    V = hsv[:, :, 2]
    
    bx, by, bw, bh = closest_obj['bbox_px']
    # Define search directions (dx, dy)
    directions = {
        'N': (0, -1), 'NE': (1, -1), 'E': (1, 0), 'SE': (1, 1),
        'S': (0, 1), 'SW': (-1, 1), 'W': (-1, 0), 'NW': (-1, -1)
    }
    
    # For each direction, compute average brightness of pixels just outside the bbox
    # We sample a strip of 10 pixels outside the bbox in that direction
    pad = 15
    for name, (dx, dy) in directions.items():
        # define region outside the boundary
        # Let's check average value of V in a shifted box
        sx = int(bx + dx * pad)
        sy = int(by + dy * pad)
        # crop window
        x0 = max(0, sx)
        y0 = max(0, sy)
        x1 = min(bgr.shape[1], sx + bw)
        y1 = min(bgr.shape[0], sy + bh)
        
        V_crop = V[y0:y1, x0:x1]
        mean_v = np.mean(V_crop) if V_crop.size > 0 else 255
        print(f"  Direction {name}: Mean V = {mean_v:.2f}")

if __name__ == '__main__':
    analyze_center_building()
