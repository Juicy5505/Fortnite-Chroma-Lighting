"""Opt-in live acceptance check; briefly animates the already-running renderer."""
import asyncio
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime'))
import server


async def wait_for(predicate, seconds=40):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        state = server.controller_state()
        if state['fresh'] and predicate(state):
            return state
        await asyncio.sleep(.25)
    raise TimeoutError(json.dumps(server.controller_state()))


async def main():
    before = server.controller_state()
    assert before['fresh'], 'Start the controller before this opt-in check.'
    receipt = {'timestamp': time.time(), 'physical_verified': False}
    try:
        await server.razer_control_lighting('configure', effect='idle',
            allow_outside_fortnite=True, automatic_hud=False)
        started = await wait_for(lambda s: s['sdk_output']['phase'] == 'streaming')
        first = started['sdk_diagnostics']['changed_frames']
        session = started['sdk_output']['session']
        await asyncio.sleep(12)
        active = server.controller_state()
        diag = active['sdk_diagnostics']
        assert active['fresh'] and active['sdk_output']['phase'] == 'streaming'
        assert active['sdk_output']['error'] is None
        assert active['sdk_output']['session'] == session
        assert diag['control_result'] == 0 and diag['control_active'] is True
        assert diag['changed_frames'] - first >= 100, diag
        assert all(code == 0 for code in active['sdk_last_result'].values())
        receipt['streaming'] = active
        await server.razer_control_lighting('configure', effect='dj',
            allow_outside_fortnite=True, automatic_hud=False,
            dj_scale=1.4, dj_decay=.35, dj_background=False)
        dj = await wait_for(lambda s: s['mode'] == 'dj'
                            and s['dj_settings'] == {'scale': 1.4, 'decay': .35,
                                                     'background': False})
        assert dj['audio'].startswith('Audio loopback:'), dj['audio']
        receipt['dj_configuration'] = dj
    finally:
        await server.razer_control_lighting('configure', effect='idle',
            allow_outside_fortnite=False, automatic_hud=True,
            harvest_mode='equipped', pickaxe_key='MiddleMouse',
            dj_scale=1.15, dj_decay=.22, dj_background=True)
        restored = await wait_for(lambda s: not s['allow_preview'] and s['automatic']
                                 and s['manual_test'] is None)
        receipt['restored'] = restored
        (ROOT / 'controller-verification.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps({'passed': True, 'changed_frames_in_12s': diag['changed_frames'] - first,
                      'control_active': diag['control_active'],
                      'connections': diag['connections'],
                      'automatic_restored': restored['automatic'] and not restored['allow_preview'],
                      'physical_verified': False}))


asyncio.run(main())
