"""Check the native ABI and routing without claiming physical LED output."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from sdk import AppInfo, DeviceInfo, EffectId, Chroma, DEVICES, bind, application_info, CustomEffect, device_guid, discover_bungees


class FakeFunction:
    def __init__(self, result=0, count=0, generic=False):
        self.result, self.calls, self.colors = result, [], []
        self.count, self.generic = count, generic
        self.sizes=[]

    def __call__(self, *args):
        self.calls.append(args)
        if self.generic:
            data=C.cast(args[2],C.POINTER(CustomEffect)).contents
            self.sizes.append(data.Size)
            self.colors.append([[int(v) for v in row] for row in data.Color])
        elif self.count:
            self.colors.append(list(C.cast(args[1],C.POINTER(C.c_uint32 * self.count)).contents))
        return self.result


class FakeDLL:
    def __init__(self):
        for name in ('InitSDK', 'UnInit', 'IsActive', 'IsConnected',
                     'SetEffect', 'DeleteEffect', 'QueryDevice'):
            setattr(self, name, FakeFunction())
        for name, _, rows, cols in DEVICES.values():
            setattr(self,name,FakeFunction(count=rows*cols))
        self.CreateEffect=FakeFunction(generic=True)


class NativeTests(unittest.TestCase):
    def test_registration_keeps_diagnostics_distinct_and_required_fields_nonempty(self):
        renderer = application_info('pythonw.exe')
        diagnostic = application_info('python.exe')
        self.assertEqual(renderer.Title, 'Fortnite Chroma Custom Lighting')
        self.assertIn('Diagnostic', diagnostic.Title)
        self.assertNotEqual(renderer.Title, diagnostic.Title)
        for info in (renderer, diagnostic):
            self.assertTrue(info.Author_Contact)  # Empty contact returned native error 87.
            self.assertTrue(info.Author_Name)
            self.assertTrue(info.Description)

    def test_windows_unicode_and_bool_abi(self):
        self.assertEqual(C.sizeof(AppInfo), 3592)
        self.assertEqual(C.sizeof(DeviceInfo), 8)
        self.assertEqual(C.sizeof(W.BOOL), 4)
        self.assertEqual(C.sizeof(EffectId), 16)
        dll = FakeDLL()
        bind(dll)
        self.assertEqual(dll.IsActive.argtypes, [C.POINTER(W.BOOL)])
        self.assertEqual(dll.SetEffect.argtypes, [EffectId])

    def sdk(self):
        sdk = Chroma()
        sdk.dll = FakeDLL()
        sdk.geometry = {name: (spec[2], spec[3]) for name, spec in DEVICES.items()}
        # The 6x22 key-only path; the 8x24 CUSTOM2 path is covered in test_underglow.
        sdk.keyboard_extended = False
        return sdk

    def test_device_families_and_rgb_packing(self):
        sdk = self.sdk()
        sdk.send([[(1, 2, 3)] * 22 for _ in range(6)])
        for export, effect, rows, cols in DEVICES.values():
            call, = getattr(sdk.dll, export).calls
            self.assertEqual(call[0], effect)
            self.assertIsNone(call[2])  # NULL effect ID: applied immediately, nothing stored
            colors = getattr(sdk.dll, export).colors[0]
            self.assertEqual(list(colors), [0x030201] * (rows * cols))
        self.assertEqual(len(sdk.dll.SetEffect.calls), 0)
        self.assertEqual(sdk.diagnostics['effect_mode'], 'immediate')
        self.assertEqual(sdk.diagnostics['retained_effects'], 0)

    def test_unchanged_frames_are_skipped_then_reasserted(self):
        sdk = self.sdk()
        pixels = [[(1, 2, 3)] * 22 for _ in range(6)]
        with patch('sdk.time.monotonic', return_value=10):
            sdk.send(pixels)
            sdk.send(pixels)
        with patch('sdk.time.monotonic', return_value=10.9):
            sdk.send(pixels)
        self.assertEqual(len(sdk.dll.CreateMouseEffect.calls), 1)
        self.assertEqual(sdk.diagnostics['skipped_frames'], 12)
        self.assertEqual(sdk.diagnostics['stages']['mouse'], {'skipped': True})
        with patch('sdk.time.monotonic', return_value=11.1):
            sdk.send(pixels)
        self.assertEqual(len(sdk.dll.CreateMouseEffect.calls), 2)
        with patch('sdk.time.monotonic', return_value=11.2):
            sdk.send([[(9, 9, 9)] * 22 for _ in range(6)])
        self.assertEqual(len(sdk.dll.CreateMouseEffect.calls), 3)

    def test_effect_id_fallback_keeps_replaced_frames_alive_then_releases(self):
        sdk = self.sdk()
        sdk.immediate = False
        frame = lambda v: [[(v, 2, 3)] * 22 for _ in range(6)]
        with patch('sdk.time.monotonic', return_value=10):
            sdk.send(frame(1))
            sdk.send(frame(2))
        with patch('sdk.time.monotonic', return_value=10.9):
            sdk.send(frame(3))
        self.assertEqual(len(sdk.dll.SetEffect.calls), 18)
        self.assertEqual(len(sdk.dll.DeleteEffect.calls), 0)
        with patch('sdk.time.monotonic', return_value=11.1):
            sdk.send(frame(4))
        self.assertEqual(len(sdk.dll.DeleteEffect.calls), 6)
        self.assertEqual(sdk.diagnostics['retained_effects'], 18)
        dll = sdk.dll
        sdk.stop()
        self.assertEqual(len(dll.DeleteEffect.calls), 24)
        self.assertEqual(len(dll.UnInit.calls), 1)
        self.assertFalse(sdk.retired_effects)
        self.assertFalse(sdk.active_effects)
        self.assertFalse(sdk.delivered)

    def test_rejected_immediate_frames_switch_the_session_to_effect_ids(self):
        sdk = self.sdk()

        class NullRejecting(FakeFunction):
            def __call__(self, *args):
                super().__call__(*args)
                return 87 if args[2] is None else 0
        sdk.dll.CreateMouseEffect = NullRejecting(count=9 * 7)
        result = sdk.send([[(1, 2, 3)] * 22 for _ in range(6)])
        self.assertEqual(result['mouse'], 0)
        self.assertFalse(sdk.immediate)
        self.assertIn('87', sdk.diagnostics['effect_mode'])
        self.assertEqual(sdk.diagnostics['stages']['mouse']['mode'], 'effect-id')

    def test_inactive_and_unknown_control_are_distinct(self):
        sdk = self.sdk()
        sdk.probe(force=True)
        self.assertIs(sdk.diagnostics['control_active'], False)
        sdk.dll.IsActive.result = 87
        sdk.probe(force=True)
        self.assertIsNone(sdk.diagnostics['control_active'])
        self.assertEqual(sdk.diagnostics['control_result'], 87)

    def test_all_device_failures_are_not_success(self):
        sdk = self.sdk()
        for export, *_ in DEVICES.values():
            getattr(sdk.dll, export).result = 6
        with self.assertRaisesRegex(RuntimeError, 'All Chroma device commands failed'):
            sdk.send([[(4, 5, 6)] * 22 for _ in range(6)])

    def test_one_failed_target_does_not_interrupt_other_devices(self):
        sdk = self.sdk()
        sdk.dll.CreateHeadsetEffect.result = 6
        sdk.send([[(4, 5, 6)] * 22 for _ in range(6)])
        self.assertEqual(sdk.last['headset'], 6)
        self.assertEqual(sdk.last['keyboard'], 0)
        self.assertEqual(sdk.last['mouse'], 0)
        self.assertIsNotNone(sdk.dll)


    def test_overrides_replace_device_cells_only(self):
        sdk = self.sdk()
        sdk.send([[(1, 2, 3)] * 22 for _ in range(6)], {'mouse': {(2, 3): (255, 0, 0), (99, 99): (0, 255, 0)}})
        rows, cols = sdk.geometry['mouse']
        export = DEVICES['mouse'][0]
        call, = getattr(sdk.dll, export).calls
        colors = getattr(sdk.dll, export).colors[0]
        self.assertEqual(colors[2 * cols + 3], 0x0000ff)
        self.assertEqual(colors.count(0x030201), rows * cols - 1)


class BungeeTests(unittest.TestCase):
    sdk=NativeTests.sdk
    def test_generic_bungee_uses_matrix_columns_and_device_guid(self):
        sdk=self.sdk()
        target={'id':'55b2189b-ddd6-11f1-ae45-2cf05da2b06b','name':'Test Bungee','rows':5,'cols':3}
        sdk.bungees=[target]
        from effects import bungee_overlay
        view={'current':2,'slots':{2:'mythic'},'previous':(1,'rare'),'next':(3,'epic')}
        overlay=bungee_overlay(view,1.)
        result=sdk.send([[(0,0,0)]*22 for _ in range(6)],{'bungee':overlay})
        self.assertEqual(result['bungee:'+target['id']],0)
        call=sdk.dll.CreateEffect.calls[0]
        self.assertEqual(call[1],7)
        self.assertEqual(bytes(call[0]),bytes(device_guid(target['id'])))
        colors=sdk.dll.CreateEffect.colors[0]
        for r in range(5):
            for c in range(3):
                red,green,blue=overlay[r,c]
                self.assertEqual(colors[r][c],red | green << 8 | blue << 16)
        self.assertEqual(C.sizeof(CustomEffect),3616)
        self.assertEqual(sdk.dll.CreateEffect.sizes,[C.sizeof(CustomEffect)])
        bind(sdk.dll)
        self.assertEqual(sdk.dll.CreateEffect.argtypes[0],EffectId)


if __name__ == '__main__':
    unittest.main()
