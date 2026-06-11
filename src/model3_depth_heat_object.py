from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import subprocess, cv2, numpy as np, math
from PIL import Image, ImageDraw
from skimage import measure, morphology
from utils import ensure_dir, save_json

@dataclass
class SceneObject:
    object_id:str; label:str; bbox_px:list[int]; contour_px:list[list[int]]; area_px:float; width_m:float; length_m:float; height_m:float; heat_score:float; depth_score:float; confidence:float; method:str
    def to_dict(self):
        d=asdict(self)
        for k in ['area_px','width_m','length_m','height_m','heat_score','depth_score','confidence']: d[k]=round(float(d[k]),4)
        return d

class DepthHeatObjectModel:
    def run(self, *, image_path, output_dir, metres_per_pixel_x, metres_per_pixel_y, lat=None, lon=None, area_width_m=None, area_height_m=None, osm_buildings=None, monodepth_repo=None, external_depth_map=None, default_building_height_m=9.0):
        out=ensure_dir(output_dir); depth_path=out/'depth_map.png'
        if external_depth_map and Path(external_depth_map).exists(): Image.open(external_depth_map).convert('L').save(depth_path); depth_method='external_depth_map'
        elif monodepth_repo:
            made=self.try_monodepth(image_path=image_path, repo_path=monodepth_repo, output_dir=str(out/'monodepth'))
            if made and Path(made).exists(): Image.open(made).convert('L').save(depth_path); depth_method='monodepth_satellite_toolbox'
            else: self.create_pseudo_depth(image_path,str(depth_path)); depth_method='heuristic_pseudo_depth'
        else: self.create_pseudo_depth(image_path,str(depth_path)); depth_method='heuristic_pseudo_depth'
        masks=self.segment_multiclass(image_path)
        heat_path=out/'heat_map.png'; self.create_heat_map(masks=masks, depth_path=str(depth_path), output_path=str(heat_path))
        objects=self.extract_objects(masks=masks, depth_path=str(depth_path), metres_per_pixel_x=metres_per_pixel_x, metres_per_pixel_y=metres_per_pixel_y, default_building_height_m=default_building_height_m, lat=lat, lon=lon, area_width_m=area_width_m, area_height_m=area_height_m, osm_buildings=osm_buildings)
        preview=out/'segmentation_preview.png'; self.save_preview(image_path,objects,str(preview))
        dim_map_path = out/'panorama_dimensions.png'; self.save_dimension_map(image_path,objects,str(dim_map_path))
        obj_json=out/'objects.json'; dim_json=out/'dimensions.json'
        save_json(obj_json, {'objects':[o.to_dict() for o in objects], 'depth_method':depth_method})
        save_json(dim_json, {'objects':[o.to_dict() for o in objects], 'depth_method':depth_method})
        return {'objects':[o.to_dict() for o in objects], 'objects_json':str(obj_json), 'dimensions_json':str(dim_json), 'depth_map':str(depth_path), 'heat_map':str(heat_path), 'segmentation_preview':str(preview), 'panorama_dimensions':str(dim_map_path), 'depth_method':depth_method}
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
            if name=='building': m=cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8),iterations=1); m=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((3,3),np.uint8),iterations=1)
            else: m=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((3,3),np.uint8),iterations=1)
            masks[name]=m>0
        return masks
    def create_pseudo_depth(self, image_path, output_path):
        img=cv2.imread(image_path); gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY); blur=cv2.GaussianBlur(gray,(0,0),9)
        detail=cv2.absdiff(gray,blur); dark=255-gray; depth=cv2.normalize((0.55*detail+0.45*dark).astype(np.float32),None,0,255,cv2.NORM_MINMAX); cv2.imwrite(output_path, depth.astype(np.uint8))
    def create_heat_map(self, *, masks, depth_path, output_path):
        depth=np.array(Image.open(depth_path).convert('L')).astype(np.float32)/255.0; heat=np.zeros_like(depth)
        heat+=masks['building'].astype(np.float32)*0.55; heat+=masks['road'].astype(np.float32)*0.20; heat+=masks['water'].astype(np.float32)*0.15; heat+=depth*0.30
        colored=cv2.applyColorMap((np.clip(heat,0,1)*255).astype(np.uint8), cv2.COLORMAP_JET); cv2.imwrite(output_path,colored)
    def extract_objects(self, *, masks, depth_path, metres_per_pixel_x, metres_per_pixel_y, default_building_height_m, lat=None, lon=None, area_width_m=None, area_height_m=None, osm_buildings=None):
        depth=np.array(Image.open(depth_path).convert('L')).astype(np.float32)/255.0; labels=measure.label(morphology.remove_small_objects(masks['building'].astype(bool), min_size=250)); image_area=labels.shape[0]*labels.shape[1]; objects=[]
        for region in measure.regionprops(labels):
            area=float(region.area); minr,minc,maxr,maxc=region.bbox; w=maxc-minc; h=maxr-minr
            if area<250 or w<10 or h<10 or area>image_area*0.18 or max(w/max(h,1),h/max(w,1))>10: continue
            obj_mask=labels==region.label; ds=float(np.mean(depth[obj_mask])); hs=min(1.0,0.55+ds*0.45); contour=self.mask_to_contour(obj_mask)
            if len(contour)<3: contour=[[int(minc),int(minr)],[int(maxc),int(minr)],[int(maxc),int(maxr)],[int(minc),int(maxr)]]
            
            calc_height = default_building_height_m * (0.65 + ds * 0.85)
            method_used = 'segmentation_plus_depth_heat_fusion'
            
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
            
            objects.append(SceneObject(f'building_{len(objects)+1:03d}','building',[int(minc),int(minr),int(w),int(h)],contour,area,w*metres_per_pixel_x,h*metres_per_pixel_y,calc_height,hs,ds,min(0.88,0.55+min(area/5000.0,0.25)+ds*0.1),method_used))
        objects.sort(key=lambda o:o.area_px, reverse=True); return objects[:80]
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
