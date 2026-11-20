"""Live recovery check: releases SDK, stops only the identified controller, then observes the watcher."""
from pathlib import Path
import json
import sys
import time
import uuid
import psutil
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from watchdog import ROOT, owned_controller, read_state
from lifecycle import resume

def command(action):
    ident = uuid.uuid4().hex
    path = ROOT / 'commands' / f'{ident}.json'
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps({'id': ident, 'timestamp': time.time(), 'action': action}))
    temp.replace(path)
    return ident

def wait_for(predicate, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = read_state()
        if predicate(state):
            return state
        time.sleep(.2)
    raise RuntimeError('Timed out waiting for the requested controller state')

def main():
    watcher = json.loads((ROOT / 'watchdog-state.json').read_text())
    watch_process = psutil.Process(watcher['pid'])
    entry = ROOT / 'runtime/watchdog.py'
    # The watchdog rewrites its state on change plus a 30 s heartbeat.
    if (time.time() - watcher['timestamp'] > 35 or watch_process.name().lower() != 'pythonw.exe'
            or not any(str(Path(a).resolve()).casefold() == str(entry.resolve()).casefold()
                       for a in watch_process.cmdline()[1:] if not a.startswith('-'))):
        raise RuntimeError('No fresh identified watchdog; nothing stopped')
    state = read_state()
    if not state.get('game_running') or not state.get('output_armed'):
        raise RuntimeError('This live check needs Fortnite and armed output')
    owner = owned_controller(state['pid'])
    if owner is None:
        raise RuntimeError('Controller identity mismatch; nothing stopped')
    born, args = owner.create_time(), owner.cmdline()
    try:
        ident = command('stop')
        wait_for(lambda s: ident in s.get('acknowledged', []) and s.get('sdk_output', {}).get('phase') == 'off', 8)
        time.sleep(4.2)  # More than two watchdog polls: Stop must remain respected.
        stopped = read_state()
        watcher = json.loads((ROOT / 'watchdog-state.json').read_text())
        if stopped.get('pid') != owner.pid or stopped.get('output_armed') or not watcher.get('paused_for_current_game'):
            raise RuntimeError('Explicit Stop was not preserved; nothing terminated')
        if owner.create_time() != born or owner.cmdline() != args:
            raise RuntimeError('Controller identity changed; nothing terminated')
        owner.terminate()
        owner.wait(5)
        resume(ROOT)
        recovered = wait_for(lambda s: s.get('pid') != owner.pid and owned_controller(s.get('pid', 0))
                             and s.get('output_armed') and s.get('sdk_output', {}).get('phase') == 'streaming'
                             and 0 <= time.time() - s.get('timestamp', 0) < 4, 24)
        receipt = {'version': recovered['controller_version'], 'previous_pid': owner.pid,
                   'recovered_pid': recovered['pid'], 'stop_respected': True,
                   'sdk_released_before_termination': True, 'watchdog_launched_controller': True,
                   'physical_verified': False, 'timestamp': time.time()}
        (ROOT / 'recovery-verification.json').write_text(json.dumps(receipt, indent=2))
        print(json.dumps(receipt))
    finally:
        resume(ROOT)
        if owned_controller(read_state().get('pid', 0)):
            command('start')

if __name__ == '__main__':
    main()
