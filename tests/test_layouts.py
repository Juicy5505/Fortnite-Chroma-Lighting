"""Installed metadata must not masquerade as live or physical evidence."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from layouts import device_layouts


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.record = {'param': {'category': 'accessory', 'productName': 'Razer Bungee V3 Chroma',
            'containerId': '{00000000-0000-0000-0000-000000000001}',
            'ledConfig': {'VID': 0x1532, 'PID': 0x0F1D, 'MatrixMaxRow': 5, 'MatrixMaxCol': 3,
                'LedMatrix': [{'DevicePos': [0, i], 'MatrixPos': cell} for i, cell in enumerate(
                    [[0,1],[1,2],[2,2],[3,2],[4,1],[3,0],[2,0],[1,0]])]}}}

    def write(self, name='device.json'):
        (self.directory / name).write_text(json.dumps(self.record))

    def test_geometry_distinguishes_physical_reference_from_sdk(self):
        self.write()
        device, = device_layouts(self.directory)['devices']
        self.assertEqual(device['windows_matrix'], {'rows': 5, 'columns': 3})
        self.assertEqual(device['physical_reference']['columns'], 8)
        self.assertEqual(device['mapped_led_count'], 8)
        self.assertIsNone(device['connected'])
        self.assertIsNone(device['last_sdk_result'])
        self.assertFalse(device['physical_verified'])

    def test_duplicates_and_malformed_records_do_not_hide_valid_map(self):
        self.write(); self.write('duplicate.json')
        (self.directory / 'broken.json').write_text('{')
        self.record['param']['ledConfig']['LedMatrix'][0]['MatrixPos'] = [30, 0]
        self.write('invalid.json')
        result = device_layouts(self.directory)
        self.assertEqual(len(result['devices']), 1)
        self.assertEqual(result['skipped_records'], 2)

    def test_stale_results_are_not_reported_as_live(self):
        self.write()
        target = 'bungee:00000000-0000-0000-0000-000000000001'
        state = {'fresh': True, 'sdk_diagnostics': {'connections': {target: {'connected': None, 'result': 50}}},
                 'sdk_last_result': {target: 0}}
        device, = device_layouts(self.directory, state)['devices']
        self.assertEqual(device['last_sdk_result'], 0)
        self.assertIsNone(device['connected'])
        state['fresh'] = False
        self.assertIsNone(device_layouts(self.directory, state)['devices'][0]['last_sdk_result'])

    def test_family_connection_and_render_geometry_are_separate(self):
        self.record['param'].update(category='mouse', productName='Razer Mamba Elite')
        config = self.record['param']['ledConfig']
        config.update(PID=0x006C, MatrixMaxRow=9, MatrixMaxCol=5)
        self.write()
        state = {'fresh': True, 'sdk_diagnostics': {'connections': {'mouse': {'result': 0, 'connected': True}}}}
        device, = device_layouts(self.directory, state)['devices']
        self.assertTrue(device['connected'])
        self.assertEqual(device['windows_matrix']['columns'], 5)
        self.assertEqual(device['render_frame']['columns'], 7)
        self.assertEqual(device['physical_reference']['columns'], 20)

    def test_missing_metadata_directory_is_explicit(self):
        result = device_layouts(self.directory / 'missing')
        self.assertFalse(result['metadata_available'])
        self.assertEqual(result['devices'], [])


if __name__ == '__main__':
    unittest.main()
