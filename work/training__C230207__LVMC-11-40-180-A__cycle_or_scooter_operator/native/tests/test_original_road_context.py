"""The original bicycle audit must inspect the saved road and sign source."""
import unittest

from delivery_audit import check_original_road_context
from geometry import SIGN_NAME, open_drive


class OriginalRoadContextTests(unittest.TestCase):
    def test_road_sidewalk_and_sign_join(self):
        context = {'street_name': 'Fremont Street', 'sign_id': '100',
                   'sign_text': SIGN_NAME, 'sign_orientation': 'positive_s',
                   'sign_x_m': -55,
                   'sidewalk_xy_m': [[-60, -6.5], [60, -6.5],
                                     [60, -3.5], [-60, -3.5]]}
        road = open_drive()
        self.assertTrue(check_original_road_context(road, context)['sign_source_joined'])
        with self.assertRaisesRegex(ValueError, 'road, sidewalk or sign source differs'):
            check_original_road_context(road.replace('type="sidewalk"', 'type="driving"'), context)
        with self.assertRaisesRegex(ValueError, 'road, sidewalk or sign source differs'):
            check_original_road_context(road.replace('s="25" t="-6.2"', 's="25" t="-5"'), context)
        with self.assertRaisesRegex(ValueError, 'road, sidewalk or sign source differs'):
            check_original_road_context(road, {**context, 'sign_x_m': -54})
