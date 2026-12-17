import sys,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np,trimesh
from tree_canopies import canopy_center
from tree_assets import ASSETS,add_asset_trees

class RealisticTreeTests(unittest.TestCase):
    def test_concave_canopy_center_stays_on_detected_region(self):
        mask=np.zeros((30,30),bool);mask[3:27,3:8]=True;mask[3:8,3:27]=True
        yy,xx=np.nonzero(mask);centroid=(int(yy.mean()),int(xx.mean()))
        self.assertFalse(mask[centroid])
        row,col=canopy_center(mask,np.ones(mask.shape)*15)
        self.assertTrue(mask[row,col])
    def test_empty_region_is_rejected(self):
        with self.assertRaises(ValueError):canopy_center(np.zeros((5,5),bool))
    def test_default_tree_is_realistic_asset_with_preserved_leaf_area(self):
        manifest=json.loads((ASSETS/'manifest.json').read_text());entry=next(e for e in manifest['assets'] if e.get('style')=='realistic')
        source=trimesh.load(ASSETS/entry['file'],force='scene')
        leaves=next(m for m in source.geometry.values() if 'leaves' in m.visual.material.name)
        self.assertGreater(leaves.area,10,'Foliage LOD lost most of the leaf surface')
        self.assertEqual(leaves.visual.material.alphaMode,'MASK')
        self.assertEqual(leaves.visual.material.baseColorTexture.mode,'RGBA')
        tree={'tree_id':'x','height_m':15,'ground_elevation_m':100,'center_scene_m':[0,0],'crown_radii_m':[5,5]}
        report=add_asset_trees(trimesh.Scene(),[tree],100)
        self.assertIn('Poly Haven',report['creator'])
        self.assertEqual(report['models'][0]['style'],'realistic')

if __name__=='__main__':unittest.main()
