import argparse
from model1_geodata import GeospatialDataCollectionModel
from model2_panorama import AIPanoramaGenerationModel
from model3_depth_heat_object import DepthHeatObjectModel
from model4_scene_fusion import SceneFusion3DModel
from llm_orchestrator import LLMOrchestrator
from utils import ensure_dir, save_json

def parse_args():
    p=argparse.ArgumentParser(description='Satellite + AI panorama + depth/heat + 3D GLB fusion pipeline')
    p.add_argument('--image', required=True); p.add_argument('--lat', type=float, required=True); p.add_argument('--lon', type=float, required=True); p.add_argument('--area-width-m', type=float, required=True); p.add_argument('--area-height-m', type=float, required=True)
    p.add_argument('--output', default='outputs/scene.glb'); p.add_argument('--output-dir', default='outputs'); p.add_argument('--download-tiles', action='store_true', default=True); p.add_argument('--no-download-tiles', action='store_true'); p.add_argument('--tile-grid', type=int, default=3); p.add_argument('--zoom', type=int, default=18); p.add_argument('--tile-provider-url', default=None); p.add_argument('--use-osm', action='store_true', default=True); p.add_argument('--no-use-osm', action='store_true'); p.add_argument('--use-pix2pix', action='store_true'); p.add_argument('--pix2pix-repo', default=None); p.add_argument('--monodepth-repo', default=None); p.add_argument('--depth-map', default=None); p.add_argument('--default-building-height-m', type=float, default=9.0)
    return p.parse_args()

def main():
    a=parse_args(); out=ensure_dir(a.output_dir)
    download_tiles = False if a.no_download_tiles else a.download_tiles
    use_osm = False if a.no_use_osm else a.use_osm
    LLMOrchestrator().build_decision_plan(location={'lat':a.lat,'lon':a.lon}, available_data={'input_image':a.image,'download_tiles':download_tiles,'use_osm':use_osm,'use_pix2pix':a.use_pix2pix,'monodepth_repo':a.monodepth_repo,'external_depth_map':a.depth_map}, output_dir=str(out))
    geo=GeospatialDataCollectionModel().run(image_path=a.image, lat=a.lat, lon=a.lon, area_width_m=a.area_width_m, area_height_m=a.area_height_m, download_tiles=download_tiles, tile_grid=a.tile_grid, zoom=a.zoom, tile_provider_url=a.tile_provider_url, cache_dir='cache/tiles', use_osm=use_osm); save_json(out/'geo_context.json', geo.to_dict())
    pano=AIPanoramaGenerationModel().run(input_image=a.image, tile_mosaic_path=geo.tile_mosaic_path, output_dir=str(out), use_pix2pix=a.use_pix2pix, pix2pix_repo=a.pix2pix_repo)
    understanding=DepthHeatObjectModel().run(image_path=pano['panorama_enhanced'], output_dir=str(out), metres_per_pixel_x=geo.metres_per_pixel_x, metres_per_pixel_y=geo.metres_per_pixel_y, lat=geo.lat, lon=geo.lon, area_width_m=geo.area_width_m, area_height_m=geo.area_height_m, osm_buildings=geo.osm_buildings, monodepth_repo=a.monodepth_repo, external_depth_map=a.depth_map, default_building_height_m=a.default_building_height_m)
    scene=SceneFusion3DModel().run(image_path=a.image, panorama_path=pano['panorama_stitched'], enhanced_path=pano['panorama_enhanced'], depth_path=understanding['depth_map'], heat_path=understanding['heat_map'], objects=understanding['objects'], area_width_m=a.area_width_m, area_height_m=a.area_height_m, image_width_px=geo.image_width_px, image_height_px=geo.image_height_px, output_glb=a.output, output_dir=str(out))
    summary={'status':'success','panorama':pano,'understanding':{k:v for k,v in understanding.items() if k!='objects'},'object_count':len(understanding['objects']),'scene':scene}; save_json(out/'run_summary.json', summary)
    print('Done.'); print(f"Objects detected: {len(understanding['objects'])}"); print(f"Panorama stitched: {pano['panorama_stitched']}"); print(f"Panorama enhanced: {pano['panorama_enhanced']}"); print(f"Depth map: {understanding['depth_map']}"); print(f"Heat map: {understanding['heat_map']}"); print(f"Dimensions: {understanding['dimensions_json']}"); print(f"Scene GLB: {scene['scene_glb']}")
if __name__=='__main__': main()
