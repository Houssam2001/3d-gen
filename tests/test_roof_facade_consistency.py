import sys,unittest,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np
from roof_surfaces import regularize_roof
from lidar_refinement import roof_mesh
from general_enhancement import generic_profile
from architectural_details import architecture_meshes
from shapely.geometry import Polygon

class RoofFacadeConsistencyTests(unittest.TestCase):
    def test_isolated_low_returns_do_not_become_roof_craters(self):
        y,x=np.indices((41,41));truth=110+.12*x+.08*y
        values=truth.copy();values[(x%5==0)&(y%4!=0)]-=10
        snapshot=values.copy();trusted=np.ones(values.shape,bool)
        fitted,diagnostics=regularize_roof(values,trusted,x,y)
        self.assertTrue(np.array_equal(values,snapshot))
        self.assertLess(np.percentile(np.abs(fitted-truth),99),.2)
        self.assertEqual(diagnostics['method'],'connected_roof_planes_with_supported_completion')
        self.assertLess(np.max(np.abs(np.diff(fitted,axis=0))),.3)
    def test_disconnected_lower_wing_keeps_supported_level(self):
        y,x=np.indices((30,60));trusted=((x>2)&(x<24))|((x>36)&(x<57))
        values=np.where(x<30,115.,105.)
        fitted,_=regularize_roof(values,trusted,x,y)
        self.assertAlmostEqual(fitted[15,10],115,places=4)
        self.assertAlmostEqual(fitted[15,45],105,places=4)
    def test_sparse_roof_returns_use_bounded_plane_instead_of_spikes(self):
        y,x=np.indices((9,9));trusted=np.zeros((9,9),bool);trusted[2:6,2:5]=True
        z=np.zeros((9,9))+100;z[2:6,2:5]=np.array([[100,111,104],[110,103,105],[101,109,112],[105,102,108]])
        roof,fit=regularize_roof(z,trusted,x,y)
        self.assertEqual(fit['method'],'low_support_robust_plane_approximation')
        gy,gx=np.gradient(roof)
        self.assertLessEqual(np.max(np.hypot(gx,gy)),1.201)
        self.assertTrue(np.isfinite(roof).all())
    def test_facade_rows_align_over_sloped_ground_and_uvs_continue(self):
        polygon=Polygon([(-12,-12),(12,-12),(12,12),(-12,12)])
        rv,rf,wv,wf=roof_mesh(polygon,lambda x,y:np.zeros_like(x)+113,lambda x,y:100+np.asarray(x)*.03,spacing=2)
        obj={'object_id':'new','contour_px':[[20,80],[80,80],[80,20],[20,20]],'details':{
            'architectural_image_size':[100,100],'architectural_area_m':[40,40]}}
        measured={'roof_vertices':rv,'roof_faces':rf,'wall_vertices':wv,'wall_faces':wf}
        with tempfile.TemporaryDirectory() as out:
            parts,counts=architecture_meshes(obj,measured,100,generic_profile(obj),out,(0,0))
        parts=dict(parts);glass=parts['sash_glazing']
        # Glazing boxes have a small, common set of row centre heights despite
        # the sloped source ground, instead of a different datum per window.
        centres=[float(c.bounds[:,2].mean()) for c in glass.split(only_watertight=False)]
        self.assertGreater(len(centres),8)
        self.assertLessEqual(len(set(np.round(centres,4))),4)
        uv=parts['wall'].visual.uv
        self.assertGreater(uv[:,0].max(),5)
        self.assertTrue(np.allclose(uv[1,:1],uv[4,:1]))
        # All four exterior elevations retain windows under the shared budget.
        points=np.array([c.centroid for c in glass.split(only_watertight=False)])
        for axis in [0,1]:
            self.assertTrue(np.any(points[:,axis]<-11))
            self.assertTrue(np.any(points[:,axis]>11))

if __name__=='__main__':unittest.main()
