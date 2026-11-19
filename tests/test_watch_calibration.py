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


class GameplayCalibrationTests(unittest.TestCase):
    def test_sampled_rarities_scale_across_renderers(self):
        from effects import rarity_rgb
        from moments import rarity_color
        samples = {'uncommon': (110, 190, 20), 'rare': (25, 169, 238),
                   'epic': (200, 92, 247), 'exotic': (33, 230, 190)}
        for name, rgb in samples.items():
            with self.subTest(rarity=name):
                self.assertEqual(rarity_color(name), rgb)
                self.assertEqual(rarity_rgb(name, 1, 1), rgb)
                self.assertEqual(rarity_rgb(name, .5, .5), tuple(round(v / 4) for v in rgb))
        self.assertEqual(rarity_rgb('unknown', .2, 1), (51, 51, 51))

    def test_meter_follows_a_numeric_drop_and_expires(self):
        from dataclasses import replace
        from gameplay import Gameplay, Hud
        from moments import frame, WRIST, METER_SECONDS
        for stat, initial, final, rgb in [('health', 100, 97, (45, 182, 53)),
                                          ('shield', 50, 20, (7, 145, 220))]:
            with self.subTest(stat=stat):
                game = Gameplay()
                first = Hud(sequence=1, observed=2., in_match=True, **{stat: initial})
                game.update(first, 2.)
                game.update(replace(first, sequence=2, observed=3., **{stat: final}), 3.)
                self.assertEqual(game.history[-1]['stat_change'], (initial, final))
                early = frame(3., game.history)['above']
                settled = frame(3.6, game.history)['above']
                self.assertEqual(settled[WRIST, 0][:3], rgb)
                edge = (WRIST, (24 * initial - 1) // 100)
                self.assertGreater(early[edge][3], settled.get(edge, (0, 0, 0, 0))[3])
                self.assertFalse(frame(3.01 + METER_SECONDS, game.history)['above'])

    def test_missing_value_gap_and_legacy_event_do_not_invent_meter(self):
        from gameplay import Gameplay, Hud
        from moments import frame
        for initial, elapsed in [(None, .5), (80, 2.)]:
            game = Gameplay()
            game.update(Hud(sequence=1, observed=1., in_match=True, shield=initial), 1.)
            game.update(Hud(sequence=2, observed=1. + elapsed, in_match=True, shield=20), 1. + elapsed)
            self.assertFalse(game.history)
        self.assertFalse(frame(.6, [{'mode': 'shield_hit', 'at': 0.}])['above'])

    def test_confirmed_reload_starts_full_and_glint_moves(self):
        from moments import RELOAD_SECONDS, WRIST, reload_bar
        start = reload_bar(0., 'epic')
        later = reload_bar(.35, 'epic')
        self.assertEqual(set(start), {(WRIST, c) for c in range(24)})
        self.assertTrue(all(cell[:3] == (200, 92, 247) and cell[3] > 0 for cell in start.values()))
        self.assertGreater(start[WRIST, 0][3], later[WRIST, 0][3])
        self.assertGreater(later[WRIST, 12][3], start[WRIST, 12][3])
        self.assertFalse(reload_bar(RELOAD_SECONDS, 'epic'))

    def test_reboot_beacon_requires_player_context(self):
        from hud import parse_hud
        cases = [
            ('REBOOT', 'ELIMINATED BY', True),
            ('YOUR REBOOT CARD', 'SPECTATING', True),
            ('Waiting to be rebooted', '', True),
            ('REBOOT CARD', '', False),
            ('', 'SPECTATING', False),
            ('Return to lobby waiting to be rebooted', '', False),
        ]
        for center, banner, expected in cases:
            with self.subTest(center=center, banner=banner):
                self.assertEqual(parse_hud(1, 1., center, '', [], spectator_text=banner).reboot_wait, expected)

    def test_beacon_starts_at_center_and_resets_when_prompt_clears(self):
        from glow import Glow
        from music import WRIST
        g = Glow()
        first = g.frame(8., reboot_wait=True)['underglow']
        pulse = g.frame(8.16, reboot_wait=True)['underglow']
        self.assertEqual(pulse[WRIST, 11], pulse[WRIST, 12])
        self.assertEqual(pulse[WRIST, 11][:3], (237, 255, 255))
        self.assertGreater(pulse[WRIST, 11][3], pulse[WRIST, 0][3])
        self.assertFalse(g.frame(9.)['underglow'])
        self.assertEqual(first, g.frame(10., reboot_wait=True)['underglow'])

    def test_wheel_uses_sampled_sector_and_glyph(self):
        from glow import Glow
        wheel = Glow().frame(0., wheel_open=True)['underglow']
        colors = [cell[:3] for cell in wheel.values()]
        self.assertIn((47, 48, 48), colors)
        self.assertGreater(max(rgb[0] for rgb in colors), 200)
