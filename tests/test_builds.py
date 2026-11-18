"""Behavior tests for masked edit cells and confirmed, shape-local placement."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from gameplay import Hud
from builds import BuildPad, KEYS, SHAPES, BLUE, shape_keys, EDIT_GROUPS
from hud import parse_hud
import keybinds


def hud(seq, at, **kwargs):
    return Hud(sequence=seq,observed=at,in_match=True,**kwargs)


class BuildPadTests(unittest.TestCase):
    def test_distinct_held_shapes_only_override_numpad(self):
        signatures = set()
        for piece in SHAPES:
            pad = BuildPad()
            pad.tick(1,hud(1,1),enabled=True,moves={'build','build_'+piece})
            pixels = pad.overlay(1)
            self.assertEqual(set(pixels),set(KEYS.values()))
            lit = {k for k,v in pixels.items() if any(v)}
            self.assertEqual(lit,{KEYS[k] for k in shape_keys(piece)})
            self.assertTrue(all(pixels[KEYS[k]]==BLUE for k in SHAPES[piece]['outline']))
            signatures.add(frozenset(lit))
        self.assertEqual(len(signatures),4)

    def test_trap_conflicts_and_weapon_switch_do_not_reuse_shape(self):
        pad = BuildPad()
        pad.tick(1,hud(1,1),enabled=True,moves={'build','build_wall'})
        pad.tick(1.1,hud(2,1.1),enabled=True,moves={'build'})
        self.assertFalse(pad.overlay(1.1))
        pad.tick(1.2,hud(3,1.2),enabled=True,moves={'build','build_floor'})
        pad.tick(1.3,hud(4,1.3),enabled=True,switch=True)
        self.assertFalse(pad.overlay(1.3))
        pad.tick(1.4,hud(5,1.4),enabled=True,moves={'build_toggle'})
        self.assertEqual(pad.piece,'floor')
        pad.tick(1.5,hud(6,1.5),enabled=True,moves={'build','build_cone','build_wall'})
        self.assertFalse(pad.overlay(1.5))

    def test_click_alone_or_resource_change_alone_never_confirms_placement(self):
        pad = BuildPad()
        for seq,at in ((1,0),(2,.35)):
            pad.tick(at,hud(seq,at,resources=(100,100,100)),enabled=True)
        pad.tick(.4,hud(2,.35,resources=(100,100,100)),enabled=True,moves={'build','build_stair'},click=True)
        self.assertIsNone(pad.placed)
        for seq,at in ((3,.7),(4,1.05)):
            pad.tick(at,hud(seq,at,resources=(100,100,100)),enabled=True)
        self.assertIsNone(pad.placed)
        other = BuildPad()
        for seq,at,counts in ((1,0,(100,100,100)),(2,.35,(100,100,100)),(3,.7,(90,100,100)),(4,1.05,(90,100,100))):
            other.tick(at,hud(seq,at,resources=counts),enabled=True,moves={'build_floor'} if seq==1 else set())
        self.assertIsNone(other.placed)

    def placed_pad(self, material):
        pad = BuildPad()
        for seq,at in ((1,0),(2,.35)):
            pad.tick(at,hud(seq,at,resources=(100,100,100)),enabled=True)
        pad.tick(.4,hud(2,.35,resources=(100,100,100)),enabled=True,moves={'build','build_stair'},click=True)
        counts = tuple(90 if i==material else 100 for i in range(3))
        for seq,at in ((3,.7),(4,1.05)):
            pad.tick(at,hud(seq,at,resources=counts),enabled=True)
        return pad

    def test_material_deduction_and_animation_stay_on_saved_shape(self):
        for index,name in enumerate(('wood','brick','metal')):
            pad = self.placed_pad(index)
            self.assertEqual(pad.placed['material'],name)
            pad.tick(1.1,hud(4,1.05,resources=pad.resources),enabled=True,moves={'build','build_wall'})
            for now in (1.1,1.4,1.8):
                lit = {k for k,v in pad.overlay(now).items() if any(v)}
                self.assertEqual(lit,{KEYS[k] for k in shape_keys('stair')})
            pad.tick(2.01,hud(5,2.01,resources=pad.resources),enabled=True)
            self.assertIsNone(pad.placed)
            self.assertEqual({k for k,v in pad.overlay(2.01).items() if any(v)},set(KEYS.values()))

    def test_ambiguous_piece_changes_do_not_get_a_material_shimmer(self):
        pad = BuildPad()
        pad.tick(0,hud(1,0,resources=(100,100,100)),enabled=True)
        pad.tick(.3,hud(2,.3,resources=(100,100,100)),enabled=True)
        pad.tick(.4,hud(2,.3),enabled=True,moves={'build','build_stair'},click=True)
        pad.tick(.6,hud(2,.3),enabled=True,moves={'build','build_wall'},click=True)
        for seq,at in ((3,.8),(4,1.1)):
            pad.tick(at,hud(seq,at,resources=(90,100,100)),enabled=True)
        self.assertIsNone(pad.placed)

    def test_edit_select_and_deselect_requires_distinct_frame_consensus(self):
        pad = BuildPad()
        cells = (True,False,True,False,True,False,True,True,False)
        for seq,at in ((1,0),(2,.35)):
            pad.tick(at,hud(seq,at,edit_mode=True,edit_grid=3,edit_cells=cells,edit_confidence=.9),enabled=True)
            if seq==1:
                self.assertFalse(any(any(v) for v in pad.overlay(at).values()))
        for keep,group in zip(cells,EDIT_GROUPS[3]):
            self.assertEqual(pad.overlay(.35)[KEYS[group[0]]],BLUE if keep else (0,0,0))
        changed = (False,)+cells[1:]
        pad.tick(.7,hud(3,.7,edit_mode=True,edit_grid=3,edit_cells=changed,edit_confidence=.9),enabled=True)
        self.assertEqual(pad.overlay(.7)[KEYS['NUMPAD7']],(0,0,0))
        # A repeated frame with a new sequence cannot become a second vote.
        pad.tick(.8,hud(4,.7,edit_mode=True,edit_grid=3,edit_cells=changed,edit_confidence=.9),enabled=True)
        self.assertEqual(pad.grid,3)
        self.assertEqual(pad.overlay(.8)[KEYS['NUMPAD9']],BLUE)
        self.assertEqual(pad.cell_votes[0],1)
        pad.tick(1.05,hud(5,1.05,edit_mode=True,edit_grid=3,edit_cells=changed,edit_confidence=.9),enabled=True)
        self.assertEqual(pad.grid,3)
        self.assertEqual(pad.overlay(1.05)[KEYS['NUMPAD7']],(0,0,0))

    def test_one_changed_cell_preserves_the_other_confirmed_cells(self):
        pad = BuildPad()
        def scan(seq,at,cells,grid=3,confidence=.9):
            pad.tick(at,hud(seq,at,edit_mode=True,edit_grid=grid,edit_cells=cells,
                            edit_confidence=confidence),enabled=True)
        scan(1,0,(True,)*9)
        scan(2,.35,(True,)*9)
        scan(3,.7,(False,)+(True,)*8)
        self.assertEqual(pad.overlay(.7)[KEYS['NUMPAD7']],(0,0,0))
        self.assertEqual(sum(any(rgb) for rgb in pad.overlay(.7).values()),8)
        scan(4,1.05,(False,)+(True,)*8)
        self.assertIs(pad.cells[0],False)
        scan(5,1.4,(True,)*9)
        self.assertEqual(sum(any(rgb) for rgb in pad.overlay(1.4).values()),8)
        scan(6,1.75,(True,)*9)
        self.assertEqual(sum(any(rgb) for rgb in pad.overlay(1.75).values()),9)

    def test_occluded_cell_needs_two_fresh_frames_to_relight(self):
        pad = BuildPad()
        for seq,at,cells in ((1,0,(True,)*4),(2,.35,(True,)*4),
                             (3,.7,(None,True,True,True)),(4,1.05,(True,)*4)):
            pad.tick(at,hud(seq,at,edit_mode=True,edit_grid=2,edit_cells=cells,
                            edit_confidence=.9),enabled=True)
        self.assertEqual(pad.overlay(1.05)[KEYS['NUMPAD7']],(0,0,0))
        self.assertEqual(pad.overlay(1.05)[KEYS['NUMPAD3']],BLUE)
        pad.tick(1.4,hud(5,1.4,edit_mode=True,edit_grid=2,edit_cells=(True,)*4,
                          edit_confidence=.9),enabled=True)
        self.assertEqual(pad.overlay(1.4)[KEYS['NUMPAD7']],BLUE)

    def test_edit_context_grid_change_and_low_confidence_reset_cell_history(self):
        for reset in (dict(edit_mode=False),
                      dict(edit_mode=True,edit_grid=2,edit_cells=(True,)*4,edit_confidence=.9),
                      dict(edit_mode=True,edit_grid=3,edit_cells=(True,)*9,edit_confidence=.5)):
            pad = BuildPad()
            for seq,at in ((1,0),(2,.35)):
                pad.tick(at,hud(seq,at,edit_mode=True,edit_grid=3,edit_cells=(True,)*9,
                                edit_confidence=.9),enabled=True)
            pad.tick(.7,hud(3,.7,**reset),enabled=True)
            pad.tick(1.05,hud(4,1.05,edit_mode=True,edit_grid=3,edit_cells=(True,)*9,
                              edit_confidence=.9),enabled=True)
            self.assertFalse(any(any(rgb) for rgb in pad.overlay(1.05).values()))

    def test_material_motion_is_distinct_and_confined_for_every_shape(self):
        from builds import MATERIALS,PLACEMENT_SECONDS
        for piece in SHAPES:
            signatures=[]
            for material,base in MATERIALS.items():
                pad=BuildPad()
                pad.active=True
                pad.piece=piece
                pad.placed=dict(at=0,piece=piece,keys=shape_keys(piece),material=material)
                signature=[]
                for frame in range(29):
                    now=frame*PLACEMENT_SECONDS/30
                    pixels=pad.overlay(now)
                    self.assertEqual({k for k,v in pixels.items() if any(v)},
                                     {KEYS[k] for k in shape_keys(piece)})
                    self.assertTrue(all(0 <= c <= 255 for rgb in pixels.values() for c in rgb))
                    # Compare the fill pattern, not just the material hue.
                    signature.append(tuple(k for k,v in pixels.items()
                                           if any(v) and v != tuple(round(c*.35) for c in BLUE)))
                signatures.append(tuple(signature))
                self.assertTrue(all(rgb==(0,0,0) for rgb in pad.overlay(.3,0).values()))
                self.assertEqual(pad.overlay(PLACEMENT_SECONDS),
                                 self.held_pixels(piece,PLACEMENT_SECONDS))
            self.assertEqual(len(set(signatures)),3)

    def held_pixels(self,piece,now):
        pad=BuildPad()
        pad.active=True
        pad.piece=piece
        return pad.overlay(now)

    def test_floor_quadrants_and_unknown_cells_stay_dark(self):
        pad = BuildPad()
        for seq,at in ((1,0),(2,.35)):
            pad.tick(at,hud(seq,at,edit_mode=True,edit_grid=2,edit_cells=(True,False,None,True),edit_confidence=.9),enabled=True)
        lit = {k for k,v in pad.overlay(.35).items() if any(v)}
        self.assertEqual(lit,{KEYS[k] for i in (0,3) for k in EDIT_GROUPS[2][i]})
        self.assertEqual(pad.overlay(.35)[KEYS['NUMPAD5']],(0,0,0))

    def test_stale_menu_blocked_disabled_and_spectator_inputs_clear_local_build(self):
        cases = [(3,hud(2,0),dict(enabled=True)),(1.1,hud(2,1.1,menu=True),dict(enabled=True)),
                 (1.1,hud(2,1.1),dict(enabled=True,blocked=True)),
                 (1.1,hud(2,1.1),dict(enabled=False)),
                 (1.1,hud(2,1.1,spectating=True),dict(enabled=True))]
        for at,view,options in cases:
            pad = self.placed_pad(0)
            pad.tick(at,view,moves={'build_wall'},click=True,**options)
            self.assertFalse(pad.overlay(at))
            self.assertIsNone(pad.placed)

    def test_hud_requires_explicit_edit_context(self):
        scan=(3,(True,)*9,.9)
        self.assertFalse(parse_hud(1,0,'EDIT wall','','',edit_scan=scan).edit_mode)
        view=parse_hud(1,0,'CONFIRM G RESET Mouse2','','',edit_scan=scan)
        self.assertTrue(view.edit_mode)
        self.assertEqual(view.edit_cells,(True,)*9)
        self.assertFalse(parse_hud(1,0,'CONFIRM RESET resume game','','',edit_scan=scan).edit_mode)

    def test_each_piece_uses_its_specific_action_from_settings(self):
        records=[{'action':'HotbarKeyF'+str(n),'group':'Building','KeyBind1':key}
                 for n,key in enumerate(('CapsLock','F','LeftShift','ThumbMouseButton2'),1)]
        codes=keybinds.to_codes(keybinds.resolve(records))
        for piece,key in zip(('wall','floor','stair','cone'),(20,70,160,6)):
            self.assertEqual(codes['build_'+piece],{key})

if __name__=='__main__':
    unittest.main()
