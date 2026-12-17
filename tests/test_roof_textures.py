import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np
from PIL import Image
from roof_textures import observed_roof_texture


class ObservedRoofTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'reference.png'
        image=np.zeros((100,100,3),np.uint8)
        image[:50,:50]=[220,20,10];image[:50,50:]=[10,220,20]
        image[50:,:50]=[10,20,220];image[50:,50:]=[220,210,10]
        Image.fromarray(image).save(self.path)
    def sample(self,result):
        crop,uv,_=result;rgb=np.asarray(crop)
        column=np.clip((uv[:,0]*crop.width).astype(int),0,crop.width-1)
        row=np.clip(((1-uv[:,1])*crop.height).astype(int),0,crop.height-1)
        return rgb[row,column]
    def test_north_south_and_east_west_registration_preserve_roof_heights(self):
        vertices=np.array([[-25,25,10],[25,25,15],[-25,-25,12],[25,-25,7]],float);snapshot=vertices.copy()
        result=observed_roof_texture(vertices,self.path,[100,100])
        np.testing.assert_array_equal(self.sample(result),[[220,20,10],[10,220,20],[10,20,220],[220,210,10]])
        np.testing.assert_array_equal(vertices,snapshot)
        self.assertTrue(result[2]['appearance_only']);self.assertFalse(result[2]['height_inferred_from_texture'])
    def test_disconnected_parts_and_shared_vertices_keep_global_registration(self):
        first=np.array([[-25,25,10],[25,25,15],[-25,-25,12]],float)
        second=np.array([[-25,25,20],[25,-25,7],[25,25,12]],float)
        a=observed_roof_texture(first,self.path,[100,100]);b=observed_roof_texture(second,self.path,[100,100])
        np.testing.assert_array_equal(self.sample(a)[[0,1]],self.sample(b)[[0,2]])
        # Height discontinuities must not move the same XY texture location.
        np.testing.assert_allclose(a[1][0],b[1][0])
    def test_rectangular_scene_keeps_each_axis_at_its_own_scale(self):
        path=Path(self.tmp.name)/'rectangle.png'
        Image.open(self.path).resize((200,100)).save(path)
        vertices=np.array([[-50,25,10],[50,-25,15]],float)
        result=observed_roof_texture(vertices,path,[200,100])
        np.testing.assert_array_equal(self.sample(result),[[220,20,10],[220,210,10]])

    def test_absent_and_tiny_sources_use_fallback_without_inventing_detail(self):
        vertices=np.array([[0,0,5],[.01,0,5],[0,.01,5]])
        self.assertIsNone(observed_roof_texture(vertices,None,[100,100]))
        self.assertIsNone(observed_roof_texture(vertices,self.path,[100,100]))
        self.assertIsNone(observed_roof_texture(vertices,self.path.parent/'missing.png',[100,100]))
        with self.assertRaises(ValueError):observed_roof_texture(vertices,self.path,[0,100])
    def test_observed_texture_and_uvs_survive_actual_glb_export(self):
        import trimesh
        from architectural_details import textured_mesh
        vertices=np.array([[-25,25,10],[25,25,15],[-25,-25,12]],float)
        image,uv,_=observed_roof_texture(vertices,self.path,[100,100])
        mesh=textured_mesh(vertices,[[0,1,2]],image,uv,1)
        output=Path(self.tmp.name)/'roof.glb';trimesh.Scene(mesh).export(output)
        loaded=next(iter(trimesh.load(output,force='scene').geometry.values()))
        np.testing.assert_allclose(loaded.visual.uv,uv,atol=1e-6)
        np.testing.assert_array_equal(np.asarray(loaded.visual.material.baseColorTexture),np.asarray(image))
        np.testing.assert_allclose(loaded.vertices,vertices)

if __name__=='__main__':unittest.main()
