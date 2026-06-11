import cv2
import numpy as np
import math
from skimage import measure, morphology

def check_building_shape(contour_pts, area_px):
    if len(contour_pts) < 3:
        return False, 0.0, 0.0
    contour = np.array(contour_pts, dtype=np.int32).reshape(-1, 1, 2)
    perimeter = cv2.arcLength(contour, True)
    if perimeter == 0:
        return False, 0.0, 0.0
    compactness = 4 * np.pi * area_px / (perimeter ** 2)
    
    rect = cv2.minAreaRect(contour)
    box_w, box_h = rect[1]
    box_area = box_w * box_h
    if box_area == 0:
        return False, 0.0, 0.0
    rectangularity = area_px / box_area
    
    # Trees have very high perimeter relative to area, so compactness is low.
    # Trees are also not rectangular, so rectangularity is low.
    is_building = (rectangularity > 0.45) and (compactness > 0.15)
    return is_building, rectangularity, compactness

def test_shape_filtering():
    image_path = 'examples/parnham_satellite.png'
    bgr = cv2.imread(image_path)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    
    H, S, V = cv2.split(hsv)
    r = bgr[:, :, 2].astype(np.float32)
    g = bgr[:, :, 1].astype(np.float32)
    b = bgr[:, :, 0].astype(np.float32)
    
    exg = 2 * g - r - b
    veg = (exg > 20) & (g > 60)
    water = ((b > g + 5) & (b > r + 5) & (V < 120)) | ((V < 55) & (S > 25))
    
    # building colors
    terracotta = (r > 105) & (g > 65) & (b > 50) & (r > g + 12) & (g > b - 15) & (S > 30)
    slate = (r > 70) & (g > 75) & (b > 80) & (b > r - 10) & (S < 65) & (V > 70) & (V < 180)
    bright = (S < 45) & (V > 160)
    beige = (r > 95) & (g > 85) & (b > 65) & (np.abs(r - g) < 45) & (r >= b)
    
    edges = cv2.dilate(cv2.Canny(gray, 40, 120), np.ones((3, 3), np.uint8), iterations=1) > 0
    building_raw = (terracotta | slate | bright | beige | edges) & (~veg) & (~water) & (V > 50)
    
    building_mask = building_raw.astype(np.uint8) * 255
    building_mask = cv2.morphologyEx(building_mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8), iterations=2)
    
    contours, _ = cv2.findContours(building_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled_mask = np.zeros_like(building_mask)
    for cnt in contours:
        if cv2.contourArea(cnt) > 100:
            cv2.drawContours(filled_mask, [cnt], -1, 255, -1)
            
    clean_mask = morphology.remove_small_objects(filled_mask > 0, min_size=250)
    labels = measure.label(clean_mask)
    regions = measure.regionprops(labels)
    
    filtered_count = 0
    buildings_final = []
    
    metres_per_pixel = 0.488
    
    for region in regions:
        # Get contour coordinates
        mask = labels == region.label
        cnts, _ = cv2.findContours(mask.astype(np.uint8) * 255, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts:
            continue
        c_pts = cnts[0].reshape(-1, 2).tolist()
        
        # Max building area filter: 4000 m2
        area_m2 = region.area * (metres_per_pixel**2)
        if area_m2 > 4000.0:
            filtered_count += 1
            continue
            
        is_b, rect_val, comp_val = check_building_shape(c_pts, region.area)
        if not is_b:
            filtered_count += 1
            continue
            
        buildings_final.append((region, area_m2, rect_val, comp_val))
        
    print(f"Total raw objects: {len(regions)}")
    print(f"Filtered out: {filtered_count} objects")
    print(f"Final valid buildings: {len(buildings_final)}")
    
    for idx, (region, area_m2, rect_val, comp_val) in enumerate(buildings_final[:10]):
        print(f"Building {idx+1}: Centroid (x={region.centroid[1]:.1f}, y={region.centroid[0]:.1f}), Area: {area_m2:.1f} m2, Rectangularity: {rect_val:.2f}, Compactness: {comp_val:.2f}")

if __name__ == '__main__':
    test_shape_filtering()
