"""Razer's installed Unicode core SDK, with explicit ownership reporting.

ABI: razerofficial/CChromaEditor/CChromaEditorLibrary/RzChromaSDK{,Types}.h.
Plugin* functions belong to the editor helper API, not this core API.
"""
from __future__ import annotations
import ctypes as C
from collections import deque
from ctypes import wintypes as W
import hashlib
import json
import uuid
import os
from pathlib import Path
import sys
import time

from effects import device_pixels
import underglow

# Keep the public geometry map used by the local MCP device listing.
DEVICES = {
    'keyboard': ('CreateKeyboardEffect', 2, 6, 22),
    'mouse': ('CreateMouseEffect', 8, 9, 7),
    'mousepad': ('CreateMousepadEffect', 2, 1, 15),
    'headset': ('CreateHeadsetEffect', 4, 1, 5),
    'keypad': ('CreateKeypadEffect', 2, 4, 5),
    'chromalink': ('CreateChromaLinkEffect', 1, 1, 5),
}
CORE_TYPES = {'keyboard': 1, 'mouse': 2, 'mousepad': 4,
              'headset': 3, 'keypad': 5, 'chromalink': 8}


class EffectId(C.Structure):
    _fields_ = [('Data1', C.c_uint32), ('Data2', C.c_uint16),
                ('Data3', C.c_uint16), ('Data4', C.c_ubyte * 8)]


class CustomEffect(C.Structure):
    _fields_ = [('Size', C.c_size_t), ('Param', C.c_uint32),
                ('Color', (C.c_uint32 * 30) * 30)]


def blend(base, value):
    """An override cell: (r, g, b) replaces, (r, g, b, alpha) blends over the frame."""
    if len(value) == 4:
        *rgb, alpha = value
        alpha = max(0., min(1., alpha))
        return tuple(round(b + (f - b)*alpha) for b, f in zip(base, rgb))
    return tuple(value)


def discover_bungees(directory=None):
    """Read installed SDK device layouts; never bake this PC's device GUID into a package."""
    directory=Path(directory or (Path(os.environ.get('ProgramFiles(x86)','C:/Program Files (x86)')) / 'Razer Chroma SDK' / 'Devices'))
    targets=[]
    for path in sorted(directory.glob('*.json')):
        try:
            param=json.loads(path.read_text(encoding='utf-8-sig'))['param']
            if 'bungee' not in param.get('productName','').lower():
                continue
            layout=param['ledConfig']
            rows,cols=int(layout['MatrixMaxRow']),int(layout['MatrixMaxCol'])
            if not (1 <= rows <= 30 and 1 <= cols <= 30):
                continue
            targets.append({'id':str(uuid.UUID(param['containerId'])),
                            'name':param['productName'],'rows':rows,'cols':cols})
        except (OSError,ValueError,KeyError,TypeError):
            continue
    return targets


def device_guid(value):
    return EffectId.from_buffer_copy(uuid.UUID(value).bytes_le)


class AppInfo(C.Structure):
    _fields_ = [('Title', C.c_wchar * 256), ('Description', C.c_wchar * 1024),
                ('Author_Name', C.c_wchar * 256), ('Author_Contact', C.c_wchar * 256),
                ('SupportedDevice', C.c_uint32), ('Category', C.c_uint32)]


class DeviceInfo(C.Structure):
    _fields_ = [('DeviceType', C.c_int), ('Connected', C.c_uint32)]


def application_info(executable=None):
    """Keep console diagnostics distinct from the enabled background renderer."""
    background = Path(executable or sys.executable).name.lower() == 'pythonw.exe'
    title = 'Fortnite Chroma Custom Lighting' if background else 'Razer SDK Diagnostic (python.exe)'
    return AppInfo(title,
        'Automatic Fortnite lighting from local HUD and input observation.' if background
        else 'Disabled diagnostic interpreter. Use Fortnite Chroma Custom Lighting (pythonw.exe).',
        'Alex', 'Local PC', 0x3f, 2)


def bind(dll):
    """Bind the core API, including a 32-bit BOOL* and GUIDs passed by value."""
    signatures = {
        'InitSDK': [C.POINTER(AppInfo)], 'UnInit': [],
        'IsActive': [C.POINTER(W.BOOL)],
        'IsConnected': [C.POINTER(DeviceInfo)],
        'SetEffect': [EffectId], 'DeleteEffect': [EffectId],
        'CreateEffect': [EffectId, C.c_int, C.c_void_p, C.POINTER(EffectId)],
        'QueryDevice': [EffectId, C.POINTER(DeviceInfo)],
    }
    for export, _, _, _ in DEVICES.values():
        signatures[export] = [C.c_int, C.c_void_p, C.POINTER(EffectId)]
    for name, args in signatures.items():
        fn = getattr(dll, name)
        fn.argtypes, fn.restype = args, C.c_int


class Chroma:
    def __init__(self):
        self.dll = None
        self.last = {}
        self.bungees = []
        self.mutex = None
        self.geometry = {}
        self.active_effects = {}
        self.retired_effects = deque()
        # The SDK service consumes effects asynchronously. Keep replaced frames
        # alive across its delivery interval instead of deleting them at once.
        self.effect_retention_seconds = 1.0
        # NULL effect IDs apply a frame without creating a stored effect object.
        # The per-frame create/set/delete cycle grew the process by ~3 MB/s.
        self.immediate = os.environ.get('FORTNITE_CHROMA_IMMEDIATE', '1') != '0'
        self.delivered = {}
        self.reassert_seconds = 1.0
        self.diagnostics = {'backend': 'RzChromatic64 Unicode core',
                            'frames_sent': 0, 'changed_frames': 0,
                            'skipped_frames': 0, 'control_active': None}
        self._next_probe = 0.
        # CHROMA_CUSTOM2 adds the 8x24 Color grid the Huntsman Elite underglow
        # reads. A nonzero create falls back to the 6x22 effect for the session.
        self.keyboard_extended = os.environ.get('FORTNITE_CHROMA_KEYBOARD_EXTENDED', '1') != '0'
        self.diagnostics['keyboard_mode'] = 'extended' if self.keyboard_extended else 'standard'

    def start(self):
        if self.dll:
            return
        kernel = C.WinDLL('kernel32', use_last_error=True)
        kernel.CreateMutexW.argtypes = [C.c_void_p, W.BOOL, W.LPCWSTR]
        kernel.CreateMutexW.restype = W.HANDLE
        kernel.CloseHandle.argtypes = [W.HANDLE]
        C.set_last_error(0)
        mutex = kernel.CreateMutexW(None, False, 'Local\\AlexFortniteChromaSDKOutput')
        if not mutex:
            raise C.WinError(C.get_last_error())
        if C.get_last_error() == 183:
            kernel.CloseHandle(mutex)
            raise RuntimeError('Another Fortnite Chroma process owns lighting output.')
        self.kernel, self.mutex = kernel, mutex
        initialized = False
        dll = None
        try:
            path = Path(os.environ['SystemRoot']) / 'System32' / 'RzChromatic64.dll'
            dll = C.CDLL(str(path))
            bind(dll)
            self.app_info = application_info()
            rc = int(dll.InitSDK(C.byref(self.app_info)))
            if rc:
                raise RuntimeError(f'Razer Unicode SDK initialization returned {rc}')
            initialized = True
            # Razer requires a short connection delay after successful InitSDK.
            time.sleep(.1)
            geometry = {name: (rows, cols)
                        for name, (_, _, rows, cols) in DEVICES.items()}
            self.geometry, self.dll = geometry, dll
            self.bungees = discover_bungees()
            self.diagnostics.update(dll_path=str(path), geometry=geometry)
            self.probe(force=True)
        except BaseException:
            if initialized:
                dll.UnInit()
            self.dll = None
            self.kernel.CloseHandle(self.mutex)
            self.mutex = None
            raise

    def probe(self, force=False):
        if not self.dll or (not force and time.monotonic() < self._next_probe):
            return
        active = W.BOOL()
        rc = int(self.dll.IsActive(C.byref(active)))
        connections = {}
        for name, core_type in CORE_TYPES.items():
            info = DeviceInfo(core_type, 0)
            result = int(self.dll.IsConnected(C.byref(info)))
            connections[name] = {'result': result,
                                 'connected': bool(info.Connected) if result == 0 else None}
        for target in self.bungees:
            info=DeviceInfo()
            result=int(self.dll.QueryDevice(device_guid(target['id']),C.byref(info)))
            connections['bungee:'+target['id']]={'result':result,
                'connected':bool(info.Connected) if result == 0 else None,
                'name':target['name']}
        self.diagnostics.update(control_result=rc,
            control_active=bool(active.value) if rc == 0 else None,
            connections=connections, probed_at=time.time())
        self._next_probe = time.monotonic() + 1.

    def _deliver(self, device, key, create):
        """Apply one device frame. ``create(pointer)`` calls the native Create*Effect.

        Immediate mode passes a NULL effect ID, which the core API documents as
        "apply now, keep nothing": no per-frame effect object exists, so there is
        nothing to set, retain or delete. Frames identical to the last delivered
        one are skipped, with a periodic re-assert in case another app took over.
        """
        now = time.monotonic()
        previous = self.delivered.get(device)
        if previous and previous[0] == key and now - previous[1] < self.reassert_seconds:
            self.diagnostics['skipped_frames'] += 1
            return 0, {'skipped': True}
        immediate_rc = None
        if self.immediate:
            immediate_rc = int(create(None))
            if immediate_rc == 0:
                self.delivered[device] = (key, now)
                return 0, {'create': 0, 'mode': 'immediate'}
        effect_id = EffectId()
        created = int(create(C.byref(effect_id)))
        activated = int(self.dll.SetEffect(effect_id)) if created == 0 else None
        if created == 0:
            if activated == 0:
                previous_id = self.active_effects.get(device)
                self.active_effects[device] = effect_id
                if previous_id is not None:
                    self.retired_effects.append((now, previous_id))
                self.delivered[device] = (key, now)
                if immediate_rc:
                    # The NULL-ID call failed where an effect ID works: this SDK
                    # build does not support immediate frames. Stay on IDs.
                    self.immediate = False
                    self.diagnostics['effect_mode'] = f'effect-id (immediate returned {immediate_rc})'
            else:
                self.dll.DeleteEffect(effect_id)
        return created or activated or 0, {'create': created, 'activate': activated, 'mode': 'effect-id'}

    def send(self, pixels, overrides=None):
        if not self.dll:
            raise RuntimeError('SDK is not initialized')
        results = {}
        stages = {}
        overrides = overrides or {}
        for device, (export, effect, _, _) in DEVICES.items():
            rows, cols = self.geometry[device]
            colors = device_pixels(pixels, rows, cols)
            for (r, c), rgb in overrides.get(device, {}).items():
                if 0 <= r < rows and 0 <= c < cols:
                    colors[r*cols+c] = blend(colors[r*cols+c], rgb)
            native = getattr(self.dll, export)
            result = stage = None
            if device == 'keyboard' and self.keyboard_extended:
                keys = [colors[r*cols:(r+1)*cols] for r in range(rows)]
                grid = underglow.compose(keys, overrides.get('underglow'))
                values = underglow.buffer(keys, grid)
                data = (C.c_uint32 * len(values))(*values)
                result, stage = self._deliver(device, ('extended', tuple(values)),
                    lambda pointer: native(underglow.EFFECT_TYPE, C.byref(data), pointer))
                if stage.get('create'):
                    self.keyboard_extended = False
                    self.diagnostics['keyboard_mode'] = f'standard (extended create returned {stage["create"]})'
                    result = stage = None
            if stage is None:
                values = tuple(r | g << 8 | b << 16 for r, g, b in colors)
                data = (C.c_uint32 * len(values))(*values)
                result, stage = self._deliver(device, values,
                    lambda pointer: native(effect, C.byref(data), pointer))
            stages[device], results[device] = stage, result
        for target in self.bungees:
            device = 'bungee:' + target['id']
            data = CustomEffect()
            # Razer core API requires the full structure size, unlike the editor helper.
            data.Size = C.sizeof(CustomEffect)
            rows, cols = target['rows'], target['cols']
            colors = device_pixels(pixels, rows, cols)
            for (r, c), rgb in overrides.get('bungee', {}).items():
                if 0 <= r < rows and 0 <= c < cols:
                    colors[r*cols+c] = blend(colors[r*cols+c], rgb)
            values = tuple(red | green << 8 | blue << 16 for red, green, blue in colors)
            for r in range(rows):
                for c in range(cols):
                    data.Color[r][c] = values[r*cols+c]
            guid = device_guid(target['id'])
            results[device], stages[device] = self._deliver(device, values,
                lambda pointer: self.dll.CreateEffect(guid, 7, C.byref(data), pointer))
        cutoff = time.monotonic() - self.effect_retention_seconds
        while self.retired_effects and self.retired_effects[0][0] <= cutoff:
            _, retired = self.retired_effects.popleft()
            self.dll.DeleteEffect(retired)
        self.diagnostics['retained_effects'] = len(self.retired_effects) + len(self.active_effects)
        if self.immediate:
            self.diagnostics['effect_mode'] = 'immediate'
        digest = hashlib.sha256(bytes(v for row in pixels for pixel in row for v in pixel)).hexdigest()[:16]
        if digest != self.diagnostics.get('frame_hash'):
            self.diagnostics['changed_frames'] += 1
        self.diagnostics.update(frames_sent=self.diagnostics['frames_sent'] + 1,
                                frame_hash=digest, sent_at=time.time(), stages=stages)
        self.last = results
        self.probe()
        if all(results.values()):
            raise RuntimeError(f'All Chroma device commands failed: {results}')
        return results

    def stop(self):
        try:
            if self.dll:
                for _, effect_id in self.retired_effects:
                    self.dll.DeleteEffect(effect_id)
                for effect_id in self.active_effects.values():
                    self.dll.DeleteEffect(effect_id)
                self.dll.UnInit()
        finally:
            self.active_effects.clear()
            self.retired_effects.clear()
            self.delivered.clear()
            self.diagnostics['retained_effects'] = 0
            self.dll = None
            self.diagnostics['control_active'] = None
            if self.mutex:
                self.kernel.CloseHandle(self.mutex)
                self.mutex = None
