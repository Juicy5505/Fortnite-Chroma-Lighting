"""A transient Windows status-file conflict must not end automatic lighting."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from controller import App


class ControllerRecoveryTests(unittest.TestCase):
    def test_status_file_access_denied_does_not_end_the_frame_loop(self):
        app = App.__new__(App)
        app.root = Mock()
        app._tick = Mock(side_effect=[PermissionError(5, 'Access is denied'), None])

        app.tick()
        reported = app.root.report_callback_exception.call_args.args
        self.assertIs(reported[0], PermissionError)
        self.assertIsInstance(reported[1], PermissionError)
        delay, callback = app.root.after.call_args.args
        self.assertEqual(delay, 33)

        # Execute the scheduled callback: rendering and status updates resume.
        callback()
        self.assertEqual(app._tick.call_count, 2)
        self.assertEqual(app.root.after.call_count, 2)
        self.assertEqual(app.root.report_callback_exception.call_count, 1)


if __name__ == '__main__':
    unittest.main()
