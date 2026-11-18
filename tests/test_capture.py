import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from capture import ClientCapture


class CaptureTests(unittest.TestCase):
    def camera(self,frames):
        camera=Mock()
        camera._output.desc.DesktopCoordinates=SimpleNamespace(left=0,top=0,right=1920,bottom=1080)
        camera.grab.side_effect=frames
        return camera

    def test_stale_camera_reopens_and_does_not_refresh_stale_timestamp(self):
        pixels=np.full((20,20,3),100,dtype=np.uint8)
        first=self.camera([pixels,None])
        second=self.camera([pixels])
        dx=SimpleNamespace(output_info=lambda:'Device[0] Output[0]',create=Mock(side_effect=[first,second]))
        capture=ClientCapture()
        with patch.dict(sys.modules,{'dxcam':dx}),patch('capture.time.monotonic',return_value=10.) as clock:
            _,observed=capture.grab((0,0,20,20))
            self.assertEqual(observed,10.)
            clock.return_value=12.
            with self.assertRaisesRegex(RuntimeError,'fresh'):
                capture.grab((0,0,20,20))
            first.release.assert_called_once()
            self.assertIsNone(capture.previous)
            _,observed=capture.grab((0,0,20,20))
            self.assertEqual(observed,12.)
            self.assertEqual(dx.create.call_count,2)
        capture.close()

    def test_initial_no_frame_keeps_camera_during_startup_grace(self):
        camera=self.camera([None])
        dx=SimpleNamespace(output_info=lambda:'Device[0] Output[0]',create=Mock(return_value=camera))
        capture=ClientCapture()
        with patch.dict(sys.modules,{'dxcam':dx}),patch('capture.time.monotonic',return_value=10.):
            with self.assertRaisesRegex(RuntimeError,'fresh'):
                capture.grab((0,0,20,20))
            self.assertIs(capture.camera,camera)
            camera.release.assert_not_called()
        capture.close()

    def test_lost_duplication_closes_camera_for_recovery(self):
        camera=self.camera([RuntimeError('DXGI access lost')])
        dx=SimpleNamespace(output_info=lambda:'Device[0] Output[0]',create=Mock(return_value=camera))
        capture=ClientCapture()
        with patch.dict(sys.modules,{'dxcam':dx}):
            with self.assertRaisesRegex(RuntimeError,'DXGI'):
                capture.grab((0,0,20,20))
        camera.release.assert_called_once()
        self.assertIsNone(capture.camera)


if __name__=='__main__':unittest.main()
