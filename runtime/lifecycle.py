"""Game process presence and explicit-stop policy; no game command lines or memory."""
from __future__ import annotations
import json
from pathlib import Path
import time
import psutil

GAME = 'fortniteclient-win64-shipping.exe'

def game_sessions():
    sessions = []
    for process in psutil.process_iter(['name']):
        try:
            if (process.info['name'] or '').lower() == GAME:
                sessions.append(f'{process.pid}:{process.create_time():.3f}')
        except psutil.Error:
            continue
    return sorted(sessions)

class GamePresence:
    def __init__(self, probe=game_sessions, interval=2.):
        self.probe, self.interval = probe, interval
        self.current, self.next_probe = [], 0.
    def sessions(self, now=None):
        now = time.monotonic() if now is None else now
        if now >= self.next_probe:
            self.current = self.probe()
            self.next_probe = now + self.interval
        return list(self.current)

def pause_for_session(root, sessions):
    path = Path(root) / 'autostart-pause.json'
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps({'sessions': list(sessions), 'at': time.time()}))
    temp.replace(path)

def resume(root):
    (Path(root) / 'autostart-pause.json').unlink(missing_ok=True)

def paused(root, sessions):
    try:
        prior = json.loads((Path(root) / 'autostart-pause.json').read_text())['sessions']
    except (OSError, ValueError, KeyError, TypeError):
        return False
    # Stop applies only to that game instance. A new launch automatically resumes.
    return isinstance(prior, list) and all(isinstance(item, str) for item in prior) and bool(set(prior) & set(sessions))

def fresh_controller(state, now):
    try:
        return 0 <= now - state.get('timestamp', float('-inf')) < 15
    except (TypeError, AttributeError):
        return False
