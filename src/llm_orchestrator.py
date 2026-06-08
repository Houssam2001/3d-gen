from pathlib import Path
from utils import save_json
class LLMOrchestrator:
    def build_decision_plan(self, *, location, available_data, output_dir):
        plan={'pipeline':['collect_geospatial_data','build_or_load_panorama','enhance_panorama','segment_objects','estimate_depth_and_heat','estimate_dimensions','fuse_to_3d_scene'],'location':location,'available_data':available_data,'decisions':{'panorama_source':'downloaded_tile_mosaic_if_available_else_user_image','height_priority':['OSM height/levels','external monodepth','heuristic depth','fallback height'],'texture_priority':['enhanced_panorama','stitched_panorama','original_satellite']},'ai_prompt_for_panorama':'Create a clean top-down satellite panorama using real map structure as control. Remove labels and UI artefacts. Preserve geometry, buildings, roads, water and vegetation. Do not invent large new buildings.'}
        save_json(Path(output_dir)/'llm_plan.json', plan); return plan
