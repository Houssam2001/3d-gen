from pathlib import Path
import subprocess
import json
import base64
from PIL import Image, ImageFilter, ImageEnhance
from utils import ensure_dir

class AIPanoramaGenerationModel:
    ESTATE_360_STYLE = (
        "Visual target: a realistic estate arrival panorama like a professional ground-level manor photograph. "
        "Use an eye-height camera on a gravel or paved approach path, manicured green lawns, mature trees framing the left and right edges, "
        "blue sky with natural daylight, detailed stone or masonry building facades, garden walls, gates, fences, hedges, paths, windows, doors, chimneys, and roof texture. "
        "The horizon should sit near the middle-upper third, with believable perspective and no top-down satellite look. "
        "Make the center view useful as a facade reference for 3D modeling, with clear scale cues from doors, windows, wall height, path width, and trees. "
        "For the equirectangular wrap, keep the far left and far right edges compatible, using trees/sky/landscape at the seams. "
        "Avoid map labels, flat roof blobs, warped satellite texture, aerial viewpoint, duplicated windows, floating buildings, distorted people, and abstract painterly style."
    )

    def run(self, *, input_image, tile_mosaic_path, downloaded_tiles=None, scraped_images=None, scraped_images_analysis=None, output_dir, use_pix2pix=False, pix2pix_repo=None, gemini_api_key=None, hf_token=None, lat=None, lon=None, area_width_m=None, area_height_m=None, point_grid_rows=5, point_grid_cols=7, max_point_panoramas=64, panorama_style_reference=None, require_ai_panoramas=False, use_local_sd=None, local_sd_model="stabilityai/sd-turbo"):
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
                
        survey_points = self.build_satellite_survey_points(
            input_image=input_image,
            lat=lat,
            lon=lon,
            area_width_m=area_width_m,
            area_height_m=area_height_m,
            rows=point_grid_rows,
            cols=point_grid_cols
        )
        point_inputs = self.merge_reference_and_survey_points(
            scraped_images_analysis=scraped_images_analysis,
            survey_points=survey_points,
            max_points=max_point_panoramas
        )
        point_panoramas = self.generate_point_panoramas(
            input_image=input_image,
            scraped_images_analysis=point_inputs,
            output_dir=output_dir,
            gemini_api_key=gemini_api_key,
            hf_token=hf_token,
            panorama_style_reference=panorama_style_reference,
            require_ai_panoramas=require_ai_panoramas,
            use_local_sd=use_local_sd,
            local_sd_model=local_sd_model
        )
        return {'panorama_stitched':str(stitched),'panorama_enhanced':str(enhanced),'panorama_with_points':str(points_map_path) if points_map_path.exists() else None,'point_panoramas':point_panoramas,'prompt':str(prompt),'method':'tile_mosaic_plus_ai_enhancement' if mosaic_file else 'input_image_plus_ai_enhancement','downloaded_tiles':downloaded_tiles,'scraped_images':scraped_images,'scraped_images_analysis':scraped_images_analysis}

    def build_satellite_survey_points(self, *, input_image, lat=None, lon=None, area_width_m=None, area_height_m=None, rows=5, cols=7):
        import math
        img = Image.open(input_image)
        w, h = img.size
        rows = max(1, int(rows or 1))
        cols = max(1, int(cols or 1))
        margin_x = max(40, int(w * 0.08))
        margin_y = max(40, int(h * 0.08))
        points = []
        for r in range(rows):
            py = int(margin_y + (h - 2 * margin_y) * (r + 0.5) / rows)
            for c in range(cols):
                px = int(margin_x + (w - 2 * margin_x) * (c + 0.5) / cols)
                pt_lat = None
                pt_lon = None
                if lat is not None and lon is not None and area_width_m and area_height_m:
                    dx_m = (px / max(w, 1) - 0.5) * area_width_m
                    dy_m = (0.5 - py / max(h, 1)) * area_height_m
                    pt_lat = lat + dy_m / 111320.0
                    pt_lon = lon + dx_m / (111320.0 * math.cos(math.radians(lat)))
                idx = len(points) + 1
                points.append({
                    "image_path": None,
                    "image_name": f"satellite_survey_point_{idx:03d}",
                    "purpose": "Satellite Survey Point",
                    "helpfulness": 0.65,
                    "similarity_score": 1.0,
                    "lat": pt_lat,
                    "lon": pt_lon,
                    "pixel_x": px,
                    "pixel_y": py,
                    "source": "satellite_grid"
                })
        return points

    def merge_reference_and_survey_points(self, *, scraped_images_analysis, survey_points, max_points=64):
        merged = []
        seen = []

        def far_enough(item, min_dist=72.0):
            px = item.get("pixel_x")
            py = item.get("pixel_y")
            if px is None or py is None:
                return False
            for sx, sy in seen:
                if ((px - sx) ** 2 + (py - sy) ** 2) ** 0.5 < min_dist:
                    return False
            seen.append((px, py))
            return True

        refs = list(scraped_images_analysis or [])
        refs.sort(key=lambda x: (float(x.get("helpfulness", 0.0)), float(x.get("similarity_score", 0.0))), reverse=True)
        for item in refs:
            if far_enough(item):
                merged.append(item)
            if len(merged) >= max_points:
                return merged
        for item in survey_points or []:
            if far_enough(item, min_dist=96.0):
                merged.append(item)
            if len(merged) >= max_points:
                break
        return merged

    def file_to_inline_part(self, image_path):
        path = Path(image_path)
        if not path.exists():
            return None
        suffix = path.suffix.lower()
        mime = "image/png" if suffix == ".png" else "image/jpeg"
        return {
            "inline_data": {
                "mime_type": mime,
                "data": base64.b64encode(path.read_bytes()).decode("utf-8")
            }
        }

    def extract_gemini_image_bytes(self, response_json):
        for cand in response_json.get("candidates", []):
            content = cand.get("content", {})
            for part in content.get("parts", []):
                inline = part.get("inline_data") or part.get("inlineData")
                if inline and inline.get("data"):
                    return base64.b64decode(inline["data"])
        return None

    def generate_ai_360_with_gemini(self, *, gemini_api_key, prompt_text, control_image_path, reference_image_path, style_reference_path, output_path):
        import requests

        parts = [{"text": prompt_text}]
        control_part = self.file_to_inline_part(control_image_path)
        if control_part:
            parts.append(control_part)
        ref_part = self.file_to_inline_part(reference_image_path) if reference_image_path else None
        if ref_part:
            parts.append(ref_part)
        style_part = self.file_to_inline_part(style_reference_path) if style_reference_path else None
        if style_part:
            parts.append({"text": "Use this final image as the style/reference target for composition quality, ground-level estate realism, lawns, trees, driveway, sky, and facade detail. Do not copy it exactly; adapt the look to the detected satellite scene."})
            parts.append(style_part)

        payload = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0.75,
                "response_modalities": ["TEXT", "IMAGE"],
                "responseModalities": ["TEXT", "IMAGE"]
            }
        }
        model_candidates = [
            "gemini-2.5-flash-image-preview",
            "gemini-2.0-flash-preview-image-generation",
            "gemini-3-pro-image-preview"
        ]
        last_error = None
        for model_name in model_candidates:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={gemini_api_key}"
                r = requests.post(url, json=payload, timeout=75)
                if r.status_code != 200:
                    last_error = f"{model_name} status {r.status_code}: {r.text[:240]}"
                    continue
                img_bytes = self.extract_gemini_image_bytes(r.json())
                if not img_bytes:
                    last_error = f"{model_name} returned no image bytes"
                    continue
                output_path.write_bytes(img_bytes)
                return {
                    "provider": "gemini",
                    "model": model_name,
                    "api_status": "success",
                    "prompt": prompt_text
                }
            except Exception as exc:
                last_error = f"{model_name} exception: {exc}"
        return {
            "provider": "gemini",
            "api_status": "failed",
            "error": last_error,
            "prompt": prompt_text
        }

    def build_point_ai_prompt(self, *, idx, lat, lon, px, py, item, has_style_reference=False):
        location_text = f"Lat={lat:.6f}, Lon={lon:.6f}" if lat is not None and lon is not None else f"satellite pixel ({px}, {py})"
        dim_ref = item.get("object_dimensions_m") or {}
        dim_text = ""
        if dim_ref:
            dim_text = (
                f"Detected object dimensions to respect: width {dim_ref.get('width')}m, "
                f"length {dim_ref.get('length')}m, height {dim_ref.get('height')}m, "
                f"footprint area {dim_ref.get('footprint_area_m2')}m2, volume {dim_ref.get('volume_estimate_m3')}m3. "
                "Use these values to infer floor count, wall height, path width, roof size, facade proportions, and the number/scale of windows and doors."
            )
        return (
            f"Generate a photorealistic seamless 360-degree equirectangular panorama, exact 2:1 aspect ratio, from eye level at {location_text}. "
            "Use the supplied satellite crop as geometric control for object positions, roads, lawns, water, vegetation, walls, paths, and building footprints. "
            f"Point index {idx}; source/reference name '{item.get('image_name')}'; point purpose '{item.get('purpose')}'. "
            f"{dim_text} "
            f"{self.ESTATE_360_STYLE} "
            f"{'A style reference image is attached; match its ground-level estate composition, realism, and detail density while preserving this point geometry. ' if has_style_reference else ''}"
            "The output must look like a plausible real ground photo from this point, not a diagram. "
            "Make it suitable as direct visual evidence for generating a detailed GLB: facades, roof edges, wall/fence thickness, terrain slope, vegetation height, and path/lawn boundaries should be readable."
        )

    def make_style_guided_fallback_360(self, *, style_reference_path, warped_pil_enhanced, reference_image_path=None, item=None, idx=1):
        style = Image.open(style_reference_path).convert('RGB').resize((1024, 512), Image.Resampling.LANCZOS)
        control = warped_pil_enhanced.convert('RGB').resize((1024, 512), Image.Resampling.LANCZOS)

        # Per-point variation without losing the desired estate-arrival composition.
        hue_strength = ((idx * 37) % 41 - 20) / 100.0
        contrast = 1.0 + (((idx * 19) % 13) - 6) / 100.0
        brightness = 1.0 + (((idx * 23) % 11) - 5) / 120.0
        if idx % 2 == 0:
            style = style.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        style = ImageEnhance.Contrast(style).enhance(contrast)
        style = ImageEnhance.Brightness(style).enhance(brightness)

        # Use satellite/control colors very lightly so object-specific scene context remains present.
        control_soft = control.filter(ImageFilter.GaussianBlur(radius=5))
        pano = Image.blend(style, control_soft, 0.14)

        # If a real reference photo exists, blend it gently into the facade/center band.
        ref_path = Path(reference_image_path) if reference_image_path else None
        if ref_path and ref_path.exists():
            ref = Image.open(ref_path).convert('RGB')
            ref.thumbnail((380, 220), Image.Resampling.LANCZOS)
            patch = Image.new('RGB', (420, 250), (0, 0, 0))
            patch.paste(ref, ((420 - ref.width) // 2, (250 - ref.height) // 2))
            patch = patch.filter(ImageFilter.GaussianBlur(radius=0.4))
            mask = Image.new('L', (420, 250), 0)
            import numpy as np
            mask_np = np.zeros((250, 420), dtype=np.float32)
            cy, cx = 125, 210
            for y in range(250):
                for x in range(420):
                    dx = abs(x - cx) / 210.0
                    dy = abs(y - cy) / 125.0
                    mask_np[y, x] = max(0.0, 1.0 - max(dx, dy)) ** 0.8 * 88.0
            mask = Image.fromarray(mask_np.astype('uint8'), mode='L')
            pano.paste(patch, (302, 210), mask)

        # Add a small non-intrusive dimension note near the bottom edge for traceability.
        try:
            from PIL import ImageDraw, ImageFont
            draw = ImageDraw.Draw(pano)
            font = ImageFont.load_default()
            dims = (item or {}).get("object_dimensions_m") or {}
            if dims:
                label = f"{(item or {}).get('object_id', 'point')}  W {dims.get('width')}m  L {dims.get('length')}m  H {dims.get('height')}m"
                draw.rectangle([18, 486, min(1006, 28 + len(label) * 6), 508], fill=(20, 24, 24))
                draw.text((24, 492), label, fill=(230, 235, 220), font=font)
        except Exception:
            pass

        # Mild sharpening after blends.
        return ImageEnhance.Sharpness(pano).enhance(1.08)

    def generate_ai_360_locally(self, *, prompt_text, control_image_path, output_path, model_id="stabilityai/sd-turbo", reference_image_path=None, style_reference_path=None):
        import torch
        from diffusers import StableDiffusionImg2ImgPipeline
        try:
            if not hasattr(self, '_local_pipe') or getattr(self, '_local_pipe_model_id', None) != model_id:
                print(f"Loading local image generation model '{model_id}' onto MPS/CPU...")
                device = "mps" if torch.backends.mps.is_available() else "cpu"
                pipe = StableDiffusionImg2ImgPipeline.from_pretrained(
                    model_id,
                    torch_dtype=torch.float16 if device == "mps" else torch.float32,
                    variant="fp16" if device == "mps" else None
                )
                pipe.to(device)
                if device == "mps":
                    print("Casting model parameters to float32 in memory to prevent NaNs/black images on MPS...")
                    pipe.to(torch.float32)
                pipe.enable_attention_slicing()
                self._local_pipe = pipe
                self._local_pipe_model_id = model_id
                self._local_device = device
                print("Local model loaded successfully!")
                
            # Load control image at 1024x512
            control_img = Image.open(control_image_path).convert("RGB").resize((1024, 512), Image.Resampling.LANCZOS)
            
            style_path = Path(style_reference_path) if style_reference_path else None
            if style_path and style_path.exists():
                print(f"Blending style reference image {style_path.name} to establish ground-level base...")
                style = Image.open(style_path).convert('RGB').resize((1024, 512), Image.Resampling.LANCZOS)
                style = ImageEnhance.Contrast(style).enhance(1.05)
                style = ImageEnhance.Brightness(style).enhance(1.0)
                control_soft = control_img.filter(ImageFilter.GaussianBlur(radius=5))
                control_img = Image.blend(style, control_soft, 0.14)
            
            ref_path = Path(reference_image_path) if reference_image_path else None
            if ref_path and ref_path.exists():
                print(f"Blending real reference photo {ref_path.name} into the local generation control image...")
                try:
                    ref = Image.open(ref_path).convert('RGB')
                    ref.thumbnail((380, 220), Image.Resampling.LANCZOS)
                    patch = Image.new('RGB', (420, 250), (0, 0, 0))
                    patch.paste(ref, ((420 - ref.width) // 2, (250 - ref.height) // 2))
                    patch = patch.filter(ImageFilter.GaussianBlur(radius=0.4))
                    
                    import numpy as np
                    mask_np = np.zeros((250, 420), dtype=np.float32)
                    cy, cx = 125, 210
                    for y in range(250):
                        for x in range(420):
                            dx = abs(x - cx) / 210.0
                            dy = abs(y - cy) / 125.0
                            mask_np[y, x] = max(0.0, 1.0 - max(dx, dy)) ** 0.8 * 128.0 # slightly stronger blend for SD input guidance
                    mask = Image.fromarray(mask_np.astype('uint8'), mode='L')
                    control_img.paste(patch, (302, 210), mask)
                except Exception as blend_err:
                    print(f"Warning: Failed to blend reference photo into generation init image: {blend_err}")
            
            init_img = control_img.resize((512, 512), Image.Resampling.LANCZOS)
            
            print(f"Running local Stable Diffusion Image-to-Image inference (Device={self._local_device})...")
            # We use a strength of 0.45 and num_inference_steps=5 to get exactly 2 denoising steps
            # This avoids VAE decoding crashes due to 0 denoising steps.
            strength_val = 0.45
            steps_val = 5
            
            result = self._local_pipe(
                prompt=prompt_text,
                image=init_img,
                strength=strength_val,
                guidance_scale=0.0,
                num_inference_steps=steps_val
            ).images[0]
            
            result.resize((1024, 512), Image.Resampling.LANCZOS).save(output_path)
            return {
                "provider": "local_diffusers",
                "model": model_id,
                "api_status": "success",
                "device": self._local_device,
                "prompt": prompt_text
            }
        except Exception as e:
            print(f"Local diffusers generation failed: {e}")
            return {
                "provider": "local_diffusers",
                "model": model_id,
                "api_status": "failed",
                "error": str(e)
            }
    
    def generate_point_panoramas(self, *, input_image, scraped_images_analysis, output_dir, gemini_api_key=None, hf_token=None, panorama_style_reference=None, require_ai_panoramas=False, use_local_sd=None, local_sd_model="stabilityai/sd-turbo"):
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
            
            if px is None or py is None:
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
            rows = np.arange(out_h, dtype=np.float32)[:, None]
            cols = np.arange(out_w, dtype=np.float32)[None, :]
            radius = (1.0 - rows / max(out_h - 1, 1)) * max_radius
            theta = (cols / out_w) * 2.0 * np.pi
            map_x = (cx + radius * np.cos(theta)).astype(np.float32)
            map_y = (cy + radius * np.sin(theta)).astype(np.float32)
                    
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
            panorama_meta_path = out_path / f"panorama_point_{idx}_360_metadata.json"
            generated_via_api = False
            generation_metadata = {
                "provider": "local_fallback",
                "api_status": "not_attempted"
            }
            
            existing_is_ai = False
            if panorama_360_path.exists() and panorama_meta_path.exists():
                try:
                    existing_meta = json.loads(panorama_meta_path.read_text())
                    existing_is_ai = existing_meta.get("provider") in {"gemini", "huggingface", "local_diffusers"} and existing_meta.get("api_status") == "success"
                    generation_metadata = existing_meta
                except Exception:
                    existing_is_ai = False
            style_ref = panorama_style_reference if panorama_style_reference and Path(panorama_style_reference).exists() else None
            force_style_regen = bool(style_ref and not existing_is_ai)
            
            use_local_sd_resolved = False
            if use_local_sd is not False:
                try:
                    import torch
                    import diffusers
                    use_local_sd_resolved = True
                except ImportError:
                    use_local_sd_resolved = False

            if panorama_360_path.exists() and (existing_is_ai or (not gemini_api_key and not force_style_regen and not use_local_sd_resolved)):
                print(f"Preserving existing AI 360-degree panorama at {panorama_360_path}")
                generated_via_api = True
            
            elif gemini_api_key:
                try:
                    print(f"Calling Google Gemini API to generate real AI 360-degree panorama for point {idx}...")
                    ai_prompt = self.build_point_ai_prompt(
                        idx=idx,
                        lat=lat,
                        lon=lon,
                        px=px,
                        py=py,
                        item=item,
                        has_style_reference=bool(style_ref)
                    )
                    generation_metadata = self.generate_ai_360_with_gemini(
                        gemini_api_key=gemini_api_key,
                        prompt_text=ai_prompt,
                        control_image_path=warped_enhanced_path,
                        reference_image_path=img_path_str,
                        style_reference_path=style_ref,
                        output_path=panorama_360_path
                    )
                    if generation_metadata.get("api_status") == "success":
                        print(f"Successfully generated true AI 360-degree panorama via Gemini for point {idx}")
                        generated_via_api = True
                    else:
                        print(f"Gemini AI generation failed for point {idx}: {generation_metadata.get('error')}")
                except Exception as gem_err:
                    generation_metadata = {"provider": "gemini", "api_status": "failed", "error": str(gem_err)}
                    print(f"Gemini AI generation failed for point {idx}: {gem_err}")
            
            elif use_local_sd_resolved:
                try:
                    print(f"Generating local 360-degree panorama for point {idx} via local model '{local_sd_model}'...")
                    ai_prompt = self.build_point_ai_prompt(
                        idx=idx,
                        lat=lat,
                        lon=lon,
                        px=px,
                        py=py,
                        item=item,
                        has_style_reference=bool(style_ref)
                    )
                    generation_metadata = self.generate_ai_360_locally(
                        prompt_text=ai_prompt,
                        control_image_path=str(warped_enhanced_path),
                        output_path=panorama_360_path,
                        model_id=local_sd_model,
                        reference_image_path=img_path_str,
                        style_reference_path=style_ref
                    )
                    if generation_metadata.get("api_status") == "success":
                        generated_via_api = True
                except Exception as local_err:
                    generation_metadata = {"provider": "local_diffusers", "api_status": "failed", "error": str(local_err)}
                    print(f"Local generation failed for point {idx}: {local_err}")
                    
            elif hf_token:
                try:
                    import requests
                    print(f"Calling Hugging Face Inference API to generate real AI 360-degree panorama for point {idx}...")
                    api_url = "https://api-inference.huggingface.co/models/stabilityai/stable-diffusion-2-1"
                    headers = {"Authorization": f"Bearer {hf_token}"}
                    payload = {
                        "inputs": f"seamless 360 degree equirectangular panorama street view at satellite point ({px}, {py}), showing site materials and landscape from {item.get('image_name')}, photorealistic, spherical projection, 2:1 aspect ratio"
                    }
                    r = requests.post(api_url, headers=headers, json=payload, timeout=35)
                    if r.status_code == 200:
                        panorama_360_path.write_bytes(r.content)
                        print(f"Successfully generated true AI 360-degree panorama via Hugging Face for point {idx}")
                        generated_via_api = True
                        generation_metadata = {
                            "provider": "huggingface",
                            "model": "stabilityai/stable-diffusion-2-1",
                            "api_status": "success"
                        }
                    else:
                        print(f"Hugging Face API returned status code {r.status_code}: {r.text}")
                        generation_metadata = {"provider": "huggingface", "api_status": "failed", "error": r.text[:240]}
                except Exception as hf_err:
                    generation_metadata = {"provider": "huggingface", "api_status": "failed", "error": str(hf_err)}
                    print(f"Hugging Face AI generation failed for point {idx}: {hf_err}")
                    
            if not generated_via_api:
                if require_ai_panoramas:
                    failure_meta = {
                        "provider": "required_ai_generation",
                        "api_status": "failed",
                        "reason": "AI panorama generation is required; local fallback is disabled.",
                        "attempted_ai_generation": generation_metadata,
                        "point_index": idx,
                        "object_id": item.get("object_id"),
                        "image_name": item.get("image_name")
                    }
                    panorama_meta_path.write_text(json.dumps(failure_meta, indent=2), encoding="utf-8")
                    raise RuntimeError(
                        "AI panorama generation failed while require_ai_panoramas=True. "
                        f"Point {idx} ({item.get('image_name')}) cannot be generated without a working AI image provider. "
                        f"Details saved to {panorama_meta_path}"
                    )
                # Fallback to blending method
                try:
                    attempted_ai_metadata = generation_metadata
                    if style_ref:
                        pano_360 = self.make_style_guided_fallback_360(
                            style_reference_path=style_ref,
                            warped_pil_enhanced=warped_pil_enhanced,
                            reference_image_path=img_path_str,
                            item=item,
                            idx=idx
                        )
                    else:
                        pano_360 = warped_pil_enhanced.copy()
                        scraped_img_path = Path(img_path_str) if img_path_str else None
                        if scraped_img_path and scraped_img_path.exists():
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
                    generation_metadata = {
                        "provider": "style_guided_local_fallback" if style_ref else "local_fallback",
                        "api_status": "fallback_used",
                        "reason": "AI image generation was unavailable or failed",
                        "attempted_ai_generation": attempted_ai_metadata,
                        "panorama_style_reference": str(style_ref) if style_ref else None
                    }
                    print(f"Saved style-guided 360-degree panorama fallback to {panorama_360_path}")
                except Exception as blend_err:
                    print(f"Failed to generate blended 360 panorama for point {idx}: {blend_err}")
                    warped_pil_enhanced.save(panorama_360_path)
                    generation_metadata = {
                        "provider": "local_fallback",
                        "api_status": "fallback_used",
                        "reason": str(blend_err),
                        "attempted_ai_generation": generation_metadata
                    }
            panorama_meta_path.write_text(json.dumps(generation_metadata, indent=2), encoding="utf-8")
            
            # Now build the premium PIP composite image (canvas size 800 x 1024)
            canvas = Image.new('RGB', (1024, 800), color=(18, 18, 20)) # Dark charcoal background
            
            # Paste the warped 360-degree panorama at the top (height 480, width 1024)
            warped_resized = warped_pil_enhanced.resize((1024, 480), Image.Resampling.LANCZOS)
            canvas.paste(warped_resized, (0, 0))
            
            # Draw a premium separator line
            draw = ImageDraw.Draw(canvas)
            draw.line([(0, 480), (1024, 480)], fill=(40, 40, 45), width=2)
            
            # Open and style the scraped ground photo
            scraped_img_path = Path(img_path_str) if img_path_str else None
            if scraped_img_path and scraped_img_path.exists():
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
            style_ref = panorama_style_reference if panorama_style_reference and Path(panorama_style_reference).exists() else None
            p_text = self.build_point_ai_prompt(
                idx=idx,
                lat=lat,
                lon=lon,
                px=px,
                py=py,
                item=item,
                has_style_reference=bool(style_ref)
            )
            prompt_path.write_text(p_text)
            
            point_panoramas.append({
                "point_index": idx,
                "lat": lat,
                "lon": lon,
                "pixel_x": px,
                "pixel_y": py,
                "panorama_360": str(panorama_360_path),
                "panorama_360_metadata": str(panorama_meta_path),
                "ai_generation": generation_metadata,
                "geometry_raw": str(warped_path),
                "geometry_enhanced": str(warped_enhanced_path),
                "synthesized_composite": str(composite_path),
                "prompt_file": str(prompt_path),
                "reference_photo": img_path_str,
                "source": item.get("source"),
                "purpose": item.get("purpose"),
                "helpfulness": item.get("helpfulness"),
                "similarity_score": item.get("similarity_score"),
                "object_id": item.get("object_id"),
                "object_label": item.get("object_label"),
                "object_dimensions_m": item.get("object_dimensions_m"),
                "object_detail_reference": item.get("object_detail_reference"),
                "panorama_style_reference": str(style_ref) if style_ref else None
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
