"""Audio envelope/reconnection policies without recording playback or a microphone."""
from pathlib import Path
import math
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from audio import Audio, SpectrumEnvelope, band_spectrum


class BandSpectrumTests(unittest.TestCase):
    def setUp(self):
        import numpy as np
        self.np = np
        rate = 48000
        self.window = np.hanning(2048)
        freqs = np.fft.rfftfreq(2048, 1 / rate)
        edges = np.geomspace(60, 16000, 23)
        self.masks = [(freqs >= a) & (freqs < b) for a, b in zip(edges[:-1], edges[1:])]
        t = np.arange(2048) / rate
        self.tone = np.sin(2 * np.pi * 1000 * t).astype(np.float32)

    def test_opposite_phase_stereo_keeps_its_energy(self):
        # Averaging channels first cancelled this to silence (pre-0.2.29 bug).
        stereo = self.np.stack([self.tone, -self.tone], axis=1)
        mono = self.tone[:, None]
        self.assertGreater(max(band_spectrum(stereo, self.window, self.masks)), .1)
        for a, b in zip(band_spectrum(stereo, self.window, self.masks),
                        band_spectrum(mono, self.window, self.masks)):
            self.assertAlmostEqual(a, b, places=5)

    def test_tone_lands_in_its_band_and_silence_is_zero(self):
        values = band_spectrum(self.tone[:, None], self.window, self.masks)
        self.assertEqual(len(values), 22)
        peak = values.index(max(values))
        self.assertTrue(self.masks[peak][round(1000 * 2048 / 48000)])
        silent = band_spectrum(self.np.zeros((2048, 2), self.np.float32), self.window, self.masks)
        self.assertEqual(silent, [0.] * 22)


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
