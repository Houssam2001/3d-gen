from __future__ import annotations
from dataclasses import dataclass, asdict, field
from pathlib import Path
import subprocess, cv2, numpy as np, math
import warnings
import json, base64
from PIL import Image, ImageDraw
from skimage import measure, morphology
from utils import ensure_dir, save_json

@dataclass
class SceneObject:
    object_id:str; label:str; bbox_px:list[int]; contour_px:list[list[int]]; area_px:float; width_m:float; length_m:float; height_m:float; heat_score:float; depth_score:float; confidence:float; method:str; details:dict=field(default_factory=dict)
    def to_dict(self):
        d=asdict(self)
        for k in ['area_px','width_m','length_m','height_m','heat_score','depth_score','confidence']: d[k]=round(float(d[k]),4)
        return d

class DepthHeatObjectModel:
    def run(self, *, image_path, output_dir, metres_per_pixel_x, metres_per_pixel_y, lat=None, lon=None, area_width_m=None, area_height_m=None, osm_buildings=None, monodepth_repo=None, external_depth_map=None, default_building_height_m=9.0, ai_object_detector='auto', gemini_api_key=None, use_sat2city=False, use_ssrecon=False, building_source="auto"):
        self.building_source = building_source
        out=ensure_dir(output_dir); depth_path=out/'depth_map.png'
        if external_depth_map and Path(external_depth_map).exists(): Image.open(external_depth_map).convert('L').save(depth_path); depth_method='external_depth_map'
        elif monodepth_repo:
            made=self.try_monodepth(image_path=image_path, repo_path=monodepth_repo, output_dir=str(out/'monodepth'))
            if made and Path(made).exists(): Image.open(made).convert('L').save(depth_path); depth_method='monodepth_satellite_toolbox'
            else: self.create_pseudo_depth(image_path,str(depth_path)); depth_method='heuristic_pseudo_depth'
        else: self.create_pseudo_depth(image_path,str(depth_path)); depth_method='heuristic_pseudo_depth'
        masks=self.segment_multiclass(image_path)
        if depth_method == 'heuristic_pseudo_depth':
            self.refine_depth_with_scene_masks(image_path=image_path, masks=masks, output_path=str(depth_path))

        # SSRecon (IEEE 11493928): Step-Segmented Gradient-Guided Depth Completion
        if use_ssrecon and Path(depth_path).exists():
            self.apply_step_segmented_gradient_guidance(image_path=image_path, depth_path=str(depth_path), masks=masks)
            depth_method += '+procedural_edge_filter'

        # Sat2City (arXiv:2507.04403): Cascaded VAE Elevation / Height Map Grid Generation
        cascaded_height_path = cascaded_npy_path = None
        if use_sat2city:
            cascaded_height_path = out/'height_map_cascaded.png'
            cascaded_npy_path = out/'height_map_cascaded.npy'
            cascaded_data = self.generate_cascaded_height_map(image_path=image_path, depth_path=str(depth_path), masks=masks, metres_per_pixel_x=metres_per_pixel_x, metres_per_pixel_y=metres_per_pixel_y, default_building_height_m=default_building_height_m)
            cv2.imwrite(str(cascaded_height_path), (cv2.normalize(cascaded_data, None, 0, 255, cv2.NORM_MINMAX)).astype(np.uint8))
            np.save(str(cascaded_npy_path), cascaded_data)

        heat_path=out/'heat_map.png'; self.create_heat_map(masks=masks, depth_path=str(depth_path), output_path=str(heat_path))
        ai_detections = self.detect_objects_with_internet_ai(
            image_path=image_path,
            detector=ai_object_detector,
            gemini_api_key=gemini_api_key
        )
        objects=self.extract_objects(image_path=image_path, masks=masks, depth_path=str(depth_path), metres_per_pixel_x=metres_per_pixel_x, metres_per_pixel_y=metres_per_pixel_y, default_building_height_m=default_building_height_m, lat=lat, lon=lon, area_width_m=area_width_m, area_height_m=area_height_m, osm_buildings=osm_buildings, ai_detections=ai_detections)
        preview=out/'segmentation_preview.png'; self.save_preview(image_path,objects,str(preview))
        dim_map_path = out/'panorama_dimensions.png'; self.save_dimension_map(image_path,objects,str(dim_map_path))
        obj_json=out/'objects.json'; dim_json=out/'dimensions.json'
        save_json(obj_json, {'objects':[o.to_dict() for o in objects], 'ai_detections':ai_detections, 'depth_method':depth_method, 'sat2city_cascaded_height':str(cascaded_height_path) if cascaded_height_path else None})
        save_json(dim_json, {'objects':[o.to_dict() for o in objects], 'ai_detections':ai_detections, 'depth_method':depth_method, 'sat2city_cascaded_height':str(cascaded_height_path) if cascaded_height_path else None})
        return {'objects':[o.to_dict() for o in objects], 'ai_detections':ai_detections, 'objects_json':str(obj_json), 'dimensions_json':str(dim_json), 'depth_map':str(depth_path), 'heat_map':str(heat_path), 'cascaded_height_map':str(cascaded_height_path) if cascaded_height_path else None, 'cascaded_height_npy':str(cascaded_npy_path) if cascaded_npy_path else None, 'segmentation_preview':str(preview), 'panorama_dimensions':str(dim_map_path), 'depth_method':depth_method}

    def detect_objects_with_internet_ai(self, *, image_path, detector='auto', gemini_api_key=None):
        if detector == 'none':
            return []
        if detector in ('auto', 'gemini') and gemini_api_key:
            return self.detect_objects_with_gemini(image_path=image_path, gemini_api_key=gemini_api_key)
        if detector != 'none':
            print("AI object detector requested, but no supported API key was provided. Falling back to local OSM/segmentation.")
        return []

    def detect_objects_with_gemini(self, *, image_path, gemini_api_key):
        try:
            import requests
            img = Image.open(image_path).convert('RGB')
            width, height = img.size
            img_bytes = Path(image_path).read_bytes()
            mime = "image/png" if str(image_path).lower().endswith(".png") else "image/jpeg"
            prompt = (
                "You are an expert satellite-image object detector for 3D reconstruction. "
                f"The image size is width={width}, height={height} pixels. "
                "Detect visible constructed objects that should become 3D geometry: buildings, houses, outbuildings, barns, towers, walls, greenhouses, bridges, large paved courts, and other man-made structures. "
                "Return ONLY valid JSON with key 'objects'. Each object must have: "
                "label, bbox_px [x,y,w,h] in pixel coordinates, confidence 0..1, height_hint_m if inferable else null, notes. "
                "Do not include trees, shadows, labels, roads, water, or tiny ambiguous objects unless they are clearly man-made 3D structures."
            )
            payload = {
                "contents": [{
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": mime, "data": base64.b64encode(img_bytes).decode("utf-8")}}
                    ]
                }],
                "generationConfig": {"temperature": 0.1, "response_mime_type": "application/json"}
            }
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_api_key}"
            r = requests.post(url, json=payload, timeout=45)
            if r.status_code != 200:
                print(f"Gemini object detection failed with status {r.status_code}: {r.text[:300]}")
                return []
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            text = text.replace("```json", "").replace("```", "").strip()
            data = json.loads(text)
            detections = []
            for raw in data.get("objects", []):
                bbox = raw.get("bbox_px")
                if not bbox or len(bbox) != 4:
                    continue
                x, y, w, h = [float(v) for v in bbox]
                # Accept normalized boxes too, just in case the model returns 0..1.
                if max(abs(x), abs(y), abs(w), abs(h)) <= 1.5:
                    x, w = x * width, w * width
                    y, h = y * height, h * height
                x = max(0, min(width - 1, int(round(x))))
                y = max(0, min(height - 1, int(round(y))))
                w = max(1, min(width - x, int(round(w))))
                h = max(1, min(height - y, int(round(h))))
                if w * h < 80:
                    continue
                detections.append({
                    "label": str(raw.get("label", "structure")).lower(),
                    "bbox_px": [x, y, w, h],
                    "confidence": float(raw.get("confidence", 0.75) or 0.75),
                    "height_hint_m": raw.get("height_hint_m"),
                    "notes": raw.get("notes"),
                    "method": "AI_vision_gemini_object_detection"
                })
            print(f"Gemini AI detected {len(detections)} satellite objects.")
            return detections
        except Exception as exc:
            print(f"Gemini AI object detection failed: {exc}")
            return []

    def segment_multiclass(self, image_path):
        bgr=cv2.imread(image_path); hsv=cv2.cvtColor(bgr,cv2.COLOR_BGR2HSV); gray=cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY); rgb=cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB)
        H,S,V=cv2.split(hsv); r=rgb[:,:,0].astype(np.float32); g=rgb[:,:,1].astype(np.float32); b=rgb[:,:,2].astype(np.float32)
        exg=2*g-r-b; veg=(exg>25)&(g>65); water=((b>g+5)&(b>r+5)&(V<120))|((V<55)&(S>25)); road=((S<55)&(V>105)&(~veg)&(~water))
        edges=cv2.dilate(cv2.Canny(gray,50,150), np.ones((3,3),np.uint8), iterations=1)>0
        beige=((r>100)&(g>85)&(b>65)&(np.abs(r-g)<45)&(r>=b)); gray_roof=((S<75)&(V>70)&(V<210)); brown_roof=((r>g+5)&(g>=b-10)&(r>80)&(V>70))
        white_text=(S<35)&(V>210); building=(beige|gray_roof|brown_roof|edges)&(~veg)&(~water)&(~white_text)
        masks={}
        for name,raw in {'building':building,'road':road,'vegetation':veg,'water':water}.items():
            m=(raw.astype(np.uint8)*255)
            if name=='building':
                # Stronger morphological closing to consolidate fragments, then opening to remove noise
                m=cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((7,7),np.uint8),iterations=2)
                m=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((5,5),np.uint8),iterations=2)
            else:
                m=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((3,3),np.uint8),iterations=1)
            masks[name]=m>0
        return masks

    def create_pseudo_depth(self, image_path, output_path):
        img=cv2.imread(image_path); gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY); blur=cv2.GaussianBlur(gray,(0,0),9)
        detail=cv2.absdiff(gray,blur); dark=255-gray; depth=cv2.normalize((0.55*detail+0.45*dark).astype(np.float32),None,0,255,cv2.NORM_MINMAX); cv2.imwrite(output_path, depth.astype(np.uint8))

    def refine_depth_with_scene_masks(self, *, image_path, masks, output_path):
        img = cv2.imread(image_path)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        _, s, v = cv2.split(hsv)
        s = s.astype(np.float32) / 255.0
        v = v.astype(np.float32) / 255.0

        blur = cv2.GaussianBlur(gray, (0, 0), 7)
        detail = cv2.normalize(np.abs(gray - blur), None, 0, 1, cv2.NORM_MINMAX)
        shadow = np.clip(1.0 - v, 0, 1)
        building_dist = cv2.distanceTransform((masks['building'].astype(np.uint8) * 255), cv2.DIST_L2, 5)
        if building_dist.max() > 0:
            building_dist = building_dist / building_dist.max()
        veg_dist = cv2.distanceTransform((masks['vegetation'].astype(np.uint8) * 255), cv2.DIST_L2, 5)
        if veg_dist.max() > 0:
            veg_dist = veg_dist / veg_dist.max()

        depth = (
            detail * 0.28
            + shadow * 0.22
            + building_dist * 0.28
            + veg_dist * 0.12
            + masks['building'].astype(np.float32) * 0.34
            + masks['vegetation'].astype(np.float32) * 0.10
            - masks['road'].astype(np.float32) * 0.08
            - masks['water'].astype(np.float32) * 0.14
            + s * 0.06
        )
        depth = cv2.GaussianBlur(depth, (0, 0), 2)
        depth = cv2.normalize(depth, None, 0, 255, cv2.NORM_MINMAX)
        cv2.imwrite(output_path, depth.astype(np.uint8))

    def apply_step_segmented_gradient_guidance(self, *, image_path, depth_path, masks):
        """
        SSRecon (IEEE JSTARS 2026 / 11493928): Step-Segmented Gradient-Guided Depth Guidance.
        Enforces sharp depth discontinuities at building boundaries and smooth depth continuity
        along roof planes and ground surfaces.
        """
        try:
            img = cv2.imread(image_path)
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
            depth = cv2.imread(depth_path, cv2.IMREAD_GRAYSCALE).astype(np.float32) / 255.0

            # Compute image structural gradients
            gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
            gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
            grad_mag = np.sqrt(gx**2 + gy**2)
            grad_norm = cv2.normalize(grad_mag, None, 0, 1, cv2.NORM_MINMAX)

            # Step-segmented edge mask (high gradient = sharp step)
            edge_mask = grad_norm > 0.18
            building_mask = masks.get('building', np.zeros_like(gray, dtype=bool))

            # Bilateral filter for flat regions (preserves edges while smoothing interiors)
            depth_smooth = cv2.bilateralFilter((depth * 255.0).astype(np.uint8), d=7, sigmaColor=35, sigmaSpace=9).astype(np.float32) / 255.0

            # Morphological gradient to enhance depth step at building walls
            bld_u8 = (building_mask.astype(np.uint8) * 255)
            boundary = cv2.morphologyEx(bld_u8, cv2.MORPH_GRADIENT, np.ones((5, 5), np.uint8)) > 0

            guided_depth = np.where(boundary, depth * 1.15, depth_smooth)
            guided_depth = np.clip(guided_depth, 0.0, 1.0)

            # Normalize and save back
            final_depth = (guided_depth * 255.0).astype(np.uint8)
            cv2.imwrite(depth_path, final_depth)
            print("Applied procedural edge filter inspired by SSRecon (no diffusion model).")
        except Exception as err:
            print(f"SSRecon gradient guidance warning: {err}")

    def generate_cascaded_height_map(self, *, image_path, depth_path, masks, metres_per_pixel_x, metres_per_pixel_y, default_building_height_m=9.0):
        """
        Sat2City (arXiv:2507.04403): Cascaded VAE Elevation Grid Generator.
        Progressively computes a multi-stage metric height map H(x,y):
        - Stage 1: Low-frequency base terrain elevation
        - Stage 2: Building structural height offsets
        - Stage 3: Multi-scale roof elevation grid (gables, ridges, roof terraces)
        """
        try:
            depth = cv2.imread(depth_path, cv2.IMREAD_GRAYSCALE).astype(np.float32) / 255.0
            bld_mask = masks.get('building', np.zeros_like(depth, dtype=bool)).astype(np.float32)
            veg_mask = masks.get('vegetation', np.zeros_like(depth, dtype=bool)).astype(np.float32)
            water_mask = masks.get('water', np.zeros_like(depth, dtype=bool)).astype(np.float32)

            # Stage 1: Base terrain elevation (smooth low-pass + ground offset)
            terrain_base = cv2.GaussianBlur(depth * (1.0 - bld_mask), (21, 21), 0) * 2.5
            terrain_base = np.where(water_mask > 0, 0.0, terrain_base)

            # Stage 2: Building structural height map (in metric meters)
            bld_height_m = bld_mask * default_building_height_m * (0.65 + 0.35 * depth)

            # Stage 3: Roof detail elevation offsets (multi-scale top-hat transform for ridges/gables)
            kernel_small = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
            kernel_large = cv2.getStructuringElement(cv2.MORPH_RECT, (11, 11))
            top_hat = cv2.morphologyEx((depth * 255).astype(np.uint8), cv2.MORPH_TOPHAT, kernel_small).astype(np.float32) / 255.0
            top_hat_large = cv2.morphologyEx((depth * 255).astype(np.uint8), cv2.MORPH_TOPHAT, kernel_large).astype(np.float32) / 255.0

            roof_details_m = bld_mask * (top_hat * 2.5 + top_hat_large * 1.5)
            tree_heights_m = veg_mask * 4.5 * depth

            # Fuse cascaded height grid (units: meters above ground)
            cascaded_height_m = terrain_base + bld_height_m + roof_details_m + tree_heights_m
            print("Generated procedural height map inspired by Sat2City (no trained model).")
            return cascaded_height_m.astype(np.float32)
        except Exception as err:
            print(f"Sat2City cascaded height map generation warning: {err}")
            # Fallback
            depth = cv2.imread(depth_path, cv2.IMREAD_GRAYSCALE).astype(np.float32) / 255.0
            return depth * default_building_height_m

    def create_heat_map(self, *, masks, depth_path, output_path):
        depth=np.array(Image.open(depth_path).convert('L')).astype(np.float32)/255.0
        building=masks['building'].astype(np.float32)
        road=masks['road'].astype(np.float32)
        veg=masks['vegetation'].astype(np.float32)
        water=masks['water'].astype(np.float32)
        edges=cv2.Canny((depth*255).astype(np.uint8),40,120).astype(np.float32)/255.0
        heat=(building*0.48)+(road*0.16)+(veg*0.10)+(water*0.06)+(depth*0.42)+(edges*0.12)
        heat=cv2.GaussianBlur(heat,(0,0),2.2)
        colored=cv2.applyColorMap((np.clip(heat,0,1)*255).astype(np.uint8), cv2.COLORMAP_TURBO)
        cv2.imwrite(output_path,colored)

    def merge_adjacent_buildings(self, building_mask):
        """
        Merge adjacent/overlapping building fragments by dilating, relabeling,
        then eroding back. This consolidates fragments of the same building.
        """
        mask_u8 = building_mask.astype(np.uint8) * 255
        # Dilate to bridge small gaps between building fragments
        dilated = cv2.morphologyEx(mask_u8, cv2.MORPH_DILATE, np.ones((9, 9), np.uint8), iterations=2)
        # Erode back to roughly original size
        merged = cv2.morphologyEx(dilated, cv2.MORPH_ERODE, np.ones((9, 9), np.uint8), iterations=2)
        # Intersect with original to avoid expanding into non-building areas
        result = (merged > 0) & building_mask
        return result

    def compute_contour_clean(self, obj_mask, bbox, area_px):
        """
        Produce clean architectural contours:
        - Small buildings (< 2000px): use minimum area rectangle (cleanest)
        - Medium buildings (< 8000px): use convex hull
        - Large buildings: use simplified contour with stronger epsilon
        """
        minr, minc, maxr, maxc = bbox
        w = maxc - minc
        h = maxr - minr

        contours, _ = cv2.findContours(
            (obj_mask.astype(np.uint8) * 255), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        if not contours:
            return [[int(minc), int(minr)], [int(maxc), int(minr)],
                    [int(maxc), int(maxr)], [int(minc), int(maxr)]]

        c = max(contours, key=cv2.contourArea)

        if area_px < 2000:
            # Use minimum area bounding rectangle for clean rectangular shapes
            rect = cv2.minAreaRect(c)
            box = cv2.boxPoints(rect)
            box = np.intp(box)
            return [[int(p[0]), int(p[1])] for p in box]
        elif area_px < 8000:
            # Use convex hull for medium buildings — removes concavities/noise
            hull = cv2.convexHull(c)
            # Simplify the hull to 4-8 points
            eps = 0.04 * cv2.arcLength(hull, True)
            approx = cv2.approxPolyDP(hull, eps, True)
            pts = [[int(p[0][0]), int(p[0][1])] for p in approx[:12]]
            if len(pts) >= 3:
                return pts
            return [[int(minc), int(minr)], [int(maxc), int(minr)],
                    [int(maxc), int(maxr)], [int(minc), int(maxr)]]
        else:
            # Large buildings: use stronger Douglas-Peucker simplification
            eps = 0.035 * cv2.arcLength(c, True)
            approx = cv2.approxPolyDP(c, eps, True)
            pts = [[int(p[0][0]), int(p[0][1])] for p in approx[:20]]
            if len(pts) >= 3:
                return pts
            # Fallback to convex hull
            hull = cv2.convexHull(c)
            eps2 = 0.04 * cv2.arcLength(hull, True)
            approx2 = cv2.approxPolyDP(hull, eps2, True)
            pts2 = [[int(p[0][0]), int(p[0][1])] for p in approx2[:16]]
            if len(pts2) >= 3:
                return pts2
            return [[int(minc), int(minr)], [int(maxc), int(minr)],
                    [int(maxc), int(maxr)], [int(minc), int(maxr)]]

    def estimate_height_from_area(self, area_px, depth_score, default_height_m):
        """
        Estimate building height using area and depth score.
        Larger buildings tend to be taller; depth score modulates.
        Clamp between 3m and 25m for residential/suburban scenes.
        """
        # Base height from depth
        base = default_height_m * (0.65 + depth_score * 0.85)

        # Area-based scaling: large footprint buildings are likely taller
        if area_px > 15000:
            area_factor = 1.3  # Large building (e.g., main estate, warehouse)
        elif area_px > 5000:
            area_factor = 1.15  # Medium building
        elif area_px > 2000:
            area_factor = 1.0  # Standard building
        else:
            area_factor = 0.8  # Small structure (shed, outbuilding)

        height = base * area_factor
        # Clamp to realistic range
        return max(3.0, min(25.0, height))

    def object_center_px(self, obj):
        x, y, w, h = obj.bbox_px
        return x + w / 2.0, y + h / 2.0

    def metric_dimensions_from_contour(self, contour_px, bbox_px, metres_per_pixel_x, metres_per_pixel_y):
        x, y, w, h = bbox_px
        fallback_w = max(0.05, float(w) * metres_per_pixel_x)
        fallback_l = max(0.05, float(h) * metres_per_pixel_y)
        if not contour_px or len(contour_px) < 3:
            return fallback_w, fallback_l, 0.0
        pts = np.array(contour_px, dtype=np.float32)
        if len(pts) < 3:
            return fallback_w, fallback_l, 0.0
        metric_pts = np.column_stack((pts[:, 0] * metres_per_pixel_x, pts[:, 1] * metres_per_pixel_y)).astype(np.float32)
        rect = cv2.minAreaRect(metric_pts)
        (rw, rh) = rect[1]
        if rw <= 0 or rh <= 0:
            return fallback_w, fallback_l, float(rect[2])
        width_m = float(min(rw, rh))
        length_m = float(max(rw, rh))
        return max(0.05, width_m), max(0.05, length_m), float(rect[2])

    def contour_area_m2(self, contour_px, metres_per_pixel_x, metres_per_pixel_y):
        if not contour_px or len(contour_px) < 3:
            return 0.0
        pts = np.array(contour_px, dtype=np.float32)
        metric_pts = np.column_stack((pts[:, 0] * metres_per_pixel_x, pts[:, 1] * metres_per_pixel_y)).astype(np.float32)
        return abs(float(cv2.contourArea(metric_pts)))

    def enrich_objects(self, *, objects, image_shape, metres_per_pixel_x, metres_per_pixel_y, lat=None, lon=None, area_width_m=None, area_height_m=None, ai_detections=None):
        img_h, img_w = image_shape
        detections = ai_detections or []
        for obj in objects:
            x, y, w, h = obj.bbox_px
            cx = x + w / 2.0
            cy = y + h / 2.0
            scene_x = None
            scene_y = None
            obj_lat = None
            obj_lon = None
            if area_width_m is not None and area_height_m is not None:
                scene_x = (cx / max(img_w, 1) - 0.5) * area_width_m
                scene_y = (0.5 - cy / max(img_h, 1)) * area_height_m
                if lat is not None and lon is not None:
                    obj_lat = lat + scene_y / 111320.0
                    obj_lon = lon + scene_x / (111320.0 * math.cos(math.radians(lat)))

            contour_w, contour_l, orientation_deg = self.metric_dimensions_from_contour(
                obj.contour_px, obj.bbox_px, metres_per_pixel_x, metres_per_pixel_y
            )
            obj.width_m = contour_w
            obj.length_m = contour_l
            footprint_area_m2 = self.contour_area_m2(obj.contour_px, metres_per_pixel_x, metres_per_pixel_y)
            if footprint_area_m2 <= 0:
                footprint_area_m2 = obj.width_m * obj.length_m

            holes = obj.details.get('footprint_holes_px', [])
            for hole in holes:
                footprint_area_m2 -= self.contour_area_m2(hole, metres_per_pixel_x, metres_per_pixel_y)
            obj.details.setdefault('height_source', 'image_heuristic' if 'segmentation' in obj.method else 'provider_inference')
            obj.details.setdefault('height_is_measured', False)
            evidence = []
            method_tokens = str(obj.method).split('+')
            for method in method_tokens:
                evidence.append({"type": method.strip(), "confidence": round(float(obj.confidence), 4)})

            best_ai = None
            best_iou = 0.0
            for det in detections:
                iou = self.bbox_iou(obj.bbox_px, det.get('bbox_px', [0, 0, 0, 0]))
                if iou > best_iou:
                    best_iou = iou
                    best_ai = det
            if best_ai and best_iou > 0.08:
                evidence.append({
                    "type": "ai_detection_match",
                    "label": best_ai.get("label"),
                    "confidence": round(float(best_ai.get("confidence", 0.0) or 0.0), 4),
                    "iou": round(best_iou, 4),
                    "height_hint_m": best_ai.get("height_hint_m"),
                    "notes": best_ai.get("notes")
                })

            floors_est = max(1, int(round(max(float(obj.height_m), 2.5) / 3.0)))
            roof_style_hint = "flat" if footprint_area_m2 > 320 else "pitched_or_gabled"
            detail_level = "high" if obj.confidence >= 0.82 else ("medium" if obj.confidence >= 0.62 else "low")

            obj.details.update({
                "center_px": [round(cx, 2), round(cy, 2)],
                "center_scene_m": [round(scene_x, 4), round(scene_y, 4)] if scene_x is not None else None,
                "center_geo": {"lat": round(obj_lat, 8), "lon": round(obj_lon, 8)} if obj_lat is not None and obj_lon is not None else None,
                "bbox_size_px": {"width": int(w), "height": int(h)},
                "metric_bbox_m": {
                    "width": round(float(w) * metres_per_pixel_x, 4),
                    "length": round(float(h) * metres_per_pixel_y, 4)
                },
                "oriented_footprint_m": {
                    "width": round(obj.width_m, 4),
                    "length": round(obj.length_m, 4),
                    "area_m2": round(footprint_area_m2, 4),
                    "orientation_deg": round(orientation_deg, 3)
                },
                "volume_estimate_m3": round(footprint_area_m2 * float(obj.height_m), 4),
                "floors_estimate": floors_est,
                "roof_style_hint": roof_style_hint,
                "detail_level": detail_level,
                "evidence": evidence,
                "dimension_confidence": round(min(1.0, float(obj.confidence) * (0.75 + min(obj.area_px / 10000.0, 0.25))), 4)
            })
        return objects

    def bbox_iou(self, a, b):
        try:
            ax, ay, aw, ah = [float(v) for v in a]
            bx, by, bw, bh = [float(v) for v in b]
        except Exception:
            return 0.0
        ax2, ay2 = ax + aw, ay + ah
        bx2, by2 = bx + bw, by + bh
        ix1, iy1 = max(ax, bx), max(ay, by)
        ix2, iy2 = min(ax2, bx2), min(ay2, by2)
        iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
        inter = iw * ih
        union = max(aw * ah + bw * bh - inter, 1e-9)
        return inter / union

    def parse_osm_height(self, building, fallback_height):
        import re
        h_val = building.get('height')
        if h_val:
            text = str(h_val).lower().strip()
            match = re.fullmatch(r"([0-9]+(?:[.,][0-9]+)?)\s*(m|metres?|meters?|ft|feet|')?", text)
            if match:
                height = float(match.group(1).replace(',', '.'))
                if match.group(2) in {'ft','feet',"'"}: height *= 0.3048
                if math.isfinite(height) and 0 < height <= 2000: return height
        try:
            levels = float(building.get('building_levels'))
            if math.isfinite(levels) and 0 < levels <= 600: return levels * 3.0
        except (ValueError,TypeError): pass
        return fallback_height

    def add_osm_fallback_objects(self, *, objects, osm_buildings, image_shape, lat, lon, area_width_m, area_height_m, metres_per_pixel_x, metres_per_pixel_y, depth, default_building_height_m):
        from building_footprints import mapped_objects
        return objects + mapped_objects(self, SceneObject, buildings=osm_buildings,
            image_shape=image_shape,lat=lat,lon=lon,area_width_m=area_width_m,area_height_m=area_height_m,
            metres_per_pixel_x=metres_per_pixel_x,metres_per_pixel_y=metres_per_pixel_y,
            depth=depth,default_height=default_building_height_m)


    def _refine_contour_from_bbox(self, img_bgr, bbox_px, masks):
        x, y, w, h = bbox_px
        x2, y2 = x + w, y + h
        if img_bgr is None:
            return [[x, y], [x2, y], [x2, y2], [x, y2]]

        try:
            # If building mask already has pixels in this area, try using it
            crop_mask = masks['building'][y:y2, x:x2]
            if np.sum(crop_mask) > 10:
                contours, _ = cv2.findContours(
                    (crop_mask.astype(np.uint8) * 255), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
                )
                if contours:
                    c = max(contours, key=cv2.contourArea)
                    pts = [[int(p[0][0] + x), int(p[0][1] + y)] for p in c]
                    if len(pts) >= 3:
                        return pts
        except Exception:
            pass

        # Fallback to local Otsu thresholding on crop
        try:
            crop_img = img_bgr[y:y2, x:x2]
            if crop_img.size > 0:
                gray = cv2.cvtColor(crop_img, cv2.COLOR_BGR2GRAY)
                _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                thresh = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, np.ones((3,3), np.uint8))
                contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                if contours:
                    c = max(contours, key=cv2.contourArea)
                    pts = [[int(p[0][0] + x), int(p[0][1] + y)] for p in c]
                    if len(pts) >= 3:
                        return pts
        except Exception:
            pass

        return [[x, y], [x2, y], [x2, y2], [x, y2]]

    def add_ai_detection_objects(self, *, objects, ai_detections, image_shape, metres_per_pixel_x, metres_per_pixel_y, depth, default_building_height_m, image_path, masks):
        if not ai_detections:
            return objects
        img_h, img_w = image_shape
        existing_centers = [self.object_center_px(o) for o in objects]
        allowed = {'building', 'house', 'outbuilding', 'barn', 'structure', 'tower', 'greenhouse', 'bridge', 'wall', 'roof', 'pavilion', 'shed'}

        for det in ai_detections:
            label = str(det.get('label', 'structure')).lower()
            if not any(token in label for token in allowed):
                continue
            x, y, w, h = [int(v) for v in det.get('bbox_px', [0, 0, 0, 0])]
            x = max(0, min(img_w - 1, x))
            y = max(0, min(img_h - 1, y))
            w = max(1, min(img_w - x, w))
            h = max(1, min(img_h - y, h))
            if w < 8 or h < 8 or w * h < 140:
                continue
            cx = x + w / 2.0
            cy = y + h / 2.0
            duplicate = False
            for ex, ey in existing_centers:
                if math.sqrt((cx - ex) ** 2 + (cy - ey) ** 2) < max(18.0, min(w, h) * 0.75):
                    duplicate = True
                    break
            if duplicate:
                best_idx = None
                best_iou = 0.0
                for idx, obj in enumerate(objects):
                    iou = self.bbox_iou(obj.bbox_px, [x, y, w, h])
                    if iou > best_iou:
                        best_iou = iou
                        best_idx = idx
                if best_idx is not None:
                    obj = objects[best_idx]
                    obj.confidence = max(float(obj.confidence), max(0.35, min(0.98, float(det.get('confidence', 0.75) or 0.75))))
                    if 'AI_vision_object_detection' not in obj.method and 'AI_vision_gemini_object_detection' not in obj.method:
                        obj.method = f"{obj.method}+{det.get('method', 'AI_vision_object_detection')}"
                    obj.details.setdefault('merged_ai_detections', []).append({
                        "label": label,
                        "bbox_px": [x, y, w, h],
                        "confidence": float(det.get('confidence', 0.75) or 0.75),
                        "height_hint_m": det.get('height_hint_m'),
                        "notes": det.get('notes'),
                        "iou": round(best_iou, 4)
                    })
                    height_hint = det.get('height_hint_m')
                    if height_hint is not None:
                        try:
                            obj.height_m = max(float(obj.height_m), max(2.5, min(80.0, float(height_hint))))
                        except (TypeError, ValueError):
                            pass
                continue

            x2 = x + w
            y2 = y + h
            mask = np.zeros((img_h, img_w), dtype=np.uint8)
            mask[y:y2, x:x2] = 1
            ds = float(np.mean(depth[mask > 0])) if np.any(mask) else 0.45
            height_hint = det.get('height_hint_m')
            height_m = None
            if height_hint is not None:
                try:
                    height_m = max(2.5, min(80.0, float(height_hint)))
                except (TypeError, ValueError):
                    height_m = None
            if height_m is None:
                height_m = self.estimate_height_from_area(w * h, ds, default_building_height_m)
            conf = max(0.35, min(0.98, float(det.get('confidence', 0.75) or 0.75)))
            img_bgr = cv2.imread(image_path)
            refined = self._refine_contour_from_bbox(img_bgr, [x, y, w, h], masks)
            ref_mask = np.zeros(image_shape, dtype=np.uint8)
            cv2.fillPoly(ref_mask, [np.array(refined, dtype=np.int32)], 1)
            contour = self.compute_contour_clean(ref_mask > 0, [y, x, y2, x2], w * h)

            objects.append(SceneObject(
                f'building_{len(objects)+1:03d}',
                'building' if label in {'house', 'barn', 'outbuilding', 'shed', 'roof'} else label,
                [int(x), int(y), int(w), int(h)],
                contour,
                float(w * h),
                w * metres_per_pixel_x,
                h * metres_per_pixel_y,
                height_m,
                min(1.0, 0.62 + ds * 0.34),
                ds,
                conf,
                det.get('method', 'AI_vision_object_detection')
            ))
            existing_centers.append((cx, cy))
        return objects

    def extract_objects(self, *, image_path, masks, depth_path, metres_per_pixel_x, metres_per_pixel_y, default_building_height_m, lat=None, lon=None, area_width_m=None, area_height_m=None, osm_buildings=None, ai_detections=None):
        depth=np.array(Image.open(depth_path).convert('L')).astype(np.float32)/255.0
        image_shape = masks['building'].shape

        osm_objects = self.add_osm_fallback_objects(
            objects=[],
            osm_buildings=osm_buildings,
            image_shape=image_shape,
            lat=lat,
            lon=lon,
            area_width_m=area_width_m,
            area_height_m=area_height_m,
            metres_per_pixel_x=metres_per_pixel_x,
            metres_per_pixel_y=metres_per_pixel_y,
            depth=depth,
            default_building_height_m=default_building_height_m
        )
        source_mode = getattr(self, 'building_source', 'auto')
        if source_mode == 'heuristic':
            osm_objects = []
        if source_mode == 'osm' or (source_mode == 'auto' and osm_objects):
            objects = self.enrich_objects(objects=osm_objects,image_shape=image_shape,
                metres_per_pixel_x=metres_per_pixel_x,metres_per_pixel_y=metres_per_pixel_y,
                lat=lat,lon=lon,area_width_m=area_width_m,area_height_m=area_height_m)
            return sorted(objects,key=lambda o:o.area_px,reverse=True)[:300]
        objects = osm_objects[:]
        objects = self.add_ai_detection_objects(
            objects=objects,
            ai_detections=ai_detections,
            image_shape=image_shape,
            metres_per_pixel_x=metres_per_pixel_x,
            metres_per_pixel_y=metres_per_pixel_y,
            depth=depth,
            default_building_height_m=default_building_height_m,
            image_path=image_path,
            masks=masks
        )
        existing_centers = [self.object_center_px(o) for o in objects]

        # Merge adjacent building fragments before labeling
        merged_building_mask = self.merge_adjacent_buildings(masks['building'])

        # Higher min_size to eliminate small noise and false positives
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore', message='Parameter `min_size` is deprecated.*', category=FutureWarning)
            labels=measure.label(morphology.remove_small_objects(merged_building_mask.astype(bool), 1500))
        image_area=labels.shape[0]*labels.shape[1]

        for region in measure.regionprops(labels):
            area=float(region.area); minr,minc,maxr,maxc=region.bbox; w=maxc-minc; h=maxr-minr

            # Basic size filters — reject objects too small to be buildings
            min_area = max(60, 20.0 / (metres_per_pixel_x * metres_per_pixel_y))
            min_side = 5
            if area < min_area or w < min_side or h < min_side:
                continue
            if area > image_area * 0.18:
                continue

            # Aspect ratio filter: reject very elongated shapes (fences, roads, edges)
            aspect = max(w / max(h, 1), h / max(w, 1))
            if aspect > 6:
                continue

            # Solidity filter: reject irregular shapes (tree canopies, scattered pixels)
            # solidity = area / convex_hull_area; buildings should be > 0.5
            solidity = float(region.solidity) if hasattr(region, 'solidity') else 1.0
            if solidity < 0.70:
                continue

            # Extent filter: ratio of region area to bounding box area
            # Buildings typically fill their bounding box reasonably well
            extent = area / (w * h)
            if extent < 0.50:
                continue

            cx_px = minc + w / 2.0
            cy_px = minr + h / 2.0
            duplicate = False
            for ex, ey in existing_centers:
                if math.sqrt((cx_px - ex) ** 2 + (cy_px - ey) ** 2) < max(24.0, min(w, h) * 0.8):
                    duplicate = True
                    break
            if duplicate:
                continue

            obj_mask = labels == region.label
            ds = float(np.mean(depth[obj_mask]))
            hs = min(1.0, 0.55 + ds * 0.45)

            # Clean contour extraction
            contour = self.compute_contour_clean(obj_mask, region.bbox, area)

            # Height estimation with area-based variation
            calc_height = self.estimate_height_from_area(area, ds, default_building_height_m)
            method_used = 'segmentation_unverified'
            crop_mask = obj_mask & masks['vegetation']
            if float(crop_mask.sum()) / max(area,1) > 0.15:
                continue

            # OSM height matching (unchanged logic)
            if lat is not None and lon is not None and area_width_m is not None and area_height_m is not None and osm_buildings:
                cx = ((minc + w/2) / labels.shape[1] - 0.5) * area_width_m
                cy = (0.5 - (minr + h/2) / labels.shape[0]) * area_height_m
                lat_offset = cy / 111320.0
                lon_offset = cx / (111320.0 * math.cos(math.radians(lat)))
                obj_lat = lat + lat_offset
                obj_lon = lon + lon_offset

                min_dist = float('inf')
                nearest_b = None
                for b in osm_buildings:
                    b_coords = self.parse_wkt_points(b['geometry_wkt'])
                    if b_coords:
                        b_lat, b_lon = self.get_centroid(b_coords)
                        dist = math.sqrt((obj_lat - b_lat)**2 + (obj_lon - b_lon)**2)
                        if dist < 0.001 and dist < min_dist:
                            min_dist = dist
                            nearest_b = b

                if nearest_b:
                    osm_height = None
                    h_val = nearest_b.get('height')
                    if h_val:
                        try:
                            h_str = str(h_val).lower().replace('m', '').strip()
                            osm_height = float(h_str)
                        except ValueError:
                            pass
                    if osm_height is None:
                        levels = nearest_b.get('building_levels')
                        if levels:
                            try:
                                osm_height = float(levels) * 3.0
                            except ValueError:
                                pass
                    if osm_height is not None:
                        calc_height = osm_height
                        method_used = 'OSM_height_or_levels'
                        print(f"Matched building with OSM ID {nearest_b.get('osm_id')} using height: {calc_height}m")
                    else:
                        method_used = 'OSM_matched_with_depth_height'
                        print(f"Matched building with OSM ID {nearest_b.get('osm_id')} (no height tag, using depth height: {calc_height:.2f}m)")

            # Confidence: incorporate solidity into confidence score
            conf = min(0.55, 0.25 + solidity * 0.2 + ds * 0.1)

            objects.append(SceneObject(
                f'building_{len(objects)+1:03d}', 'building',
                [int(minc), int(minr), int(w), int(h)], contour, area,
                w * metres_per_pixel_x, h * metres_per_pixel_y,
                calc_height, hs, ds, conf, method_used
            ))
            existing_centers.append((cx_px, cy_px))

        objects = self.enrich_objects(
            objects=objects,
            image_shape=image_shape,
            metres_per_pixel_x=metres_per_pixel_x,
            metres_per_pixel_y=metres_per_pixel_y,
            lat=lat,
            lon=lon,
            area_width_m=area_width_m,
            area_height_m=area_height_m,
            ai_detections=ai_detections
        )
        objects.sort(key=lambda o: o.area_px, reverse=True)
        return objects[:80]

    def mask_to_contour(self, mask):
        contours,_=cv2.findContours((mask.astype(np.uint8)*255), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours: return []
        c=max(contours,key=cv2.contourArea); eps=0.02*cv2.arcLength(c,True); approx=cv2.approxPolyDP(c,eps,True)
        return [[int(p[0][0]),int(p[0][1])] for p in approx[:50]]

    def parse_wkt_points(self, wkt):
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

    def get_centroid(self, coords):
        if not coords:
            return 0.0, 0.0
        lats = [c[0] for c in coords]
        lons = [c[1] for c in coords]
        return sum(lats) / len(lats), sum(lons) / len(lons)

    def save_dimension_map(self, image_path, objects, output_path):
        from PIL import ImageDraw, ImageFont
        img = Image.open(image_path).convert('RGB')
        overlay = Image.new('RGBA', img.size, (0,0,0,0))
        draw_overlay = ImageDraw.Draw(overlay)
        draw_base = ImageDraw.Draw(img)

        font = None
        font_bold = None
        try:
            font = ImageFont.load_default()
            font_bold = ImageFont.load_default()
        except Exception:
            pass

        for o in objects:
            contour = o.contour_px
            if len(contour) >= 3:
                flat_contour = [coord for pt in contour for coord in pt]
                draw_overlay.polygon(flat_contour, fill=(0, 240, 255, 45), outline=(0, 240, 255, 255))
            else:
                x, y, w, h = o.bbox_px
                draw_overlay.rectangle([x, y, x+w, y+h], fill=(0, 240, 255, 45), outline=(0, 240, 255, 255))

            if len(contour) >= 3:
                xs = [pt[0] for pt in contour]
                ys = [pt[1] for pt in contour]
                cx = sum(xs) // len(contour)
                cy = sum(ys) // len(contour)
            else:
                x, y, w, h = o.bbox_px
                cx = x + w // 2
                cy = y + h // 2

            label_id = o.object_id.upper()
            label_dims = f"{o.width_m:.1f}x{o.length_m:.1f}x{o.height_m:.1f}m"

            iw, ih = len(label_id) * 7, 12
            dw, dh = len(label_dims) * 6, 10

            bw = max(iw, dw) + 12
            bh = ih + dh + 10

            bx = cx - bw // 2
            by = cy - bh // 2

            bx = max(4, min(bx, img.size[0] - bw - 4))
            by = max(4, min(by, img.size[1] - bh - 4))

            draw_overlay.rectangle([bx, by, bx+bw, by+bh], fill=(15, 23, 42, 220), outline=(0, 240, 255, 120), width=1)

            draw_base.text((bx + 6, by + 4), label_id, fill=(0, 240, 255))
            draw_base.text((bx + 6, by + ih + 6), label_dims, fill=(240, 240, 250))

        img_out = Image.alpha_composite(img.convert('RGBA'), overlay)
        img_out.convert('RGB').save(output_path)
        print(f"Dimension map successfully saved to {output_path}")

    def save_preview(self, image_path, objects, output_path):
        img=Image.open(image_path).convert('RGB'); draw=ImageDraw.Draw(img)
        for o in objects:
            x,y,w,h=o.bbox_px; draw.rectangle([x,y,x+w,y+h], outline=(255,0,0), width=3); draw.text((x,max(0,y-14)),f'{o.object_id} {o.height_m:.1f}m', fill=(255,0,0))
        img.save(output_path)

    def try_monodepth(self, *, image_path, repo_path, output_dir):
        repo=Path(repo_path); ensure_dir(output_dir)
        if not repo.exists(): print(f'monodepth repo not found: {repo}'); return None
        for script in ['infer.py','predict.py','test.py','main.py']:
            sp=repo/script
            if sp.exists():
                try:
                    subprocess.run(['python3',str(sp),'--input',image_path,'--output',output_dir], cwd=str(repo), check=True, timeout=900)
                    for p in Path(output_dir).rglob('*'):
                        if p.suffix.lower() in ['.png','.jpg','.jpeg','.tif','.tiff']: return str(p)
                except Exception as exc: print(f'monodepth attempt failed with {script}: {exc}')
        return None
