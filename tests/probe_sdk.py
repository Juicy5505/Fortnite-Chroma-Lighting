"""One isolated SDK registration; never runs alongside the output owner."""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime'))
from sdk import Chroma

sdk = Chroma()
report = {'timestamp': time.time(), 'physical_verified': False}
try:
    print('Initializing installed Razer Unicode SDK...', flush=True)
    sdk.start()
    report['initialized'] = True
    report['initial'] = dict(sdk.diagnostics)
    if '--animate' in sys.argv:
        from effects import frame
        started = time.monotonic()
        while time.monotonic() - started < 8:
            sdk.send(frame('idle', time.monotonic() - started))
            time.sleep(.04)
    sdk.probe(force=True)
    report['final'] = dict(sdk.diagnostics)
except Exception as exc:
    report['error'] = repr(exc)
finally:
    sdk.stop()
    (ROOT / 'sdk-probe.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2), flush=True)
