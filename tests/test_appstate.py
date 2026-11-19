"""Chroma Apps switch detection, without touching the real registry."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import appstate


def reader(values):
    def read(path, name):
        try:
            return values[(path, name)]
        except KeyError:
            raise FileNotFoundError(path)
    return read


APP = appstate.APPS + '\\pythonw.exe'


class AppStateTests(unittest.TestCase):
    def test_enabled_app_has_no_problem(self):
        flags = appstate.read_flags('pythonw.exe', reader({(appstate.APPS, 'Enable'): 1, (APP, 'Enable'): 1}))
        self.assertEqual(flags['app'], 1)
        self.assertIsNone(appstate.problem(flags))

    def test_synapse_disabled_renderer_is_explained(self):
        flags = appstate.read_flags('pythonw.exe', reader({(appstate.APPS, 'Enable'): 1, (APP, 'Enable'): 0}))
        self.assertIn('switched off', appstate.problem(flags))

    def test_global_switch_off_wins(self):
        flags = appstate.read_flags('pythonw.exe', reader({(appstate.APPS, 'Enable'): 0, (APP, 'Enable'): 1}))
        self.assertIn('Chroma Apps switched off', appstate.problem(flags))

    def test_unregistered_app_is_not_a_false_alarm(self):
        flags = appstate.read_flags('pythonw.exe', reader({(appstate.APPS, 'Enable'): 1}))
        self.assertFalse(flags['registered'])
        self.assertIsNone(appstate.problem(flags))

    def test_missing_registry_is_quiet(self):
        flags = appstate.read_flags('pythonw.exe', reader({}))
        self.assertIsNone(appstate.problem(flags))


if __name__ == '__main__':
    unittest.main()
