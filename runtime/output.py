"""One SDK owner thread; keep registration alive while the controller is armed."""
from __future__ import annotations

from copy import deepcopy
import threading
import time

from sdk import Chroma


class LightingOutput:
    def __init__(self, factory=Chroma, retry_seconds=1.0):
        self._factory = factory
        self._retry_seconds = retry_seconds
        self._condition = threading.Condition()
        self._enabled = False
        self._pixels = None
        self._overrides = None
        self._keyboard_extended = None  # Pending request, applied on the output thread.
        self._revision = 0
        self._closing = False
        self._state = {'phase': 'off', 'initialized': False, 'session': 0,
                       'error': None, 'last_result': {}, 'diagnostics': {},
                       'failures_total': 0, 'recoveries_total': 0,
                       'last_failure': None, 'last_success_at': None}
        self._thread = threading.Thread(target=self._run, name='Chroma output', daemon=True)
        self._thread.start()

    def update(self, enabled, pixels=None, overrides=None):
        """overrides: {device: {(row, col): rgb}} drawn over the resampled canvas."""
        # Only the newest frame matters. Never build a backlog during SDK startup.
        pixels = tuple(tuple(tuple(rgb) for rgb in row) for row in pixels) if pixels is not None else None
        overrides = {device: dict(cells) for device, cells in overrides.items() if cells} if overrides else None
        with self._condition:
            self._enabled = bool(enabled)
            self._pixels = pixels if enabled else None
            self._overrides = overrides if enabled and pixels is not None else None
            self._revision += 1
            self._condition.notify_all()

    def set_keyboard_extended(self, value):
        """Request the 8x24 extended keyboard frame (True) or the 6x22 key frame."""
        with self._condition:
            self._keyboard_extended = bool(value)
            self._revision += 1
            self._condition.notify_all()

    def snapshot(self):
        with self._condition:
            return deepcopy(self._state)

    def _publish(self, **values):
        with self._condition:
            self._state.update(deepcopy(values))

    def close(self, timeout=8):
        with self._condition:
            self._closing = True
            self._condition.notify_all()
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def _run(self):
        sdk = self._factory()
        sent_revision = -1
        retry_at = 0.0
        recovering = False
        try:
            while True:
                with self._condition:
                    if self._closing:
                        break
                    if not self._enabled:
                        if sdk.dll:
                            action = 'stop'
                        else:
                            self._state.update(phase='off', initialized=False,
                                               last_result={}, diagnostics={})
                            self._condition.wait()
                            continue
                    elif not sdk.dll and self._pixels is None:
                        self._state.update(phase='waiting', initialized=False,
                                           last_result={}, diagnostics={})
                        self._condition.wait()
                        continue
                    elif retry_at > time.monotonic():
                        self._condition.wait(retry_at - time.monotonic())
                        continue
                    elif not sdk.dll:
                        action = 'start'
                        self._state.update(phase='starting', last_result={}, diagnostics={})
                    elif self._pixels is None:
                        # Background Fortnite pauses frames, not the app registration.
                        self._state['phase'] = 'holding'
                        self._condition.wait()
                        continue
                    elif sent_revision == self._revision:
                        self._condition.wait()
                        continue
                    else:
                        action = 'send'
                        pixels, revision = self._pixels, self._revision
                        overrides = self._overrides
                        extended, self._keyboard_extended = self._keyboard_extended, None
                try:
                    if action == 'stop':
                        self._publish(phase='stopping', last_result={}, diagnostics={})
                        sdk.stop()
                        sent_revision = -1
                        self._publish(phase='off', initialized=False, error=None)
                    elif action == 'start':
                        sdk.start()
                        sent_revision = -1
                        self._publish(initialized=True, error=None,
                                      diagnostics=sdk.diagnostics,
                                      session=self.snapshot()['session'] + 1,
                                      ready_at=time.monotonic())
                    else:
                        if extended is not None and hasattr(sdk, 'keyboard_extended'):
                            sdk.keyboard_extended = extended
                            sdk.diagnostics['keyboard_mode'] = 'extended' if extended else 'standard (configured)'
                        if overrides:
                            sdk.send(pixels, overrides)
                        else:
                            sdk.send(pixels)
                        sent_revision = revision
                        history = self.snapshot()
                        self._publish(phase='streaming', initialized=True, error=None,
                                      last_result=sdk.last, diagnostics=sdk.diagnostics,
                                      last_success_at=time.time(),
                                      recoveries_total=history['recoveries_total'] + int(recovering))
                        recovering = False
                except Exception as exc:
                    error = str(exc)
                    failure = {'at': time.time(), 'action': action, 'error': error,
                               'last_result': deepcopy(sdk.last),
                               'diagnostics': deepcopy(sdk.diagnostics)}
                    recovering = True
                    try:
                        sdk.stop()
                    except Exception as stop_error:
                        error += '; release: ' + str(stop_error)
                    retry_at = time.monotonic() + self._retry_seconds
                    self._publish(phase='retrying', initialized=False, error=error,
                                  last_result={}, diagnostics={}, last_failure=failure,
                                  failures_total=self.snapshot()['failures_total'] + 1)
        finally:
            try:
                sdk.stop()
            finally:
                self._publish(phase='off', initialized=False, last_result={}, diagnostics={})
