"""Audio envelope/reconnection policies without recording playback or a microphone."""
from pathlib import Path
import math
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from audio import Audio, SpectrumEnvelope


class AudioTests(unittest.TestCase):
    def test_release_is_independent_of_buffer_rate(self):
        results=[]
        for chunks in (10,100):
            envelope=SpectrumEnvelope()
            envelope.step([.01]*22,.04,scale=1,decay=.22)
            for _ in range(chunks):
                envelope.step([0]*22,1/chunks,scale=1,decay=.22)
            results.append(envelope.bands[0])
        self.assertAlmostEqual(results[0],results[1],places=10)
        self.assertAlmostEqual(results[0],math.exp(-1/.22),places=10)

    def test_scale_changes_height_and_clamps_loud_audio(self):
        low=SpectrumEnvelope().step([.002]*22,.04,scale=.5)
        high=SpectrumEnvelope().step([.002]*22,.04,scale=3)
        self.assertGreater(high[0],low[0])
        self.assertTrue(all(0 <= value <= 1 for value in high))

    def test_silence_and_nonfinite_noise_do_not_grow_bars(self):
        envelope=SpectrumEnvelope()
        for _ in range(100):
            bands=envelope.step([.00001, float('nan'), float('inf')],.1)
        self.assertEqual(bands,[0.]*22)

    def test_audio_failure_clears_bands_and_retries(self):
        audio=Audio.__new__(Audio)
        audio.bands=[1.]*22
        audio.stop_event=threading.Event()
        audio.status='test'
        def recovered():
            self.assertEqual(audio.bands,[0.]*22)
            audio.stop_event.set()
        attempts=iter((False,True))
        def capture_once():
            if not next(attempts): raise OSError('device removed')
            recovered()
        with patch.object(audio,'capture',side_effect=capture_once) as capture, \
             patch.object(audio.stop_event,'wait',return_value=False):
            audio.run()
        self.assertEqual(capture.call_count,2)
        self.assertIn('reconnecting',audio.status)


if __name__=='__main__': unittest.main()
