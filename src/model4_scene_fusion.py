from pathlib import Path
import trimesh
from utils import ensure_dir, save_json

class SceneFusion3DModel:
    def run(self, *, image_path, panorama_path, enhanced_path, depth_path, heat_path, objects, area_width_m, area_height_m, image_width_px, image_height_px, output_glb, output_dir):
        out=ensure_dir(output_dir); scene=trimesh.Scene(); ground=trimesh.creation.box(extents=(area_width_m,area_height_m,0.05)); ground.apply_translation((0,0,-0.025)); ground.visual.face_colors=[90,130,90,255]; scene.add_geometry(ground,node_name='satellite_ground_plane')
        for obj in objects:
            x,y,w,h=obj['bbox_px']; width_m=max(float(obj['width_m']),0.2); length_m=max(float(obj['length_m']),0.2); height_m=max(float(obj['height_m']),0.2)
            cx=((x+w/2)/image_width_px-0.5)*area_width_m; cy=(0.5-(y+h/2)/image_height_px)*area_height_m
            mesh=trimesh.creation.box(extents=(width_m,length_m,height_m)); mesh.apply_translation((cx,cy,height_m/2)); heat=float(obj.get('heat_score',0.5)); mesh.visual.face_colors=[int(120+100*heat),int(100+60*(1-heat)),80,220]; scene.add_geometry(mesh,node_name=obj['object_id'])
        out_glb=Path(output_glb); ensure_dir(out_glb.parent); scene.export(out_glb)
        meta={'scene_file':str(out_glb),'source_images':{'satellite_original':image_path,'panorama_stitched':panorama_path,'panorama_enhanced':enhanced_path,'depth_map':depth_path,'heat_map':heat_path},'area_width_m':area_width_m,'area_height_m':area_height_m,'object_count':len(objects),'objects':objects,'notes':['Approximate extrusion-based scene.','Use OSM/DSM/LiDAR/drone imagery for better geometry.']}
        meta_path=out/'scene_metadata.json'; save_json(meta_path,meta); return {'scene_glb':str(out_glb),'scene_metadata':str(meta_path)}
