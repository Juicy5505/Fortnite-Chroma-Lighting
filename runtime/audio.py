"""Local playback FFT with a time-based envelope and endpoint recovery."""
from __future__ import annotations

import math
import threading
import time


def band_spectrum(samples, window, masks):
    import numpy as np

    # Mix magnitudes so phase differences between stereo channels preserve energy.
    spectra = np.abs(np.fft.rfft(samples * window[:, None], axis=0)) / len(samples)
    spectrum = spectra.mean(axis=1)
    return [float(np.max(spectrum[mask], initial=0)) for mask in masks]


class SpectrumEnvelope:
    """Normalize audio, with immediate attack and decay measured in seconds.

    Scale controls bar height; decay is the time to fall to 1/e. A noise floor
    keeps silence from being amplified as the adaptive peak falls.
    """
    def __init__(self, count=22):
        self.bands = [0.] * count
        self.peak = .005

    def step(self, values, dt, scale=1.15, decay=.22):
        dt = max(0., dt)
        values = [max(0., float(v)) if math.isfinite(v) else 0. for v in values]
        values = (values + [0.] * len(self.bands))[:len(self.bands)]
        self.peak = max(max(values), self.peak * math.exp(-dt / 2.), .002)
        release = math.exp(-dt / max(.05, decay))
        self.bands = [min(1., max((v / self.peak * scale) if v >= .00008 else 0., old * release))
                      for v, old in zip(values, self.bands)]
        return self.bands[:]


class MusicMotion:
    """Bass onset envelope and music-driven travel; no tempo or song guesses."""
    def __init__(self):
        self.baseline = .002
        self.last_bass = 0.
        self.cooldown = 0.
        self.pulse = 0.
        self.phase = 0.

    def step(self, raw, bands, dt):
        dt = max(0., min(.25, dt))
        clean = lambda values: [max(0., float(v)) if math.isfinite(v) else 0. for v in values]
        raw, bands = clean(raw), clean(bands)
        bass = max(raw[:6], default=0.)
        energy = sum(bands) / max(1, len(bands))
        treble = sum(bands[14:]) / max(1, len(bands[14:]))
        self.cooldown = max(0., self.cooldown - dt)
        self.pulse *= math.exp(-dt / .20)
        onset = (bass > max(.0004, self.baseline * 1.5) and
                 bass - self.last_bass > max(.00015, self.baseline * .35))
        if onset and self.cooldown == 0.:
            self.pulse = min(1., bass / max(.002, self.baseline * 3.))
            self.cooldown = .18
        self.baseline += (bass - self.baseline) * (1 - math.exp(-dt / .7))
        self.last_bass = bass
        # Freeze the color travel in silence rather than running a clock rainbow.
        self.phase = (self.phase + dt * (.08 * energy + .22 * self.pulse)) % 1.
        return {'pulse': self.pulse, 'phase': self.phase,
                'energy': energy, 'treble': treble}


class Audio:
    def __init__(self):
        self.bands = [0.] * 22
        self.motion = {'pulse': 0., 'phase': 0., 'energy': 0., 'treble': 0.}
        self.status = 'Starting audio loopback'
        self.settings = (1.15, .22)
        self.stop_event = threading.Event()
        threading.Thread(target=self.run, daemon=True).start()

    def configure(self, scale, decay):
        self.settings = (max(.25, min(3., float(scale))), max(.05, min(1.5, float(decay))))

    def run(self):
        while not self.stop_event.is_set():
            try:
                self.capture()
            except Exception as exc:
                self.bands = [0.] * 22
                self.motion = {'pulse': 0., 'phase': 0., 'energy': 0., 'treble': 0.}
                self.status = f'Audio reconnecting: {exc}'
                self.stop_event.wait(2.)

    def capture(self):
        import numpy as np
        import pyaudiowpatch as pyaudio
        with pyaudio.PyAudio() as pa:
            device = pa.get_default_wasapi_loopback()
            rate = int(device['defaultSampleRate'])
            channels = int(device['maxInputChannels'])
            edges = np.geomspace(60, min(16000, rate / 2), 23)
            freqs = np.fft.rfftfreq(2048, 1 / rate)
            masks = [(freqs >= low) & (freqs < high) for low, high in zip(edges[:-1], edges[1:])]
            window = np.hanning(2048)
            envelope = SpectrumEnvelope()
            motion = MusicMotion()
            endpoint_check = time.monotonic() + 2.
            previous = time.monotonic()
            with pa.open(format=pyaudio.paFloat32, channels=channels, rate=rate, input=True,
                         input_device_index=int(device['index']), frames_per_buffer=2048) as stream:
                self.status = 'Audio loopback: ' + device['name']
                while not self.stop_event.is_set():
                    samples = np.frombuffer(stream.read(2048, exception_on_overflow=False),
                                            dtype=np.float32).reshape(-1, channels)
                    values = band_spectrum(samples, window, masks)
                    now = time.monotonic()
                    scale, decay = self.settings
                    self.bands = envelope.step(values, now - previous, scale, decay)
                    self.motion = motion.step(values, self.bands, now - previous)
                    previous = now
                    if now >= endpoint_check:
                        current = pa.get_default_wasapi_loopback()
                        if (current['index'], current['name']) != (device['index'], device['name']):
                            self.bands = [0.] * 22
                            self.motion = {'pulse': 0., 'phase': 0., 'energy': 0., 'treble': 0.}
                            self.status = 'Audio switching playback device'
                            return
                        endpoint_check = now + 2.
