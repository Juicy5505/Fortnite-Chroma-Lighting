from dataclasses import replace
from pathlib import Path
import colorsys
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from effects import EFFECTS, RARITY_HUES, frame
from gameplay import Gameplay, Hud

class CombatAnimationTests(unittest.TestCase):
    def test_reload_uses_all_rarity_hues_and_neutral_unknown(self):
        for rarity in [*RARITY_HUES, 'unknown']:
            pixels = frame('reload', .3, brightness=1, rarity=rarity)
            peak = max((rgb for row in pixels for rgb in row), key=max)
            hue, saturation, value = colorsys.rgb_to_hsv(*(v / 255 for v in peak))
            self.assertGreater(value, .3)
            if rarity in ('common', 'unknown'):
                self.assertTrue(all(r == g == b for row in pixels for r, g, b in row))
            else:
                difference = abs(hue - RARITY_HUES[rarity])
                self.assertLess(min(difference, 1 - difference), .015)

    def test_reload_moves_up_and_elimination_moves_right_then_fades(self):
        def center(mode, fraction, axis):
            pixels = frame(mode, EFFECTS[mode].duration * fraction, brightness=1)
            samples = [(r if axis == 'row' else c, max(rgb))
                       for r, row in enumerate(pixels) for c, rgb in enumerate(row)]
            return sum(position * weight for position, weight in samples) / sum(w for _, w in samples)
        self.assertGreater(center('reload', .15, 'row'), center('reload', .6, 'row') + 1.5)
        self.assertGreater(center('elimination', .6, 'column'), center('elimination', .15, 'column') + 5)
        for mode in ('reload', 'elimination', 'shield_break'):
            def peak(fraction):
                return max(max(rgb) for row in frame(mode, EFFECTS[mode].duration * fraction, brightness=1) for rgb in row)
            self.assertGreater(peak(.35), peak(1) + 80)

    def test_shield_shards_stay_cyan_and_change_shape(self):
        early = frame('shield_break', .15, brightness=1)
        later = frame('shield_break', .6, brightness=1)
        self.assertNotEqual(tuple(max(rgb) > 70 for row in early for rgb in row),
                            tuple(max(rgb) > 70 for row in later for rgb in row))
        for pixels in (early, later):
            r, g, b = max((rgb for row in pixels for rgb in row), key=max)
            self.assertGreater(b, r)
            self.assertGreater(g, r)

    def test_refill_captures_rarity_and_shield_break_overrides_reload(self):
        for rarity in RARITY_HUES:
            game = Gameplay()
            first = Hud(sequence=1, observed=10., in_match=True, selection=(172,180,6),
                        weapon='rifle', ammo=5, rarity=rarity, rarity_confidence=.95, health=100, shield=100)
            game.tick(10., True, True, first)
            game.tick(10.2, True, True, replace(first, sequence=2, observed=10.2))
            game.tick(10.6, True, True, replace(first, sequence=3, observed=10.6, ammo=30))
            self.assertEqual(game.action.mode, 'reload')
            self.assertEqual(game.action.rarity, rarity)
            self.assertAlmostEqual(game.action.until - game.action.started, EFFECTS['reload'].duration)
            game.tick(10.8, True, True, replace(first, sequence=4, observed=10.8, ammo=30, shield=0))
            self.assertEqual(game.action.mode, 'shield_break')

if __name__ == '__main__':
    unittest.main()
