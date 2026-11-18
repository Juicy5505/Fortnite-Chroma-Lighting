"""Music onset and rendering regressions using synthetic numeric spectra only."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from audio import MusicMotion
from effects import frame, compose

class MusicMotionTests(unittest.TestCase):
    def test_silence_freezes_and_does_not_pulse(self):
        m=MusicMotion()
        for _ in range(100): result=m.step([0]*22,[0]*22,.04)
        self.assertEqual(result,dict(pulse=0.,phase=0.,energy=0.,treble=0.))
    def test_bass_attack_drives_pulse_and_travel(self):
        m=MusicMotion()
        hit=m.step([.02]*6+[0]*16,[.8]*6+[0]*16,.04)
        self.assertGreater(hit['pulse'],.8)
        self.assertGreater(hit['phase'],0)
        tail=m.step([0]*22,[0]*22,.04)
        self.assertLess(tail['pulse'],hit['pulse'])
    def test_sustained_bass_does_not_retrigger(self):
        m=MusicMotion()
        first=m.step([.02]*22,[1]*22,.04)
        for _ in range(30): last=m.step([.02]*22,[1]*22,.04)
        self.assertLess(last['pulse'],first['pulse']*.01)
    def test_refractory_period_and_new_attack(self):
        m=MusicMotion()
        m.step([.02]*22,[1]*22,.04)
        m.step([0]*22,[0]*22,.04)
        second=m.step([.02]*22,[1]*22,.04)
        self.assertLess(second['pulse'],1)
        for _ in range(8): m.step([0]*22,[0]*22,.04)
        self.assertGreater(m.step([.04]*22,[1]*22,.04)['pulse'],.9)
    def test_fractional_bars_and_bloom_are_music_driven(self):
        a=frame('dj',1,[.40]*22,1,dj_background=False)
        b=frame('dj',1,[.45]*22,1,dj_background=False)
        self.assertNotEqual(a,b)
        self.assertEqual(frame('dj',1,[0]*22),frame('dj',20,[0]*22))
        motion=dict(pulse=.7,phase=.1,treble=.8)
        self.assertNotEqual(frame('dj',1,[.4]*22),frame('dj',1,[.4]*22,dj_motion=motion))
        self.assertEqual(compose('dj',1,bands=[.4]*22,dj_motion=motion),frame('dj',1,[.4]*22,dj_motion=motion))
    def test_brightness_zero_still_black(self):
        p=frame('dj',1,[1]*22,0,dj_motion=dict(pulse=1,phase=.5,treble=1))
        self.assertTrue(all(rgb==(0,0,0) for row in p for rgb in row))

if __name__=='__main__': unittest.main()
