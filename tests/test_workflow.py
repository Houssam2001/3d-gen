import asyncio
import importlib
import json
import math
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from model1_geodata import GeospatialDataCollectionModel
from model2_panorama import AIPanoramaGenerationModel
from model3_depth_heat_object import DepthHeatObjectModel
from streetview_coverage import check_coverage
from workflow_provenance import build_run_manifest
import main

class WorkflowRegressionTests(unittest.TestCase):
    def test_cli_rejects_invalid_inputs(self):
        for args in [['--lat','20'], ['--lat','nan','--lon','0'], ['--tile-grid','2'], ['--area-width-m','0'], ['--offline'], ['--image','does-not-exist.png']]:
            with self.subTest(args=args), patch.object(sys, 'argv', ['main.py'] + args), patch('sys.stderr'), self.assertRaises(SystemExit) as exc:
                main.parse_args()
            self.assertEqual(exc.exception.code, 2)

    def test_unresolved_location_never_substitutes_parnham(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sys,'argv',['main.py','--location','missing-test-place','--output-dir',tmp,'--use-local-sd','false']), patch.object(main,'geocode_nominatim',return_value=None), self.assertRaisesRegex(ValueError, 'no substitute'):
            main.main()

    def test_missing_image_fails_without_placeholder(self):
        with self.assertRaisesRegex(ValueError, 'No input image'):
            GeospatialDataCollectionModel().run(lat=50, lon=0, area_width_m=100, area_height_m=100, download_tiles=False, use_osm=False, scrape_images=False, collect_elevation=False)

    def test_point_limit_including_zero(self):
        model=AIPanoramaGenerationModel()
        refs=[{'pixel_x':x,'pixel_y':10,'helpfulness':1} for x in [10,200,400]]
        self.assertEqual(model.merge_reference_and_survey_points(scraped_images_analysis=refs,survey_points=refs,max_points=0),[])
        self.assertEqual(len(model.merge_reference_and_survey_points(scraped_images_analysis=refs,survey_points=refs,max_points=1)),1)

    def test_stale_panorama_not_reused_as_ai(self):
        with tempfile.TemporaryDirectory() as tmp:
            image=Path(tmp)/'input.png'; Image.new('RGB',(128,128),'green').save(image)
            pano=Path(tmp)/'panorama_point_1_360.png'; Image.new('RGB',(1024,512),'red').save(pano)
            (Path(tmp)/'panorama_point_1_360_metadata.json').write_text(json.dumps({'provider':'gemini','api_status':'success'}))
            records=AIPanoramaGenerationModel().generate_point_panoramas(input_image=str(image),scraped_images_analysis=[{'pixel_x':64,'pixel_y':64,'image_name':'new point'}],output_dir=tmp,use_local_sd=False)
            self.assertEqual(records[0]['ai_generation']['provider'],'local_fallback')
            self.assertFalse(records[0]['ai_generation']['is_observed_streetview'])
            self.assertNotEqual(Image.open(pano).getpixel((10,10)),(255,0,0))
            with self.assertRaisesRegex(RuntimeError,'require_ai_panoramas'):
                AIPanoramaGenerationModel().generate_point_panoramas(input_image=str(image),scraped_images_analysis=[{'pixel_x':64,'pixel_y':64}],output_dir=tmp,use_local_sd=False,require_ai_panoramas=True)

    def test_disabled_height_approximation(self):
        with tempfile.TemporaryDirectory() as tmp:
            image=Path(tmp)/'input.png';Image.new('RGB',(128,128),'green').save(image)
            model=DepthHeatObjectModel()
            with patch.object(model,'generate_cascaded_height_map',side_effect=AssertionError('must not run')):
                result=model.run(image_path=str(image),output_dir=tmp,metres_per_pixel_x=1,metres_per_pixel_y=1,ai_object_detector='none',use_sat2city=False,use_ssrecon=False)
            self.assertIsNone(result['cascaded_height_map'])
            self.assertFalse((Path(tmp)/'height_map_cascaded.npy').exists())

    def test_streetview_coverage_semantics(self):
        self.assertEqual(check_coverage(50,0)['status'],'not_checked')
        for api_status,expected in [('OK','available'),('ZERO_RESULTS','unavailable_within_query'),('REQUEST_DENIED','unknown'),('OVER_QUERY_LIMIT','unknown'),('INVALID_REQUEST','unknown')]:
            session=Mock();session.get.return_value.status_code=200;session.get.return_value.json.return_value={'status':api_status}
            result=check_coverage(50,0,api_key='secret-test-key',session=session)
            self.assertEqual(result['status'],expected)
            self.assertNotIn('secret-test-key',json.dumps(result))
        session=Mock();session.get.side_effect=__import__('requests').Timeout('secret-test-key')
        self.assertEqual(check_coverage(50,0,api_key='secret-test-key',session=session)['status'],'unknown')

    def test_server_rejects_duplicate_before_spawn(self):
        import server
        old=server.state.copy()
        try:
            server.state['status']='running'
            server.current_process=None
            with self.assertRaises(server.HTTPException) as exc:
                asyncio.run(server.api_run(server.RunRequest(lat=50,lon=0)))
            self.assertEqual(exc.exception.status_code,400)
        finally:
            server.state.update(old)

    def test_server_validates_geometry_and_hides_stale_outputs(self):
        import server
        from pydantic import ValidationError
        for kwargs in [{'lat':91,'lon':0},{'tile_grid':2},{'area_width_m':-1},{'lat':50}]:
            with self.assertRaises(ValidationError):server.RunRequest(**kwargs)
        server.state['status']='idle'
        response=asyncio.run(server.api_status())
        self.assertFalse(any(response['outputs'].values()))

if __name__ == '__main__':
    unittest.main()
