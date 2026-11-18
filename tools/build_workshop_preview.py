"""Build a local sharing preview from the actual renderer, without the SDK.

This is a review bundle, not a Razer Studio import or Workshop upload format.
"""
from __future__ import annotations

import base64
from dataclasses import asdict
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'runtime'))
from effects import EFFECTS, RARITY_HUES, frame

OUT = ROOT / 'workshop'
AUTOMATIC = {
    'idle': 'Fallback scene when no supported action is detected.',
    'harvest': 'Middle mouse equip or visible pickaxe, then left click. Held swing cadence is estimated; no hit telemetry.',
    'fire': 'Readable weapon/ammo and shot input or magazine decrease. Rarity requires two confident selected-slot readings.',
    'storm': 'Fresh, specific English in-storm warning. No continuous storm-membership feed.',
    'dj': 'Emote keybind inference or visible stop-emote cue, then real system playback FFT; movement and gameplay inputs cancel.',
    'reload': 'Magazine count increases in the same selected slot; refill completion, not reload start.',
    'damage': 'Readable local health decrease aligned with a HUD bar.',
    'shield_hit': 'Readable local shield decrease aligned with a HUD bar.',
    'shield_break': 'Readable shield drop to zero; missing OCR is unknown.',
    'victory': 'Specific victory notification after recognized match HUD.',
    'eliminated': 'Specific placement/eliminated notification after recognized match HUD.',
    'downed': 'Specific downed notification after recognized match HUD.',
    'elimination': 'Specific elimination notification after recognized match HUD.',
    'reboot': 'Specific reboot notification after recognized match HUD.',
}
for name in ('rifle', 'shotgun', 'smg', 'pistol', 'sniper', 'explosive'):
    AUTOMATIC[name] = AUTOMATIC['fire']
for name in ('jump', 'sprint', 'slide', 'interact'):
    AUTOMATIC[name] = 'Local keybind inference during a fresh match HUD; not game telemetry.'
for name in ('build', 'edit'):
    AUTOMATIC[name] = 'Numpad overlay only during automatic play; this gallery shows the standalone catalog preview.'
for name in ('mini', 'big', 'slurp', 'splash', 'chug', 'bandage', 'medkit', 'medmist', 'food'):
    AUTOMATIC[name] = 'Selected consumable name plus held use input. Inferred use; cancels on release or item change.'


def build():
    OUT.mkdir(exist_ok=True)
    entries = []
    choices = [(name, None) for name in EFFECTS]
    choices += [(mode, rarity) for mode in ('fire', 'reload') for rarity in RARITY_HUES]
    for name, rarity in choices:
        effect = EFFECTS[name]
        duration = effect.duration or 4.
        count = max(8, math.ceil(duration * 20))
        raw = bytearray()
        for n in range(count):
            elapsed = n * duration / count
            # Preview-only synthetic audio; runtime uses local playback FFT.
            bands = [.08 + .85 * (.5 + .5 * math.sin(elapsed * 5 + col * .7)) ** 2
                     for col in range(22)]
            motion = {'phase': elapsed * .12, 'bass': bands[0], 'treble': bands[-1], 'pulse': max(0., math.sin(elapsed * 5))}
            pixels = frame(name, elapsed, bands, 1., rarity, dj_motion=motion)
            raw.extend(channel for row in pixels for pixel in row for channel in pixel)
        entries.append({
            'id': name + (':' + rarity if rarity else ''), 'mode': name,
            'rarity': rarity, **asdict(effect),
            'label': effect.label + (' — ' + rarity if rarity else ''),
            'automatic': name in AUTOMATIC, 'detection': AUTOMATIC.get(name,
                'Catalog preview only; no verified automatic detector for this action.'),
            'seconds': duration, 'frames': count,
            'rgb': base64.b64encode(raw).decode('ascii'),
        })
    catalog = {
        'name': 'Fortnite Chroma — local review bundle', 'controller_version': (ROOT / 'VERSION').read_text().strip(),
        'format': 'Local RGB preview data; not a native Razer import or official Workshop submission format',
        'effect_count': len(EFFECTS), 'preview_count': len(entries),
        'physical_verified': False, 'full_match_verified': False,
        'dj_preview': 'Synthetic bars in gallery only; controller captures real playback audio.',
        'entries': [{k: v for k, v in entry.items() if k != 'rgb'} for entry in entries],
    }
    (OUT / 'catalog.json').write_text(json.dumps(catalog, indent=2), encoding='utf-8')
    template = (Path(__file__).with_name('workshop_preview.html')).read_text(encoding='utf-8')
    (OUT / 'preview.html').write_text(template.replace('__EFFECT_DATA__', json.dumps(entries)), encoding='utf-8')
    print(json.dumps({'effects': len(EFFECTS), 'previews': len(entries),
                      'artifact': str(OUT / 'preview.html'), 'bytes': (OUT / 'preview.html').stat().st_size}))


if __name__ == '__main__':
    build()
