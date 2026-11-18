"""Status remains useful when optional Windows diagnostics fail."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import server


class StatusTests(unittest.IsolatedAsyncioTestCase):
    def test_layout_tool_is_read_only_and_forwards_freshness(self):
        state = {'fresh': False}
        with patch.object(server, 'controller_state', return_value=state), \
             patch.object(server, 'device_layouts', return_value={'devices': []}) as read:
            self.assertEqual(server.razer_get_device_layouts(), {'devices': []})
            read.assert_called_once_with(controller=state)

    async def test_diagnostic_timeout_keeps_controller_status(self):
        heartbeat={'fresh':True,'pid':123,'physical_verified':False}
        with patch.object(server, 'powershell', side_effect=subprocess.TimeoutExpired('powershell',20)), \
             patch.object(server, 'controller_state', return_value=heartbeat), \
             patch.object(server, 'apps', return_value={'settings':{'Enable':1}}):
            status=await server.razer_get_status()
        self.assertIs(status['windows']['available'],False)
        self.assertIn('timed out', status['windows']['error'])
        self.assertEqual(status['controller'],heartbeat)
        self.assertEqual(status['chroma_apps']['Enable'],1)


    def test_gameplay_tool_reports_quickbar_and_requires_heartbeat(self):
        state={'fresh':True,'controller_version':'0.2.12','mode':'idle','gameplay':{'slots':{'1':'rare'},'slot':2,'emoting':False},
               'build_pad':{'edit_grid':3,'edit_cells':[True,False,None],'screen_calibrated':False},
               'observer_diagnostics':{'slot_scan':['rare',None,None,None,None],'resources':[100,90,80],'edit_scan':[3,[],.8]}}
        with patch.object(server,'controller_state',return_value=state):
            result=server.razer_get_gameplay()
        self.assertEqual(result['gameplay']['slots'],{'1':'rare'})
        self.assertEqual(result['slot_scan'][0],'rare')
        self.assertEqual(result['build_pad'],state['build_pad'])
        self.assertEqual(result['build_scan']['resources'],[100,90,80])
        self.assertIs(result['physical_verified'],False)
        with patch.object(server,'controller_state',return_value={'fresh':False}):
            with self.assertRaises(ValueError): server.razer_get_gameplay()

    async def test_quickbar_preview_sends_overlay_and_releases(self):
        sent=[]
        class FakeChroma:
            last={'mouse':0}
            def start(self): pass
            def send(self,pixels,overrides=None): sent.append(overrides)
            def stop(self): sent.append('stopped')
        with patch.object(server,'controller_state',return_value={'sdk_initialized':False}),              patch.object(server,'Chroma',FakeChroma):
            result=await server.razer_preview_quickbar({1:'legendary',3:'epic'},current=3,seconds=.2)
        self.assertEqual(result['view']['previous'],(1,'legendary'))
        self.assertEqual(result['view']['next'],(0,'pickaxe'))
        self.assertIn((2,3),sent[0]['mouse'])
        self.assertEqual(sent[-1],'stopped')
        with patch.object(server,'controller_state',return_value={'sdk_initialized':True}):
            with self.assertRaises(ValueError): await server.razer_preview_quickbar({1:'rare'})


if __name__ == '__main__':
    unittest.main()
