import sys
from pathlib import Path
import unittest
from dataclasses import replace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from gameplay import Gameplay, Hud, Action
from effects import compose, frame
from hud import parse_hud, selected_slot, stat_bars, magazine_text, weapon_class
from PIL import Image, ImageDraw


class GameplayTests(unittest.TestCase):
    def setUp(self):
        self.game=Gameplay()
        self.hud=Hud(sequence=1,observed=10.,in_match=True,selection=(172,180,6),
                     weapon='rifle',ammo=30,rarity='epic',rarity_confidence=.95,health=100,shield=100)
    def tick(self,now=10.,hud=None,**kwargs):
        self.game.tick(now,True,True,hud or self.hud,**kwargs)

    def test_requires_two_rarity_samples_then_fires_equipped_color(self):
        self.tick(click=True)
        self.assertEqual(self.game.action.mode,'rifle')
        self.assertEqual(self.game.action.rarity,'unknown')
        second=replace(self.hud,sequence=2,observed=10.6,ammo=29)
        self.tick(10.6,second,click=True)
        self.assertEqual(self.game.action.mode,'rifle')
        self.assertEqual(self.game.action.rarity,'epic')

    def test_each_weapon_class_has_its_own_mode_and_generic_stays_fire(self):
        for weapon in ('rifle','shotgun','smg','pistol','sniper','explosive','weapon'):
            game=Gameplay()
            game.tick(10.,True,True,replace(self.hud,weapon=weapon),click=True)
            self.assertEqual(game.action.mode,'fire' if weapon=='weapon' else weapon)
        game=Gameplay()
        game.tick(10.,True,True,replace(self.hud,weapon='weapon'),click=True)
        self.assertIsNone(game.action.rarity)

    def test_automatic_weapons_repeat_while_held_but_semi_auto_does_not(self):
        smg=replace(self.hud,weapon='smg')
        for t in (10.,10.14,10.28): self.tick(t,smg,click=True)
        self.assertEqual(len(self.game.history),3)
        game=Gameplay(); shotgun=replace(self.hud,weapon='shotgun')
        for t in (10.,10.3,10.6): game.tick(t,True,True,shotgun,click=True)
        self.assertEqual(len(game.history),1)
        empty=Gameplay(); dry=replace(self.hud,weapon='rifle',ammo=0)
        for t in (10.,10.3): empty.tick(t,True,True,dry,click=True)
        self.assertEqual(len(empty.history),1)

    def test_build_key_turns_clicks_into_build_until_weapon_slot(self):
        self.tick(moves=frozenset({'build'}))
        self.assertTrue(self.game.building)
        self.tick(10.1,click=True)
        self.assertEqual(self.game.action.mode,'build')
        self.tick(10.2,click=False); self.tick(10.3,click=True)
        self.assertEqual(self.game.history[-1]['mode'],'build')
        self.assertEqual(len(self.game.history),2)
        self.tick(10.4,click=False,switch=True)
        self.assertFalse(self.game.building)
        self.tick(11.5,click=True)
        self.assertEqual(self.game.action.mode,'rifle')

    def test_build_mode_expires_and_magazine_drop_exits_it(self):
        self.tick(moves=frozenset({'build'}))
        self.tick(25.,replace(self.hud,sequence=2,observed=25.))
        self.assertFalse(self.game.building)
        game=Gameplay()
        game.tick(10.,True,True,self.hud,moves=frozenset({'build'}))
        game.tick(10.6,True,True,replace(self.hud,sequence=2,observed=10.6,ammo=29))
        self.assertFalse(game.building)
        self.assertEqual(game.action.mode,'rifle')

    def test_edit_jump_slide_sprint_interact_from_keybinds(self):
        for moves,moving,expected in [({'edit'},False,'edit'),({'jump'},False,'jump'),({'crouch'},True,'slide'),
                                      ({'sprint'},True,'sprint'),({'use'},False,'interact'),
                                      ({'crouch'},False,None),({'sprint'},False,None)]:
            game=Gameplay()
            game.tick(10.,True,True,self.hud,moves=frozenset(moves),moving=moving)
            self.assertEqual(game.action.mode if game.action else None,expected,moves)

    def test_movement_never_overrides_combat_and_respects_chat_and_lobby(self):
        self.tick(click=True)
        self.tick(10.05,moves=frozenset({'jump'}),click=True)
        self.assertEqual(self.game.action.mode,'rifle')
        game=Gameplay(); game.tick(10.,True,True,self.hud,moves=frozenset({'jump'}),blocked=True)
        self.assertIsNone(game.action)
        game=Gameplay(); game.tick(10.,True,True,replace(self.hud,in_match=False),moves=frozenset({'jump'}))
        self.assertIsNone(game.action)

    def test_repeated_jump_is_rate_limited(self):
        self.tick(moves=frozenset({'jump'})); self.tick(10.1,moves=frozenset({'jump'}))
        self.assertEqual(len(self.game.history),1)
        self.tick(10.5,moves=frozenset({'jump'}))
        self.assertEqual(len(self.game.history),2)

    def test_slot_change_does_not_infer_shot_or_keep_old_rarity(self):
        self.tick()
        self.tick(10.6,replace(self.hud,sequence=2,observed=10.6))
        self.tick(11.2,replace(self.hud,sequence=3,observed=11.2,selection=(180,180,6),ammo=5,rarity='rare'))
        self.assertIsNone(self.game.action)
        self.assertIsNone(self.game.stable_rarity)

    def test_menu_lobby_stale_and_background_ignore_fire(self):
        for hud in (replace(self.hud,in_match=False),replace(self.hud,menu=True),replace(self.hud,observed=1.)):
            game=Gameplay()
            game.tick(10.,True,True,hud,click=True,equip=True)
            self.assertIsNone(game.action)
        self.tick(click=True)
        self.game.tick(10.1,False,True,self.hud,click=True)
        self.assertIsNone(self.game.action)
        self.assertIsNone(self.game.stable_rarity)

    def test_middle_click_survives_next_hud_selection_then_switch_clears(self):
        self.tick(equip=True)
        pickaxe=replace(self.hud,sequence=2,observed=10.6,selection=(160,180,6),weapon=None,ammo=None,rarity=None)
        self.tick(10.6,pickaxe,click=True)
        self.assertEqual(self.game.action.mode,'harvest')
        self.tick(10.8,pickaxe,click=True)
        self.assertEqual(len(self.game.history),1)
        self.tick(11.3,replace(pickaxe,sequence=3,observed=11.3),click=True)
        self.assertEqual(len(self.game.history),2)
        self.tick(11.4,self.hud,switch=True)
        self.assertFalse(self.game.pickaxe)

    def test_consumable_overrides_fire_and_cancels_on_release(self):
        mini=replace(self.hud,item='mini',weapon=None,ammo=None)
        self.tick(hud=mini,click=True,equip=True)
        self.assertEqual(self.game.action.mode,'mini')
        self.tick(10.1,mini,click=False)
        self.assertIsNone(self.game.action)

    def test_damage_priority_and_reload(self):
        self.tick()
        self.tick(10.6,replace(self.hud,sequence=2,observed=10.6,shield=0,health=90,ammo=29),click=True)
        self.assertEqual(self.game.action.mode,'shield_break')
        self.tick(12.,replace(self.hud,sequence=3,observed=12.,ammo=5))
        self.tick(12.6,replace(self.hud,sequence=4,observed=12.6,ammo=30))
        self.assertEqual(self.game.action.mode,'reload')

    def test_chat_blocks_input_and_ammo_inference(self):
        self.tick()
        self.tick(10.6,replace(self.hud,sequence=2,observed=10.6,ammo=29),click=True,blocked=True)
        self.assertIsNone(self.game.action)

    def test_victory_after_hud_disappears_and_deduplicates(self):
        self.tick()
        end=replace(self.hud,sequence=2,observed=10.6,in_match=False,notice='victory')
        self.tick(10.6,end)
        self.assertEqual(self.game.action.mode,'victory')
        self.tick(11.2,replace(end,sequence=3,observed=11.2))
        self.assertEqual(len(self.game.history),1)

    def test_storm_survives_burst_and_returns_after_it(self):
        storm=replace(self.hud,storm=True,weapon=None,item='harvest',ammo=None)
        self.tick(hud=storm,click=True)
        self.assertEqual(self.game.base,'storm')
        self.assertEqual(self.game.action.mode,'harvest')
        action=self.game.action
        self.assertNotEqual(compose('storm',10.2,action,brightness=1,now=10.2),frame('harvest',.2,brightness=1))
        self.tick(10.8,replace(storm,sequence=2,observed=10.8))
        self.assertIsNone(self.game.action)
        self.assertEqual(self.game.base,'storm')

    def test_unknown_rarity_is_neutral_and_known_is_colored(self):
        unknown=frame('fire',.15,brightness=1)
        self.assertTrue(all(r==g==b for row in unknown for r,g,b in row))
        epic=frame('fire',.15,brightness=1,rarity='epic')
        peak=max((pixel for row in epic for pixel in row),key=max)
        self.assertAlmostEqual(peak[2] / peak[1], 247 / 92, delta=.05)


class HudTests(unittest.TestCase):
    def test_current_selected_footer_identifies_rarity_with_count_text(self):
        image=Image.new('RGB',(1920,1080),(5,5,5))
        draw=ImageDraw.Draw(image)
        draw.rectangle((1640,930,1710,1000),fill=(170,40,220))
        draw.rectangle((1640,982,1710,1000),fill='white')
        draw.rectangle((1660,986,1685,996),fill='black')
        selection,rarity,confidence=selected_slot(image)
        self.assertIsNotNone(selection)
        self.assertEqual(rarity,'epic')
        self.assertGreaterEqual(confidence,.7)
        draw.rectangle((1740,930,1810,1000),fill=(20,50,240))
        draw.rectangle((1740,982,1810,1000),fill='white')
        self.assertEqual(selected_slot(image),(None,None,0.))

    def test_thick_local_bars_exclude_squad_list(self):
        image=Image.new('RGB',(1920,1080),(5,5,5))
        draw=ImageDraw.Draw(image)
        draw.rectangle((60,970,330,989),fill=(30,160,235))
        draw.rectangle((60,994,330,1024),fill=(100,235,10))
        draw.rectangle((60,900,500,910),fill=(10,240,10))
        bars=stat_bars(image)
        self.assertGreater(bars['health'][1],.90)
        self.assertAlmostEqual(bars['health'][1],1009/1080,places=2)
        self.assertAlmostEqual(bars['shield'][1],979.5/1080,places=2)

    def test_dedicated_ammo_crop_is_separate_from_item_counts(self):
        for text,expected in [('26 500',26),('0 | 60',0),('O 60',0),('30/100',30),('526',None),('26 500 6',None),('Small shield 2',None)]:
            self.assertEqual(magazine_text(text),expected)
        hud=parse_hud(1,10,'','',[],selection=(174,178,7),ammo_text='26 500')
        self.assertEqual(hud.ammo,26)
        self.assertEqual(hud.weapon,'weapon')
        self.assertTrue(hud.in_match)
        mini=parse_hud(2,11,'','Small Shield Potion',[],selection=(174,178,7),ammo_text='26 500')
        self.assertIsNone(mini.ammo)
        self.assertIsNone(mini.weapon)

    def test_stat_ocr_uses_nearest_bar_instead_of_first_number(self):
        hud=parse_hud(1,10,'','',[('100',.17,.934),('49',.17,.909)],{'health':(.03,.934),'shield':(.03,.920)})
        self.assertEqual(hud.health,100)
        self.assertEqual(hud.shield,49)

    def test_empty_shield_requires_an_aligned_zero_and_readable_health(self):
        image = Image.new('RGB', (1920, 1080), (5, 5, 5))
        ImageDraw.Draw(image).rectangle((60, 1000, 330, 1019), fill=(45, 182, 53))
        bars = stat_bars(image)
        health_row = ('100', .17, .934)
        shield_zero = ('0', .17, .909)
        hud = parse_hud(2, 10.3, '', '', [health_row, shield_zero], bars)
        self.assertEqual(hud.shield, 0)
        game = Gameplay()
        previous = parse_hud(1, 10., '', '', [health_row, ('50', .17, .909)],
                             dict(bars, shield=(.03, .909)))
        game.tick(10., True, True, previous)
        game.tick(10.3, True, True, hud)
        self.assertEqual(game.action.mode, 'shield_break')
        for rows in ([health_row], [shield_zero], [health_row, ('50', .17, .909)],
                     [health_row, ('0', .17, .891)], [health_row, ('0', .10, .909)]):
            with self.subTest(rows=rows):
                self.assertIsNone(parse_hud(3, 10.5, '', '', rows, bars).shield)

    def test_storm_timer_and_emote_menu_do_not_activate(self):
        hud=parse_hud(1,10,'STORM EYE SHRINKING EMOTE','EMOTE',[])
        self.assertFalse(hud.storm)
        self.assertFalse(hud.emote)
        self.assertFalse(hud.in_match)
        hud=parse_hud(2,11,"YOU'RE IN THE STORM",'STOP EMOTE',[])
        self.assertTrue(hud.storm)
        self.assertTrue(hud.emote)

    def test_selected_mini_cannot_be_mistaken_for_weapon(self):
        hud=parse_hud(1,10,'','Small Shield Potion rifle 30/100',[],selection=(1,2,3),rarity='uncommon',confidence=.9)
        self.assertEqual(hud.item,'mini')
        self.assertIsNone(hud.weapon)
        self.assertIsNone(hud.ammo)

    def test_stats_require_aligned_numeric_ocr_and_bar(self):
        hud=parse_hud(1,10,'','', [('100',.12,.9),('42',.12,.87)],{'health':(.10,.9),'shield':(.10,.87)})
        self.assertEqual(hud.health,100)
        self.assertEqual(hud.shield,42)
        self.assertTrue(hud.in_match)
        missing=parse_hud(2,11,'','',[],{'health':(.10,.9)})
        self.assertIsNone(missing.health)
        self.assertFalse(missing.in_match)

    def test_terrain_color_alone_is_not_selected_rarity(self):
        image=Image.new('RGB',(1920,1080),'purple')
        self.assertEqual(selected_slot(image),(None,None,0.))

    def test_white_selected_slot_reads_color_and_rejects_ambiguous_two_slots(self):
        image=Image.new('RGB',(1920,1080),(5,5,5))
        draw=ImageDraw.Draw(image)
        draw.rectangle((1600,950,1660,1010),fill=(140,30,220),outline='white',width=3)
        selection,rarity,confidence=selected_slot(image)
        self.assertIsNotNone(selection)
        self.assertEqual(rarity,'epic')
        self.assertGreaterEqual(confidence,.7)
        draw.rectangle((1680,950,1740,1010),fill=(30,80,240),outline='white',width=3)
        self.assertEqual(selected_slot(image),(None,None,0.))

    # Regressions from the November 17 live-match HUD repair (controller 0.2.9).
    def test_magazine_crop_accepts_weapon_caption_but_not_third_count(self):
        for text,expected in [('26 500 Shotgun',26),('7 42 Hand Cannon',7),('0 | 60 Maven Auto Shotgun',0),
                              ('26 500 6',None),('26 500 6 Shotgun',None)]:
            self.assertEqual(magazine_text(text),expected,text)
        # The item crop can carry "ammo reserve caption" when the ammo crop OCR is empty.
        hud=parse_hud(1,10,'','26 500 Maven Auto Shotgun',[],selection=(174,178,7),ammo_text='')
        self.assertEqual(hud.weapon,'shotgun')
        self.assertEqual(hud.ammo,26)
        self.assertTrue(hud.in_match)

    def test_ocr_misread_harvesting_tool_still_selects_pickaxe(self):
        for text in ('Harvesting Tool','Harvestinq Tool','Harvcsting Tool','HARVESTING TOOL'):
            self.assertEqual(parse_hud(1,10,'',text,[],selection=(174,178,7)).item,'harvest',text)
        for text in ('Repair Tool','Tool','Harvesting'):
            self.assertIsNone(parse_hud(1,10,'',text,[],selection=(174,178,7)).item,text)

    def test_ocr_misread_weapon_names_still_classify(self):
        # Live read 2026-11-17; magazine "1611" has no separator so ammo stays unknown.
        hud=parse_hud(1,10,'','16 UNCOMMON TACTICAL SUBMACÆNE GUN',[],selection=(174,178,7),ammo_text='1611')
        self.assertEqual(hud.weapon,'smg')
        for text,expected in [('Submachlne Gun','smg'),('Sh0tgun','shotgun'),('Assau1t Rlfle','rifle'),('Burst AR','rifle'),
                              ('Snlper','sniper'),('Pist0l','pistol'),('Grenade Launcher','explosive'),
                              ('Launch Pad',None),('Crash Pad',None),('Grappler',None),('Shockwave Grenade',None)]:
            self.assertEqual(weapon_class(text),expected,text)

    def test_live_assault_caption_recovers_mythic_rifle_fire_without_inventing_ammo(self):
        game=Gameplay()
        for sequence in (1,2):
            now=10+sequence*.5
            hud=parse_hud(sequence,now,'','30 sgves ASAULT MVLE',[('100',.17,.934)],
                          {'health':(.03,.934)},selection=(160,178,7),rarity='mythic',
                          confidence=.818,ammo_text='res ASAULT',slot=1)
            self.assertEqual(hud.weapon,'rifle')
            self.assertIsNone(hud.ammo)
            game.tick(now,True,True,hud,click=sequence==2)
        self.assertEqual(game.action.mode,'rifle')
        self.assertEqual(game.action.rarity,'mythic')
        self.assertEqual(game.slots[1],'mythic')
        for caption in ('Salt','Assorted Fish','Vault Key','Launch Pad'):
            self.assertIsNone(weapon_class(caption),caption)
        self.assertEqual(weapon_class('Assault SMG'),'smg')

    def test_footer_count_glyph_does_not_move_the_selected_tile(self):
        # The ammo/count glyph changes as you shoot. If it shifted the detected
        # tile, Gameplay would see a "new" selection and drop shots and rarity.
        results=set()
        for glyph in ((1680,984,1690,998),(1700,984,1712,998),(1665,984,1672,998)):
            image=Image.new('RGB',(1920,1080),(5,5,5))
            draw=ImageDraw.Draw(image)
            draw.rectangle((1640,900,1730,1000),fill=(170,40,220))
            draw.rectangle((1640,982,1730,1000),fill='white')
            draw.rectangle(glyph,fill='black')
            selection,rarity,confidence=selected_slot(image)
            self.assertEqual(rarity,'epic')
            self.assertGreaterEqual(confidence,.7)
            results.add(selection)
        self.assertEqual(len(results),1,results)

    def test_overshield_number_right_of_local_bar_is_not_health(self):
        hud=parse_hud(1,10,'','',[('100',.17,.934),('50',.20,.934)],{'health':(.03,.934)})
        self.assertEqual(hud.health,100)




class QuickbarAndEmoteTests(unittest.TestCase):
    def setUp(self):
        self.game=Gameplay()
        self.seq=0
    def hud(self,t,**values):
        self.seq+=1
        base=dict(sequence=self.seq,observed=t,in_match=True,selection=(167,180,6),slot=2,
                  weapon='rifle',ammo=30,rarity='epic',rarity_confidence=.95,
                  slot_scan=('legendary',None,'rare',None,None))
        base.update(values)
        return Hud(**base)
    def tick(self,t,**kwargs):
        hud=kwargs.pop('hud',None) or self.hud(t)
        self.game.tick(t,True,True,hud,**kwargs)

    def test_scan_slots_reads_colored_tiles_and_rejects_translucent_ones(self):
        from hud import scan_slots
        for w,h in ((1920,1080),(2560,1440)):
            s=h/1080
            image=Image.new('RGB',(w,h),(40,60,40)); draw=ImageDraw.Draw(image)
            shift=w-1920*s
            def at(k,rgb):
                x=round(shift+(1537+71*(k-1))*s)
                draw.rectangle((x,round(972*s),x+round(62*s),round(1028*s)),fill=rgb)
            at(1,(247,140,30))   # legendary
            at(2,(40,110,250))   # rare
            at(3,(150,150,150))  # common / empty gray
            at(4,(170,90,245))   # epic
            at(5,(110,170,120))  # translucent green over grass
            self.assertEqual(scan_slots(image),('legendary','rare',None,'epic',None))

    def test_live_pale_gold_mythic_is_learned_when_not_selected(self):
        from hud import scan_slots
        for w,h in ((1920,1080),(2560,1440)):
            s=h/1080;shift=w-1920*s
            image=Image.new('RGB',(w,h),(40,60,40));draw=ImageDraw.Draw(image)
            x=round(shift+1537*s)
            draw.rectangle((x,round(972*s),x+round(62*s),round(1028*s)),fill=(219,194,89))
            draw.rectangle((x,round(1022*s),x+round(62*s),round(1028*s)),fill=(224,198,95))
            scan=scan_slots(image)
            self.assertEqual(scan[0],'mythic')
            for t in (10.,10.2,10.4,10.6):
                self.tick(t,hud=self.hud(t,slot_scan=scan))
            self.assertEqual(self.game.slots[1],'mythic')
            self.assertEqual(self.game.neighbor(2,-1),(1,'mythic'))

    def test_slot_index_maps_raised_tiles(self):
        from hud import slot_index
        self.assertEqual([slot_index((x,180,6),(1920,1080)) for x in (152,160,167,174,182,189)],[0,1,2,3,4,5])
        self.assertIsNone(slot_index((156,180,6),(1920,1080)))
        self.assertIsNone(slot_index(None,(1920,1080)))

    def test_scan_votes_and_selected_rarity_build_the_quickbar(self):
        self.tick(10.)
        self.assertEqual(self.game.slots,{})  # one scan is not enough
        self.tick(10.2)
        self.assertEqual(self.game.slots,{1:'legendary',2:'epic',3:'rare'})
        view=self.game.slot_view(10.2)
        self.assertEqual(view['current'],2)
        self.assertEqual(view['previous'],(1,'legendary'))
        self.assertEqual(view['next'],(3,'rare'))

    def test_scroll_neighbors_skip_empty_and_wrap_through_pickaxe(self):
        self.game.slots={1:'rare',4:'legendary'}
        self.assertEqual(self.game.neighbor(4,1),(0,'pickaxe'))
        self.assertEqual(self.game.neighbor(4,-1),(1,'rare'))
        self.assertEqual(self.game.neighbor(1,-1),(0,'pickaxe'))
        self.assertEqual(self.game.neighbor(0,1),(1,'rare'))
        self.assertEqual(self.game.neighbor(0,-1),(4,'legendary'))

    def test_vanished_color_is_forgotten_but_common_is_kept(self):
        for t in (10.,10.2): self.tick(t)
        self.game.slots[4]='common'
        empty=(None,None,None,None,None)
        for t in (10.4,10.6): self.tick(t,hud=self.hud(t,slot_scan=empty))
        self.assertIn(1,self.game.slots)
        self.tick(10.8,hud=self.hud(10.8,slot_scan=empty))
        self.assertNotIn(1,self.game.slots)
        self.assertEqual(self.game.slots[4],'common')

    def test_memory_expires_without_a_visible_quickbar(self):
        for t in (10.,10.2): self.tick(t)
        self.tick(56.,hud=self.hud(56.,selection=None,slot=None))
        self.assertEqual(self.game.slots,{})

    def test_emote_key_starts_dj_hides_overlay_and_movement_ends_it(self):
        for t in (10.,10.2): self.tick(t)
        self.tick(10.4,moves=frozenset({'emote'}))
        self.assertEqual(self.game.base,'dj')
        self.assertIsNone(self.game.slot_view(10.4))
        self.tick(11.,hud=self.hud(11.,storm=True))
        self.assertEqual(self.game.base,'dj')  # music wins over storm
        self.tick(11.2,moving=True)
        self.assertEqual(self.game.base,'idle')
        self.assertIsNotNone(self.game.slot_view(11.2))

    def test_wheel_click_picks_emote_without_firing(self):
        self.tick(10.,moves=frozenset({'emote_picker'}),held=frozenset({'emote_picker'}))
        self.tick(10.1)
        self.assertTrue(self.game.snapshot()['emote_wheel_open'])
        self.tick(10.3,click=True)
        self.assertEqual(self.game.base,'dj')
        self.assertIsNone(self.game.action)
        self.tick(10.5,click=True)  # same held click is still the pick
        self.assertIsNone(self.game.action)
        self.tick(10.7)
        self.tick(10.9,click=True)  # a new click cancels the emote and fires
        self.assertNotEqual(self.game.base,'dj')
        self.assertEqual(self.game.action.mode,'rifle')

    def test_wheel_click_starts_dj_while_match_hud_is_hidden(self):
        self.tick(10., moves={'emote_picker'})
        self.tick(14., hud=self.hud(14., in_match=False))
        self.assertTrue(self.game.snapshot()['emote_wheel_open'])
        self.tick(14.2, hud=self.hud(14.2, in_match=False), click=True)
        self.assertEqual(self.game.base, 'dj')
        self.assertFalse(self.game.snapshot()['emote_wheel_open'])
        self.tick(14.4, click=True)
        self.assertIsNone(self.game.action)
        self.tick(14.6)
        self.tick(14.8, click=True)
        self.assertEqual(self.game.base, 'idle')
        self.assertEqual(self.game.action.mode, 'rifle')

    def test_wheel_hold_release_and_movement_work_without_match_hud(self):
        self.tick(10., moves={'emote_picker'}, held={'emote_picker'})
        self.tick(10.6, hud=self.hud(10.6, in_match=False), held={'emote_picker'})
        self.tick(10.8, hud=self.hud(10.8, in_match=False))
        self.assertEqual(self.game.base, 'dj')
        self.tick(11., hud=self.hud(11., in_match=False), moving=True)
        self.assertEqual(self.game.base, 'idle')

    def test_expired_wheel_does_not_consume_later_click(self):
        self.tick(10., moves={'emote_picker'})
        self.tick(18.1, click=True)
        self.assertEqual(self.game.base, 'idle')
        self.assertFalse(self.game.snapshot()['emote_wheel_open'])
        self.assertEqual(self.game.action.mode, 'rifle')

    def test_wheel_cannot_select_in_menu_chat_or_spectator_mode(self):
        for state in ('menu', 'blocked', 'spectating'):
            with self.subTest(state=state):
                self.game = Gameplay()
                self.tick(10., moves={'emote_picker'})
                hud = self.hud(10.2, in_match=False, menu=state == 'menu',
                               spectating=state == 'spectating')
                self.tick(10.2, hud=hud, blocked=state == 'blocked', click=True)
                self.assertEqual(self.game.base, 'idle')
                self.assertFalse(self.game.snapshot()['emote_wheel_open'])

    def test_missing_match_hud_cannot_start_new_wheel(self):
        self.tick(10., hud=self.hud(10., in_match=False), moves={'emote_picker'})
        self.assertFalse(self.game.snapshot()['emote_wheel_open'])

    def test_wheel_opens_just_after_the_wheel_hides_the_match_hud(self):
        # The capture can land after the wheel already hid the HUD.
        self.tick(10.)
        self.tick(11.2, hud=self.hud(11.2, in_match=False), moves={'emote_picker'})
        self.assertTrue(self.game.snapshot()['emote_wheel_open'])
        self.tick(11.4, hud=self.hud(11.4, in_match=False), click=True)
        self.assertEqual(self.game.base, 'dj')

    def test_wheel_grace_expires_and_never_allows_the_direct_emote_key(self):
        self.tick(10.)
        self.tick(11.7, hud=self.hud(11.7, in_match=False), moves={'emote_picker'})
        self.assertFalse(self.game.snapshot()['emote_wheel_open'])
        self.game = Gameplay()
        self.tick(10.)
        self.tick(11., hud=self.hud(11., in_match=False), moves={'emote'})
        self.assertEqual(self.game.base, 'idle')

    def test_menu_clears_the_wheel_grace(self):
        self.tick(10.)
        self.tick(10.3, hud=self.hud(10.3, in_match=False, menu=True))
        self.tick(10.6, hud=self.hud(10.6, in_match=False), moves={'emote_picker'})
        self.assertFalse(self.game.snapshot()['emote_wheel_open'])

    def test_wheel_hold_and_release_starts_emote(self):
        self.tick(10.,moves=frozenset({'emote_picker'}),held=frozenset({'emote_picker'}))
        self.tick(10.3,held=frozenset({'emote_picker'}))
        self.tick(10.6)
        self.assertEqual(self.game.base,'dj')

    def test_quick_wheel_tap_twice_closes_without_emote_and_chat_blocks(self):
        self.tick(10.,moves=frozenset({'emote_picker'}))
        self.tick(10.2,moves=frozenset({'emote_picker'}))
        self.assertFalse(self.game.snapshot()['emote_wheel_open'])
        self.tick(10.4,moves=frozenset({'emote_picker'}))
        self.tick(10.6,blocked=True)
        self.tick(10.8,click=True)
        self.assertNotEqual(self.game.base,'dj')
        self.tick(11.,blocked=True,moves=frozenset({'emote'}))
        self.assertNotEqual(self.game.base,'dj')


if __name__=='__main__':
    unittest.main()
