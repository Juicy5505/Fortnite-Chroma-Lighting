import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from lifecycle import GamePresence, pause_for_session, paused, resume, fresh_controller

class AutomaticLaunchTests(unittest.TestCase):
    def test_process_probe_is_cached_and_not_foreground_dependent(self):
        probe = Mock(side_effect=[['42:1.000'], []])
        presence = GamePresence(probe)
        self.assertEqual(presence.sessions(10), ['42:1.000'])
        self.assertEqual(presence.sessions(11.9), ['42:1.000'])
        self.assertEqual(presence.sessions(12), [])
        self.assertEqual(probe.call_count, 2)

    def test_stop_suppresses_only_the_current_game_instance(self):
        with tempfile.TemporaryDirectory() as folder:
            pause_for_session(folder, ['42:1.000'])
            self.assertTrue(paused(folder, ['42:1.000']))
            self.assertFalse(paused(folder, []))
            self.assertFalse(paused(folder, ['42:2.000']))
            self.assertFalse(paused(folder, ['43:3.000']))
            resume(folder)
            self.assertFalse(paused(folder, ['42:1.000']))

    def test_missing_or_transient_state_does_not_block_launch(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertFalse(paused(folder, ['42:1']))
            Path(folder, 'autostart-pause.json').write_text('{')
            self.assertFalse(paused(folder, ['42:1']))
            for value in ('null', '{"sessions": null}', '{"sessions": [null]}'):
                Path(folder, 'autostart-pause.json').write_text(value)
                self.assertFalse(paused(folder, ['42:1']))
        self.assertFalse(fresh_controller(None, 20))
        self.assertFalse(fresh_controller({'timestamp': 'invalid'}, 20))
        self.assertFalse(fresh_controller({'timestamp': None}, 20))
        self.assertFalse(fresh_controller({}, 20))
        self.assertFalse(fresh_controller({'timestamp': 21}, 20))
        self.assertFalse(fresh_controller({'timestamp': 1}, 20))
        self.assertTrue(fresh_controller({'timestamp': 19}, 20))

if __name__ == '__main__':
    unittest.main()
