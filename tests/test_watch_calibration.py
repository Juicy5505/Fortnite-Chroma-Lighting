from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import storyboard


class StoryboardTests(unittest.TestCase):
    def test_device_flash_covers_free_cells_and_blends_existing_cells(self):
        for device, size in [('mouse', 63), ('bungee', 15)]:
            cells = {(0, 0): (10, 30, 50)}
            cue = {device + '_cells': cells, device: ((210, 130, 50), .5)}
            result = storyboard.device_cells(cue, device)
            self.assertEqual(len(result), size)
            self.assertEqual(result[0, 0], (110, 80, 50))
            self.assertEqual(result[0, 1], (210, 130, 50, .5))
            self.assertEqual(storyboard.css(result[0, 0]), '#6e5032')
            self.assertEqual(storyboard.css(result[0, 1]), '#694119')
            self.assertEqual(cells, {(0, 0): (10, 30, 50)})
