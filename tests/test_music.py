"""Music / emote director (0.2.25). Audio summaries only; no physical LED claims."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import glow
import music
from music import (MusicDirector, PALETTES, KICKS_PER_PALETTE, RING, KICK_ORIGIN, WRIST,
                   DROP_FLASH, DROP_SECONDS, QUIET_AFTER, RESET_GAP)


def motion(pulse=0., energy=.2, treble=0.):
    return {'pulse': pulse, 'phase': 0., 'energy': energy, 'treble': treble}


def kick(d, t):
    """One kick: rising pulse edge then decay over the next tick."""
    d.step(t, motion(0.))
    return d.step(t + .05, motion(.9))


class DirectorTests(unittest.TestCase):
    def test_ring_matches_glow(self):
        self.assertEqual(RING, glow.RING)
        self.assertEqual(RING[KICK_ORIGIN], (WRIST, 12))

    def test_kicks_are_rising_pulse_edges(self):
        d = MusicDirector()
        d.step(0., motion(0.))
        state = d.step(.05, motion(.8))
        self.assertEqual(state['kicks'], [.05])
        state = d.step(.10, motion(.6))     # decaying pulse is not a new kick
        self.assertEqual(d.kick_count, 1)

    def test_palette_rotates_every_sixteen_kicks_with_a_fade(self):
        d = MusicDirector()
        for i in range(KICKS_PER_PALETTE - 1):
            kick(d, i * .5)
        self.assertEqual(d.palette, 0)
        t = (KICKS_PER_PALETTE - 1) * .5
        kick(d, t)
        self.assertEqual(d.palette, 1)
        start = d.colors(t + .05)
        end = d.colors(t + 5.)
        self.assertNotEqual(start, end)
        self.assertEqual(end, PALETTES[1][1])

    def test_drop_needs_a_breakdown_then_a_surge(self):
        d = MusicDirector()
        t = 0.
        for _ in range(100):                 # steady groove builds the long-run level
            d.step(t, motion(energy=.3)); t += .1
        self.assertIsNone(d.drop_at)
        for _ in range(30):                  # breakdown arms the drop
            d.step(t, motion(energy=.05)); t += .1
        self.assertTrue(d.armed)
        for _ in range(20):                  # surge fires it once
            d.step(t, motion(energy=.95)); t += .1
        self.assertIsNotNone(d.drop_at)
        first = d.drop_at
        for _ in range(20):
            d.step(t, motion(energy=.95)); t += .1
        self.assertEqual(d.drop_at, first)   # no retrigger while it stays loud

    def test_quiet_emote_and_new_emote_reset(self):
        d = MusicDirector()
        self.assertFalse(d.step(0., motion(energy=0.))['quiet'])
        self.assertTrue(d.step(QUIET_AFTER + .1, motion(energy=0.))['quiet'])
        d.palette = 3
        d.step(QUIET_AFTER + RESET_GAP + 1, motion(energy=.4))
        self.assertIsNone(d.quiet_since)
        self.assertEqual(d.palette, 3)       # palette survives between emotes

    def test_peak_holds_then_falls(self):
        d = MusicDirector()
        d.step(0., motion(energy=.5))
        loud = d.peak
        d.step(.2, motion(energy=0.))
        self.assertEqual(d.peak, loud)
        d.step(1.2, motion(energy=0.))
        self.assertLess(d.peak, loud)


class RenderTests(unittest.TestCase):
    def state(self, **kw):
        base = {'now': 10., 'colors': PALETTES[0][1], 'palette': 'Neon Night', 'pulse': 0.,
                'level': 0., 'peak': 0., 'kicks': [], 'drop_at': None, 'phase': 0.,
                'quiet': False, 'bass': 0., 'mid': 0., 'treble': 0.}
        base.update(kw)
        return base

    def test_kick_ring_starts_at_the_wrist_rest_and_splits(self):
        early = music.kick_rings([10.], 10.02, (255, 0, 0))
        top = max(early, key=lambda k: early[k][3])
        self.assertEqual(top[0], WRIST)
        late = music.kick_rings([10.], 10.3, (255, 0, 0))
        lit = [cell for cell, v in late.items() if v[3] > .2]
        self.assertTrue(any(c < 12 for _, c in lit) and any(c > 12 for _, c in lit))
        self.assertEqual(music.kick_rings([10.], 11., (255, 0, 0)), {})

    def test_vu_grows_from_the_center_with_a_peak_marker(self):
        colors = PALETTES[0][1]
        low = music.vu_rest(.2, .6, colors)
        high = music.vu_rest(.9, .9, colors)
        self.assertEqual({r for r, _ in high}, {WRIST})
        self.assertGreater(low[(WRIST, 12)][3], low[(WRIST, 0)][3])
        self.assertGreater(high[(WRIST, 2)][3], low[(WRIST, 2)][3])
        peak_cell = low[(WRIST, 18)]
        self.assertGreater(peak_cell[3], .9)

    def test_drop_flashes_then_chases_then_ends(self):
        flash = music.drop_burst(.05)
        self.assertEqual(len(flash), 8 * 24)
        self.assertGreater(min(sum(v[:3]) for v in flash.values()), 700)
        chase = music.drop_burst(DROP_FLASH + .2)
        self.assertEqual(set(chase), set(RING))
        self.assertEqual(music.drop_burst(DROP_SECONDS), {})
        keys = music.drop_keys(self.state(drop_at=9.7))
        self.assertTrue(keys)
        self.assertTrue(all(0 <= r < 6 and 0 <= c < 22 for r, c in keys))

    def test_sparkles_follow_treble(self):
        self.assertEqual(music.top_sparkle(0., 1., (0, 0, 255)), {})
        dense = sum(len(music.top_sparkle(1., t / 10, (0, 0, 255))) for t in range(50))
        sparse = sum(len(music.top_sparkle(.2, t / 10, (0, 0, 255))) for t in range(50))
        self.assertGreater(dense, sparse)

    def test_mouse_fills_rear_to_front_and_bungee_splits_bands(self):
        m = music.mouse(self.state(level=.5))
        self.assertEqual(len(m), 63)
        self.assertGreater(m[(8, 3)][3], m[(0, 3)][3])
        b = music.bungee(self.state(bass=1., mid=0., treble=.5))
        self.assertEqual(len(b), 15)
        self.assertGreater(b[(2, 0)][3], b[(2, 2)][3])
        self.assertGreater(b[(2, 2)][3], b[(2, 1)][3])

    def test_brightness_zero_is_dark(self):
        s = self.state(level=1., peak=1., kicks=[10.], drop_at=9.9, treble=1., quiet=True)
        for cells in (music.underglow(s, 0.), music.mouse(s, 0.), music.bungee(s, 0.)):
            self.assertTrue(all(max(v[:3]) == 0 for v in cells.values()))

    def test_apply_keys_blends(self):
        px = [[(100, 100, 100)] * 22 for _ in range(6)]
        music.apply_keys(px, {(0, 0): (200, 0, 0, .5), (9, 9): (1, 1, 1, 1.)})
        self.assertEqual(px[0][0], (150, 50, 50))


class GlowIntegrationTests(unittest.TestCase):
    def test_dj_frame_carries_music_cells(self):
        g = glow.Glow()
        g.frame(0., base='dj', motion=motion(0., .3), bands=[.4] * 22)
        out = g.frame(.05, base='dj', motion=motion(.9, .3, .4), bands=[.4] * 22)
        self.assertTrue(out['mouse_cells'])
        self.assertTrue(out['bungee_cells'])
        self.assertIn((WRIST, 12), out['underglow'])

    def test_wheel_spinner_covers_underglow_keys_mouse_and_bungee(self):
        g = glow.Glow()
        spin = g.frame(1., wheel_open=True)
        self.assertEqual(set(spin['underglow']), set(RING))
        self.assertEqual(set(spin['keys']), set(music.WHEEL_KEYS))
        self.assertEqual(set(spin['mouse_cells']),
                         {(r, c) for r in range(music.MOUSE_ROWS) for c in range(music.MOUSE_COLS)})
        self.assertEqual(set(spin['bungee_cells']),
                         {(r, c) for r in range(music.BUNGEE_ROWS) for c in range(music.BUNGEE_COLS)})
        self.assertEqual(glow.Glow().frame(1.)['underglow'], {})

    def test_wheel_keys_ring_the_keyboard_inside_the_grid(self):
        self.assertEqual(len(set(music.WHEEL_KEYS)), 8)
        self.assertTrue(all(0 <= r < 6 and 0 <= c < 22 for r, c in music.WHEEL_KEYS))

    def test_wheel_glyph_travels_along_the_mouse(self):
        def brightest(now):
            mouse, _ = music.wheel_peripherals(now)
            return max(range(music.MOUSE_ROWS), key=lambda r: mouse[r, 0][0])
        rows = {brightest(t * music.WHEEL_PERIOD / 4) for t in range(4)}
        self.assertGreater(len(rows), 1)
        mouse, bungee = music.wheel_peripherals(.3, brightness=0.)
        self.assertTrue(all(max(v[:3]) == 0 for v in [*mouse.values(), *bungee.values()]))

    def test_open_wheel_replaces_the_dj_show_until_it_closes(self):
        g = glow.Glow()
        out = g.frame(1., base='dj', wheel_open=True, motion=motion(.9, .3, .4), bands=[.4] * 22)
        self.assertEqual(set(out['keys']), set(music.WHEEL_KEYS))
        dj = g.frame(1.05, base='dj', motion=motion(.9, .3, .4), bands=[.4] * 22)
        self.assertNotEqual(set(dj['keys']), set(music.WHEEL_KEYS))

    def test_controller_merges_music_cells_under_flash(self):
        import controller
        cue = {'underglow': {}, 'mouse': ((255, 255, 255), .5), 'bungee': None,
               'keys': {}, 'mouse_cells': {(0, 0): (0, 0, 200, 1.)},
               'bungee_cells': {(0, 0): (10, 20, 30, .5)}}
        out = controller.App.glow_overrides(cue, {})
        self.assertEqual(out['bungee'][(0, 0)], (10, 20, 30, .5))
        self.assertNotEqual(out['mouse'][(0, 0)][:3], (0, 0, 200))


if __name__ == '__main__':
    unittest.main()
