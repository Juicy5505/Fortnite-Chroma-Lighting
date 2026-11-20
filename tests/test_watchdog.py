"""Watchdog policy: quit the game-launched controller after Fortnite exits, write state sparingly."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from watchdog import HEARTBEAT, QUIT_AFTER, quit_due, record_due


class QuitTests(unittest.TestCase):
    state = {'pid': 42, 'window_visible': False, 'allow_preview': False, 'manual_test': None}

    def test_controller_seen_with_the_game_quits_after_the_grace_period(self):
        self.assertFalse(quit_due(self.state, True, 42, QUIT_AFTER - 1))
        self.assertTrue(quit_due(self.state, True, 42, QUIT_AFTER))

    def test_controller_never_seen_with_the_game_is_left_alone(self):
        self.assertFalse(quit_due(self.state, True, None, 999))
        self.assertFalse(quit_due(self.state, True, 7, 999))  # a different, newer controller

    def test_hand_opened_or_testing_controller_is_left_alone(self):
        for key, value in (('window_visible', True), ('allow_preview', True), ('manual_test', 'dj')):
            self.assertFalse(quit_due(dict(self.state, **{key: value}), True, 42, 999), key)

    def test_stale_or_missing_controller_gets_no_command(self):
        self.assertFalse(quit_due(self.state, False, 42, 999))
        self.assertFalse(quit_due({}, True, 42, 999))


class RecordTests(unittest.TestCase):
    def test_unchanged_record_waits_for_the_heartbeat(self):
        record = {'game_running': False}
        self.assertTrue(record_due(record, None, 0, 0))
        self.assertFalse(record_due(record, dict(record), HEARTBEAT - 1, 0))
        self.assertTrue(record_due(record, dict(record), HEARTBEAT, 0))

    def test_changed_record_is_written_at_once(self):
        self.assertTrue(record_due({'game_running': True}, {'game_running': False}, 1, 0))


if __name__ == '__main__':
    unittest.main()
