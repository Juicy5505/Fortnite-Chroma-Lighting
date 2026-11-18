import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from effects import bungee_overlay,rarity_rgb,lighting_summary

# Razer Bungee V3 Chroma device definition, in clockwise ring order.
RING = {0:(0,1),1:(1,2),2:(2,2),3:(3,2),4:(4,1),5:(3,0),6:(2,0),7:(1,0)}

class FrontArcTests(unittest.TestCase):
    def test_front_half_shows_previous_held_next(self):
        view={'current':2,'slots':{1:'rare',2:'mythic',3:'epic'},'previous':(1,'rare'),'next':(3,'epic')}
        colors=bungee_overlay(view,1.)
        # The visible lower-left / front-center / lower-right arc.
        self.assertEqual([colors[RING[i]] for i in (5,4,3)],
                         [rarity_rgb(r,.9,1.) for r in ('rare','mythic','epic')])
        for led in (7,6,5): self.assertEqual(colors[RING[led]],rarity_rgb('rare',.9,1.))
        for led in (1,2,3): self.assertEqual(colors[RING[led]],rarity_rgb('epic',.9,1.))
        self.assertEqual(colors[RING[0]],colors[RING[4]])
    def test_center_follows_each_new_held_rarity_without_neighbor_preview(self):
        for rarity in ('common','uncommon','rare','epic','legendary','mythic','exotic'):
            view={'current':2,'slots':{2:rarity},'previous':(1,'rare'),'next':(3,'epic')}
            for _ in range(3):
                colors=bungee_overlay(view,1.)
                self.assertEqual(colors[RING[4]],rarity_rgb(rarity,.9,1.))
        self.assertEqual(bungee_overlay(None),{})
    def test_telemetry_matches_physical_ring_allocation(self):
        view={'current':2,'slots':{2:'mythic'},'previous':(1,'rare'),'next':(3,'epic')}
        s=lighting_summary(view,1.)
        self.assertEqual(s['held']['rarity'],'mythic')
        self.assertEqual(s['bungee_leds'],{'scroll_up':[7,6,5],'held':[0,4],'scroll_down':[1,2,3]})
        self.assertEqual(s['bungee_front_mode'],'steady held rarity')
        self.assertFalse(lighting_summary(None)['active'])

if __name__=='__main__': unittest.main()
