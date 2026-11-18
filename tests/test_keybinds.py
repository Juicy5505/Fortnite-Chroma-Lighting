import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import keybinds


class KeybindTests(unittest.TestCase):
    def test_in_match_group_wins_and_gamepad_and_reserved_keys_are_ignored(self):
        records=[{'action':'Crouch','group':'AllModes','KeyBind1':'LeftControl','KeyBind2':'None'},
                 {'action':'Crouch','group':'CombatAndAthenaLTMAbilities','KeyBind1':'ThumbMouseButton','KeyBind2':'None'},
                 {'action':'Jump','group':'AllModes','KeyBind1':'SpaceBar','KeyBind2':'Gamepad_FaceButton_Bottom'},
                 {'action':'HotbarKeyF1','group':'Building','KeyBind1':'CapsLock','KeyBind2':'Tab'}]
        codes=keybinds.to_codes(keybinds.resolve(records))
        self.assertEqual(codes['crouch'],{5})
        self.assertEqual(codes['jump'],{0x20})
        self.assertEqual(codes['build'],{0x14})

    def test_missing_settings_fall_back_to_verified_alexpc_binds(self):
        codes,source=keybinds.load(Path('missing-ClientSettings.Sav'))
        self.assertEqual(source,'built-in ALEXPC binds')
        self.assertEqual(codes['sprint'],{0xA2})
        self.assertEqual(codes['build'],{0x14,ord('F'),0xA0,6,ord('T')})
        self.assertEqual(codes['edit'],{ord('G')})

    @unittest.skipUnless(keybinds.SAVE.exists(),'Fortnite settings not present')
    def test_live_settings_parse_battle_royale_table(self):
        codes,source=keybinds.load()
        self.assertTrue(source.startswith('Fortnite settings'),source)
        self.assertTrue(codes['jump'] and codes['build'] and codes['crouch'])


    def test_emote_roles_from_defaults(self):
        codes=keybinds.to_codes(keybinds.ALEX_DEFAULTS)
        self.assertEqual(codes['emote'],set(range(0x61,0x69))|{0xDC})
        self.assertEqual(codes['emote_picker'],{0x42})


if __name__=='__main__':
    unittest.main()
