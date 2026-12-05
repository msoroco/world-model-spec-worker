import json
import unittest
from pathlib import Path
import runner
import parking_controller

class SelectedReference(unittest.TestCase):
    def test_exact_sources_and_cameras(self):
        result=runner.check()
        self.assertTrue(result['source_bound'])
        self.assertEqual(result['frames'],240)
        self.assertFalse(result['original_native_observed'])
        cfg=json.loads((Path(__file__).resolve().parents[1]/'config.json').read_text())
        self.assertEqual(cfg['requested_target_x_m'],40 if cfg['case_id'].endswith('__reference') else 60)
        self.assertEqual([(v['width'],v['height']) for v in cfg['cameras']],
                         [(1920,1080),(1280,720),(1280,720),(1280,720)])

    def test_controller_uses_measured_speed(self):
        cfg=json.loads((Path(__file__).resolve().parents[1]/'config.json').read_text())
        target=cfg['requested_target_x_m']
        far=parking_controller.command(5,-6.8,2,target,-6.8)
        near=parking_controller.command(target-1,-6.8,2,target,-6.8)
        self.assertEqual(far['phase'],'approach')
        self.assertEqual(near['phase'],'brake_to_park')
        self.assertEqual(near['throttle'],0)

    def test_candidate_camera_and_speed_mechanisms(self):
        cfg=json.loads((Path(__file__).resolve().parents[1]/'config.json').read_text())
        cameras=runner.camera_plan(cfg['camera_policy'])
        self.assertEqual([x[0] for x in cameras],list(runner.VIEWS))
        self.assertEqual(cameras[0][4][2],45 if cfg['camera_policy']=='elevated_overview' else 35)
        self.assertAlmostEqual(runner.approach_speed(cfg),(cfg['requested_target_x_m']-5)*20/cfg['requested_approach_frames'])
        with self.assertRaisesRegex(ValueError,'camera policy'):
            runner.camera_plan('unknown')

if __name__=='__main__': unittest.main()
