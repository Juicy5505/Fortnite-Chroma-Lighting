"""Render a lighting storyboard from the real cue code (no hardware, no game).

Each row is one cue; each column is a moment in time. A cell shows the
Huntsman underglow / wrist rest (8x24 Color grid over black), the mouse (9x7)
and the Mouse Bungee (5x3) exactly as glow.Glow.frame returns them. This is a
design preview of the frame data only; it says nothing about physical LEDs.

    python tools/storyboard.py [out.html]      (default: workshop/storyboard.html)
"""
from pathlib import Path
import html
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime'))
import glow      # noqa: E402
import moments   # noqa: E402


def music_motion(t):
    beat = (t * 2) % 1                     # 120 bpm
    pulse = max(0., 1 - beat * 4)
    return {'pulse': pulse, 'phase': t * .25, 'energy': .25 + .5 * pulse, 'treble': .4 + .3 * (beat > .5)}


def bands(t):
    m = music_motion(t)
    return [min(1., m['pulse'] * (1 - i / 22) + .2 + .1 * ((i * 7 + int(t * 10)) % 3)) for i in range(22)]


# (title, caption, times, frame kwargs builder)
CUES = [
    ('Elimination', 'Gold comet laps the ring, then flashes the mouse and Bungee.',
     (.1, .5, 1., 1.6, 1.75), lambda t: dict(history=[{'mode': 'elimination', 'at': 0.}])),
    ('Shield break', 'Cyan ring splits apart from the center.',
     (.05, .3, .6, .9), lambda t: dict(history=[{'mode': 'shield_break', 'at': 0.}])),
    ('Storm', 'Purple creeps in from both ends the longer you stay in.',
     (1., 10., 20., 30.), lambda t: dict(base='storm')),
    ('Low health', 'Slow red heartbeat on the wrist rest only.',
     (0., .15, .35, .7), lambda t: dict(low_health=True)),
    ('Edit mode', 'Dim blueprint #A7B4D1 on the wrist rest.',
     (0.,), lambda t: dict(editing=True)),
    ('Emote / DJ', 'Kick rings, VU wrist rest, sparkles, mouse level, Bungee bands.',
     (.02, .1, .3, .52), lambda t: dict(base='dj', motion=music_motion(t), bands=bands(t))),
    ('Emote wheel', 'A white glyph orbits the charcoal wheel while choosing.',
     (0., .3, .6, .9), lambda t: dict(wheel_open=True)),
    ('Victory Royale', 'Fireworks over a gold-rainbow swirl; mouse and Bungee celebrate.',
     (.2, 1., 3., 6., 11.), lambda t: dict(history=[{'mode': 'victory', 'at': 0.}])),
    ('Knocked down', 'Red siren arcs rotate; peripherals fade red.',
     (0., .3, .6, 1.5), lambda t: dict(history=[{'mode': 'downed', 'at': 0.}])),
    ('Eliminated', 'Ring drains red into the wrist rest.',
     (.1, 1., 2., 2.8), lambda t: dict(history=[{'mode': 'eliminated', 'at': 0.}])),
    ('Reboot card beacon', 'Two pale pulses travel from the middle of the wrist rest while the reboot prompt is visible.',
     (0., .18, .56, .95, 1.8), lambda t: dict(reboot_wait=True)),
    ('Reboot', 'Mint light rises from the wrist rest.',
     (.2, .7, 1.2, 1.7), lambda t: dict(history=[{'mode': 'reboot', 'at': 0.}])),
    ('Big shield pot', 'Wrist-rest progress bar over the 5.5 s use time, then a glint.',
     (1., 2.75, 5., 5.6), lambda t: dict(action=('big', 0.))),
    ('Medkit at low health', 'Heal bar stays readable over the heartbeat.',
     (2., 5., 9.5), lambda t: dict(action=('medkit', 0.), low_health=True)),
    ('Reload (epic)', 'A confirmed refill lights all eight segments. A glint crosses the epic magazine.',
     (0., .15, .35, .65), lambda t: dict(history=[{'mode': 'reload', 'at': 0., 'rarity': 'epic'}])),
    ('Shield impact meter', 'The wrist rest holds the remaining shield as the lost portion recedes. Example: 50 to 20.',
     (0., .2, .45, 1.1), lambda t: dict(history=[{'mode': 'shield_hit', 'at': 0., 'stat_change': (50, 20)}])),
    ('Health impact meter', 'A three-point health loss leaves a short pale trail at the end of the green bar.',
     (0., .2, .45, 1.1), lambda t: dict(history=[{'mode': 'damage', 'at': 0., 'stat_change': (100, 97)}])),
    ('Health damage', 'Red ring vignette.',
     (.02, .2, .45), lambda t: dict(history=[{'mode': 'damage', 'at': 0.}])),
    ('Shield hit', 'Blue ripple from the center.',
     (.05, .2, .4), lambda t: dict(history=[{'mode': 'shield_hit', 'at': 0.}])),
]


def css(rgb):
    alpha = rgb[3] if len(rgb) == 4 else 1.
    r, g, b = (round(v * alpha) for v in rgb[:3])
    return f'#{r:02x}{g:02x}{b:02x}'


def grid(rows, cols, cells, size, cls):
    out = [f'<div class="{cls}" style="grid-template-columns:repeat({cols},{size}px)">']
    for r in range(rows):
        for c in range(cols):
            v = cells.get((r, c))
            out.append(f'<i style="background:{css(v) if v else "#000"}"></i>')
    out.append('</div>')
    return ''.join(out)


def device_cells(cue, device):
    cells = cue[device + '_cells']
    if not cue[device]:
        return cells
    region = {'mouse': glow.MOUSE_CELLS, 'bungee': glow.BUNGEE_CELLS}[device]
    return glow.follow(cells, region, *cue[device])


def render(names=None):
    """HTML for every cue, or only the cue titles in ``names`` (case-insensitive)."""
    wanted = {n.lower() for n in names} if names else None
    rows = []
    for title, caption, times, kwargs in CUES:
        if wanted is not None and title.lower() not in wanted:
            continue
        frames = [figure(cue, at) for at, cue in frames_for(kwargs, times)]
        rows.append(f'<section><h2>{html.escape(title)}</h2><p>{html.escape(caption)}</p>'
                    f'<div class="row">{"".join(frames)}</div></section>')
    return PAGE.format(rows=''.join(rows))


def frames_for(kwargs, times):
    """[(t, glow frame)] at each time, stepping the cue state through time."""
    g = glow.Glow()
    out = []
    # Step the director through time so stateful cues (storm, music) evolve.
    t = 0.
    for target in times:
        while t < target:
            g.frame(t, **kwargs(t))
            t = round(t + .033, 3)
        out.append((target, g.frame(target, **kwargs(target))))
    return out


def figure(cue, at):
    return (f'<figure><figcaption>{at:.2f} s</figcaption>'
            f'{grid(8, 24, cue["underglow"], 9, "kb")}'
            f'<div class="per">{grid(9, 7, device_cells(cue, "mouse"), 6, "ms")}'
            f'{grid(5, 3, device_cells(cue, "bungee"), 8, "bg")}</div></figure>')


PAGE = '''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Lighting Storyboard</title><style>
:root{{color-scheme:dark}}body{{margin:0;padding:24px 16px;background:#0b0d12;color:#d9dde6;
font:14px/1.45 system-ui,Segoe UI,sans-serif}}h1{{font-size:20px;margin:0 0 4px}}
.lead{{color:#8a93a6;margin:0 0 24px;max-width:70ch}}section{{margin:0 0 22px}}
h2{{font-size:15px;margin:0}}p{{margin:2px 0 8px;color:#8a93a6}}
.row{{display:flex;gap:14px;overflow-x:auto;padding-bottom:4px}}
figure{{margin:0;display:flex;flex-direction:column;gap:6px;background:#141821;
border:1px solid #232937;border-radius:8px;padding:8px}}figcaption{{font:12px ui-monospace,monospace;color:#8a93a6}}
.kb,.ms,.bg{{display:grid;gap:1px;background:#05060a;padding:2px;border-radius:4px;width:max-content}}
.kb i{{width:9px;height:9px}}.ms i{{width:6px;height:6px}}.bg i{{width:8px;height:8px}}
.per{{display:flex;gap:10px;align-items:flex-end}}i{{display:block}}
</style></head><body><h1>Fortnite Chroma lighting storyboard</h1>
<p class="lead">Frames rendered by the controller's own cue code: keyboard underglow and wrist rest
(8x24, bottom row = wrist rest), then the mouse (front at top) and the Mouse Bungee (left, center,
right arcs). Ambient key colors are omitted. This previews frame data only, not physical LEDs.</p>
{rows}</body></html>'''


if __name__ == '__main__':
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'workshop' / 'storyboard.html'
    out.write_text(render(), encoding='utf-8')
    print(out)
