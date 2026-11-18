"""Spectator camera input must not manufacture another player's actions."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from gameplay import Gameplay, Hud
from hud import parse_hud


class SpectatorTests(unittest.TestCase):
    def hud(self, **kwargs):
        return replace(Hud(sequence=1, observed=10., in_match=True, spectating=True,
                           selection=(1,2,3), slot=2, rarity='mythic', rarity_confidence=.95,
                           weapon='rifle', ammo=30, health=100), **kwargs)

    def test_only_explicit_banner_enables_spectating(self):
        self.assertTrue(parse_hud(1,10.,'','','',spectator_text='SPECTATING Friend').spectating)
        self.assertFalse(parse_hud(1,10.,'','','',spectator_text='Spectate').spectating)
        self.assertFalse(parse_hud(1,10.,'resume game','','',spectator_text='SPECTATING Friend').spectating)

    def test_camera_inputs_do_not_override_spectated_weapon(self):
        game = Gameplay()
        game.tick(10., True, True, self.hud(), click=True, equip=True, switch=True,
                  moves=frozenset({'jump','build','emote'}), moving=True, held=frozenset({'emote'}))
        self.assertIsNone(game.action)
        self.assertFalse(game.pickaxe)
        self.assertFalse(game.building)
        self.assertIsNone(game.emoting_since)

    def test_spectated_hud_still_drives_fire_rarity_and_damage(self):
        game = Gameplay()
        game.tick(10., True, True, self.hud())
        game.tick(10.4, True, True, self.hud(sequence=2, observed=10.4, ammo=29))
        self.assertEqual(game.action.mode, 'rifle')
        self.assertEqual(game.action.rarity, 'mythic')
        self.assertEqual(game.slots[2], 'mythic')
        game.tick(10.8, True, True, self.hud(sequence=3, observed=10.8, ammo=29, health=70))
        self.assertEqual(game.action.mode, 'damage')

    def test_entering_spectating_resets_player_loadout_and_comparison(self):
        game = Gameplay()
        game.tick(10., True, True, self.hud(spectating=False, health=100, slot=1, rarity='rare'),click=True)
        game.slots[1] = 'rare'
        game.tick(10.4, True, True, self.hud(sequence=2, observed=10.4, health=20))
        self.assertIsNone(game.action)
        self.assertNotIn(1, game.slots)


if __name__ == '__main__':
    unittest.main()
