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
    from location_input import coordinates_from_text
    coordinates = coordinates_from_text(query)
    if coordinates:
        return {'lat': coordinates[0], 'lon': coordinates[1], 'area_width_m': 500.0,
                'area_height_m': 500.0, 'display_name': f'{coordinates[0]}, {coordinates[1]}',
                'location_source': 'explicit_coordinates_or_map_url'}
    if query.strip().startswith(('https://', 'http://')):
        return None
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
                area_width_m = min(max(dx * 1.5, 300.0), 2000.0)
                area_height_m = min(max(dy * 1.5, 300.0), 2000.0)
                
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


class RPC2PinholeCamera:
    """
    Legacy camera helper using an assumed affine map from pixels to local metres.
    No RPC coefficients are consumed or fitted. K and viewing angles are assumed;
    this helper is not an implementation of SSRecon camera calibration.
    """
    def __init__(self, width_px, height_px, metres_per_pixel_x, metres_per_pixel_y, off_nadir_deg=5.0, azimuth_deg=45.0):
        self.w = float(width_px)
        self.h = float(height_px)
        self.m_per_px_x = float(metres_per_pixel_x)
        self.m_per_px_y = float(metres_per_pixel_y)

        # Physical width & height in meters
        self.width_m = self.w * self.m_per_px_x
        self.height_m = self.h * self.m_per_px_y

        # Principal point (center of satellite crop)
        self.cx = self.w / 2.0
        self.cy = self.h / 2.0

        # Virtual focal length for satellite overhead perspective (approx 50mm equivalent to preserve orthographic proportions)
        fov_deg = 45.0
        self.fx = (self.w / 2.0) / math.tan(math.radians(fov_deg / 2.0))
        self.fy = (self.h / 2.0) / math.tan(math.radians(fov_deg / 2.0))

        # 3x3 Intrinsic matrix K
        self.K = np.array([
            [self.fx, 0.0, self.cx],
            [0.0, self.fy, self.cy],
            [0.0, 0.0, 1.0]
        ], dtype=np.float64)

        self.off_nadir_deg = float(off_nadir_deg)
        self.azimuth_deg = float(azimuth_deg)

        # Overhead camera position altitude in meters
        self.altitude_m = max(self.width_m, self.height_m) * 1.5

    def project_3d_to_2d(self, x_m, y_m, z_m):
        """
        Project 3D metric coordinates (origin at scene center) to 2D pixel coordinates (u, v).
        """
        # Convert metric scene offset to pixel offsets
        u = self.cx + (x_m / self.m_per_px_x)
        # In image coordinates, Y goes downwards
        v = self.cy - (y_m / self.m_per_px_y)
        return float(u), float(v)

    def unproject_2d_to_3d(self, u_px, v_px, depth_m, base_z_m=0.0):
        """
        Back-project 2D pixel coordinates (u, v) with metric depth into 3D metric scene space.
        """
        x_m = (float(u_px) - self.cx) * self.m_per_px_x
        y_m = (self.cy - float(v_px)) * self.m_per_px_y
        z_m = float(base_z_m) + float(depth_m)
        return x_m, y_m, z_m

    def get_novel_view_pose(self, yaw_deg, pitch_deg=35.0, distance_m=None):
        """
        Compute 4x4 metric camera pose transformation matrix [R | t] for novel view synthesis.
        """
        if distance_m is None:
            distance_m = max(self.width_m, self.height_m) * 0.95

        yaw = math.radians(yaw_deg)
        pitch = math.radians(pitch_deg)

        cam_x = distance_m * math.cos(pitch) * math.sin(yaw)
        cam_y = -distance_m * math.cos(pitch) * math.cos(yaw)
        cam_z = distance_m * math.sin(pitch)

        target = np.array([0.0, 0.0, 5.0], dtype=np.float64)
        pos = np.array([cam_x, cam_y, cam_z], dtype=np.float64)

        forward = target - pos
        forward = forward / np.linalg.norm(forward)

        up_temp = np.array([0.0, 0.0, 1.0], dtype=np.float64)
        right = np.cross(forward, up_temp)
        if np.linalg.norm(right) < 1e-6:
            right = np.array([1.0, 0.0, 0.0], dtype=np.float64)
        else:
            right = right / np.linalg.norm(right)

        up = np.cross(right, forward)
        up = up / np.linalg.norm(up)

        R = np.stack([right, up, -forward], axis=1)
        pose = np.eye(4, dtype=np.float64)
        pose[:3, :3] = R
        pose[:3, 3] = pos
        return pose
