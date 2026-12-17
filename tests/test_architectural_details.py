import unittest,sys,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np
from shapely.geometry import Polygon
from lidar_refinement import roof_mesh
from architectural_details import architecture_meshes,material_texture

class ArchitecturalTests(unittest.TestCase):
    def test_material_patterns_repeat_deterministically(self):
        a=np.asarray(material_texture([100,110,120],'roof'))
        b=np.asarray(material_texture([100,110,120],'roof'))
        self.assertTrue(np.array_equal(a,b));self.assertGreater(float(a.std()),2)
    def test_detail_layer_keeps_source_roof_and_is_scoped_to_building(self):
        poly=Polygon([(-12,-12),(12,-12),(12,12),(-12,12)])
        rv,rf,wv,wf=roof_mesh(poly,lambda x,y:np.zeros_like(x)+110,lambda x,y:np.zeros_like(x)+100,spacing=2)
        measured={'roof_vertices':rv,'roof_faces':rf,'wall_vertices':wv,'wall_faces':wf}
        original=rv.copy()
        obj={'object_id':'test','contour_px':[[20,80],[80,80],[80,20],[20,20]],'details':{'osm_id':'way/93094187','architectural_image_size':[100,100],'architectural_area_m':[40,40]}}
        profile=json.loads((Path(__file__).resolve().parents[1]/'profiles/althorp_architecture.json').read_text())
        with tempfile.TemporaryDirectory() as d:
            meshes,counts=architecture_meshes(obj,measured,100,profile,d,(52.2800647,-1.0018243))
            self.assertTrue(np.array_equal(rv,original))
            # Shading can weld duplicate vertices and reorder faces; the actual
            # triangles must retain every source position and the same surface.
            roof=dict(meshes)['roof']
            def triangle_set(vertices,faces):
                return sorted(tuple(sorted(tuple(p) for p in np.round(triangle,7))) for triangle in vertices[faces])
            self.assertEqual(triangle_set(roof.vertices,roof.faces),triangle_set(original-[0,0,100],measured['roof_faces']))
            self.assertGreater(counts['windows'],0)
            self.assertLessEqual(counts['dormers'],10);self.assertLessEqual(counts['chimneys'],6)
            for _,mesh in meshes:self.assertTrue(np.isfinite(mesh.vertices).all())
            self.assertTrue(np.isfinite(dict(meshes)['wall'].visual.uv).all())
            obj['details']['osm_id']='way/unrelated'
            self.assertIsNone(architecture_meshes(obj,measured,100,profile,d,(52.2800647,-1.0018243)))

if __name__=='__main__':unittest.main()
