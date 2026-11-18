"""Weapon switches accent the keyboard without hiding rarity overlays or alerts."""
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from effects import SelectionRipple, selection_ripple, compose, slot_overlay, SLOT_KEYS


def view(current, rarity='mythic'):
    return {'current':current,'slots':{1:'rare',2:rarity},
            'previous':(1,'rare'),'next':(0,'pickaxe')}


class SelectionRippleTests(unittest.TestCase):
    def test_one_cue_per_switch_and_quick_switch_restarts_origin(self):
        cue=SelectionRipple()
        self.assertIsNone(cue.observe(view(1),10))
        self.assertEqual(cue.observe(view(2),11),(2,'mythic',0))
        self.assertEqual(cue.observe(view(2),11.5),(2,'mythic',.5))
        self.assertIsNone(cue.observe(view(2),12))
        self.assertEqual(cue.observe(view(1),12.1),(1,'rare',0))

    def test_disabled_missing_and_spectator_transitions_reset_cue(self):
        for reset in ('disabled','missing','spectator'):
            with self.subTest(reset=reset):
                cue=SelectionRipple()
                cue.observe(view(1),10,context=False)
                cue.observe(view(2),11,context=False)
                self.assertIsNone(cue.observe(None if reset=='missing' else view(1),11.1,
                                             enabled=reset!='disabled',context=reset=='spectator'))
                self.assertIsNone(cue.observe(view(1),11.2,context=reset=='spectator'))

    def test_unknown_and_build_selection_do_not_flash(self):
        cue=SelectionRipple()
        cue.observe(view(1),10)
        self.assertIsNone(cue.observe(view(2,'unknown'),11))
        self.assertIsNone(cue.observe(view(None),12))
        self.assertIsNone(cue.observe(view(1),13))

    def test_wave_expands_from_key_and_expires_without_mutating_base(self):
        black=[[(0,0,0)]*22 for _ in range(6)]
        early=selection_ripple(black,2,'mythic',0,1)
        later=selection_ripple(black,2,'mythic',.25,1)
        self.assertEqual(max(range(22),key=lambda c:max(early[1][c])),SLOT_KEYS[2][1])
        self.assertGreater(max(range(22),key=lambda c:max(later[1][c])),SLOT_KEYS[2][1])
        self.assertTrue(all(rgb==(0,0,0) for row in black for rgb in row))
        self.assertEqual(selection_ripple(black,2,'mythic',.75,1),black)
        self.assertEqual(selection_ripple(black,2,'mythic',.25,0),black)
        r,g,b=early[1][3]
        self.assertGreater(r,g)
        self.assertGreater(g,b*5)

    def test_alerts_and_dj_take_priority_and_hotbar_stays_bright(self):
        cue=(2,'mythic',.1)
        for base,action in [('storm',None),('dj',None),
                            ('idle',SimpleNamespace(mode='damage',started=9.9,rarity=None))]:
            with self.subTest(base=base):
                self.assertEqual(compose(base,10,action,brightness=1,now=10,equip_cue=cue),
                                 compose(base,10,action,brightness=1,now=10))
        scene=compose('idle',10,brightness=1,equipped_rarity='mythic',equip_cue=cue)
        keys,mouse=slot_overlay(view(2),10,1)
        for (row,col),rgb in keys.items():
            scene[row][col]=rgb
        self.assertEqual(scene[1][3],keys[(1,3)])
        self.assertGreater(max(scene[1][3]),max(scene[1][2]))
        self.assertTrue(mouse)


if __name__=='__main__':
    unittest.main()
