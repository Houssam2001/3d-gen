from pathlib import Path
import subprocess
from PIL import Image, ImageFilter, ImageEnhance
from utils import ensure_dir

class AIPanoramaGenerationModel:
    def run(self, *, input_image, tile_mosaic_path, downloaded_tiles=None, scraped_images=None, scraped_images_analysis=None, output_dir, use_pix2pix=False, pix2pix_repo=None, gemini_api_key=None, hf_token=None):
        out=ensure_dir(output_dir); stitched=out/'panorama_stitched.png'; enhanced=out/'panorama_enhanced.png'
        
        mosaic_file = tile_mosaic_path
        if (not mosaic_file or not Path(mosaic_file).exists()) and downloaded_tiles:
            try:
                tiles_with_coords = []
                for tile_path in downloaded_tiles:
                    p = Path(tile_path)
                    if p.exists():
                        name = p.stem
                        parts = name.split('_')
                        x_val = None
                        y_val = None
                        for part in parts:
                            if part.startswith('x'):
                                try: x_val = int(part[1:])
                                except ValueError: pass
                            elif part.startswith('y'):
                                try: y_val = int(part[1:])
                                except ValueError: pass
                        if x_val is not None and y_val is not None:
                            tiles_with_coords.append((x_val, y_val, p))
                
                if tiles_with_coords:
                    xs = [t[0] for t in tiles_with_coords]
                    ys = [t[1] for t in tiles_with_coords]
                    min_x, max_x = min(xs), max(xs)
                    min_y, max_y = min(ys), max(ys)
                    grid_w = max_x - min_x + 1
                    grid_h = max_y - min_y + 1
                    
                    tile_size = 256
                    mosaic_img = Image.new('RGB', (grid_w * tile_size, grid_h * tile_size))
                    
                    for x_val, y_val, p in tiles_with_coords:
                        gx = x_val - min_x
                        gy = y_val - min_y
                        im = Image.open(p).convert('RGB').resize((tile_size, tile_size))
                        mosaic_img.paste(im, (gx * tile_size, gy * tile_size))
                    
                    stitched_mosaic_path = out / 'stitched_mosaic_fallback.png'
                    mosaic_img.save(stitched_mosaic_path)
                    mosaic_file = str(stitched_mosaic_path)
                    print(f"Dynamically stitched {len(tiles_with_coords)} tiles into {mosaic_file}")
            except Exception as e:
                print(f"Failed to dynamically stitch downloaded_tiles: {e}")

        # Always use the original example input_image as the base for all models
        Image.open(input_image).convert('RGB').save(stitched)
        ai_path=None
        if use_pix2pix and pix2pix_repo: ai_path=self.try_pix2pix(image_path=str(stitched), repo_path=pix2pix_repo, output_dir=str(out/'pix2pix'))
        if ai_path and Path(ai_path).exists(): Image.open(ai_path).convert('RGB').save(enhanced)
        else: self.builtin_enhance(str(stitched), str(enhanced))
        
        prompt_text = 'Enhance this satellite panorama without changing geometry. Remove labels/UI. Preserve building footprints, roads, water and vegetation. Do not invent major buildings.'
        if scraped_images_analysis:
            aerial_ref = [a['image_name'] for a in scraped_images_analysis if a['purpose'] == 'Satellite/Aerial View']
            ground_ref = [a['image_name'] for a in scraped_images_analysis if a['purpose'] == 'Ground/Street-Level Photo']
            map_ref = [a['image_name'] for a in scraped_images_analysis if a['purpose'] == 'Map/Diagram']
            
            if aerial_ref:
                prompt_text += f" Refer to these top-down aerial reference images of the location for structural layout details: {', '.join(aerial_ref)}."
            if ground_ref:
                prompt_text += f" Refer to these ground-level or street-level photos for textures, materials, and facade details: {', '.join(ground_ref)}."
            if map_ref:
                prompt_text += f" Refer to these maps or diagrams for schematic alignment guidance: {', '.join(map_ref)}."
        elif scraped_images:
            scraped_names = [Path(img).name for img in scraped_images]
            prompt_text += f" Refer to these real-world images of the location for style and visual details: {', '.join(scraped_names)}."
            
        prompt=out/'ai_panorama_prompt.txt'; prompt.write_text(prompt_text)
        
        # Draw scraped image locations on the panorama map
        points_map_path = out / 'panorama_with_points.png'
        if scraped_images_analysis:
            try:
                from PIL import ImageDraw
                base_img_path = enhanced if enhanced.exists() else stitched
                map_img = Image.open(base_img_path).convert('RGB')
                draw = ImageDraw.Draw(map_img)
                
                orig_img = Image.open(input_image)
                orig_w, orig_h = orig_img.size
                pan_w, pan_h = map_img.size
                
                scale_x = pan_w / orig_w
                scale_y = pan_h / orig_h
                
                pin_idx = 1
                for item in scraped_images_analysis:
                    px = item.get("pixel_x")
                    py = item.get("pixel_y")
                    
                    if px is not None and py is not None:
                        px_pan = int(px * scale_x)
                        py_pan = int(py * scale_y)
                        
                        if 0 <= px_pan < pan_w and 0 <= py_pan < pan_h:
                            r = 12
                            draw.ellipse([px_pan - r, py_pan - r, px_pan + r, py_pan + r], fill=(255, 0, 0), outline=(255, 255, 255), width=2)
                            draw.ellipse([px_pan - 4, py_pan - 4, px_pan + 4, py_pan + 4], fill=(255, 255, 255))
                            
                            label_str = str(pin_idx)
                            draw.text((px_pan + 14, py_pan - 8), label_str, fill=(255, 255, 255), stroke_fill=(0, 0, 0), stroke_width=2)
                            
                    pin_idx += 1
                
                map_img.save(points_map_path)
                print(f"Saved annotated locations map to {points_map_path}")
            except Exception as draw_err:
                print(f"Failed to draw location points on panorama: {draw_err}")
                
        point_panoramas = self.generate_point_panoramas(
            input_image=input_image,
            scraped_images_analysis=scraped_images_analysis,
            output_dir=output_dir,
            gemini_api_key=gemini_api_key,
            hf_token=hf_token
        )
        return {'panorama_stitched':str(stitched),'panorama_enhanced':str(enhanced),'panorama_with_points':str(points_map_path) if points_map_path.exists() else None,'point_panoramas':point_panoramas,'prompt':str(prompt),'method':'tile_mosaic_plus_ai_enhancement' if mosaic_file else 'input_image_plus_ai_enhancement','downloaded_tiles':downloaded_tiles,'scraped_images':scraped_images,'scraped_images_analysis':scraped_images_analysis}
    
    def generate_point_panoramas(self, *, input_image, scraped_images_analysis, output_dir, gemini_api_key=None, hf_token=None):
        import numpy as np
        import cv2
        from PIL import ImageDraw, ImageFont, ImageOps
        
        out_path = Path(output_dir)
        ensure_dir(out_path)
        
        if not scraped_images_analysis:
            print("No scraped images available for point panoramas.")
            return []
            
        base_img = Image.open(input_image)
        base_w, base_h = base_img.size
        
        point_panoramas = []
        
        idx = 1
        for item in scraped_images_analysis:
            px = item.get("pixel_x")
            py = item.get("pixel_y")
            lat = item.get("lat")
            lon = item.get("lon")
            img_path_str = item.get("image_path")
            
            if px is None or py is None or lat is None or lon is None or not img_path_str:
                continue
                
            # Filter out coordinates that fall outside the satellite image bounds
            if not (0 <= px < base_w and 0 <= py < base_h):
                print(f"Skipping point panorama {idx} - coordinates out of bounds: ({px}, {py})")
                idx += 1
                continue
                
            print(f"Generating point panorama {idx} centered at ({px}, {py}) for {item.get('image_name')}...")
            
            # Crop a region of 400x400 centered at (px, py)
            crop_size = 400
            half_c = crop_size // 2
            
            # Calculate source crop bounds (with padding/clamping)
            src_x1 = max(0, px - half_c)
            src_y1 = max(0, py - half_c)
            src_x2 = min(base_w, px + half_c)
            src_y2 = min(base_h, py + half_c)
            
            cv_base = cv2.imread(str(input_image))
            if cv_base is None:
                print(f"Could not read base image {input_image} with cv2")
                idx += 1
                continue
                
            crop_cv = cv_base[src_y1:src_y2, src_x1:src_x2]
            
            # Add padding if crop size is not 400x400
            pad_top = max(0, half_c - py)
            pad_bottom = max(0, py + half_c - base_h)
            pad_left = max(0, half_c - px)
            pad_right = max(0, px + half_c - base_w)
            
            if pad_top > 0 or pad_bottom > 0 or pad_left > 0 or pad_right > 0:
                crop_cv = cv2.copyMakeBorder(crop_cv, pad_top, pad_bottom, pad_left, pad_right, cv2.BORDER_REPLICATE)
                
            # Warping the crop into a 360-degree street view
            ch, cw, cc = crop_cv.shape
            cx, cy = cw / 2.0, ch / 2.0
            max_radius = min(cx, cy)
            
            out_h, out_w = 512, 1024
            map_x = np.zeros((out_h, out_w), dtype=np.float32)
            map_y = np.zeros((out_h, out_w), dtype=np.float32)
            
            for r_idx in range(out_h):
                r = (1.0 - float(r_idx) / max_radius) * max_radius
                r = max(0.0, r)
                for c_idx in range(out_w):
                    theta = (float(c_idx) / out_w) * 2.0 * np.pi
                    x = cx + r * np.cos(theta)
                    y = cy + r * np.sin(theta)
                    map_x[r_idx, c_idx] = x
                    map_y[r_idx, c_idx] = y
                    
            warped_cv = cv2.remap(crop_cv, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            
            # Save raw warped image
            warped_path = out_path / f"panorama_point_{idx}_geometry.png"
            cv2.imwrite(str(warped_path), warped_cv)
            
            # Load the warped image using PIL
            warped_pil = Image.open(warped_path).convert('RGB')
            
            # Perform enhancement
            warped_enhanced_path = out_path / f"panorama_point_{idx}_geometry_enhanced.png"
            self.builtin_enhance(str(warped_path), str(warped_enhanced_path))
            warped_pil_enhanced = Image.open(warped_enhanced_path).convert('RGB')
            
            # Create a true 360-degree equirectangular panorama image (aspect ratio 2:1)
            # by blending the ground photo into the center of the warped satellite perspective
            panorama_360_path = out_path / f"panorama_point_{idx}_360.png"
            generated_via_api = False
            
            if panorama_360_path.exists():
                print(f"Preserving existing AI 360-degree panorama at {panorama_360_path}")
                generated_via_api = True
            
            elif gemini_api_key:
                try:
                    import requests, base64
                    print(f"Calling Google Gemini API to generate real AI 360-degree panorama for point {idx}...")
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:generateImages?key={gemini_api_key}"
                    payload = {
                        "prompt": f"A photorealistic seamless 360-degree equirectangular panorama street view at coordinates Lat={lat:.6f}, Lon={lon:.6f}, incorporating visual details from {item.get('image_name')}, spherical 360 projection, 2:1 aspect ratio",
                        "numberOfImages": 1,
                        "aspectRatio": "2:1",
                        "outputMimeType": "image/png"
                    }
                    r = requests.post(url, json=payload, timeout=35)
                    if r.status_code == 200:
                        data = r.json()
                        img_b64 = data["generatedImages"][0]["image"]["imageBytes"]
                        panorama_360_path.write_bytes(base64.b64decode(img_b64))
                        print(f"Successfully generated true AI 360-degree panorama via Gemini for point {idx}")
                        generated_via_api = True
                    else:
                        print(f"Gemini API returned status code {r.status_code}: {r.text}")
                except Exception as gem_err:
                    print(f"Gemini AI generation failed for point {idx}: {gem_err}")
                    
            elif hf_token:
                try:
                    import requests
                    print(f"Calling Hugging Face Inference API to generate real AI 360-degree panorama for point {idx}...")
                    api_url = "https://api-inference.huggingface.co/models/stabilityai/stable-diffusion-2-1"
                    headers = {"Authorization": f"Bearer {hf_token}"}
                    payload = {
                        "inputs": f"seamless 360 degree equirectangular panorama street view at Lat={lat:.6f}, Lon={lon:.6f}, showing details from {item.get('image_name')}, photorealistic, spherical projection, 2:1 aspect ratio"
                    }
                    r = requests.post(api_url, headers=headers, json=payload, timeout=35)
                    if r.status_code == 200:
                        panorama_360_path.write_bytes(r.content)
                        print(f"Successfully generated true AI 360-degree panorama via Hugging Face for point {idx}")
                        generated_via_api = True
                    else:
                        print(f"Hugging Face API returned status code {r.status_code}: {r.text}")
                except Exception as hf_err:
                    print(f"Hugging Face AI generation failed for point {idx}: {hf_err}")
                    
            if not generated_via_api:
                # Fallback to blending method
                try:
                    # Base 360 image from warped satellite geometry (size 512x1024)
                    pano_360 = warped_pil_enhanced.copy()
                    
                    scraped_img_path = Path(img_path_str)
                    if scraped_img_path.exists():
                        scr_img = Image.open(scraped_img_path).convert('RGB')
                        
                        over_w, over_h = 384, 256
                        scr_img_resized = scr_img.resize((over_w, over_h), Image.Resampling.LANCZOS)
                        
                        mask_np = np.ones((over_h, over_w), dtype=np.float32) * 255.0
                        feather = 40.0
                        for y_idx in range(over_h):
                            for x_idx in range(over_w):
                                dx = min(x_idx, over_w - 1 - x_idx)
                                dy = min(y_idx, over_h - 1 - y_idx)
                                d = min(dx, dy)
                                if d < feather:
                                    mask_np[y_idx, x_idx] = 255.0 * (d / feather)
                                    
                        mask_pil = Image.fromarray(mask_np.astype(np.uint8), mode='L')
                        
                        offset_x = (1024 - over_w) // 2
                        offset_y = (512 - over_h) // 2
                        pano_360.paste(scr_img_resized, (offset_x, offset_y), mask_pil)
                        
                    pano_360.save(panorama_360_path)
                    print(f"Saved blended 360-degree panorama fallback to {panorama_360_path}")
                except Exception as blend_err:
                    print(f"Failed to generate blended 360 panorama for point {idx}: {blend_err}")
                    warped_pil_enhanced.save(panorama_360_path)
            
            # Now build the premium PIP composite image (canvas size 800 x 1024)
            canvas = Image.new('RGB', (1024, 800), color=(18, 18, 20)) # Dark charcoal background
            
            # Paste the warped 360-degree panorama at the top (height 480, width 1024)
            warped_resized = warped_pil_enhanced.resize((1024, 480), Image.Resampling.LANCZOS)
            canvas.paste(warped_resized, (0, 0))
            
            # Draw a premium separator line
            draw = ImageDraw.Draw(canvas)
            draw.line([(0, 480), (1024, 480)], fill=(40, 40, 45), width=2)
            
            # Open and style the scraped ground photo
            scraped_img_path = Path(img_path_str)
            if scraped_img_path.exists():
                try:
                    scr_img = Image.open(scraped_img_path).convert('RGB')
                    scr_img.thumbnail((360, 240), Image.Resampling.LANCZOS)
                    sw, sh = scr_img.size
                    
                    bordered_scr = ImageOps.expand(scr_img, border=4, fill=(255, 255, 255))
                    bw, bh = bordered_scr.size
                    
                    bx = 512 - bw // 2
                    by = 640 - bh // 2
                    canvas.paste(bordered_scr, (bx, by))
                    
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
                    
                    # Left coordinate text:
                    draw.text((40, 520), f"POINT #{idx}", fill=(255, 255, 255), font=font_title)
                    draw.text((40, 550), f"Latitude: {lat:.6f}", fill=(180, 180, 190), font=font_body)
                    draw.text((40, 570), f"Longitude: {lon:.6f}", fill=(180, 180, 190), font=font_body)
                    draw.text((40, 590), f"Pixel Offset: ({px}, {py})", fill=(140, 140, 150), font=font_body)
                    
                    # Right metadata text:
                    purpose = item.get("purpose", "Other/Unclassified")
                    helpfulness = item.get("helpfulness", 0.0)
                    sim_score = item.get("similarity_score", 0.0)
                    
                    draw.text((720, 520), "SOURCE PHOTO METADATA", fill=(255, 255, 255), font=font_title)
                    draw.text((720, 550), f"Category: {purpose}", fill=(180, 180, 190), font=font_body)
                    draw.text((720, 570), f"Helpfulness: {helpfulness:.2f}", fill=(180, 180, 190), font=font_body)
                    draw.text((720, 590), f"Similarity: {sim_score:.3f}", fill=(180, 180, 190), font=font_body)
                    
                    name_trunc = item.get('image_name', '')
                    if len(name_trunc) > 25:
                        name_trunc = name_trunc[:25] + "..."
                    draw.text((720, 610), f"File: {name_trunc}", fill=(140, 140, 150), font=font_body)
                    
                    # Add Title
                    draw.text((40, 720), "360° SATELLITE TO STREETVIEW FUSION", fill=(220, 220, 230), font=font_title)
                    draw.text((40, 740), f"Reference Image Point {idx} projection", fill=(100, 100, 110), font=font_body)
                    
                except Exception as comp_err:
                    print(f"Error styling composite ground photo for point {idx}: {comp_err}")
            
            composite_path = out_path / f"panorama_point_{idx}_synthesized.png"
            canvas.save(composite_path)
            print(f"Saved point panorama composite to {composite_path}")
            
            # Generate tailored prompt
            prompt_path = out_path / f"panorama_point_{idx}_prompt.txt"
            p_text = (
                f"Synthesize a 360-degree street-view panorama for point {idx} at coordinates Lat={lat:.6f}, Lon={lon:.6f}.\n"
                f"Use the polar warped satellite geometry as the spatial guide (roads, lawns, building footprints).\n"
                f"Inject details, textures, and facades from the reference ground photo: {item.get('image_name')}.\n"
                f"Classified purpose: {item.get('purpose')}.\n"
                f"Ensure the perspective is realistic, horizontal yaw sweep covers 360 degrees, and lighting matches."
            )
            prompt_path.write_text(p_text)
            
            point_panoramas.append({
                "point_index": idx,
                "lat": lat,
                "lon": lon,
                "pixel_x": px,
                "pixel_y": py,
                "panorama_360": str(panorama_360_path),
                "geometry_raw": str(warped_path),
                "geometry_enhanced": str(warped_enhanced_path),
                "synthesized_composite": str(composite_path),
                "prompt_file": str(prompt_path),
                "reference_photo": img_path_str
            })
            
            idx += 1
            
        return point_panoramas

    def builtin_enhance(self, input_path, output_path):
        img=Image.open(input_path).convert('RGB').filter(ImageFilter.MedianFilter(size=3))
        img=ImageEnhance.Contrast(img).enhance(1.18); img=ImageEnhance.Sharpness(img).enhance(1.35); img.save(output_path)
    def try_pix2pix(self, *, image_path, repo_path, output_dir):
        repo=Path(repo_path); ensure_dir(output_dir)
        if not repo.exists(): print(f'pix2pix repo not found: {repo}'); return None
        for script in ['test.py','predict.py','inference.py','main.py']:
            sp=repo/script
            if sp.exists():
                try:
                    subprocess.run(['python3',str(sp),'--input',image_path,'--output',output_dir], cwd=str(repo), check=True, timeout=600)
                    for p in Path(output_dir).glob('*'):
                        if p.suffix.lower() in ['.png','.jpg','.jpeg']: return str(p)
                except Exception as exc: print(f'pix2pix attempt failed with {script}: {exc}')
        return None
