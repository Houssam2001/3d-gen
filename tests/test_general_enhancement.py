import unittest,sys,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np
from PIL import Image
from general_enhancement import generic_profile,image_tree_proposals,fallback_building_mesh
from tree_assets import normalized_asset,add_asset_trees
import trimesh

class GeneralEnhancementTests(unittest.TestCase):
    def test_generic_profile_is_not_althorp_specific(self):
        for key in ['way/unseen',None]:
            obj={'object_id':'new','details':{'osm_id':key}}
            profile=generic_profile(obj)
            self.assertIn(key or 'new',profile['buildings'])
            self.assertNotIn('reference_center_wgs84',profile)
            self.assertEqual(profile['buildings'][key or 'new']['max_dormers'],0)
    def test_blank_green_lawn_is_not_covered_with_trees(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'grass.png';Image.new('RGB',(256,256),(45,130,40)).save(p)
            proposals=image_tree_proposals(p,[],[256,256],[100,100],d)
            self.assertEqual(len(proposals['trees']),0)
    def test_clipped_gabled_roof_preserves_total_height(self):
        obj={'height_m':12,'contour_px':[[10,10],[90,10],[90,90],[10,90]],'details':{'roof_shape':'gabled'}}
        mesh=fallback_building_mesh(obj,[100,100],[40,40],lambda x,y:3)
        self.assertLessEqual(mesh['roof_vertices'][:,2].max(),15.001)
        self.assertLess(mesh['roof_vertices'][:,2].min(),14)
        self.assertTrue(np.isfinite(mesh['wall_vertices']).all())
    def test_real_tree_assets_have_texture_and_normalized_height(self):
        parts,extent=normalized_asset('QVOop92WmG.glb')
        self.assertGreater(sum(len(p.faces) for p in parts),3000)
        self.assertTrue(all(p.visual.kind=='texture' for p in parts))
        self.assertAlmostEqual(max(p.bounds[1,2] for p in parts),1)
        self.assertAlmostEqual(min(p.bounds[0,2] for p in parts),0)
    def test_tree_instances_cap_size_without_overwriting_source_height(self):
        scene=trimesh.Scene();records=[{'tree_id':str(i),'height_m':37.,'crown_radii_m':[3,3],
            'center_scene_m':[i*15.,0],'ground_elevation_m':103} for i in range(8)]
        report=add_asset_trees(scene,records,100,max_height=12)
        self.assertLessEqual(len(scene.geometry),6)
        self.assertLessEqual(scene.bounds[1,2],15.001)
        self.assertEqual(records[0]['height_m'],37.)
        self.assertTrue(all(r['display_height_m']<=12 for r in report['rendered_trees']))
        self.assertTrue(all(r['display_capped'] for r in report['rendered_trees']))

class DefaultAndBoundaryTests(unittest.TestCase):
    def test_new_cli_and_api_use_general_enhancement_defaults(self):
        from unittest.mock import patch
        import main
        from server import RunRequest
        from pydantic import ValidationError
        with patch.object(sys,'argv',['main.py']):
            args=main.parse_args()
        self.assertEqual(args.scene_detail,'enhanced');self.assertEqual(args.trees,'auto')
        self.assertIsNone(args.architectural_profile);self.assertEqual(args.max_tree_height_m,18)
        request=RunRequest(lat=1,lon=1)
        self.assertEqual(request.scene_detail,'enhanced');self.assertEqual(request.max_tree_height_m,18)
        with self.assertRaises(ValidationError):RunRequest(lat=1,lon=1,max_tree_height_m=0)
    def test_visual_trim_stays_in_selected_scene_bounds(self):
        from architectural_details import architecture_meshes
        obj={'object_id':'edge','height_m':12,'contour_px':[[0,0],[100,0],[100,100],[0,100]],
             'details':{'architectural_image_size':[100,100],'architectural_area_m':[40,40]}}
        measured=fallback_building_mesh(obj,[100,100],[40,40],lambda x,y:0)
        with tempfile.TemporaryDirectory() as d:
            meshes,_=architecture_meshes(obj,measured,0,generic_profile(obj),d,(0,0))
            for _,mesh in meshes:
                if len(mesh.vertices):self.assertLessEqual(np.abs(mesh.vertices[:,:2]).max(),20.0001)

if __name__=='__main__':unittest.main()
