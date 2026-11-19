"""Owner-requested screen watch: downscaled frames + controller state while Fortnite is foreground.

Only run this when Alex asks for a gameplay watch. It is the one exception to
"screen data stays in RAM": frames go to a temp folder OUTSIDE the repo and must
be deleted after review (never commit them, never upload them).

Uses GDI (PIL ImageGrab), not DXGI, so it never competes with the controller's
desktop duplication. One frame every 2 s of foreground play, plus an extra frame
on each new gameplay event (at most one every 0.5 s). Each frame gets a line in
log.jsonl with the controller's state.json view (mode, base, action, new events,
HUD subset, build pad, lighting) so colours and cues can be compared side by side.

    python tools/watch_screen.py [foreground_seconds=600] [out_dir=%TEMP%ortnite-chroma-watch]
"""
import json
import os
import sys
import time
from pathlib import Path
from PIL import ImageGrab

ROOT = Path(__file__).resolve().parents[1]
OUT = (Path(sys.argv[2]) if len(sys.argv) > 2
       else Path(os.environ.get('TEMP', '.')) / 'fortnite-chroma-watch').resolve()
if OUT == ROOT or ROOT in OUT.parents:
    raise SystemExit('Write frames outside the repo.')
OUT.mkdir(parents=True, exist_ok=True)
STATE = ROOT / 'state.json'
TARGET = float(sys.argv[1]) if len(sys.argv) > 1 else 600.
WALL_LIMIT = 40 * 60

log = open(OUT / 'log.jsonl', 'a', encoding='utf-8')
started = time.time()
foreground_time = 0.
last_shot = 0.
seen_events = set()
index = 0
last_tick = time.time()


def read_state():
    for _ in range(3):
        try:
            return json.loads(STATE.read_text())
        except Exception:
            time.sleep(.05)
    return None


while foreground_time < TARGET and time.time() - started < WALL_LIMIT:
    now = time.time()
    dt, last_tick = now - last_tick, now
    state = read_state()
    if not state or not state.get('foreground_fortnite'):
        time.sleep(.5)
        continue
    foreground_time += min(dt, 1.)
    gp = state.get('gameplay') or {}
    events = gp.get('recent_events') or []
    new = [e for e in events if (e['mode'], e['at']) not in seen_events]
    for e in events:
        seen_events.add((e['mode'], e['at']))
    due = now - last_shot >= 2. or (new and index and now - last_shot >= .5)
    if due:
        img = ImageGrab.grab(all_screens=False)
        img = img.resize((960, round(960 * img.height / img.width)))
        name = f'{index:04d}.jpg'
        img.save(OUT / name, quality=90)
        hud = gp.get('hud') or {}
        log.write(json.dumps({
            'i': index, 'file': name, 't': round(now - started, 2), 'fg': round(foreground_time, 1),
            'mode': state.get('mode'), 'base': gp.get('base'), 'action': (gp.get('action') or {}).get('mode'),
            'new_events': [e['mode'] for e in new] if index else [],
            'hud': {k: hud.get(k) for k in ('in_match', 'menu', 'item', 'weapon', 'rarity', 'ammo', 'health',
                                            'shield', 'storm', 'emote', 'notice', 'edit_mode', 'spectating')},
            'building': gp.get('building'), 'wheel': gp.get('emote_wheel_open'),
            'build_pad': (state.get('build_pad') or {}).get('piece'),
            'lighting': state.get('lighting'),
        }) + '\n')
        log.flush()
        index += 1
        last_shot = now
    time.sleep(.25)

print(json.dumps({'out': str(OUT), 'frames': index, 'foreground_seconds': round(foreground_time), 'wall_seconds': round(time.time() - started)}))
