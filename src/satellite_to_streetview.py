import argparse
import os
import json
from pathlib import Path
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont, ImageOps
from utils import ensure_dir
from model2_panorama import AIPanoramaGenerationModel

def polar_transform(img_path, output_path, out_shape=(512, 1024)):
    """
    Vectorized warp of a top-down Cartesian satellite image into a polar 360-degree street-view layout
    as described in Toker et al. (CVPR 2021) "Coming Down to Earth".
    """
    img = cv2.imread(str(img_path))
    if img is None:
        print(f"Error: Could not read image at {img_path}")
        return False
        
    h, w, c = img.shape
    cx, cy = w / 2.0, h / 2.0
    max_radius = min(cx, cy)
    
    out_h, out_w = out_shape
    
    # Vectorized mapping grid computation (extremely fast)
    rows = np.arange(out_h, dtype=np.float32)[:, None]
    cols = np.arange(out_w, dtype=np.float32)[None, :]
    
    # Radial distance maps to vertical column
    radius = (1.0 - rows / max(out_h - 1, 1)) * max_radius
    radius = np.maximum(0.0, radius)
    
    # Angular distance maps to horizontal row (360 degrees sweep)
    theta = (cols / out_w) * 2.0 * np.pi
    
    map_x = (cx + radius * np.cos(theta)).astype(np.float32)
    map_y = (cy + radius * np.sin(theta)).astype(np.float32)
    
    # Remap Cartesian image to Polar using linear interpolation
    polar_img = cv2.remap(img, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    cv2.imwrite(str(output_path), polar_img)
    return True

def parse_args():
    parser = argparse.ArgumentParser(description="Warp and generate 360 panoramas for OSM locations")
    parser.add_argument('--metadata', default='outputs/multiple_panoramas_metadata.json', help='Path to places metadata JSON')
    parser.add_argument('--gemini-api-key', default=None, help='Gemini API key for real AI panorama generation')
    parser.add_argument('--panorama-style-reference', default=None, help='Style reference image path to guide generation')
    parser.add_argument('--use-local-sd', type=str, default='auto', choices=['auto', 'true', 'false'], help='Use local Stable Diffusion model via diffusers')
    parser.add_argument('--local-sd-model', default='stabilityai/sd-turbo', help='Local image generation model ID')
    parser.add_argument('--require-ai-panoramas', action='store_true', help='Fail if AI panorama generation fails')
    parser.add_argument('--output-dir', default='outputs', help='Directory to save outputs')
    return parser.parse_args()

def main():
    args = parse_args()
    metadata_path = Path(args.metadata)
    if not metadata_path.exists():
        print(f"Error: {metadata_path} not found! Please run the multiple panoramas generator first.")
        return
        
    with open(metadata_path, 'r') as f:
        metadata = json.load(f)
        
    outputs_dir = Path(args.output_dir)
    ensure_dir(outputs_dir)
    
    # Load scraped images for GPS-based reference matching
    scraped_path = Path("outputs/scraped_images_analysis.json")
    scraped_images = []
    if scraped_path.exists():
        try:
            with open(scraped_path, 'r') as sf:
                scraped_images = json.load(sf)
            print(f"Loaded {len(scraped_images)} scraped images for geographic reference photo matching.")
        except Exception as e:
            print(f"Warning: Failed to load scraped images analysis: {e}")
    
    # Resolve API Key
    gemini_key = args.gemini_api_key or os.environ.get('GEMINI_API_KEY')
    
    # Resolve local SD settings
    use_local_sd = args.use_local_sd
    if use_local_sd == 'auto':
        try:
            import torch
            import diffusers
            use_local_sd_resolved = True
        except ImportError:
            use_local_sd_resolved = False
    else:
        use_local_sd_resolved = (use_local_sd == 'true')
        
    local_sd_model = args.local_sd_model
    
    # Resolve style reference image
    style_ref = args.panorama_style_reference
    if not style_ref or not Path(style_ref).exists():
        # Fallbacks: check common paths
        for fallback_path in ['outputs/panorama_point_2_360.png', 'outputs/parnham_house_real.jpg']:
            if Path(fallback_path).exists():
                style_ref = fallback_path
                break
                
    if style_ref:
        print(f"Using style reference image for 360 synthesis: {style_ref}")
    else:
        print("Warning: No style reference image found. Fallbacks will use raw polar warped texture.")

    panorama_model = AIPanoramaGenerationModel()
    places_updated = []
    
    for place in metadata.get('places', []):
        idx = place['place_id']
        name = place['name']
        ptype = place['type']
        lat = place.get('lat')
        lon = place.get('lon')
        
        print(f"\n--- Processing Place #{idx}: {name} (Type: {ptype}) ---")
        
        # Geographically match the closest scraped reference image
        ref_photo = None
        min_dist = float('inf')
        if lat is not None and lon is not None and scraped_images:
            best_img = None
            for img_info in scraped_images:
                img_lat = img_info.get('lat')
                img_lon = img_info.get('lon')
                if img_lat is not None and img_lon is not None:
                    dist = ((lat - img_lat) ** 2 + (lon - img_lon) ** 2) ** 0.5
                    if dist < min_dist:
                        min_dist = dist
                        best_img = img_info
            
            # Threshold: 0.002 degrees (approx. 150m-200m)
            if min_dist <= 0.002 and best_img:
                img_path = best_img.get('image_path')
                if img_path and Path(img_path).exists():
                    ref_photo = img_path
                    print(f"  Matched real reference photo: {Path(img_path).name} (distance={min_dist:.6f})")
                else:
                    # check if the photo is relative to cache/scraped_images
                    resolved_path = Path("cache/scraped_images") / Path(img_path).name
                    if resolved_path.exists():
                        ref_photo = str(resolved_path)
                        print(f"  Matched real reference photo (resolved): {resolved_path.name} (distance={min_dist:.6f})")
        
        place['reference_photo'] = ref_photo
        place['reference_photo_distance'] = min_dist if ref_photo else None
        
        # We prefer using the enhanced satellite panorama for clean geometry warping
        sat_path = Path(place.get('panorama_enhanced') or place.get('panorama_raw'))
        if not sat_path.exists():
            print(f"Warning: Satellite image not found for {name} at {sat_path}")
            continue
            
        geom_name = f"streetview_geometry_place_{idx}.png"
        geom_path = outputs_dir / geom_name
        
        print(f"Warping satellite panorama to street-view perspective...")
        success = polar_transform(sat_path, geom_path)
        
        if not success:
            print(f"Warping failed for {name}.")
            continue
            
        print(f"Saved warped layout to {geom_path}")
        place['streetview_geometry'] = str(geom_path)
        
        # Create an enhanced version of the warped geometry
        geom_enhanced_name = f"streetview_geometry_enhanced_place_{idx}.png"
        geom_enhanced_path = outputs_dir / geom_enhanced_name
        panorama_model.builtin_enhance(str(geom_path), str(geom_enhanced_path))
        place['streetview_geometry_enhanced'] = str(geom_enhanced_path)
        
        # Paths for synthesized 360 panorama and its metadata
        synth_name = f"streetview_synthesized_place_{idx}.png"
        synth_path = outputs_dir / synth_name
        meta_name = f"streetview_metadata_place_{idx}.json"
        meta_path = outputs_dir / meta_name
        
        # Point context dictionary required by AIPanoramaGenerationModel
        item = {
            "image_path": None,
            "image_name": f"place_{idx}_{ptype}",
            "purpose": f"OSM Place - {ptype}",
            "lat": lat,
            "lon": lon,
            "pixel_x": 384,  # Center of the 768x768 cropped tile mosaic
            "pixel_y": 384,
            "source": "osm_places"
        }
        
        generated_via_api = False
        generation_metadata = {
            "provider": "local_fallback",
            "api_status": "not_attempted"
        }
        
        # Generate the 360 photo
        if gemini_key:
            try:
                print(f"Generating true AI 360-degree panorama via Gemini API...")
                ai_prompt = panorama_model.build_point_ai_prompt(
                    idx=idx,
                    lat=lat,
                    lon=lon,
                    px=384,
                    py=384,
                    item=item,
                    has_style_reference=bool(style_ref)
                )
                generation_metadata = panorama_model.generate_ai_360_with_gemini(
                    gemini_api_key=gemini_key,
                    prompt_text=ai_prompt,
                    control_image_path=str(geom_enhanced_path),
                    reference_image_path=place.get('reference_photo'),
                    style_reference_path=style_ref,
                    output_path=synth_path
                )
                if generation_metadata.get("api_status") == "success":
                    print(f"Successfully generated true AI 360-degree panorama via Gemini")
                    generated_via_api = True
                else:
                    print(f"Gemini AI generation failed: {generation_metadata.get('error')}")
            except Exception as gem_err:
                generation_metadata = {"provider": "gemini", "api_status": "failed", "error": str(gem_err)}
                print(f"Gemini AI generation failed: {gem_err}")
                
        elif use_local_sd_resolved:
            try:
                print(f"Generating local 360-degree panorama via local model '{local_sd_model}'...")
                ai_prompt = panorama_model.build_point_ai_prompt(
                    idx=idx,
                    lat=lat,
                    lon=lon,
                    px=384,
                    py=384,
                    item=item,
                    has_style_reference=bool(style_ref)
                )
                generation_metadata = panorama_model.generate_ai_360_locally(
                    prompt_text=ai_prompt,
                    control_image_path=str(geom_enhanced_path),
                    output_path=synth_path,
                    model_id=local_sd_model,
                    reference_image_path=place.get('reference_photo'),
                    style_reference_path=style_ref
                )
                if generation_metadata.get("api_status") == "success":
                    print(f"Successfully generated true AI 360-degree panorama via local Stable Diffusion")
                    generated_via_api = True
                else:
                    print(f"Local Stable Diffusion generation failed: {generation_metadata.get('error')}")
            except Exception as local_err:
                generation_metadata = {"provider": "local_diffusers", "api_status": "failed", "error": str(local_err)}
                print(f"Local Stable Diffusion generation failed: {local_err}")
                
        if not generated_via_api:
            if args.require_ai_panoramas:
                raise RuntimeError(f"AI panorama generation is required but failed for place {idx} ({name})")
            
            # Fallback blending method using AIPanoramaGenerationModel's style guide
            try:
                print(f"Falling back to style-guided synthesis...")
                if style_ref and Path(style_ref).exists():
                    pano_360 = panorama_model.make_style_guided_fallback_360(
                        style_reference_path=style_ref,
                        warped_pil_enhanced=Image.open(geom_enhanced_path),
                        reference_image_path=place.get('reference_photo'),
                        item=item,
                        idx=idx
                    )
                else:
                    pano_360 = Image.open(geom_enhanced_path).convert('RGB')
                pano_360.save(synth_path)
                generation_metadata = {
                    "provider": "style_guided_local_fallback" if style_ref else "local_fallback",
                    "api_status": "fallback_used",
                    "reason": "AI image generation was unavailable or failed",
                    "panorama_style_reference": str(style_ref) if style_ref else None
                }
                print(f"Saved style-guided 360-degree panorama fallback to {synth_path}")
            except Exception as blend_err:
                print(f"Failed to generate blended 360 panorama for place {idx}: {blend_err}")
                Image.open(geom_enhanced_path).convert('RGB').save(synth_path)
                generation_metadata = {
                    "provider": "local_fallback",
                    "api_status": "fallback_used",
                    "reason": str(blend_err)
                }
                
        # Save metadata info for the point
        meta_path.write_text(json.dumps(generation_metadata, indent=2), encoding="utf-8")
        place['streetview_synthesized'] = str(synth_path)
        place['streetview_metadata'] = str(meta_path)
        
        # Build premium synthesized dashboard composite image (canvas size 800 x 1024)
        try:
            print("Creating premium visualization dashboard...")
            canvas = Image.new('RGB', (1024, 800), color=(18, 18, 20))  # Dark charcoal theme
            
            # Paste the 360-degree panorama at the top
            synth_resized = Image.open(synth_path).convert('RGB').resize((1024, 480), Image.Resampling.LANCZOS)
            canvas.paste(synth_resized, (0, 0))
            
            # Separator line
            draw = ImageDraw.Draw(canvas)
            draw.line([(0, 480), (1024, 480)], fill=(40, 40, 45), width=2)
            
            # Paste the warped geometry or the matched real reference photo (bottom center)
            ref_photo_path = place.get('reference_photo')
            preview_img = None
            is_real_ref = False
            
            if ref_photo_path and Path(ref_photo_path).exists():
                try:
                    preview_img = Image.open(ref_photo_path).convert('RGB')
                    is_real_ref = True
                except Exception as e:
                    print(f"Error opening matched reference photo {ref_photo_path}: {e}")
                    
            if preview_img is None:
                preview_img = Image.open(geom_enhanced_path).convert('RGB')
                
            preview_img.thumbnail((360, 240), Image.Resampling.LANCZOS)
            
            # Use gold border for real matched photo, white/gray border for warped geometry
            border_color = (235, 160, 20) if is_real_ref else (255, 255, 255)
            bordered_preview = ImageOps.expand(preview_img, border=4, fill=border_color)
            
            bx = 512 - bordered_preview.width // 2
            by = 640 - bordered_preview.height // 2
            canvas.paste(bordered_preview, (bx, by))
            
            # Load fonts
            font_title = None
            font_body = None
            try:
                font_title = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 18)
                font_body = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 14)
            except IOError:
                try:
                    font_title = ImageFont.truetype("Arial.ttf", 18)
                    font_body = ImageFont.truetype("Arial.ttf", 14)
                except IOError:
                    pass
            
            # Draw labels & coordinate info (left side)
            draw.text((40, 520), f"PLACE #{idx}: {name}", fill=(255, 255, 255), font=font_title)
            draw.text((40, 550), f"Latitude: {lat:.6f}", fill=(180, 180, 190), font=font_body)
            draw.text((40, 570), f"Longitude: {lon:.6f}", fill=(180, 180, 190), font=font_body)
            draw.text((40, 590), f"Point Type: {ptype}", fill=(140, 140, 150), font=font_body)
            
            if is_real_ref:
                ref_name = Path(ref_photo_path).name
                if len(ref_name) > 30:
                    ref_name = ref_name[:27] + "..."
                draw.text((40, 615), f"Matched Photo: {ref_name}", fill=(235, 160, 20), font=font_body)
                draw.text((40, 635), f"Match Dist: {place.get('reference_photo_distance'):.6f} deg", fill=(235, 160, 20), font=font_body)
            
            # Draw generation stats (right side)
            draw.text((720, 520), "360° SYNTHESIS METADATA", fill=(255, 255, 255), font=font_title)
            draw.text((720, 550), f"Provider: {generation_metadata.get('provider')}", fill=(180, 180, 190), font=font_body)
            draw.text((720, 570), f"API Status: {generation_metadata.get('api_status')}", fill=(180, 180, 190), font=font_body)
            if generation_metadata.get("model"):
                draw.text((720, 590), f"Model: {generation_metadata.get('model')}", fill=(140, 140, 150), font=font_body)
            
            # Footer title
            draw.text((40, 720), "360° SATELLITE TO STREETVIEW FUSION", fill=(220, 220, 230), font=font_title)
            draw.text((40, 740), f"Location point {idx} streetview panorama visualization", fill=(100, 100, 110), font=font_body)
            
            dashboard_name = f"streetview_dashboard_place_{idx}.png"
            dashboard_path = outputs_dir / dashboard_name
            canvas.save(dashboard_path)
            print(f"Saved dashboard composite visualization to {dashboard_path}")
            place['streetview_dashboard'] = str(dashboard_path)
        except Exception as dash_err:
            print(f"Error creating dashboard for place {idx}: {dash_err}")
            
        places_updated.append(place)
        
    # Save updated metadata
    with open(metadata_path, 'w') as f:
        json.dump({'places': places_updated}, f, indent=2)
        
    print("\nAll location points analyzed and 360 panorama images generated successfully!")

if __name__ == '__main__':
    main()
