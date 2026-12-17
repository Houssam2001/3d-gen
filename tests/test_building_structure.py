import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import numpy as np
from shapely.geometry import box
from building_structure import building_parts, length_metres, roof_projections, projection_meshes
from general_enhancement import fallback_building_mesh


class BuildingStructureTests(unittest.TestCase):
    def test_parts_replace_parent_and_preserve_their_own_heights(self):
        parent={'osm_id':'parent','geometry_wkt':box(0,0,20,20).wkt,'height':'20','historic':'stately_home','roof_colour':'gray'}
        parts=[{'osm_id':'low','geometry_wkt':box(0,0,10,20).wkt,'building_part':'yes','height':'7'},
               {'osm_id':'tall','geometry_wkt':box(10,0,20,20).wkt,'building_part':'yes','building_levels':'4'},
               {'osm_id':'inherited','geometry_wkt':box(5,5,8,8).wkt,'building_part':'yes'}]
        result=building_parts([parent,*parts]);self.assertEqual(len(result),3)
        self.assertEqual(result[0]['height'],'7');self.assertNotIn('height',result[1])
        self.assertEqual(result[2]['height'],'20');self.assertEqual(result[0]['parent_osm_id'],'parent')
        self.assertEqual(result[0]['historic'],'stately_home');self.assertNotIn('parent_osm_id',parts[0])
        self.assertEqual(building_parts([{'geometry_wkt':'broken'}]),[])
    def test_osm_parts_and_roof_attributes_survive_loading(self):
        from osm_context import parse_elements
        tags={'building:part':'yes','height':'18','min_height':'5','roof:shape':'skillion',
              'roof:direction':'90','roof:height':'3','building:material':'brick','roof:colour':'#889999'}
        points=[{'lon':x,'lat':y} for x,y in [(0,0),(1,0),(1,1),(0,1),(0,0)]]
        buildings,_,_=parse_elements({'elements':[{'type':'way','id':1,'tags':tags,'geometry':points}]})
        self.assertEqual(len(buildings),1)
        for tag,key in [('building:part','building_part'),('min_height','min_height'),('roof:direction','roof_direction'),('roof:height','roof_height'),('building:material','building_material')]:
            self.assertEqual(buildings[0][key],tags[tag])

    def test_lengths_accept_units_and_reject_invalid_values(self):
        self.assertAlmostEqual(length_metres('10 ft'),3.048)
        self.assertEqual(length_metres('3,5 m'),3.5)
        for value in ['nan','inf','-4','100000',None]:self.assertEqual(length_metres(value,7),7)
    def test_mapped_roof_slope_and_elevated_part_base(self):
        obj={'height_m':12,'contour_px':[[10,10],[90,10],[90,90],[10,90]],
             'details':{'min_height':'4','roof_shape':'skillion','roof_height':'3','roof_direction':'90'}}
        mesh=fallback_building_mesh(obj,[100,100],[40,40],lambda x,y:100)
        roof=mesh['roof_vertices'];walls=mesh['wall_vertices']
        self.assertAlmostEqual(walls[:,2].min(),104)
        self.assertAlmostEqual(roof[:,2].max(),112)
        self.assertAlmostEqual(roof[:,2].min(),109)
        self.assertGreater(roof[roof[:,0]<-15,2].mean(),roof[roof[:,0]>15,2].mean())
        self.assertTrue(np.isfinite(walls).all())
    def test_compact_roof_features_exclude_craters_vegetation_and_broad_roof_slopes(self):
        y,x=np.indices((50,50));base=np.zeros_like(x,dtype=float)+100;raw=base.copy()
        raw[5:8,5:8]+=5;raw[15:19,15:19]+=2;raw[30:33,30:33]-=4
        raw[40:43,40:43]+=5;green=np.zeros_like(x,dtype=bool);green[40:43,40:43]=True
        features=roof_projections(box(0,0,49,49),x,y,raw,base,green=green)
        self.assertEqual(len(features),1);feature=features[0]
        self.assertEqual(feature['support_pixels'],9);self.assertTrue(feature['form_is_inferred'])
        meshes=projection_meshes(feature,90,[180,180,170,255],[80,90,100,255])
        vertices=np.vstack([m.vertices for _,m in meshes])
        self.assertAlmostEqual(vertices[:,2].min(),10);self.assertAlmostEqual(vertices[:,2].max(),15)
        self.assertTrue(np.isfinite(vertices).all())

if __name__=='__main__':unittest.main()
