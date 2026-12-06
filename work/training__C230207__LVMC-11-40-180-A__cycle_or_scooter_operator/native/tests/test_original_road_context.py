"""The original bicycle audit must inspect the saved road and sign source."""
import unittest
import xml.etree.ElementTree as ET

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
        context['native_sign_survey'] = dict(ET.fromstring(road).find('road/signals/signal').attrib)
        context['native_sidewalk_survey'] = [
            {'requested_x_m': x, 'native_xyz_m': [x, -5, 0],
             'road_id': 1, 'lane_id': -2} for x in (-40, 0, 40)]
        self.assertTrue(check_original_road_context(road, context)['sign_source_joined'])
        with self.assertRaisesRegex(ValueError, 'road, sidewalk or sign source differs'):
            check_original_road_context(road.replace('type="sidewalk"', 'type="driving"'), context)
        with self.assertRaisesRegex(ValueError, 'road, sidewalk or sign source differs'):
            check_original_road_context(road.replace('s="25" t="-6.2"', 's="25" t="-5"'), context)
        with self.assertRaisesRegex(ValueError, 'road, sidewalk or sign source differs'):
            check_original_road_context(road, {**context, 'sign_x_m': -54})
        with self.assertRaisesRegex(ValueError, 'road, sidewalk or sign source differs'):
            check_original_road_context(road, {**context, 'native_sign_survey':
                                               {**context['native_sign_survey'], 't': '-5'}})
        with self.assertRaisesRegex(ValueError, 'road, sidewalk or sign source differs'):
            changed = [dict(row) for row in context['native_sidewalk_survey']]
            changed[1]['native_xyz_m'] = [0, -2, 0]
            check_original_road_context(road, {**context, 'native_sidewalk_survey': changed})
