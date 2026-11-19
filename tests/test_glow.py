"""Underglow / wrist-rest / peripheral follow-through cues (0.2.24). No physical LED claims."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import glow
import underglow
import sdk
from glow import (Glow, RING, COMET_START, COMET_SECONDS, SPLIT_SECONDS, STORM_RAMP, STORM_GRACE,
                  WRIST, EDIT_LEVEL, BLUEPRINT, FLASH_SECONDS, BUNGEE_DELAY, PLACE_HANDOFF,
                  MOUSE_CELLS, BUNGEE_CELLS, GOLD)


def brightest(cells):
    return max(cells, key=lambda k: cells[k][3] * sum(cells[k][:3]))


class RingTests(unittest.TestCase):
    def test_ring_is_the_closed_border(self):
        self.assertEqual(len(RING), 60)
        self.assertEqual(len(set(RING)), 60)
        for (r, c), (r2, c2) in zip(RING, RING[1:] + RING[:1]):
            self.assertEqual(abs(r - r2) + abs(c - c2), 1)
        self.assertTrue(all(r in (0, 7) or c in (0, 23) for r, c in RING))


class CometTests(unittest.TestCase):
    def test_comet_laps_once_and_ends(self):
        self.assertEqual(glow.comet(-.01), {})
        self.assertEqual(glow.comet(COMET_SECONDS), {})
        heads = [RING.index(brightest(glow.comet(t))) for t in (0, .3, .6, .9, 1.2)]
        steps = [(b - a) % len(RING) for a, b in zip(heads, heads[1:])]
        self.assertEqual(heads[0], COMET_START)
        self.assertTrue(all(10 <= s <= 14 for s in steps), steps)

    def test_comet_tail_never_wraps_ahead_of_the_start(self):
        early = glow.comet(.05)
        self.assertLessEqual(len(early), 3)
        r, g, b, a = early[RING[COMET_START]]
        self.assertGreater(r, b)  # gold, not white or blue

    def test_brightness_zero_is_dark(self):
        self.assertEqual(glow.comet(.5, 0), {})


class SplitTests(unittest.TestCase):
    def test_crack_starts_in_the_middle_and_moves_outward(self):
        def front(age):
            cells = glow.split(age)
            lit = {c for (r, c), v in cells.items() if v[3] > .5}
            return min(abs(c - glow.CENTER) for c in lit), max(abs(c - glow.CENTER) for c in lit)
        self.assertLess(front(.05)[1], 2)
        self.assertGreater(front(.5)[1], front(.2)[1])
        self.assertEqual(glow.split(SPLIT_SECONDS), {})

    def test_split_turns_cyan(self):
        cells = glow.split(.6)
        r, g, b, _ = cells[brightest(cells)]
        self.assertGreater(b, r)
        self.assertGreater(g, r)


class StormTests(unittest.TestCase):
    def reach(self, cells):
        return max(min(c, 23 - c) for (_, c), v in cells.items() if v[3] > .2) + 1

    def test_storm_creeps_in_from_both_ends_over_time(self):
        g = Glow()
        early = glow.storm(*g.storm_state(True, 0.), 0.)
        for t in range(1, int(STORM_RAMP)):
            g.storm_state(True, float(t))
        late = glow.storm(*g.storm_state(True, STORM_RAMP), STORM_RAMP)
        self.assertLess(self.reach(early), self.reach(late))
        self.assertIn((3, 0), late)
        self.assertIn((3, 23), late)
        self.assertNotIn((3, 11), early)
        r, g_, b, _ = late[(3, 0)]
        self.assertGreater(b, g_)
        self.assertGreater(r, g_)  # purple

    def test_short_gap_keeps_depth_and_long_gap_resets(self):
        g = Glow()
        for t in range(21):
            g.storm_state(True, float(t))
        strength, depth = g.storm_state(False, 20.5)
        self.assertGreater(strength, 0)
        self.assertAlmostEqual(depth, 20 / STORM_RAMP)
        _, depth = g.storm_state(True, 22.)
        self.assertAlmostEqual(depth, 22 / STORM_RAMP)
        self.assertEqual(g.storm_state(False, 22. + STORM_GRACE + .1), (0., 0.))
        _, depth = g.storm_state(True, 30.)
        self.assertEqual(depth, 0.)


class WristRestTests(unittest.TestCase):
    def test_heartbeat_touches_only_the_wrist_rest_and_beats(self):
        cells = glow.heartbeat(0.)
        self.assertEqual({r for r, _ in cells}, {WRIST})
        peak = cells[(WRIST, 12)][3]
        rest = glow.heartbeat(.8)[(WRIST, 12)][3]
        self.assertGreater(peak, 3 * rest)
        self.assertGreater(cells[(WRIST, 12)][3], cells[(WRIST, 0)][3])
        r, g, b, _ = cells[(WRIST, 12)]
        self.assertGreater(r, 4 * max(g, b))

    def test_edit_is_dim_blueprint_on_the_wrist_rest(self):
        cells = glow.edit_rest()
        self.assertEqual(len(cells), 24)
        self.assertTrue(all(v == (*BLUEPRINT, EDIT_LEVEL) for v in cells.values()))
        self.assertEqual({r for r, _ in cells}, {WRIST})


class DjTests(unittest.TestCase):
    def test_floor_follows_the_pulse(self):
        quiet = glow.dj_floor({'pulse': 0., 'phase': 0.}, [0.] * 22)
        loud = glow.dj_floor({'pulse': 1., 'phase': 0.}, [0.] * 22)
        bass = glow.dj_floor({'pulse': 0., 'phase': 0.}, [1.] * 4 + [0.] * 18)
        self.assertEqual(set(quiet), set(RING))
        cell = RING[0]
        self.assertLess(quiet[cell][3], bass[cell][3])
        self.assertLess(bass[cell][3], loud[cell][3])
        self.assertEqual(glow.dj_floor(None, None)[cell][3], .12)


class FrameTests(unittest.TestCase):
    def test_idle_frame_is_empty(self):
        out = Glow().frame(1.)
        self.assertEqual(out, {'underglow': {}, 'mouse': None, 'bungee': None, 'keys': {},
                               'mouse_cells': {}, 'bungee_cells': {}})

    def test_comet_draws_over_build_and_build_over_heartbeat(self):
        g = Glow()
        build = {(WRIST, 5): (0, 255, 0)}
        out = g.frame(10., low_health=True, build=build)
        self.assertEqual(out['underglow'][(WRIST, 5)][:3], (0, 255, 0))
        self.assertEqual(out['underglow'][(WRIST, 5)][3], 1.)
        out = g.frame(10., history=[{'mode': 'elimination', 'at': 10.}],
                      build={RING[COMET_START]: (0, 255, 0)})
        r, g_, b, _ = out['underglow'][RING[COMET_START]]
        self.assertGreater(r, b)

    def test_elimination_finishes_on_mouse_then_bungee(self):
        g = Glow()
        history = [{'mode': 'elimination', 'at': 0.}]
        during = g.frame(COMET_SECONDS - .1, history=history)
        self.assertIsNone(during['mouse'])
        landed = g.frame(COMET_SECONDS + .01, history=history)
        self.assertIsNotNone(landed['mouse'])
        self.assertIsNone(landed['bungee'])
        later = g.frame(COMET_SECONDS + BUNGEE_DELAY + .05, history=history)
        self.assertEqual(later['bungee'][0], GOLD)
        self.assertGreater(later['bungee'][1], later['mouse'][1])
        gone = g.frame(COMET_SECONDS + BUNGEE_DELAY + FLASH_SECONDS + .01, history=history)
        self.assertIsNone(gone['mouse'])
        self.assertIsNone(gone['bungee'])

    def test_placement_hands_off_after_the_sweep(self):
        g = Glow()
        rgb = (200, 60, 40)
        self.assertIsNone(g.frame(PLACE_HANDOFF - .05, placement=(0., rgb))['mouse'])
        out = g.frame(PLACE_HANDOFF + .02, placement=(0., rgb))
        self.assertEqual(out['mouse'][0], rgb)


class OverrideBlendTests(unittest.TestCase):
    def test_follow_blends_owned_cells_and_marks_free_cells_rgba(self):
        out = glow.follow({(0, 0): (0, 0, 0)}, MOUSE_CELLS, (200, 100, 0), .5)
        self.assertEqual(out[(0, 0)], (100, 50, 0))
        self.assertEqual(out[(1, 1)], (200, 100, 0, .5))
        self.assertEqual(len(out), len(MOUSE_CELLS))
        self.assertEqual(glow.follow(None, BUNGEE_CELLS, (1, 1, 1), 0), {})

    def test_sdk_blend_and_underglow_compose_accept_rgba(self):
        self.assertEqual(sdk.blend((100, 100, 100), (200, 0, 0, .5)), (150, 50, 50))
        self.assertEqual(sdk.blend((100, 100, 100), (1, 2, 3)), (1, 2, 3))
        keys = [[(100, 100, 100)] * 22 for _ in range(6)]
        grid = underglow.compose(keys, {(3, 5): (200, 0, 0, .5), (3, 6): (9, 9, 9)})
        self.assertEqual(grid[3][5], (150, 50, 50))
        self.assertEqual(grid[3][6], (9, 9, 9))


if __name__ == '__main__':
    unittest.main()
