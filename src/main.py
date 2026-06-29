import argparse
import os
import json
import math
from pathlib import Path
from model1_geodata import GeospatialDataCollectionModel
from model2_panorama import AIPanoramaGenerationModel
from model3_depth_heat_object import DepthHeatObjectModel
from model4_scene_fusion import SceneFusion3DModel
from llm_orchestrator import LLMOrchestrator
from utils import (
    ensure_dir,
    save_json,
    get_image_gps,
    geocode_nominatim,
    clean_filename_for_search,
    estimate_meters_per_pixel,
    calculate_dist_m
)
from PIL import Image

def parse_args():
    p=argparse.ArgumentParser(description='Satellite + AI panorama + depth/heat + 3D GLB fusion pipeline')
    p.add_argument('--image', default=None)
    p.add_argument('--lat', type=float, default=None)
    p.add_argument('--lon', type=float, default=None)
    p.add_argument('--area-width-m', type=float, default=None)
    p.add_argument('--area-height-m', type=float, default=None)
    p.add_argument('--location', default=None, help="Location name or address to geocode")
    p.add_argument('--output', default='outputs/scene.glb')
    p.add_argument('--output-dir', default='outputs')
    p.add_argument('--download-tiles', action='store_true', default=True)
    p.add_argument('--no-download-tiles', action='store_true')
    p.add_argument('--tile-grid', type=int, default=3)
    p.add_argument('--zoom', type=int, default=18)
    p.add_argument('--tile-provider-url', default=None)
    p.add_argument('--use-osm', action='store_true', default=True)
    p.add_argument('--no-use-osm', action='store_true')
    p.add_argument('--use-pix2pix', action='store_true')
    p.add_argument('--pix2pix-repo', default=None)
    p.add_argument('--monodepth-repo', default=None)
    p.add_argument('--depth-map', default=None)
    p.add_argument('--default-building-height-m', type=float, default=9.0)
    p.add_argument('--gemini-api-key', default=None)
    p.add_argument('--hf-token', default=None)
    p.add_argument('--ai-object-detector', default='auto', choices=['auto','gemini','none'], help='Internet AI detector for satellite objects')
    p.add_argument('--point-grid-rows', type=int, default=5, help='Rows of satellite survey points for generated panoramas')
    p.add_argument('--point-grid-cols', type=int, default=7, help='Columns of satellite survey points for generated panoramas')
    p.add_argument('--max-point-panoramas', type=int, default=64, help='Maximum generated point panoramas from references plus satellite survey grid')
    p.add_argument('--panorama-style-reference', default='outputs/panorama_point_2_360.png', help='Optional image whose style/composition should guide AI 360 panorama generation')
    p.add_argument('--require-ai-panoramas', action='store_true', help='Fail instead of using local fallback images when an AI 360 panorama cannot be generated')
    p.add_argument('--use-local-sd', type=str, default='auto', choices=['auto', 'true', 'false'], help='Use local Stable Diffusion model via diffusers')
    p.add_argument('--local-sd-model', default='stabilityai/sd-turbo', help='Local image generation model ID')
    p.add_argument('--max-internet-images', type=int, default=80, help='Maximum internet/reference images to collect for the place')
    p.add_argument('--use-local-hunyuan3d', action='store_true', help='Use local Hunyuan3D pipeline for shape generation')
    return p.parse_args()

def calibrate_scale(geo, img_path):
    if not geo.osm_buildings:
        return None
    try:
        masks = DepthHeatObjectModel().segment_multiclass(img_path)
        from skimage import measure, morphology
        labels = measure.label(morphology.remove_small_objects(masks['building'].astype(bool), min_size=250))
        regions = measure.regionprops(labels)
        if not regions:
            return None
        
        regions.sort(key=lambda r: r.area, reverse=True)
        largest_seg = regions[0]
        seg_minr, seg_minc, seg_maxr, seg_maxc = largest_seg.bbox
        seg_w_px = seg_maxc - seg_minc
        seg_h_px = seg_maxr - seg_minr
        
        best_osm_building = None
        max_osm_area = 0
        for b in geo.osm_buildings:
            cleaned = b['geometry_wkt'].replace('POLYGON', '').replace('LINESTRING', '').replace('(', '').replace(')', '').replace(',', ' ')
            parts = cleaned.split()
            coords = []
            for i in range(0, len(parts), 2):
                if i + 1 < len(parts):
                    try: coords.append((float(parts[i+1]), float(parts[i])))
                    except ValueError: pass
            if len(coords) >= 3:
                lats = [c[0] for c in coords]
                lons = [c[1] for c in coords]
                min_b_lat, max_b_lat = min(lats), max(lats)
                min_b_lon, max_b_lon = min(lons), max(lons)
                
                dy_m = (max_b_lat - min_b_lat) * 111320.0
                dx_m = (max_b_lon - min_b_lon) * (111320.0 * math.cos(math.radians((min_b_lat + max_b_lat)/2.0)))
                b_area_m2 = dx_m * dy_m
                if b_area_m2 > max_osm_area:
                    max_osm_area = b_area_m2
                    best_osm_building = (dx_m, dy_m)
                    
        if best_osm_building:
            osm_w_m, osm_h_m = best_osm_building
            m_per_px_x = osm_w_m / seg_w_px
            m_per_px_y = osm_h_m / seg_h_px

            current_x = max(float(geo.metres_per_pixel_x), 1e-9)
            current_y = max(float(geo.metres_per_pixel_y), 1e-9)
            ratio_x = m_per_px_x / current_x
            ratio_y = m_per_px_y / current_y
            anisotropy = max(m_per_px_x, m_per_px_y) / max(min(m_per_px_x, m_per_px_y), 1e-9)
            if ratio_x < 0.35 or ratio_x > 2.8 or ratio_y < 0.35 or ratio_y > 2.8 or anisotropy > 2.2:
                print(
                    "Self-calibration rejected: proposed scale "
                    f"X={m_per_px_x:.4f} m/px, Y={m_per_px_y:.4f} m/px "
                    f"is inconsistent with input scale X={current_x:.4f}, Y={current_y:.4f}."
                )
                return None

            print(f"Self-Calibrating Scale: Segmented main building ({seg_w_px}x{seg_h_px} px) matched to OSM building footprint ({osm_w_m:.1f}m x {osm_h_m:.1f}m)")
            return m_per_px_x, m_per_px_y
    except Exception as e:
        print(f"Self-calibration failed: {e}")
    return None

def main():
    a=parse_args(); out=ensure_dir(a.output_dir)
    download_tiles = False if a.no_download_tiles else a.download_tiles
    use_osm = False if a.no_use_osm else a.use_osm
    
    gemini_key = a.gemini_api_key or os.environ.get('GEMINI_API_KEY')
    hf_token = a.hf_token or os.environ.get('HF_TOKEN')
    
    # Resolve local SD settings
    use_local_sd = a.use_local_sd
    if use_local_sd == 'auto':
        try:
            import torch
            import diffusers
            use_local_sd_resolved = True
        except ImportError:
            use_local_sd_resolved = False
    else:
        use_local_sd_resolved = (use_local_sd == 'true')
    
    lat = a.lat
    lon = a.lon
    area_w = a.area_width_m
    area_h = a.area_height_m
    img_path = a.image
    location_name = a.location

    # 1. Fallback to Parnham House if completely empty
    if not img_path and not location_name and lat is None and lon is None:
        location_name = "Parnham House"
        print("No inputs provided. Running default demo for 'Parnham House'...")

    # 2. Geocode location name if provided
    if location_name and (lat is None or lon is None):
        print(f"Geocoding location name: '{location_name}'...")
        geo_res = geocode_nominatim(location_name)
        if geo_res:
            lat = geo_res["lat"]
            lon = geo_res["lon"]
            if area_w is None:
                area_w = geo_res["area_width_m"]
            if area_h is None:
                area_h = geo_res["area_height_m"]
            print(f"Resolved location '{location_name}' to Lat={lat:.6f}, Lon={lon:.6f}, Area={area_w:.1f}m x {area_h:.1f}m")
        else:
            print(f"Could not geocode location '{location_name}'.")

    # 3. Analyze image if coordinates are still not resolved
    if img_path and (lat is None or lon is None):
        print(f"Coordinates not provided. Scanning image EXIF metadata: {img_path}...")
        gps_coords = get_image_gps(img_path)
        if gps_coords:
            lat, lon = gps_coords
            print(f"Extracted GPS from EXIF: Lat={lat:.6f}, Lon={lon:.6f}")
        else:
            print("No GPS info found in EXIF. Parsing filename for geocoding...")
            clean_name = clean_filename_for_search(img_path)
            if len(clean_name) >= 3:
                # Try a few query variations to get the most specific landmark/place
                for query in [f"{clean_name} House", f"{clean_name} Estate", clean_name]:
                    print(f"Geocoding cleaned query variation: '{query}'...")
                    geo_res = geocode_nominatim(query)
                    if geo_res:
                        lat = geo_res["lat"]
                        lon = geo_res["lon"]
                        if area_w is None:
                            area_w = geo_res["area_width_m"]
                        if area_h is None:
                            area_h = geo_res["area_height_m"]
                        print(f"Resolved filename query '{query}' to Lat={lat:.6f}, Lon={lon:.6f}")
                        break
            
            if (lat is None or lon is None) and gemini_key:
                try:
                    import requests, base64
                    print("Calling Gemini API to analyze satellite image landmarks...")
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_key}"
                    with open(img_path, "rb") as f:
                        img_bytes = f.read()
                    
                    payload = {
                        "contents": [{
                            "parts": [
                                {"text": "This is a satellite image. Identify the exact coordinates (latitude and longitude) of the center of this image, and estimate the physical width and height of the captured region in meters. Output ONLY a valid JSON object with keys 'lat' (float), 'lon' (float), 'width_m' (float), 'height_m' (float), and 'location_name' (string). Do not add markdown formatting."},
                                {
                                    "inline_data": {
                                        "mime_type": "image/png" if img_path.lower().endswith(".png") else "image/jpeg",
                                        "data": base64.b64encode(img_bytes).decode("utf-8")
                                    }
                                }
                            ]
                        }]
                    }
                    r = requests.post(url, json=payload, timeout=25)
                    if r.status_code == 200:
                        res_json = r.json()
                        text_out = res_json["candidates"][0]["content"]["parts"][0]["text"].strip()
                        text_out = text_out.replace("```json", "").replace("```", "").strip()
                        data = json.loads(text_out)
                        lat = float(data.get("lat"))
                        lon = float(data.get("lon"))
                        if area_w is None:
                            area_w = float(data.get("width_m", 500.0))
                        if area_h is None:
                            area_h = float(data.get("height_m", 500.0))
                        print(f"Gemini API resolved image to: {data.get('location_name')} at Lat={lat:.6f}, Lon={lon:.6f}")
                except Exception as gem_err:
                    print(f"Gemini API geolocating failed: {gem_err}")

    # 4. Final Fallback coordinates
    if lat is None or lon is None:
        print("Warning: Coordinates could not be resolved automatically. Falling back to default coordinates (Parnham House).")
        lat = 50.800689
        lon = -2.7451297

    # 5. Automatically estimate dimensions in meters if still unresolved
    if area_w is None or area_h is None:
        if img_path and os.path.exists(img_path):
            img_w, img_h = Image.open(img_path).size
            m_per_px = estimate_meters_per_pixel(lat, zoom=a.zoom)
            area_w = img_w * m_per_px
            area_h = img_h * m_per_px
            print(f"Estimated image scale resolution: {m_per_px:.4f} m/px. Resolved area dimensions to: {area_w:.1f}m x {area_h:.1f}m")
        else:
            area_w = 1000.0
            area_h = 717.0
            print(f"No input image for size reference. Defaulting to area dimensions: {area_w:.1f}m x {area_h:.1f}m")

    print(f"AUTOMATED PIPELINE SETTINGS:")
    print(f"  Coordinates: ({lat:.6f}, {lon:.6f})")
    print(f"  Dimensions: {area_w:.1f}m x {area_h:.1f}m")

    # Build LLM decision plan
    LLMOrchestrator().build_decision_plan(location={'lat':lat,'lon':lon}, available_data={'input_image':img_path,'download_tiles':download_tiles,'use_osm':use_osm,'use_pix2pix':a.use_pix2pix,'monodepth_repo':a.monodepth_repo,'external_depth_map':a.depth_map}, output_dir=str(out))
    
    # Run Geospatial collection
    geo=GeospatialDataCollectionModel().run(image_path=img_path, lat=lat, lon=lon, area_width_m=area_w, area_height_m=area_h, download_tiles=download_tiles, tile_grid=a.tile_grid, zoom=a.zoom, tile_provider_url=a.tile_provider_url, cache_dir='cache/tiles', use_osm=use_osm, max_scrape_images=a.max_internet_images)
    
    # If the user did not specify an image, use the downloaded tile mosaic
    if not img_path:
        img_path = geo.tile_mosaic_path
        print(f"No input image specified. Using downloaded tile mosaic: {img_path}")
        
    # Scale calibration from OSM building footprint matches
    if use_osm and img_path and os.path.exists(img_path):
        calibrated = calibrate_scale(geo, img_path)
        if calibrated:
            m_per_px_x, m_per_px_y = calibrated
            geo.area_width_m = geo.image_width_px * m_per_px_x
            geo.area_height_m = geo.image_height_px * m_per_px_y
            geo.metres_per_pixel_x = m_per_px_x
            geo.metres_per_pixel_y = m_per_px_y
            area_w = geo.area_width_m
            area_h = geo.area_height_m
            print(f"Calibrated scale: X={m_per_px_x:.4f} m/px, Y={m_per_px_y:.4f} m/px")
            print(f"Updated global area dimensions using self-calibration: {area_w:.1f}m x {area_h:.1f}m")

    save_json(out/'geo_context.json', geo.to_dict())
    save_json(out/'scraped_images_analysis.json', geo.scraped_images_analysis)
    
    # Run AIPanorama Model
    style_reference = a.panorama_style_reference if a.panorama_style_reference and Path(a.panorama_style_reference).exists() else None
    if style_reference:
        print(f"Using panorama style reference: {style_reference}")
    pano=AIPanoramaGenerationModel().run(
        input_image=img_path,
        tile_mosaic_path=geo.tile_mosaic_path,
        downloaded_tiles=geo.downloaded_tiles,
        scraped_images=geo.scraped_images,
        scraped_images_analysis=geo.scraped_images_analysis,
        output_dir=str(out),
        use_pix2pix=a.use_pix2pix,
        pix2pix_repo=a.pix2pix_repo,
        gemini_api_key=gemini_key,
        hf_token=a.hf_token,
        lat=geo.lat,
        lon=geo.lon,
        area_width_m=geo.area_width_m,
        area_height_m=geo.area_height_m,
        point_grid_rows=a.point_grid_rows,
        point_grid_cols=a.point_grid_cols,
        max_point_panoramas=a.max_point_panoramas,
        panorama_style_reference=style_reference,
        require_ai_panoramas=a.require_ai_panoramas,
        use_local_sd=use_local_sd_resolved,
        local_sd_model=a.local_sd_model
    )
    
    # Run Depth/Heat/Object model (now creates outputs/panorama_dimensions.png)
    understanding=DepthHeatObjectModel().run(image_path=pano['panorama_enhanced'], output_dir=str(out), metres_per_pixel_x=geo.metres_per_pixel_x, metres_per_pixel_y=geo.metres_per_pixel_y, lat=geo.lat, lon=geo.lon, area_width_m=geo.area_width_m, area_height_m=geo.area_height_m, osm_buildings=geo.osm_buildings, monodepth_repo=a.monodepth_repo, external_depth_map=a.depth_map, default_building_height_m=a.default_building_height_m, ai_object_detector=a.ai_object_detector, gemini_api_key=gemini_key)

    detected_points = []
    for obj in understanding['objects']:
        x, y, w, h = obj['bbox_px']
        detected_points.append({
            'image_path': None,
            'image_name': f"{obj['object_id']}_{obj['label']}",
            'object_id': obj.get('object_id'),
            'object_label': obj.get('label'),
            'object_dimensions_m': {
                'width': obj.get('width_m'),
                'length': obj.get('length_m'),
                'height': obj.get('height_m'),
                'footprint_area_m2': (obj.get('details') or {}).get('oriented_footprint_m', {}).get('area_m2') if obj.get('details') else None,
                'volume_estimate_m3': (obj.get('details') or {}).get('volume_estimate_m3') if obj.get('details') else None,
            },
            'object_detail_reference': obj.get('details'),
            'purpose': 'Detected Satellite Object',
            'helpfulness': obj.get('confidence', 0.75),
            'similarity_score': 1.0,
            'lat': None,
            'lon': None,
            'pixel_x': int(x + w / 2),
            'pixel_y': int(y + h / 2),
            'source': obj.get('method', 'detected_object')
        })
    if detected_points:
        object_point_inputs = AIPanoramaGenerationModel().merge_reference_and_survey_points(
            scraped_images_analysis=(geo.scraped_images_analysis or []) + detected_points,
            survey_points=[],
            max_points=a.max_point_panoramas
        )
        object_point_panoramas = AIPanoramaGenerationModel().generate_point_panoramas(
            input_image=img_path,
            scraped_images_analysis=object_point_inputs,
            output_dir=str(out),
            gemini_api_key=gemini_key,
            hf_token=a.hf_token,
            panorama_style_reference=style_reference,
            require_ai_panoramas=a.require_ai_panoramas,
            use_local_sd=use_local_sd_resolved,
            local_sd_model=a.local_sd_model
        )
        existing_keys = {(p.get('pixel_x'), p.get('pixel_y')) for p in pano.get('point_panoramas', [])}
        for item in object_point_panoramas:
            key = (item.get('pixel_x'), item.get('pixel_y'))
            if key not in existing_keys:
                pano.setdefault('point_panoramas', []).append(item)
                existing_keys.add(key)
    
    # Run 3D Scene Fusion
    scene=SceneFusion3DModel().run(image_path=img_path, panorama_path=pano['panorama_stitched'], enhanced_path=pano['panorama_enhanced'], depth_path=understanding['depth_map'], heat_path=understanding['heat_map'], objects=understanding['objects'], area_width_m=area_w, area_height_m=area_h, image_width_px=geo.image_width_px, image_height_px=geo.image_height_px, output_glb=a.output, output_dir=str(out), point_panoramas=pano.get('point_panoramas', []), scraped_images_analysis=geo.scraped_images_analysis, gemini_api_key=gemini_key, hf_token=hf_token, use_local_hunyuan3d=a.use_local_hunyuan3d)
    
    save_json(out/'points_panoramas_metadata.json', pano.get('point_panoramas', []))
    summary={'status':'success','panorama':pano,'understanding':{k:v for k,v in understanding.items() if k!='objects'},'object_count':len(understanding['objects']),'scene':scene}
    save_json(out/'run_summary.json', summary)
    
    print('Done.')
    print(f"Objects detected: {len(understanding['objects'])}")
    print(f"Panorama stitched: {pano['panorama_stitched']}")
    print(f"Panorama enhanced: {pano['panorama_enhanced']}")
    print(f"Panorama with points: {pano.get('panorama_with_points')}")
    print(f"Dimension map (W x L x H overlays): {understanding['panorama_dimensions']}")
    print(f"Depth map: {understanding['depth_map']}")
    print(f"Heat map: {understanding['heat_map']}")
    print(f"Dimensions: {understanding['dimensions_json']}")
    print(f"Scene GLB: {scene['scene_glb']}")
    print(f"Scene graph JSON: {scene.get('scene_graph_json')}")
    print(f"Scene graph GraphML: {scene.get('scene_graph_graphml')}")
    print(f"Scene graph GPL: {scene.get('scene_graph_gpl')}")
    
    pt_panos = pano.get('point_panoramas', [])
    print(f"Point panoramas generated: {len(pt_panos)} items. Metadata saved to {out/'points_panoramas_metadata.json'}")
    for item in pt_panos:
        lat_val = item.get('lat')
        lon_val = item.get('lon')
        lat_str = f"{lat_val:.6f}" if lat_val is not None else "N/A"
        lon_str = f"{lon_val:.6f}" if lon_val is not None else "N/A"
        print(f"  - Point #{item['point_index']}: Lat={lat_str}, Lon={lon_str} -> 360 Panorama: {item['panorama_360']} | Composite: {item['synthesized_composite']}")

if __name__=='__main__':
    main()
