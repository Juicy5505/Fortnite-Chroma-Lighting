"""Extended keyboard frame (CHROMA_CUSTOM2) layout, fallback and build underglow."""
from pathlib import Path
import ctypes as C
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import underglow
import sdk
from builds import BuildPad, MATERIALS, SWEEP_SECONDS, COMBO_HOLD, COMBO_FADE, UNDERGLOW_ROWS


def keys(rgb=(0, 0, 0)):
    return [[rgb for _ in range(22)] for _ in range(6)]


class BufferTests(unittest.TestCase):
    def test_buffer_matches_custom2_struct(self):
        frame = keys((10, 20, 30))
        values = underglow.buffer(frame, underglow.compose(frame))
        self.assertEqual(len(values), underglow.BUFFER_LENGTH)
        self.assertEqual(underglow.BUFFER_LENGTH, 8*24 + 6*22)
        key_part = values[8*24:]
        self.assertTrue(all(v & underglow.KEY_FLAG for v in key_part))
        self.assertEqual(key_part[0] & 0xFFFFFF, 10 | 20 << 8 | 30 << 16)

    def test_key_layer_keeps_exact_key_placement(self):
        frame = keys()
        frame[3][19] = (255, 0, 0)
        values = underglow.buffer(frame, underglow.compose(frame))
        key_part = values[8*24:]
        lit = [i for i, v in enumerate(key_part) if v & 0xFFFFFF]
        self.assertEqual(lit, [3*22 + 19])

    def test_ambient_follows_scene_and_keeps_border_lit(self):
        frame = keys()
        for r in range(5):
            frame[r][10] = (0, 0, 200)
        grid = underglow.ambient(frame)
        self.assertEqual(grid[2][11], (0, 0, 200))       # inner cell mirrors key (1,10)
        self.assertGreater(grid[7][11][2], 0)            # bottom border lit via column mean
        self.assertEqual(grid[7][3], (0, 0, 0))          # dark columns stay dark

    def test_effect_cells_are_drawn_over_ambient(self):
        frame = keys((50, 50, 50))
        grid = underglow.compose(frame, {(7, 0): (255, 0, 0), (9, 0): (1, 1, 1)})
        self.assertEqual(grid[7][0], (255, 0, 0))
        self.assertEqual(len(grid), 8)


class FakeDll:
    def __init__(self, extended_rc=0):
        self.extended_rc = extended_rc
        self.calls = []

    def CreateKeyboardEffect(self, effect, data, effect_id):
        self.calls.append((effect, len(data._obj)))
        return self.extended_rc if effect == underglow.EFFECT_TYPE else 0

    def __getattr__(self, name):
        if name.startswith('Create'):
            return lambda *a: 0
        return lambda *a: 0


class SdkFallbackTests(unittest.TestCase):
    def chroma(self, rc):
        chroma = sdk.Chroma()
        chroma.dll = FakeDll(rc)
        chroma.geometry = {name: (rows, cols) for name, (_, _, rows, cols) in sdk.DEVICES.items()}
        chroma.probe = lambda force=False: None
        chroma.keyboard_extended = True
        return chroma

    def test_extended_frame_is_sent_with_324_values(self):
        chroma = self.chroma(0)
        chroma.send(keys((5, 5, 5)), {'underglow': {(7, 0): (255, 0, 0)}})
        self.assertEqual(chroma.dll.calls, [(underglow.EFFECT_TYPE, underglow.BUFFER_LENGTH)])
        self.assertTrue(chroma.keyboard_extended)

    def test_rejected_extended_frame_falls_back_for_the_session(self):
        chroma = self.chroma(1009)
        chroma.send(keys((5, 5, 5)))
        # Immediate and effect-ID creates both reject type 9, so it is the frame type.
        self.assertEqual(chroma.dll.calls, [(underglow.EFFECT_TYPE, 324), (underglow.EFFECT_TYPE, 324), (2, 132)])
        self.assertTrue(chroma.immediate)
        self.assertFalse(chroma.keyboard_extended)
        self.assertIn('1009', chroma.diagnostics['keyboard_mode'])
        chroma.send(keys((6, 6, 6)))
        self.assertEqual(chroma.dll.calls[-1], (2, 132))


class BuildUnderglowTests(unittest.TestCase):
    def pad(self, *times, material='brick'):
        pad = BuildPad()
        pad.placements = [(t, material) for t in times]
        return pad

    def test_nothing_without_placements_or_brightness(self):
        self.assertEqual(BuildPad().underglow(1), {})
        self.assertEqual(self.pad(0).underglow(.2, 0), {})

    def test_sweep_moves_left_to_right_in_material(self):
        pad = self.pad(0)
        def brightest(now):
            cells = pad.underglow(now)
            return max(cells, key=lambda k: sum(cells[k]))[1]
        self.assertLess(brightest(.1), brightest(.3))
        self.assertLess(brightest(.3), brightest(.5))
        self.assertEqual(pad.underglow(SWEEP_SECONDS + .01), {})
        r, g, b = pad.underglow(.3)[(0, brightest(.3) - 1)]
        self.assertGreater(r, b)  # brick is red-dominant

    def test_combo_meter_fills_wrist_rest_and_fades(self):
        two = self.pad(0, 1).underglow(1 + SWEEP_SECONDS + .1)
        four = self.pad(0, 1, 2, 3).underglow(3 + SWEEP_SECONDS + .1)
        bottom = UNDERGLOW_ROWS - 1
        self.assertTrue(all(r == bottom for r, _ in two))
        self.assertLess(len(two), len(four))
        self.assertEqual(self.pad(0, 1).underglow(1 + COMBO_HOLD + COMBO_FADE + .01), {})
        self.assertEqual(self.pad(0, 5).underglow(5 + SWEEP_SECONDS + .1), {})  # gap breaks combo

    def test_combo_counts_only_the_latest_chain(self):
        pad = self.pad(0, 1, 5, 6, 7)
        self.assertEqual(pad.combo(7), 3)


if __name__ == '__main__':
    unittest.main()
