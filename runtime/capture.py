"""Low-rate DirectX client capture for the HUD reader; no images leave memory."""
from __future__ import annotations
import re
import time


def client_region(bounds, output):
    """Convert desktop client coordinates into one DXGI output's coordinates."""
    left, top, right, bottom = bounds
    x, y, end_x, end_y = output
    if left < x or top < y or right > end_x or bottom > end_y:
        return None
    if right <= left or bottom <= top:
        return None
    return left-x, top-y, right-x, bottom-y


class ClientCapture:
    def __init__(self):
        self.camera = None
        self.output = None
        self.previous = None
        self.captured_at = 0.
        self.opened_at = 0.
        self.region = None
        self.status = 'DirectX capture starting'

    def close(self):
        if self.camera is not None:
            self.camera.release()
        self.camera = None
        self.previous = None
        self.region = None
        self.captured_at = self.opened_at = 0.

    def grab(self, bounds):
        import dxcam
        from PIL import Image
        if self.camera is None or client_region(bounds, self.output) is None:
            self.close()
            for device, output in re.findall(r'Device\[(\d+)\] Output\[(\d+)\]', dxcam.output_info()):
                camera = dxcam.create(device_idx=int(device), output_idx=int(output),
                                      backend='dxgi', output_color='RGB', processor_backend='numpy')
                # DXcam 0.3 exposes output bounds through its DXGI descriptor.
                rect = camera._output.desc.DesktopCoordinates
                desktop = (rect.left, rect.top, rect.right, rect.bottom)
                if client_region(bounds, desktop) is not None:
                    self.camera, self.output = camera, desktop
                    self.opened_at = time.monotonic()
                    break
                camera.release()
            if self.camera is None:
                raise RuntimeError('Fortnite client must fit on one display')
        region = client_region(bounds, self.output)
        if region != self.region:
            self.previous = None
            self.region = region
        try:
            frame = self.camera.grab(region=region)
        except Exception:
            # Display changes can invalidate desktop duplication. Recreate on
            # the next observation instead of retaining a dead camera forever.
            self.close()
            raise
        if frame is not None:
            # Loading/death transitions can be dark; do not reuse their old HUD.
            if float((frame.max(axis=2) < 5).mean()) > .97:
                self.previous = None
                raise RuntimeError('DirectX frame is dark; waiting for visible game HUD')
            self.previous = Image.fromarray(frame)
            self.captured_at = time.monotonic()
        if self.previous is None or time.monotonic()-self.captured_at > 1.8:
            if time.monotonic()-max(self.captured_at,self.opened_at) > 1.8:
                self.close()
            raise RuntimeError('Waiting for a fresh DirectX game frame')
        self.status = 'DirectX desktop duplication'
        return self.previous, self.captured_at
