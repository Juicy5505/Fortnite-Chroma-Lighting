"""Underglow, wrist-rest and peripheral follow-through cues (0.2.24+; moments in moments.py).

Every cue reads a signal the controller already has (HUD notices, HUD health,
the storm banner, the edit panel, audio motion, confirmed build placements).
Nothing here reads game memory. Underglow cells are {(row, col): (r, g, b, a)}
on the 8x24 CHROMA_CUSTOM2 Color grid; underglow.compose() blends them over the
ambient grid, so the flagged key layer (and readable keys) never change.
"""
from __future__ import annotations
import colorsys
import math

import moments
import music

ROWS, COLS = 8, 24
WRIST = ROWS - 1
CENTER = (COLS - 1) / 2

GOLD = (255, 190, 40)
CRACK = (225, 250, 255)
CYAN = moments.SHIELD_BLUE
HEART = (255, 16, 24)
BLUEPRINT = (0xA7, 0xB4, 0xD1)   # Same whitish blue as the held numpad blueprint.

COMET_SECONDS = 1.5      # One full lap of the underglow ring.
COMET_TAIL = 12          # Ring cells in the fading wake.
SPLIT_SECONDS = 1.0      # Matches the keyboard shield-break shatter.
STORM_RAMP = 30.         # Seconds in the storm until purple reaches its deepest point.
STORM_MIN, STORM_MAX = 3., 11.   # Columns reached from each end (11 nearly meets the middle).
STORM_GRACE = 3.         # A banner gap shorter than this keeps the storm depth.
STORM_RECEDE = 1.        # Fade after leaving the storm.
LOW_HEALTH = 30          # HUD health at or below this (and above 0) is "low".
HEART_PERIOD = 1.4       # Slow lub-dub.
EDIT_LEVEL = .3          # Dim wrist-rest blueprint while the edit panel is open.
FLASH_SECONDS = .4       # Mouse / Bungee follow-through flash.
BUNGEE_DELAY = .08       # The Bungee lights just after the mouse.
PLACE_HANDOFF = .5       # The build sweep head leaves the right edge at about 0.54 s.


def _ring():
    """Border cells clockwise from the top-left corner (60 cells)."""
    top = [(0, c) for c in range(COLS)]
    right = [(r, COLS - 1) for r in range(1, ROWS)]
    bottom = [(WRIST, c) for c in range(COLS - 2, -1, -1)]
    left = [(r, 0) for r in range(ROWS - 2, 0, -1)]
    return tuple(top + right + bottom + left)


RING = _ring()
COMET_START = RING.index((ROWS // 2, COLS - 1))   # Right side, nearest the mouse.

# Peripheral regions that take a follow-through flash.
MOUSE_CELLS = tuple((r, c) for r in range(9) for c in range(7))
BUNGEE_CELLS = tuple((r, c) for r in range(5) for c in range(3))


def _clamp(v):
    return max(0., min(1., v))


def _mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _scaled(rgb, brightness):
    return tuple(v * _clamp(brightness) for v in rgb)


def over(cells, cell, rgb, alpha):
    """Composite rgb at alpha over whatever is already in cells[cell]."""
    alpha = _clamp(alpha)
    if alpha <= 0:
        return
    if cell in cells:
        *old, below = cells[cell]
        out = alpha + below * (1 - alpha)
        rgb = tuple((c * alpha + o * below * (1 - alpha)) / out for c, o in zip(rgb, old))
        alpha = out
    cells[cell] = (*rgb, alpha)


def comet(age, brightness=1.):
    """A gold comet that laps the underglow ring once, starting and ending by the mouse."""
    if not 0 <= age < COMET_SECONDS or brightness <= 0:
        return {}
    progress = age / COMET_SECONDS
    travelled = progress * len(RING)
    head = COMET_START + travelled
    fade = min(1., (1 - progress) / .12)
    cells = {}
    for i, cell in enumerate(RING):
        behind = (head - i) % len(RING)
        if behind > min(travelled, COMET_TAIL):
            continue
        level = (1 - behind / COMET_TAIL) ** 1.5
        rgb = _mix(GOLD, (255, 255, 230), max(0., 1 - behind))
        over(cells, cell, _scaled(rgb, brightness), level * fade)
    return cells


def split(age, brightness=1.):
    """A cyan ring that cracks at the center and splits toward both ends."""
    if not 0 <= age < SPLIT_SECONDS or brightness <= 0:
        return {}
    progress = age / SPLIT_SECONDS
    front = progress * (CENTER + 1.5)
    fade = (1 - progress) ** .5
    rgb = _scaled(_mix(CRACK, CYAN, min(1., progress * 2.5)), brightness)
    cells = {}
    for c in range(COLS):
        d = abs(c - CENTER)
        crack = max(0., 1 - age / .15) if d < 1.5 else 0.
        edge = max(0., 1 - abs(front - d) / 1.4)
        shards = .18 * (front - d > 1.4) * (c % 3 != 0)
        level = max(crack, edge, shards) * fade
        for r in range(ROWS):
            over(cells, (r, c), rgb, level)
    return cells


def storm(strength, depth, now, brightness=1.):
    """Purple creeping in from both ends; deeper the longer the storm banner shows."""
    if strength <= 0 or brightness <= 0:
        return {}
    reach = STORM_MIN + (STORM_MAX - STORM_MIN) * _clamp(depth)
    cells = {}
    for c in range(COLS):
        from_end = min(c, COLS - 1 - c)
        edge = _clamp((reach - from_end) / 2.5)
        if edge <= 0:
            continue
        for r in range(ROWS):
            cloud = .5 + .5 * math.sin(now * 1.8 - from_end * .45 + r * .7)
            hue = .74 + .06 * cloud
            rgb = tuple(v * 255 for v in colorsys.hsv_to_rgb(hue, .85, 1.))
            over(cells, (r, c), _scaled(rgb, brightness), edge * (.55 + .45 * cloud) * strength)
    return cells


def heartbeat(now, brightness=1.):
    """Slow red lub-dub on the wrist rest only; the key layer stays untouched."""
    if brightness <= 0:
        return {}
    p = now % HEART_PERIOD
    beat = max(math.exp(-(p / .08) ** 2), .7 * math.exp(-((p - .3) / .08) ** 2),
               math.exp(-((p - HEART_PERIOD) / .08) ** 2))
    rgb = _scaled(HEART, brightness)
    cells = {}
    for c in range(COLS):
        spread = 1 - .45 * abs(c - CENTER) / CENTER
        over(cells, (WRIST, c), rgb, (.1 + .9 * beat) * spread)
    return cells


def edit_rest(brightness=1.):
    """Dim blueprint blue on the wrist rest while the edit panel is open."""
    if brightness <= 0:
        return {}
    rgb = _scaled(BLUEPRINT, brightness)
    return {(WRIST, c): (*rgb, EDIT_LEVEL) for c in range(COLS)}


def dj_floor(motion, bands, brightness=1., colors=None):
    """A bass floor glow around the whole underglow ring that pulses with the music.

    With a palette (0.2.25 music director) the ring walks the palette instead
    of the rainbow, so the floor matches the kick rings and VU meter.
    """
    if brightness <= 0:
        return {}
    motion = motion or {}
    bands = list(bands or [])
    low = sum(_clamp(v) for v in bands[:4]) / 4 if bands else 0.
    level = .12 + .88 * max(_clamp(motion.get('pulse', 0.)), .7 * low)
    phase = motion.get('phase', 0.)
    cells = {}
    for i, cell in enumerate(RING):
        if colors:
            rgb = music.gradient(colors, phase + i / len(RING))
        else:
            hue = (phase + i / len(RING) * .25) % 1
            rgb = tuple(v * 255 for v in colorsys.hsv_to_rgb(hue, .9, 1.))
        over(cells, cell, _scaled(rgb, brightness), level)
    return cells


def flash_alpha(age, duration=FLASH_SECONDS):
    return (1 - age / duration) ** 1.5 if 0 <= age < duration else 0.


def follow(cells, region, rgb, alpha):
    """Blend a flash over a device override dict; returns a new dict.

    Cells another overlay already owns are blended here; free cells get an
    (r, g, b, alpha) value the SDK blends over the device's own frame color.
    """
    out = dict(cells or {})
    alpha = _clamp(alpha)
    if alpha <= 0:
        return out
    for cell in region:
        if cell in out:
            base = out[cell][:3]
            out[cell] = tuple(round(b + (f - b) * alpha) for b, f in zip(base, rgb))
        else:
            out[cell] = (*(round(v) for v in rgb), alpha)
    return out


def latest(history, mode):
    return max((h['at'] for h in history or () if h.get('mode') == mode), default=None)


class Glow:
    """Holds storm timing and the music director; the rest is pure."""

    def __init__(self):
        self.storm_since = None
        self.storm_seen = None
        self.music = music.MusicDirector()
        self.reboot_since = None

    def storm_state(self, active, now):
        if active:
            if self.storm_since is None or now - self.storm_seen > STORM_GRACE:
                self.storm_since = now
            self.storm_seen = now
        if self.storm_seen is None:
            return 0., 0.
        gap = now - self.storm_seen
        if gap > STORM_GRACE:
            self.storm_since = self.storm_seen = None
            return 0., 0.
        strength = 1. if active else max(0., 1 - gap / STORM_RECEDE)
        return strength, _clamp((self.storm_seen - self.storm_since) / STORM_RAMP)

    def frame(self, now, brightness=1., *, base='idle', history=(), low_health=False,
              editing=False, motion=None, bands=None, build=None, placement=None,
              wheel_open=False, action=None, reboot_wait=False):
        """Return {'underglow': cells, 'mouse': (rgb, alpha) | None, 'bungee': ...,
        'keys': cells, 'mouse_cells': cells, 'bungee_cells': cells}.

        Layer order, bottom to top: storm, DJ floor + music director (or the
        emote-wheel spinner), edit blueprint, heartbeat, moments below (heal
        bar, reload, shield ripple), shield split, build sweep / combo meter,
        elimination comet, moments above (damage, downed, eliminated, reboot,
        victory). ``action`` is (mode, started) for the current action. 'keys', 'mouse_cells' and
        'bungee_cells' are (r, g, b, alpha) music cells for the key canvas and
        peripherals; the follow-through flash still blends on top of them.
        """
        cells = {}

        def layer(extra):
            for cell, value in extra.items():
                if len(value) == 3:
                    over(cells, cell, value, 1.)
                else:
                    over(cells, cell, value[:3], value[3])

        strength, depth = self.storm_state(base == 'storm', now)
        layer(storm(strength, depth, now, brightness))
        keys, mouse_cells, bungee_cells = {}, {}, {}
        if wheel_open:
            layer(music.wheel_spinner(now, brightness))
            keys = music.wheel_spinner(now, brightness, music.WHEEL_KEYS)
            mouse_cells, bungee_cells = music.wheel_peripherals(now, brightness)
        elif base == 'dj':
            state = self.music.step(now, motion, bands)
            layer(dj_floor(motion, bands, brightness, state['colors']))
            layer(music.underglow(state, brightness))
            keys = music.drop_keys(state, brightness)
            mouse_cells = music.mouse(state, brightness)
            bungee_cells = music.bungee(state, brightness)
        if editing:
            layer(edit_rest(brightness))
        if reboot_wait:
            if self.reboot_since is None:
                self.reboot_since = now
            layer(moments.reboot_beacon(now - self.reboot_since, brightness))
        else:
            self.reboot_since = None
        if low_health:
            layer(heartbeat(now, brightness))
        moment = moments.frame(now, history, action, brightness)
        layer(moment['below'])
        shield_at = latest(history, 'shield_break')
        if shield_at is not None:
            layer(split(now - shield_at, brightness))
        layer(build or {})
        elim_at = latest(history, 'elimination')
        if elim_at is not None:
            layer(comet(now - elim_at, brightness))
        layer(moment['above'])
        mouse_cells = {**mouse_cells, **moment['mouse']}
        bungee_cells = {**bungee_cells, **moment['bungee']}
        out = {'underglow': {cell: (*(round(v) for v in value[:3]), value[3])
                             for cell, value in cells.items()},
               'mouse': None, 'bungee': None, 'keys': keys,
               'mouse_cells': mouse_cells, 'bungee_cells': bungee_cells}
        # Follow-through: the flash leaves the underglow and lands on the mouse,
        # then the Bungee. The most visible candidate wins.
        candidates = []
        if placement is not None:
            at, rgb = placement
            candidates.append((now - at - PLACE_HANDOFF, rgb))
        if elim_at is not None:
            candidates.append((now - elim_at - COMET_SECONDS, GOLD))
        for device, delay in (('mouse', 0.), ('bungee', BUNGEE_DELAY)):
            best = max(((flash_alpha(age - delay), rgb) for age, rgb in candidates),
                       default=(0., None), key=lambda x: x[0])
            if best[0] > 0:
                out[device] = (_scaled(best[1], brightness), best[0])
        return out
