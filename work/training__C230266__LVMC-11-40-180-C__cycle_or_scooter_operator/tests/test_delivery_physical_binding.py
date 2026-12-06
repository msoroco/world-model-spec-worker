"""Independent delivery requires the source-derived full pass measurement."""
import copy
import unittest

from delivery_audit import check_result


class DeliveryPhysicalBindingTests(unittest.TestCase):
    def test_completion_flag_requires_measured_full_pass(self):
        case = 'training__C230266__LVMC-11-40-180-C__cycle_or_scooter_operator__probe_a'
        result = {
            'case_id': case,
            'provenance_kind': 'native',
            'diagnostic_fixture': False,
            'behavior_attempted': True,
            'maneuver_completed': True,
            'measured_values': {
                'source_kind': 'live_external_microphone',
                'rider_id': 17, 'pedestrian_id': 19,
                'minimum_lateral_footprint_gap_m': 0.7,
                'first_footprint_overlap_frame': 100,
                'first_full_ahead_frame': 200,
            },
            'physical_acceptance_claimed': False,
            'legal_verdict_claimed': False,
            'recording_evidence': [{'name': name} for name in (
                'rider_and_pedestrian_footprints', 'pedestrian_location_audio',
                'sidewalk_map_context', 'four_source_views')],
        }
        self.assertIsNone(check_result(result, case))
        for source_kind in ('synthetic_cpu', None):
            changed = copy.deepcopy(result)
            changed['measured_values']['source_kind'] = source_kind
            with self.assertRaisesRegex(ValueError, 'live pedestrian microphone source missing'):
                check_result(changed, case)
        for overlap, ahead in ((None, 200), (100, None),
                               (200, 100), (100, 600)):
            changed = copy.deepcopy(result)
            changed['measured_values']['first_footprint_overlap_frame'] = overlap
            changed['measured_values']['first_full_ahead_frame'] = ahead
            with self.assertRaisesRegex(ValueError, 'measured full pass missing'):
                check_result(changed, case)
        changed = copy.deepcopy(result)
        changed['maneuver_completed'] = False
        with self.assertRaisesRegex(ValueError, 'pass incomplete'):
            check_result(changed, case)
        for gap in (float('nan'), float('inf'), True):
            changed = copy.deepcopy(result)
            changed['measured_values']['minimum_lateral_footprint_gap_m'] = gap
            with self.assertRaisesRegex(ValueError, 'rider and pedestrian measurements'):
                check_result(changed, case)

if __name__ == '__main__':
    unittest.main()
