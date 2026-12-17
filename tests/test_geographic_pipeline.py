import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
import numpy as np
from PIL import Image
import trimesh
from shapely.geometry import Polygon
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from geographic_imagery import tile_plan,world_pixel,collect_imagery
from location_input import coordinates_from_text
from osm_context import parse_elements,expand_map_geometry,fetch_context
from terrain_data import fetch_terrain
from model3_depth_heat_object import DepthHeatObjectModel
from model4_scene_fusion import SceneFusion3DModel
from polygon_mesh import extrude_with_holes

class GeographicPipelineTests(unittest.TestCase):
    def test_map_urls_and_coordinate_pairs(self):
        cases={'52.2800647,-1.0018243':(52.2800647,-1.0018243),
            'https://www.google.com/maps/@52.28,-1.00,148m/data=!3m1!1e3':(52.28,-1),
            'https://www.google.com/maps/place/X/@1,2,17z/data=!3d52.28!4d-1.00':(52.28,-1),
            'https://maps.google.com/?q=-33.8,151.2':(-33.8,151.2)}
        for text,expected in cases.items():self.assertEqual(coordinates_from_text(text),expected)
        self.assertIsNone(coordinates_from_text('https://google.com.evil.test/maps/@52,-1,17z'))
        with self.assertRaises(ValueError):coordinates_from_text('91,0')

    def test_extent_plan_keeps_fractional_center_and_adapts_zoom(self):
        for lat,lon in [(52.2800647,-1.0018243),(-33.8568,151.2153),(0,179.9999),(80,20)]:
            plan=tile_plan(lat,lon,1000,600,zoom=22)
            self.assertLessEqual(plan['tile_count'],49)
            self.assertLessEqual(max(plan['output_size']),1536)
            self.assertEqual(plan['area_m'],[1000,600])
            x,y=world_pixel(lon,lat,plan['zoom']);x0,y0,_,_=plan['tile_range'];left,top,right,bottom=plan['crop_px']
            self.assertAlmostEqual(x-x0*256,(left+right)/2,places=5)
            self.assertAlmostEqual(y-y0*256,(top+bottom)/2,delta=0.05)

    def test_download_crops_to_requested_area_and_wraps_tiles(self):
        class FakeSession:
            def get(self,url,**kwargs):
                x=int(url.split('/')[-2]);y=int(url.split('/')[-1].split('.')[0]);z=int(url.split('/')[-3])
                assert 0<=x<2**z
                arr=np.zeros((256,256,3),np.uint8);arr[:,:,0]=np.arange(256,dtype=np.uint8)[None,:];arr[:,:,1]=np.arange(256,dtype=np.uint8)[:,None]
                data=io.BytesIO();Image.fromarray(arr).save(data,format='PNG');response=Mock();response.content=data.getvalue();return response
        with tempfile.TemporaryDirectory() as tmp:
            paths,image,meta=collect_imagery(lat=10.123,lon=179.9999,width_m=800,height_m=500,zoom=16,output_dir=tmp,cache_dir=tmp+'/cache',provider_url='https://test/{z}/{x}/{y}.png',session=FakeSession())
            with Image.open(image) as im:
                self.assertEqual(im.size,tuple(meta['output_size']))
                self.assertGreater(im.width,im.height)
            self.assertEqual(meta['missing_tiles'],0)
            self.assertTrue(paths)

    def test_missing_tile_never_exports_blank_success(self):
        import requests
        session=Mock();session.get.side_effect=requests.Timeout()
        with tempfile.TemporaryDirectory() as tmp,self.assertRaises(RuntimeError):
            collect_imagery(lat=0,lon=0,width_m=50,height_m=50,zoom=12,output_dir=tmp,cache_dir=tmp+'/cache',provider_url='https://test/{z}/{x}/{y}',session=session)
        self.assertLessEqual(session.get.call_count,12)

    def test_osm_relation_retains_hole_and_suppresses_member_way(self):
        def points(coords):return [{'lon':x,'lat':y} for x,y in coords]
        outer=points([(0,0),(10,0),(10,10),(0,10),(0,0)])
        inner=points([(3,3),(7,3),(7,7),(3,7),(3,3)])
        data={'elements':[{'type':'way','id':1,'tags':{'building':'yes'},'geometry':outer},
            {'type':'relation','id':9,'tags':{'building':'yes'},'members':[
                {'type':'way','ref':1,'role':'outer','geometry':outer},
                {'type':'way','ref':2,'role':'inner','geometry':inner}]}]}
        buildings,roads,water=parse_elements(data)
        self.assertEqual(len(buildings),1)
        from shapely import wkt
        geometry=wkt.loads(buildings[0]['geometry_wkt'])
        self.assertEqual(len(geometry.interiors),1)
        self.assertAlmostEqual(geometry.area,84)

    def test_map_api_resolves_node_references(self):
        data={'elements':[{'type':'node','id':1,'lat':0,'lon':0},{'type':'node','id':2,'lat':0,'lon':1},{'type':'node','id':3,'lat':1,'lon':0},
            {'type':'way','id':7,'nodes':[1,2,3,1],'tags':{'building':'yes'}}]}
        self.assertEqual(len(parse_elements(expand_map_geometry(data))[0]),1)

    def test_courtyard_mesh_volume_and_roof_opening(self):
        exterior=[(0,0),(10,0),(10,10),(0,10)];hole=[(3,3),(7,3),(7,7),(3,7)]
        mesh=extrude_with_holes(exterior,[hole],5)
        self.assertTrue(mesh.is_watertight)
        self.assertAlmostEqual(mesh.volume,420,places=5)
        for vertices in mesh.triangles:
            if np.allclose(vertices[:,2],5):self.assertTrue(Polygon(exterior,[hole]).covers(Polygon(vertices[:,:2])))

    def test_height_tags_support_skyscrapers_units_and_invalid_fallback(self):
        model=DepthHeatObjectModel()
        self.assertEqual(model.parse_osm_height({'height':'828 m'},9),828)
        self.assertAlmostEqual(model.parse_osm_height({'height':'100 ft'},9),30.48)
        self.assertEqual(model.parse_osm_height({'height':'nan','building_levels':'12'},9),36)
        self.assertEqual(model.parse_osm_height({'height':'-2'},9),9)

    def test_mapped_footprint_not_replaced_by_image_noise(self):
        with tempfile.TemporaryDirectory() as tmp:
            im=Path(tmp)/'image.png';Image.new('RGB',(256,256),'gray').save(im)
            buildings=[{'osm_id':'way/1','geometry_wkt':'POLYGON ((-0.0001 -0.0001,0.0001 -0.0001,0.0001 0.0001,-0.0001 0.0001,-0.0001 -0.0001))','height':'24 m'}]
            result=DepthHeatObjectModel().run(image_path=str(im),output_dir=tmp,metres_per_pixel_x=100/256,metres_per_pixel_y=100/256,lat=0,lon=0,area_width_m=100,area_height_m=100,osm_buildings=buildings,ai_object_detector='none')
            self.assertEqual(len(result['objects']),1)
            obj=result['objects'][0];self.assertEqual(obj['method'],'OSM_footprint');self.assertEqual(obj['height_m'],24)
            self.assertEqual(obj['details']['height_source'],'osm_height_tag')

    def test_empty_mapped_scene_is_valid_terrain_and_y_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            im=Path(tmp)/'image.png';Image.new('RGB',(128,128),'green').save(im)
            result=DepthHeatObjectModel().run(image_path=str(im),output_dir=tmp,metres_per_pixel_x=1,metres_per_pixel_y=1,lat=0,lon=0,area_width_m=128,area_height_m=128,building_source='osm',ai_object_detector='none')
            self.assertEqual(result['objects'],[])
            scene=SceneFusion3DModel().run(image_path=str(im),panorama_path=str(im),enhanced_path=str(im),depth_path=result['depth_map'],heat_path=result['heat_map'],objects=[],area_width_m=128,area_height_m=128,image_width_px=128,image_height_px=128,output_glb=str(Path(tmp)/'scene.glb'),output_dir=tmp)
            loaded=trimesh.load(scene['scene_glb'],force='scene')
            self.assertTrue(np.isfinite(loaded.bounds).all())
            self.assertAlmostEqual(loaded.extents[0],128)
            self.assertAlmostEqual(loaded.extents[2],128)
            self.assertLess(loaded.extents[1],20)

    def test_incomplete_terrain_is_not_validated(self):
        session=Mock();session.get.return_value.json.return_value={'elevation':[1,None]}
        self.assertIsNone(fetch_terrain(50,0,500,500,session=session))


class SceneBoundaryRegressionTests(unittest.TestCase):
    def test_crossing_osm_roads_and_water_are_clipped(self):
        from model4_scene_fusion import create_osm_feature_meshes
        context={'lat':0,'lon':0,'osm_roads':[{'geometry_wkt':'LINESTRING (-0.01 0, 0.01 0)','highway':'primary'}],
            'osm_water':[{'geometry_wkt':'POLYGON ((-0.01 -0.01,0.01 -0.01,0.01 0.01,-0.01 0.01,-0.01 -0.01))'}]}
        meshes=create_osm_feature_meshes(context,100,80)
        self.assertEqual(len(meshes),2)
        for _,mesh in meshes:
            self.assertLessEqual(np.max(np.abs(mesh.vertices[:,0])),50+1e-8)
            self.assertLessEqual(np.max(np.abs(mesh.vertices[:,1])),40+1e-8)

class CancellationRegressionTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_before_subprocess_start(self):
        import server
        from unittest.mock import AsyncMock
        old=server.state.copy()
        try:
            server.state.update(status='running',cancel_requested=False)
            self.assertEqual((await server.api_cancel())['status'],'cancelled')
            with tempfile.TemporaryDirectory() as tmp,patch('asyncio.create_subprocess_exec',new=AsyncMock(side_effect=AssertionError('Cancelled run must not spawn'))):
                await server.run_pipeline_task([sys.executable,'-c','pass'],Path(tmp))
                self.assertEqual(server.state['status'],'failed')
        finally:server.state.update(old)

    async def test_cancel_running_real_subprocess(self):
        import asyncio
        import server
        old=server.state.copy()
        task=None
        try:
            server.state.update(status='running',cancel_requested=False)
            with tempfile.TemporaryDirectory() as tmp:
                task=asyncio.create_task(server.run_pipeline_task([sys.executable,'-c','import time;time.sleep(30)'],Path(tmp)))
                for _ in range(100):
                    if server.current_process is not None:break
                    await asyncio.sleep(.01)
                self.assertIsNotNone(server.current_process)
                self.assertEqual((await server.api_cancel())['status'],'cancelled')
                await asyncio.wait_for(task,3)
                self.assertEqual(server.state['status'],'failed')
                self.assertIn('cancelled',server.state['error_message'])
        finally:
            if server.current_process is not None and server.current_process.returncode is None:server.current_process.kill()
            if task is not None and not task.done():await task
            server.state.update(old)

if __name__=='__main__':unittest.main()
