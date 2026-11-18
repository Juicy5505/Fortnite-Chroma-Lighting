"""Exercise connection lifetime and blocked native calls without touching Razer."""
from pathlib import Path
import sys
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from output import LightingOutput


class FakeSDK:
    def __init__(self, gate=None, fail_once=False):
        self.dll = None
        self.last = {}
        self.diagnostics = {}
        self.gate = gate
        self.fail_once = fail_once
        self.started = threading.Event()
        self.starts = 0
        self.stops = 0
        self.frames = []
        self.owners = set()

    def start(self):
        self.owners.add(threading.get_ident())
        self.starts += 1
        self.started.set()
        if self.gate is not None and not self.gate.wait(2):
            raise RuntimeError('Test gate timed out')
        if self.fail_once:
            self.fail_once = False
            raise RuntimeError('Temporary SDK failure')
        self.dll = True

    def send(self, pixels):
        self.owners.add(threading.get_ident())
        self.frames.append(pixels)
        self.last = {'keyboard': 0}
        self.diagnostics = {'frames_sent': len(self.frames)}

    def stop(self):
        self.owners.add(threading.get_ident())
        if self.dll:
            self.stops += 1
        self.dll = None


class OutputTests(unittest.TestCase):
    def worker(self, sdk):
        worker = LightingOutput(lambda: sdk, retry_seconds=.025)
        self.addCleanup(worker.close)
        return worker

    def wait_for(self, predicate):
        until = time.monotonic() + 2
        while not predicate():
            if time.monotonic() > until:
                self.fail('Worker did not reach the expected state')
            time.sleep(.005)

    def test_blocked_start_does_not_block_controls_and_sends_latest_frame(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        sdk = FakeSDK(gate)
        worker = self.worker(sdk)
        worker.update(True, [[(1, 2, 3)]])
        self.assertTrue(sdk.started.wait(1))
        # This call must complete while native Init is still blocked.
        worker.update(True, [[(4, 5, 6)]])
        self.assertEqual(worker.snapshot()['phase'], 'starting')
        self.assertFalse(sdk.frames)
        gate.set()
        self.wait_for(lambda: len(sdk.frames) == 1)
        self.assertEqual(sdk.frames[0], (((4, 5, 6),),))
        self.assertEqual(len(sdk.owners), 1)
        self.assertNotIn(threading.get_ident(), sdk.owners)

    def test_background_holds_registration_and_return_resumes_same_session(self):
        sdk = FakeSDK()
        worker = self.worker(sdk)
        worker.update(True, [[(10, 20, 30)]])
        self.wait_for(lambda: worker.snapshot()['phase'] == 'streaming')
        worker.update(True, None)
        self.wait_for(lambda: worker.snapshot()['phase'] == 'holding')
        before = len(sdk.frames)
        worker.update(True, None)
        self.assertTrue(worker.snapshot()['initialized'])
        worker.update(True, [[(30, 20, 10)]])
        self.wait_for(lambda: len(sdk.frames) > before)
        self.assertEqual((sdk.starts, sdk.stops, worker.snapshot()['session']), (1, 0, 1))

    def test_stop_during_start_never_sends_a_queued_frame(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        sdk = FakeSDK(gate)
        worker = self.worker(sdk)
        worker.update(True, [[(1, 1, 1)]])
        self.assertTrue(sdk.started.wait(1))
        worker.update(False)
        gate.set()
        self.wait_for(lambda: sdk.stops == 1)
        self.assertFalse(sdk.frames)
        self.assertFalse(worker.snapshot()['initialized'])

    def test_first_arm_waits_for_fortnite_before_initializing(self):
        sdk = FakeSDK()
        worker = self.worker(sdk)
        worker.update(True, None)
        self.wait_for(lambda: worker.snapshot()['phase'] == 'waiting')
        self.assertEqual(sdk.starts, 0)

    def test_temporary_failure_recovers_without_disarming(self):
        sdk = FakeSDK(fail_once=True)
        worker = self.worker(sdk)
        worker.update(True, [[(1, 2, 3)]])
        self.wait_for(lambda: worker.snapshot()['phase'] == 'streaming')
        self.assertEqual(sdk.starts, 2)
        self.assertIsNone(worker.snapshot()['error'])

    def test_snapshot_does_not_share_mutable_diagnostics(self):
        sdk = FakeSDK()
        worker = self.worker(sdk)
        worker.update(True, [[(1, 2, 3)]])
        self.wait_for(lambda: worker.snapshot()['phase'] == 'streaming')
        state = worker.snapshot()
        state['last_result']['keyboard'] = 999
        self.assertEqual(worker.snapshot()['last_result']['keyboard'], 0)
        self.assertTrue(worker.close())
        self.assertEqual(sdk.stops, 1)

    def test_recovery_keeps_failure_history_and_resumes_latest_frame(self):
        sdk = FakeSDK()
        worker = self.worker(sdk)
        worker.update(True, [[(1, 2, 3)]])
        self.wait_for(lambda: worker.snapshot()['phase'] == 'streaming')
        original = sdk.send
        failed = threading.Event()
        def fail_once(pixels):
            sdk.send = original
            sdk.last = {'keyboard': 6}
            failed.set()
            raise RuntimeError('Connection lost')
        sdk.send = fail_once
        worker.update(True, [[(4, 5, 6)]])
        self.assertTrue(failed.wait(1))
        worker.update(True, [[(7, 8, 9)]])
        self.wait_for(lambda: worker.snapshot()['recoveries_total'] == 1)
        state = worker.snapshot()
        self.assertEqual(state['failures_total'], 1)
        self.assertEqual(state['last_failure']['error'], 'Connection lost')
        self.assertEqual(state['last_failure']['last_result'], {'keyboard': 6})
        self.assertGreater(state['last_success_at'], state['last_failure']['at'])
        self.assertEqual(state['last_result'], {'keyboard': 0})
        self.assertEqual(sdk.frames[-1], (((7, 8, 9),),))
        state['last_failure']['last_result']['keyboard'] = 999
        self.assertEqual(worker.snapshot()['last_failure']['last_result']['keyboard'], 6)

    def test_stop_clears_previous_success(self):
        sdk = FakeSDK()
        worker = self.worker(sdk)
        worker.update(True, [[(1, 2, 3)]])
        self.wait_for(lambda: worker.snapshot()['phase'] == 'streaming')
        worker.update(False)
        self.wait_for(lambda: worker.snapshot()['phase'] == 'off')
        self.assertEqual(worker.snapshot()['last_result'], {})
        self.assertEqual(worker.snapshot()['diagnostics'], {})

    def test_send_failure_invalidates_success_before_retry(self):
        sdk = FakeSDK()
        worker = LightingOutput(lambda: sdk, retry_seconds=2)
        self.addCleanup(worker.close)
        worker.update(True, [[(1, 2, 3)]])
        self.wait_for(lambda: worker.snapshot()['phase'] == 'streaming')
        def fail(pixels):
            raise RuntimeError('Connection lost')
        sdk.send = fail
        worker.update(True, [[(4, 5, 6)]])
        self.wait_for(lambda: worker.snapshot()['phase'] == 'retrying')
        state = worker.snapshot()
        self.assertEqual(state['error'], 'Connection lost')
        self.assertEqual(state['last_result'], {})
        self.assertEqual(state['diagnostics'], {})


    def test_overrides_reach_the_sdk_with_the_frame(self):
        sent = []
        class OverrideSDK(FakeSDK):
            def send(self, pixels, overrides=None):
                sent.append(overrides)
                super().send(pixels)
        sdk = OverrideSDK()
        worker = self.worker(sdk)
        pixels = [[(1, 1, 1)] * 22 for _ in range(6)]
        worker.update(True, pixels, {'mouse': {(2, 3): (9, 9, 9)}})
        self.wait_for(lambda: sent)
        self.assertEqual(sent[-1], {'mouse': {(2, 3): (9, 9, 9)}})
        worker.update(True, [[(2, 2, 2)] * 22 for _ in range(6)])
        self.wait_for(lambda: len(sent) > 1)
        self.assertIsNone(sent[-1])


if __name__ == '__main__':
    unittest.main()
