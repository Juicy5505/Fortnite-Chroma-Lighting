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
import uuid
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

ACTIVE_POLL = 2.    # seconds between checks while Fortnite or the controller runs
IDLE_POLL = 5.      # between checks while nothing runs: a launch still lights within seconds
QUIT_AFTER = 30.    # seconds without Fortnite before a controller that ran with it exits
HEARTBEAT = 30.     # rewrite an unchanged watchdog-state.json at most this often

def send_command(action):
    ident = uuid.uuid4().hex
    path = ROOT / 'commands' / f'{ident}.json'
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps({'id': ident, 'timestamp': time.time(), 'action': action}))
    temp.replace(path)
    return ident

def quit_due(state, fresh, game_pid, idle_seconds):
    """True when the controller that ran alongside Fortnite should now exit.

    A controller someone opened by hand (visible window, test output or a
    manual effect) or one never seen with the game is left alone.
    """
    return bool(fresh and game_pid and state.get('pid') == game_pid
                and idle_seconds >= QUIT_AFTER
                and not state.get('window_visible') and not state.get('allow_preview')
                and not state.get('manual_test'))

def record_due(record, last_record, now, last_written):
    """Write watchdog-state.json on change, plus a slow heartbeat."""
    return record != last_record or now - last_written >= HEARTBEAT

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
    presence = GamePresence(interval=0.)
    last_launch = 0.
    child = None
    last_game = time.monotonic()
    game_pid = None          # controller PID that was alive while Fortnite ran
    last_record, last_written = None, 0.
    while True:
        poll = IDLE_POLL
        try:
            sessions = presence.sessions()
            state = read_state()
            owner = owned_controller(state.get('pid', 0))
            fresh = bool(owner and fresh_controller(state, time.time()))
            if sessions or owner:
                poll = ACTIVE_POLL
            if sessions:
                last_game = time.monotonic()
                if owner:
                    game_pid = owner.pid
            elif quit_due(state, fresh, game_pid, time.monotonic() - last_game):
                # The controller releases the SDK and exits by itself; nothing is killed.
                send_command('quit')
                game_pid = None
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
            record = {'pid': os.getpid(), 'game_running': bool(sessions),
                      'paused_for_current_game': paused(ROOT, sessions),
                      'controller_pid': state.get('pid'), 'controller_fresh': fresh}
            now = time.monotonic()
            if record_due(record, last_record, now, last_written):
                path = ROOT / 'watchdog-state.json'
                temp = path.with_suffix('.tmp')
                temp.write_text(json.dumps(dict(record, timestamp=time.time())))
                temp.replace(path)
                last_record, last_written = record, now
        except Exception as error:
            # Keep the sign-in watcher alive through short file/service failures.
            with (ROOT / 'watchdog.log').open('a', encoding='utf-8') as log:
                log.write(f'{time.time():.3f} {type(error).__name__}: {error}\n')
        time.sleep(poll)

if __name__ == '__main__':
    run()
