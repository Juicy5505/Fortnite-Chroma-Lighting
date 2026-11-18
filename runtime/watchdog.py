"""Hidden per-user game launcher and controller crash recovery, independent of Codex."""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import psutil
from lifecycle import GamePresence, fresh_controller, paused

ROOT = Path(os.environ.get('FORTNITE_CHROMA_HOME', str(Path(__file__).resolve().parents[1])))
ENTRY = ROOT / 'runtime' / 'controller.py'

def owned_controller(pid):
    try:
        p = psutil.Process(pid)
        if p.name().lower() != 'pythonw.exe':
            return None
        args = p.cmdline()
        expected = str(ENTRY.resolve()).casefold()
        if not any(str(Path(a).resolve()).casefold() == expected for a in args[1:] if not a.startswith('-')):
            return None
        return p
    except (psutil.Error, OSError, ValueError):
        return None

def read_state():
    try:
        state = json.loads((ROOT / 'state.json').read_text())
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}

def run():
    kernel = C.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [C.c_void_p, W.BOOL, W.LPCWSTR]
    kernel.CreateMutexW.restype = W.HANDLE
    kernel.CloseHandle.argtypes = [W.HANDLE]
    C.set_last_error(0)
    mutex = kernel.CreateMutexW(None, False, 'Local\\AlexFortniteChromaWatchdog')
    if not mutex:
        raise C.WinError(C.get_last_error())
    if C.get_last_error() == 183:
        kernel.CloseHandle(mutex)
        return
    presence = GamePresence()
    last_launch = 0.
    child = None
    while True:
        try:
            sessions = presence.sessions()
            state = read_state()
            owner = owned_controller(state.get('pid', 0))
            # Never rearm an existing controller after an explicit Stop.
            if sessions and not paused(ROOT, sessions) and not (owner and fresh_controller(state, time.time())):
                if owner:
                    # A stale heartbeat alone never authorizes killing a process.
                    # The controller's own callback and SDK retry handle transient failures.
                    pass
                elif (child is None or child.poll() is not None) and time.monotonic() - last_launch >= 15:
                    pythonw = Path(sys.executable).with_name('pythonw.exe')
                    child = subprocess.Popen([str(pythonw), str(ENTRY), '--start', '--background'],
                        cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW)
                    last_launch = time.monotonic()
            record = {'pid': os.getpid(), 'timestamp': time.time(), 'game_running': bool(sessions),
                      'paused_for_current_game': paused(ROOT, sessions),
                      'controller_pid': state.get('pid'), 'controller_fresh': bool(owner and fresh_controller(state, time.time()))}
            path = ROOT / 'watchdog-state.json'
            temp = path.with_suffix('.tmp')
            temp.write_text(json.dumps(record))
            temp.replace(path)
        except Exception as error:
            # Keep the sign-in watcher alive through short file/service failures.
            with (ROOT / 'watchdog.log').open('a', encoding='utf-8') as log:
                log.write(f'{time.time():.3f} {type(error).__name__}: {error}\n')
        time.sleep(2)

if __name__ == '__main__':
    run()
