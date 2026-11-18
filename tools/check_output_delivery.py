"""Compare immediate SDK output with retained effect IDs; restore auto mode.

Run with the project's pythonw.exe so the enabled Chroma app identity is used.
This records API results, never claims physical LED verification.
"""
import ctypes as C
import json
from pathlib import Path
import sys
import time
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime'))
from sdk import Chroma, DEVICES, EffectId


def command(action):
    ident = uuid.uuid4().hex
    target = ROOT / 'commands' / f'{ident}.json'
    temp = target.with_suffix('.tmp')
    temp.write_text(json.dumps(dict(id=ident, timestamp=time.time(), action=action,
                                   mode='idle', automatic=True, allow_preview=False)))
    temp.replace(target)
    return ident


def main():
    result = {'started_at': time.time(), 'physical_verified': False, 'phases': []}
    sdk = Chroma()
    retained = []
    try:
        ident = command('stop')
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            state = json.loads((ROOT / 'state.json').read_text())
            if ident in state.get('acknowledged', []) and state['sdk_output']['phase'] == 'off':
                break
            time.sleep(.25)
        else:
            raise RuntimeError('Controller did not acknowledge release; test aborted')
        sdk.start()
        # Let Chroma's asynchronous app handoff finish before either test phase.
        time.sleep(10)
        for route in ('immediate', 'retained_id'):
            for name, rgb in (('red', (255, 0, 0)), ('green', (0, 255, 0)), ('gold', (255, 160, 0))):
                stage = {'route': route, 'color': name, 'at': time.time(), 'results': {}}
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    for device, (export, effect, rows, cols) in DEVICES.items():
                        color = rgb[0] | rgb[1] << 8 | rgb[2] << 16
                        data = (C.c_uint32 * (rows * cols))(*([color] * (rows * cols)))
                        eid = EffectId()
                        created = int(getattr(sdk.dll, export)(effect, C.byref(data),
                                      None if route == 'immediate' else C.byref(eid)))
                        activated = None
                        if route == 'retained_id' and created == 0:
                            retained.append(eid)
                            activated = int(sdk.dll.SetEffect(eid))
                        stage['results'][device] = {'create': created, 'activate': activated}
                    time.sleep(.5)
                sdk.probe(force=True)
                stage['diagnostics'] = dict(sdk.diagnostics)
                result['phases'].append(stage)
                (ROOT / 'output-delivery-verification.json').write_text(json.dumps(result, indent=2))
    except Exception:
        result['error'] = traceback.format_exc()
    finally:
        try:
            if sdk.dll:
                for eid in retained:
                    sdk.dll.DeleteEffect(eid)
            sdk.stop()
        finally:
            result['restore_command'] = command('start')
            result['finished_at'] = time.time()
            (ROOT / 'output-delivery-verification.json').write_text(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
