import json
import math

def check_osm_buildings():
    target_lat = 50.7987858
    target_lon = -2.742879
    
    with open('outputs/geo_context.json') as f:
        geo = json.load(f)
    
    osm_b = geo.get('osm_buildings', [])
    print(f"Total OSM buildings: {len(osm_b)}")
    
    def parse_wkt_points(wkt):
        cleaned = wkt.replace('POLYGON', '').replace('LINESTRING', '').replace('(', '').replace(')', '').replace(',', ' ')
        parts = cleaned.split()
        coords = []
        for i in range(0, len(parts), 2):
            if i + 1 < len(parts):
                try:
                    lon = float(parts[i])
                    lat = float(parts[i+1])
                    coords.append((lat, lon))
                except ValueError:
                    pass
        return coords

    def get_centroid(coords):
        if not coords:
            return 0.0, 0.0
        lats = [c[0] for c in coords]
        lons = [c[1] for c in coords]
        return sum(lats) / len(lats), sum(lons) / len(lons)
        
    for b in osm_b:
        pts = parse_wkt_points(b['geometry_wkt'])
        blat, blon = get_centroid(pts)
        dist_m = math.sqrt(((blat - target_lat) * 111320.0)**2 + 
                           ((blon - target_lon) * 111320.0 * math.cos(math.radians(target_lat)))**2)
        print(f"OSM ID {b['osm_id']}, Building: {b['building']}, Centroid: ({blat:.6f}, {blon:.6f}), Distance to Parnham: {dist_m:.1f} meters")

if __name__ == '__main__':
    check_osm_buildings()
