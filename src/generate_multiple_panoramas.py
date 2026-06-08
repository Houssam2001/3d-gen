from pathlib import Path
import json
import math
import requests
from PIL import Image, ImageFilter, ImageEnhance
from model1_geodata import GeospatialDataCollectionModel, lonlat_to_tile
from utils import ensure_dir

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

def enhance_image(input_path, output_path):
    try:
        img = Image.open(input_path).convert('RGB').filter(ImageFilter.MedianFilter(size=3))
        img = ImageEnhance.Contrast(img).enhance(1.18)
        img = ImageEnhance.Sharpness(img).enhance(1.35)
        img.save(output_path)
        return True
    except Exception as e:
        print(f"Enhancement failed for {input_path}: {e}")
        return False

def main():
    geo_json_path = Path('outputs/geo_context.json')
    if not geo_json_path.exists():
        print("Error: outputs/geo_context.json not found! Please run src/main.py first.")
        return

    with open(geo_json_path, 'r') as f:
        geo_data = json.load(f)

    # 1. Collect candidate places from OSM data
    places = []
    
    # Base location
    places.append({
        'name': 'Main Location Center',
        'lat': geo_data['lat'],
        'lon': geo_data['lon'],
        'type': 'center'
    })

    # Buildings
    for i, bld in enumerate(geo_data.get('osm_buildings', [])):
        wkt = bld.get('geometry_wkt')
        if not wkt:
            continue
        coords = parse_wkt_points(wkt)
        lat_c, lon_c = get_centroid(coords)
        bld_type = bld.get('building', 'building')
        places.append({
            'name': f"Building {i+1} ({bld_type})",
            'lat': lat_c,
            'lon': lon_c,
            'type': 'building'
        })

    # Roads
    for i, rd in enumerate(geo_data.get('osm_roads', [])):
        wkt = rd.get('geometry_wkt')
        if not wkt:
            continue
        coords = parse_wkt_points(wkt)
        lat_c, lon_c = get_centroid(coords)
        rd_name = rd.get('name') or rd.get('highway') or 'road'
        places.append({
            'name': f"Road segment {i+1} ({rd_name})",
            'lat': lat_c,
            'lon': lon_c,
            'type': 'road'
        })

    # Water
    for i, wt in enumerate(geo_data.get('osm_water', [])):
        wkt = wt.get('geometry_wkt')
        if not wkt:
            continue
        coords = parse_wkt_points(wkt)
        lat_c, lon_c = get_centroid(coords)
        wt_type = wt.get('water', 'waterbody')
        places.append({
            'name': f"Waterbody {i+1} ({wt_type})",
            'lat': lat_c,
            'lon': lon_c,
            'type': 'water'
        })

    # Filter places to be unique and close to center
    unique_places = []
    seen_coords = set()
    
    # We want at most 5 distinct places
    for p in places:
        # Round to 5 decimal places (~1.1m precision) to identify duplicates
        coord_key = (round(p['lat'], 4), round(p['lon'], 4))
        if coord_key not in seen_coords:
            seen_coords.add(coord_key)
            unique_places.append(p)
        if len(unique_places) >= 5:
            break

    print(f"Selected {len(unique_places)} places to generate panoramas:")
    for idx, p in enumerate(unique_places):
        print(f"Place {idx+1}: {p['name']} at Lat={p['lat']:.6f}, Lon={p['lon']:.6f}")

    # 2. Download and stitch top-down panoramas for each place
    collector = GeospatialDataCollectionModel()
    outputs_dir = Path('outputs')
    ensure_dir(outputs_dir)

    metadata = []

    for idx, p in enumerate(unique_places):
        print(f"\nProcessing place {idx+1}/{len(unique_places)}: {p['name']}...")
        cache_dir = f'cache/tiles_place_{idx+1}'
        
        # Download a 3x3 tile grid around this place at high zoom (zoom 19 for close-up detail)
        # Note: download_tile_grid returns (paths, mosaic_path)
        try:
            paths, mosaic_path = collector.download_tile_grid(
                lat=p['lat'],
                lon=p['lon'],
                zoom=19,
                grid=3,
                provider_url=collector.ESRI_TEMPLATE,
                cache_dir=cache_dir
            )
            
            if mosaic_path and Path(mosaic_path).exists():
                out_name = f"panorama_place_{idx+1}_{p['type']}.png"
                out_path = outputs_dir / out_name
                
                # Copy/save the stitched tile grid to output folder
                img = Image.open(mosaic_path)
                img.save(out_path)
                
                # Create an enhanced version
                out_enhanced_name = f"panorama_place_{idx+1}_{p['type']}_enhanced.png"
                out_enhanced_path = outputs_dir / out_enhanced_name
                enhance_image(out_path, out_enhanced_path)
                
                print(f"Saved panorama: {out_path}")
                print(f"Saved enhanced panorama: {out_enhanced_path}")
                
                metadata.append({
                    'place_id': idx + 1,
                    'name': p['name'],
                    'lat': p['lat'],
                    'lon': p['lon'],
                    'type': p['type'],
                    'panorama_raw': str(out_path),
                    'panorama_enhanced': str(out_enhanced_path)
                })
            else:
                print(f"Failed to download/stitch tile grid for {p['name']}")
        except Exception as e:
            print(f"Error generating panorama for {p['name']}: {e}")

    # Save metadata summary
    summary_path = outputs_dir / 'multiple_panoramas_metadata.json'
    with open(summary_path, 'w') as sf:
        json.dump({'places': metadata}, sf, indent=2)
    print(f"\nSuccessfully generated panoramas! Metadata saved to {summary_path}")

if __name__ == '__main__':
    main()
