import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from effects import EFFECTS, frame, device_pixels, visible_event, WEAPON_MODES
from sdk import DEVICES

class EffectsTests(unittest.TestCase):
    def test_catalog_frames_and_device_geometry(self):
        for mode in EFFECTS:
            for t in (0,.1,.35,.65,2,12):
                pixels=frame(mode,t,[.5]*22,1)
                self.assertEqual((len(pixels),len(pixels[0])),(6,22))
                self.assertTrue(all(isinstance(v,int) and 0<=v<=255 for row in pixels for rgb in row for v in rgb))
                for _,_,rows,cols in DEVICES.values():
                    self.assertEqual(len(device_pixels(pixels,rows,cols)),rows*cols)
    def test_one_material_independent_harvest(self):
        self.assertEqual([x for x in EFFECTS if x.startswith('harvest')],['harvest'])
    def test_idle_moves_on_every_device_geometry(self):
        early=frame('idle',0,brightness=1)
        later=frame('idle',1.5,brightness=1)
        for _,_,rows,cols in DEVICES.values():
            self.assertNotEqual(device_pixels(early,rows,cols),device_pixels(later,rows,cols))
    def test_harvest_is_centered_and_expands(self):
        for t in (0,.12,.3,.48):
            pixels=frame('harvest',t,brightness=1)
            for row in pixels:
                self.assertEqual(row,row[::-1])
            self.assertEqual(pixels,pixels[::-1])
        def peak_distance(t):
            row=frame('harvest',t,brightness=1)[2]
            c=max(range(11,22),key=lambda c:sum(row[c]))
            return c-10.5
        self.assertGreater(peak_distance(.3),peak_distance(0))
        self.assertLess(sum(frame('harvest',.65,brightness=1)[2][10]),sum(frame('harvest',0,brightness=1)[2][10]))
    def test_dj_uses_audio_bands(self):
        self.assertNotEqual(frame('dj',1,[0]*22),frame('dj',1,[1]*22))
    def test_dj_background_is_reactive_and_optional(self):
        silence=frame('dj',1,[0]*22)
        quiet=frame('dj',1,[.2]*22)
        self.assertGreater(sum(quiet[0][10]),sum(silence[0][10]))
        self.assertEqual(frame('dj',1,[.2]*22,dj_background=False)[0][10],(0,0,0))
    def test_ocr_specific_items_precede_generic(self):
        for text,expected in [('Small Shield Potion','mini'),('Shield Potion','big'),('Slurp Juice','slurp'),("YOU'RE IN THE STORM",'storm'),('STORM EYE SHRINKING',None),('no matching item',None)]:
            self.assertEqual(visible_event(text),expected)
    def test_black_at_zero_brightness(self):
        self.assertTrue(all(rgb==(0,0,0) for row in frame('harvest',.2,brightness=0) for rgb in row))
    def test_completed_consumable_fills_keep_flowing(self):
        for mode in ('big','chug','medkit','reboot'):
            duration=EFFECTS[mode].duration
            self.assertNotEqual(frame(mode,duration),frame(mode,duration+.35),mode)
    def test_consumables_have_distinct_palettes(self):
        def average(mode):
            pixels=[rgb for row in frame(mode,1.4,brightness=1) for rgb in row]
            return tuple(sum(rgb[k] for rgb in pixels)/len(pixels) for k in range(3))
        mini,big,slurp,medkit=map(average,('mini','big','slurp','medkit'))
        self.assertGreater(mini[1],mini[0]*2)
        self.assertGreater(big[2],big[1]*1.5)
        self.assertGreater(slurp[1],slurp[0]*2)
        self.assertGreater(medkit[1],medkit[2]*2)
    def test_long_ripples_still_have_visible_ring_mid_effect(self):
        for mode in ('elimination','interact','food'):
            pixels=frame(mode,EFFECTS[mode].duration*.5,brightness=1)
            self.assertGreater(max(max(rgb) for row in pixels for rgb in row),70,mode)
    def test_fire_preserves_rarity_hue_and_common_white(self):
        import colorsys
        from effects import RARITY_HUES
        for rarity,hue in RARITY_HUES.items():
            rgb=max((rgb for row in frame('fire',.15,brightness=1,rarity=rarity) for rgb in row),key=max)
            h,s,v=colorsys.rgb_to_hsv(*(x/255 for x in rgb))
            if rarity=='common':
                self.assertEqual(s,0)
            else:
                self.assertLess(min(abs(h-hue),1-abs(h-hue)),.015,rarity)

    def test_held_foods_are_detected_without_stealing_potions(self):
        for text,expected in [('Flopper','food'),('Small Fry','food'),('Slurpfish','food'),('Shield Fish','food'),
                              ('Jelly Fish','food'),('8 [UNCOMMON APPLE','food'),('Banana','food'),('Mushroom','food'),('Fishing Rod',None),('Slurp Juice','slurp'),
                              ('Shield Potion','big'),('Small Shield Potion','mini')]:
            self.assertEqual(visible_event(text),expected,text)
    def test_weapon_shapes_take_rarity_color_and_unknown_is_neutral(self):
        def peak(pixels): return max((p for row in pixels for p in row),key=max)
        for mode in WEAPON_MODES:
            t=EFFECTS[mode].duration*.35
            epic=peak(frame(mode,t,brightness=1,rarity='epic'))
            self.assertGreater(epic[2],epic[1]*2,mode)
            legendary=peak(frame(mode,t,brightness=1,rarity='legendary'))
            self.assertGreater(legendary[0],legendary[2]*2,mode)
            for neutral in ('unknown','common'):
                pixels=frame(mode,t,brightness=1,rarity=neutral)
                self.assertTrue(all(r==g==b for row in pixels for r,g,b in row),(mode,neutral))
    def test_weapon_shapes_differ_from_each_other(self):
        frames={mode:frame(mode,EFFECTS[mode].duration*.35,brightness=1,rarity='rare') for mode in WEAPON_MODES}
        masks={mode:tuple(max(p)>60 for row in f for p in row) for mode,f in frames.items()}
        self.assertEqual(len(set(masks.values())),len(masks))

    def test_slot_overlay_colors_keys_and_mouse_neighbors(self):
        from effects import slot_overlay, SLOT_KEYS, MOUSE_PREVIOUS, MOUSE_NEXT
        self.assertEqual(slot_overlay(None,0.),({},{}))
        view={'current':2,'slots':{1:'legendary',2:'rare',3:'common'},'previous':(1,'legendary'),'next':(0,'pickaxe')}
        keys,mouse=slot_overlay(view,0.,1.)
        self.assertEqual(set(keys),{SLOT_KEYS[1],SLOT_KEYS[2],SLOT_KEYS[3]})
        self.assertEqual(SLOT_KEYS[1],(1,2))
        r,g,b=keys[SLOT_KEYS[1]]; self.assertTrue(r>g>b)           # gold/orange
        r,g,b=keys[SLOT_KEYS[2]]; self.assertTrue(b>r and b>g)     # blue
        self.assertGreater(max(keys[SLOT_KEYS[2]]),max(keys[SLOT_KEYS[1]]))  # selected brightest
        r,g,b=keys[SLOT_KEYS[3]]; self.assertTrue(r==g==b)         # common is white
        self.assertEqual(mouse[(2,3)],mouse[MOUSE_PREVIOUS[-1]])   # scroll wheel = previous
        r,g,b=mouse[(2,3)]; self.assertTrue(r>g>b)
        r,g,b=mouse[(7,3)]; self.assertTrue(r==g==b and r<120)     # logo = pickaxe next, dim white
        self.assertTrue(all(cell in mouse for cell in MOUSE_NEXT))
        self.assertEqual(mouse[(4,0)],mouse[(4,6)])                              # middle sides stay animated

    def test_equipped_palette_changes_between_shots_and_retains_warning_scenes(self):
        import colorsys
        from effects import compose, RARITY_HUES
        for rarity,hue in RARITY_HUES.items():
            scene=compose('idle',1.2,brightness=1,equipped_rarity=rarity)
            for row in scene:
                for rgb in row:
                    h,s,v=colorsys.rgb_to_hsv(*(x/255 for x in rgb))
                    if rarity=='common': self.assertEqual(s,0)
                    else: self.assertLess(min(abs(h-hue),1-abs(h-hue)),.015,rarity)
            self.assertNotEqual(scene,compose('idle',2.,brightness=1,equipped_rarity=rarity))
        for base in ('storm','dj'):
            self.assertEqual(compose(base,1.,equipped_rarity='mythic'),compose(base,1.))
        self.assertEqual(compose('idle',1.,equipped_rarity=None),compose('idle',1.))

    def test_bright_hotbar_contrast_and_expanded_mouse_mythic(self):
        from effects import slot_overlay, SLOT_KEYS, MOUSE_PREVIOUS, MOUSE_NEXT, compose
        view={'current':5,'slots':{1:'mythic',2:'legendary',3:'rare',4:'legendary',5:'epic'},
              'previous':(4,'legendary'),'next':(1,'mythic')}
        keys,mouse=slot_overlay(view,0.,1.)
        self.assertGreaterEqual(min(max(rgb) for rgb in keys.values()),round(.78 * 238))
        bg=compose('idle',0.,brightness=1,equipped_rarity='epic')
        self.assertGreater(min(max(rgb) for rgb in keys.values()),max(max(rgb) for row in bg for rgb in row))
        self.assertFalse(set(MOUSE_PREVIOUS)&set(MOUSE_NEXT))
        self.assertIn((3,0),MOUSE_PREVIOUS);self.assertIn((5,6),MOUSE_NEXT)
        for cell in MOUSE_NEXT:
            r,g,b=mouse[cell]
            self.assertGreater(r,210);self.assertGreater(g,175);self.assertLess(b,20)
        for level in (0.,.3,1.):
            keys,mouse=slot_overlay(view,0.,level)
            if level==0: self.assertTrue(all(max(p)==0 for p in [*keys.values(),*mouse.values()]))


class RarityMatrixTests(unittest.TestCase):
    def test_all_42_weapon_rarity_combinations_preserve_their_hue(self):
        import colorsys
        from effects import RARITY_HUES
        count=0
        for mode in WEAPON_MODES:
            for rarity,hue in RARITY_HUES.items():
                pixels=frame(mode,EFFECTS[mode].duration*.35,brightness=1,rarity=rarity)
                rgb=max((p for row in pixels for p in row),key=max)
                h,s,v=colorsys.rgb_to_hsv(*(x/255 for x in rgb))
                self.assertGreater(v,0,(mode,rarity))
                if rarity=='common': self.assertEqual(s,0)
                else: self.assertLess(min(abs(h-hue),1-abs(h-hue)),.015,(mode,rarity))
                count+=1
        self.assertEqual(count,42)

    def test_mouse_held_band_and_bungee_horizontal_bands_all_rarities(self):
        from effects import RARITY_HUES,slot_overlay,bungee_overlay,rarity_rgb,MOUSE_CURRENT,MOUSE_PREVIOUS,MOUSE_NEXT
        self.assertFalse(set(MOUSE_CURRENT)&set(MOUSE_PREVIOUS+MOUSE_NEXT))
        for rarity in (*RARITY_HUES,'pickaxe','unknown'):
            view={'current':0 if rarity=='pickaxe' else 2,'slots':{2:rarity},
                  'previous':(1,'legendary'),'next':(3,'rare')}
            keys,mouse=slot_overlay(view,0,1)
            for cell in MOUSE_CURRENT: self.assertEqual(mouse[cell],rarity_rgb(rarity,.9,1))
            bungee=bungee_overlay(view,1)
            for row in range(5):
                self.assertEqual(bungee[row,0],rarity_rgb('legendary',.9,1))
                self.assertEqual(bungee[row,1],mouse[MOUSE_CURRENT[0]])
                self.assertEqual(bungee[row,2],rarity_rgb('rare',.9,1))
        self.assertEqual(len([c for r,c in MOUSE_CURRENT if c==0]),1)
        self.assertEqual(len([c for r,c in MOUSE_PREVIOUS if c==0]),3)
        self.assertEqual(bungee_overlay(None),{})


if __name__=='__main__': unittest.main()
