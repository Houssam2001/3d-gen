import sys,unittest,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np
from PIL import Image,TiffImagePlugin
from shapely.geometry import Polygon
from lidar_refinement import ElevationRaster,roof_mesh

class LidarTests(unittest.TestCase):
    def raster(self,path,crs=27700):
        tags=TiffImagePlugin.ImageFileDirectory_v2()
        tags[34735]=(1,1,0,2,1025,0,1,1,3072,0,1,crs)
        tags[33550]=(1.,1.,0.);tags[33922]=(0.,0.,0.,100.,200.,0.)
        Image.fromarray(np.array([[10,11],[20,21]],dtype=np.float32)).save(path,tiffinfo=tags)
    def test_pixel_centres_and_bilinear_elevation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'r.tif';self.raster(p);r=ElevationRaster(p)
            self.assertAlmostEqual(float(r.sample(100.5,199.5)),10)
            self.assertAlmostEqual(float(r.sample(101,199)),15.5)
            self.assertTrue(np.isnan(r.sample(99,199)))
    def test_wrong_crs_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'r.tif';self.raster(p,4326)
            with self.assertRaisesRegex(ValueError,'27700'):ElevationRaster(p)
    def test_sloping_roof_and_courtyard_remain_observed(self):
        polygon=Polygon([(0,0),(10,0),(10,10),(0,10)],holes=[[(3,3),(7,3),(7,7),(3,7)]])
        surface=lambda x,y: 110+np.asarray(x)*.5
        ground=lambda x,y: np.zeros_like(x)+100
        rv,rf,wv,wf=roof_mesh(polygon,surface,ground)
        self.assertTrue(np.isfinite(rv).all());self.assertAlmostEqual(rv[:,2].min(),110)
        self.assertAlmostEqual(rv[:,2].max(),115)
        area=0
        for face in rf:
            tri=Polygon(rv[face,:2]);self.assertTrue(polygon.covers(tri));area+=tri.area
        self.assertAlmostEqual(area,84)
        self.assertGreater(len(wf),80)
    def test_missing_data_refuses_successful_mesh(self):
        with self.assertRaisesRegex(ValueError,'coverage'):
            roof_mesh(Polygon([(0,0),(2,0),(2,2),(0,2)]),lambda x,y:np.zeros_like(x)+np.nan,lambda x,y:np.zeros_like(x))

if __name__=='__main__':unittest.main()
