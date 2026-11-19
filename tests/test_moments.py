"""Match-moment cues (0.2.26). Frame data only; no physical LED claims."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import glow
import moments
from moments import (RING, WRIST, COLS, CONSUMABLE_CUES, VICTORY_SECONDS, DOWNED_SECONDS,
                     ELIMINATED_SECONDS, RELOAD_SECONDS, DAMAGE_SECONDS, SHIELD_HIT_SECONDS,
                     REBOOT_SECONDS, HEAL_GLINT)


def lit(cells, threshold=.05):
    return {cell for cell, v in cells.items() if v[3] > threshold}


class CueTests(unittest.TestCase):
    def test_every_cue_ends(self):
        self.assertEqual(moments.victory(VICTORY_SECONDS), {})
        self.assertEqual(moments.siren(DOWNED_SECONDS), {})
        self.assertEqual(moments.drain(ELIMINATED_SECONDS), {})
        self.assertEqual(moments.reboot_rise(REBOOT_SECONDS), {})
        self.assertEqual(moments.reload_bar(RELOAD_SECONDS, 'rare'), {})
        self.assertEqual(moments.vignette(DAMAGE_SECONDS), {})
        self.assertEqual(moments.shield_ripple(SHIELD_HIT_SECONDS), {})
        self.assertEqual(moments.heal_bar('mini', CONSUMABLE_CUES['mini'][0] + HEAL_GLINT), {})
        self.assertEqual(moments.heal_bar('unknown', 1.), {})

    def test_victory_covers_the_ring_with_bursts(self):
        cells = moments.victory(1.)
        self.assertEqual(set(cells), set(RING))
        self.assertGreater(max(v[3] for v in cells.values()), .8)

    def test_siren_rotates(self):
        a = max(moments.siren(0.).items(), key=lambda kv: kv[1][3])[0]
        b = max(moments.siren(.3).items(), key=lambda kv: kv[1][3])[0]
        self.assertNotEqual(a, b)

    def test_drain_shrinks_to_the_wrist_rest(self):
        early, late = lit(moments.drain(.2)), lit(moments.drain(2.4))
        self.assertGreater(len(early), len(late))
        self.assertTrue(late)
        self.assertTrue(all(r == WRIST for r, _ in late))

    def test_heal_bar_fills_left_to_right_then_glints(self):
        seconds = CONSUMABLE_CUES['big'][0]
        quarter = moments.heal_bar('big', seconds * .25)
        self.assertGreater(quarter[(WRIST, 1)][3], quarter[(WRIST, COLS - 2)][3])
        full = moments.heal_bar('big', seconds * .99)
        self.assertGreater(full[(WRIST, COLS - 2)][3], .8)
        glint = moments.heal_bar('big', seconds + .05)
        self.assertEqual({r for r, _ in glint}, {WRIST})
        self.assertGreater(min(sum(v[:3]) for v in glint.values()), 400)

    def test_shields_read_blue_and_heals_read_green(self):
        for item in ('mini', 'big'):
            r, g, b = CONSUMABLE_CUES[item][1]
            self.assertGreater(b, max(r, g))
        for item in ('medkit', 'medmist'):
            r, g, b = CONSUMABLE_CUES[item][1]
            self.assertGreater(g, max(r, b))

    def test_reload_uses_rarity_and_has_notches(self):
        cells = moments.reload_bar(RELOAD_SECONDS * .7, 'epic')
        brightest = max(cells.values(), key=lambda v: v[3])
        r, g, b, _ = brightest
        self.assertGreater(b, g)          # epic is purple
        alphas = [cells[(WRIST, c)][3] for c in range(COLS)]
        self.assertLess(min(alphas), .5 * max(alphas))

    def test_shield_ripple_spreads(self):
        center = (3, 12)
        early = moments.shield_ripple(.02)
        late = moments.shield_ripple(.4)
        self.assertGreater(early.get(center, (0, 0, 0, 0))[3], late.get(center, (0, 0, 0, 0))[3])

    def test_brightness_zero_is_dark(self):
        for cells in (moments.victory(1., 0.), moments.siren(.5, 0.), moments.drain(.5, 0.),
                      moments.heal_bar('chug', 2., 0.), moments.reload_bar(.3, 'rare', 0.),
                      moments.vignette(.1, 0.), moments.victory_mouse(1., 0.)):
            self.assertTrue(all(max(v[:3]) == 0 for v in cells.values()))


class FrameTests(unittest.TestCase):
    def test_frame_layers_and_peripherals(self):
        history = [{'mode': 'victory', 'at': 10.}, {'mode': 'damage', 'at': 10.9}]
        out = moments.frame(11., history, None)
        self.assertTrue(out['above'])
        self.assertEqual(len(out['mouse']), 63)
        self.assertEqual(len(out['bungee']), 15)
        self.assertEqual(moments.frame(30., history, None)['above'], {})

    def test_latest_event_picks_newest(self):
        at, entry = moments.latest_event([{'mode': 'reload', 'at': 1., 'rarity': 'rare'},
                                          {'mode': 'reload', 'at': 2., 'rarity': 'epic'}], 'reload')
        self.assertEqual((at, entry['rarity']), (2., 'epic'))

    def test_glow_frame_carries_moments(self):
        g = glow.Glow()
        out = g.frame(5., action=('medkit', 2.))
        self.assertIn((WRIST, 0), out['underglow'])
        out = g.frame(5., history=[{'mode': 'eliminated', 'at': 4.}])
        self.assertEqual(len(out['mouse_cells']), 63)
        self.assertEqual(glow.Glow().frame(5.)['underglow'], {})

    def test_heal_bar_sits_over_the_heartbeat(self):
        g = glow.Glow()
        out = g.frame(5., low_health=True, action=('medkit', 0.))
        r, g_, b, _ = out['underglow'][(WRIST, 0)]
        self.assertGreater(g_, r)


if __name__ == '__main__':
    unittest.main()
