import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np
from roof_surfaces import regularize_roof
from tree_canopies import canopy_regions,tree_meshes

class RoofTreeTests(unittest.TestCase):
    def test_hipped_roof_preserves_ridge_and_elevation(self):
        y,x=np.indices((31,41));truth=110+np.minimum(np.minimum(x,40-x),np.minimum(y,30-y))*.5
        trusted=(x>1)&(x<39)&(y>1)&(y<29)
        rng=np.random.default_rng(1);noisy=truth+rng.normal(0,.10,truth.shape)
        roof,fit=regularize_roof(noisy,trusted,x,y)
        self.assertGreater(len(fit['facets']),1)
        self.assertGreater(roof[15,20]-roof[3,20],4)
        self.assertLess(np.median(np.abs(roof[trusted]-truth[trusted])),.2)
        self.assertFalse(fit['independent_accuracy_test'])
    def test_step_between_low_wing_and_main_roof_is_kept(self):
        y,x=np.indices((25,40));z=np.where(x<20,105.,114.)
        roof,fit=regularize_roof(z,np.ones(z.shape,bool),x,y)
        self.assertLess(abs(roof[12,5]-105),.05)
        self.assertLess(abs(roof[12,35]-114),.05)
    def test_grass_and_buildings_do_not_become_trees(self):
        y,x=np.indices((60,60));height=np.zeros((60,60))
        height[(x-15)**2+(y-20)**2<36]=12
        height[(x-43)**2+(y-43)**2<36]=14
        excluded=(x>35)&(y>35)
        labels=canopy_regions(height,np.ones(height.shape,bool),excluded)
        self.assertGreater(labels[20,15],0)
        self.assertEqual(labels[43,43],0)
        self.assertEqual(labels[5,5],0)
        self.assertEqual(canopy_regions(height,np.zeros(height.shape,bool),np.zeros_like(excluded)).max(),0)
    def test_tree_export_height_and_ground_datum(self):
        tree={'center_scene_m':[10,20],'height_m':15,'ground_elevation_m':103,
              'crown_radii_m':[4,3],'crown_angle_rad':0,'color_rgba':[50,100,40,255]}
        meshes=tree_meshes([tree],100);self.assertGreaterEqual(len(meshes),2)
        self.assertLessEqual(max(m.bounds[1,2] for _,m in meshes),18.001)
        self.assertAlmostEqual(min(m.bounds[0,2] for _,m in meshes),3,places=5)
        self.assertTrue(all(np.isfinite(m.vertices).all() for _,m in meshes))

if __name__=='__main__':unittest.main()
