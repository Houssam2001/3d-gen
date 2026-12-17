import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np
from shapely.geometry import box,Polygon
from shapely.affinity import rotate
from shapely import contains_xy
from roof_geometry import estimate_roof_alignment,fit_roof_model,roof_model_surface,roof_model_breaklines
from lidar_refinement import roof_mesh
from general_enhancement import fallback_building_mesh


class RoofGeometryTests(unittest.TestCase):
    def test_alignment_requires_independent_buildings_and_recovers_known_offset(self):
        y,x=np.indices((90,100),dtype=float);polygons=[box(12,12,28,32),box(45,10,65,28),box(44,50,64,72)]
        height=np.zeros_like(x)
        for polygon in polygons:height[contains_xy(polygon,x+3,y-2)]=10
        result=estimate_roof_alignment(polygons,x,y,height)
        self.assertTrue(result['applied']);np.testing.assert_allclose(result['sampling_offset_scene_m'],[-3,2],atol=1)
        self.assertFalse(estimate_roof_alignment(polygons[:1],x,y,height)['applied'])
        unchanged=np.zeros_like(x)
        for polygon in polygons:unchanged[contains_xy(polygon,x,y)]=10
        self.assertFalse(estimate_roof_alignment(polygons,x,y,unchanged)['applied'])
    def test_rotated_hip_geometry_recovers_rise_and_keeps_planar_faces(self):
        polygon=rotate(box(-12,-7,12,7),27,origin=(0,0));y,x=np.mgrid[-16:17:.7,-16:17:.7]
        from roof_geometry import rectangle_frame
        c,u,v,a,b=rectangle_frame(polygon)
        truth={'kind':'hipped','center':c.tolist(),'long_axis':u.tolist(),'half_length_m':a,'half_width_m':b,
               'eave_elevation_m':100,'rise_m':3.4,'hip_length_m':5.,'bay_count':1}
        values=roof_model_surface(truth,x,y);trusted=contains_xy(polygon.buffer(-.8),x,y)
        values[trusted]+=np.random.default_rng(4).normal(0,.025,int(trusted.sum()))
        model=fit_roof_model(polygon,x,y,values,trusted)
        self.assertIsNotNone(model);self.assertEqual(model['kind'],'hipped');self.assertAlmostEqual(model['rise_m'],3.4,delta=.2)
        surface=lambda xx,yy:roof_model_surface(model,xx,yy)
        rv,rf,wv,wf=roof_mesh(polygon,surface,lambda xx,yy:np.zeros_like(xx)+90,spacing=2.7,breaklines=roof_model_breaklines(model))
        for tri in rv[rf]:
            center=tri[:,:2].mean(axis=0)
            self.assertAlmostEqual(float(surface(*center)),float(tri[:,2].mean()),delta=.015)
        triangles=rv[rf][:,:,:2]
        edges1,edges2=triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0]
        projected_area=np.abs(edges1[:,0]*edges2[:,1]-edges1[:,1]*edges2[:,0]).sum()/2
        self.assertAlmostEqual(projected_area,polygon.area,places=5)
        self.assertLessEqual(rv[:,2].max(),104)
    def test_repeated_roof_bays_preserve_a_real_valley(self):
        polygon=box(-15,-10,15,10);y,x=np.mgrid[-10:11:.5,-15:16:.5]
        truth={'kind':'gabled','center':[0,0],'long_axis':[1,0],'half_length_m':15,'half_width_m':10,
               'eave_elevation_m':100,'rise_m':3,'bay_count':2}
        values=roof_model_surface(truth,x,y);trusted=contains_xy(polygon.buffer(-.5),x,y)
        model=fit_roof_model(polygon,x,y,values,trusted)
        self.assertIsNotNone(model);self.assertEqual(model['bay_count'],2)
        self.assertGreater(float(roof_model_surface(model,0,5)-roof_model_surface(model,0,0)),2.5)
    def test_flat_and_sparse_roofs_do_not_acquire_guessed_hips(self):
        y,x=np.indices((30,30),dtype=float);polygon=box(0,0,29,29);values=100+x*.02;trusted=contains_xy(polygon.buffer(-1),x,y)
        self.assertIsNone(fit_roof_model(polygon,x,y,values,trusted))
        trusted[:]=False;trusted[4:7,4:7]=True
        self.assertIsNone(fit_roof_model(polygon,x,y,values,trusted))
    def test_mapped_ridge_is_not_flattened_when_it_misses_the_sampling_grid(self):
        obj={'object_id':'test','height_m':12,'contour_px':[[11,13],[88,13],[88,91],[11,91]],'details':{'roof_shape':'gabled','roof_height':'3'}}
        mesh=fallback_building_mesh(obj,[100,100],[40,40],lambda x,y:0)
        self.assertAlmostEqual(mesh['roof_vertices'][:,2].max(),12,places=5)
        self.assertEqual(obj['details']['roof_geometry']['crease_lines'],1)
        self.assertGreater(np.ptp(mesh['roof_vertices'][:,2]),2.9)

if __name__=='__main__':unittest.main()
