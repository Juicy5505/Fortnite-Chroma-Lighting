"""Music / emote lighting director (0.2.25).

Reads only the loopback-audio summary the controller already has: band
levels and MusicMotion's bass-onset pulse, phase, energy and treble. There is
no tempo or song guessing and nothing is recorded. Kicks are rising edges of
the onset pulse. A "drop" is a sharp energy surge after a quieter stretch.

Every renderer returns {(row, col): (r, g, b, alpha)} cells:
- underglow / wrist rest: the 8x24 CHROMA_CUSTOM2 Color grid (row 7 = wrist rest)
- keys: the 6x22 key canvas
- mouse: the 9x7 mouse matrix (row 0 = front, row 8 = rear)
- bungee: the 5x3 Bungee matrix (col 0 left arc, 1 front/rear center, 2 right arc)
"""
from __future__ import annotations
import colorsys
import math

ROWS, COLS = 8, 24
WRIST = ROWS - 1
CENTER = (COLS - 1) / 2
KEY_ROWS, KEY_COLS = 6, 22

PALETTES = (
    ('Neon Night', ((255, 40, 200), (30, 220, 255), (140, 60, 255))),
    ('Sunset Drive', ((255, 110, 20), (255, 50, 120), (255, 200, 60))),
    ('Toxic', ((140, 255, 30), (0, 230, 170), (170, 40, 255))),
    ('Ice', ((120, 200, 255), (230, 245, 255), (40, 90, 255))),
    ('Victory', ((255, 190, 40), (170, 40, 255), (40, 140, 255))),
)
WHITE = (255, 255, 255)

KICK_RING_SECONDS = .6     # A kick ring takes ~0.5 s to meet at the top center.
KICKS_PER_PALETTE = 16     # Next palette every 16 kicks (four bars of four-on-the-floor).
PALETTE_FADE = 1.5
DROP_COOLDOWN = 8.
DROP_FLASH = .12           # Whole-grid white flash, then the rainbow chase.
DROP_SECONDS = 1.4
DROP_KEYS_SECONDS = .9     # Shockwave across the key canvas.
QUIET_LEVEL = .03          # Mean band energy below this is silence.
QUIET_AFTER = 1.5          # An emote that is silent this long gets the quiet glow.
RESET_GAP = 3.             # A gap this long between DJ ticks means a new emote.
WHEEL_PERIOD = 1.2         # One lap of the emote-wheel spinner.


def _ring():
    """Border cells clockwise from the top-left corner (same order as glow.RING)."""
    top = [(0, c) for c in range(COLS)]
    right = [(r, COLS - 1) for r in range(1, ROWS)]
    bottom = [(WRIST, c) for c in range(COLS - 2, -1, -1)]
    left = [(r, 0) for r in range(ROWS - 2, 0, -1)]
    return tuple(top + right + bottom + left)


RING = _ring()
KICK_ORIGIN = RING.index((WRIST, COLS // 2))   # Wrist-rest center, nearest the player.
MOUSE_ROWS, MOUSE_COLS = 9, 7
BUNGEE_ROWS, BUNGEE_COLS = 5, 3


def _clamp(v):
    return max(0., min(1., v))


def _mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _scaled(rgb, brightness):
    return tuple(v * _clamp(brightness) for v in rgb)


def _mean(values):
    values = list(values)
    return sum(_clamp(v) for v in values) / len(values) if values else 0.


def put(cells, cell, rgb, alpha):
    """Composite rgb at alpha over cells[cell] (same rule as glow.over)."""
    alpha = _clamp(alpha)
    if alpha <= 0:
        return
    if cell in cells:
        *old, below = cells[cell]
        out = alpha + below * (1 - alpha)
        rgb = tuple((c * alpha + o * below * (1 - alpha)) / out for c, o in zip(rgb, old))
        alpha = out
    cells[cell] = (*rgb, alpha)


def gradient(colors, t):
    """Walk the three palette colors as a loop; t in [0, 1)."""
    t = (t % 1.) * len(colors)
    i = int(t)
    return _mix(colors[i], colors[(i + 1) % len(colors)], t - i)


def _noise(a, b):
    """Deterministic hash in [0, 1) so sparkles are testable and repeatable."""
    x = math.sin(a * 12.9898 + b * 78.233) * 43758.5453
    return x - math.floor(x)


class MusicDirector:
    """Small state machine over the audio summary. Pure inputs, no clocks of its own."""

    def __init__(self):
        self.palette = 0
        self.palette_from = 0
        self.palette_at = -1e9
        self.reset()

    def reset(self):
        """A new emote. The palette carries over so consecutive emotes keep rotating."""
        self.last = None
        self.prev_pulse = 0.
        self.kicks = []
        self.kick_count = 0
        self.fast = self.slow = 0.
        self.quiet_since = None
        self.drop_at = None
        self.armed = False
        self.peak = 0.
        self.peak_at = -1e9

    def advance_palette(self, now):
        self.palette_from = self.current_index(now)
        self.palette = (self.palette + 1) % len(PALETTES)
        self.palette_at = now

    def current_index(self, now):
        return self.palette if now - self.palette_at >= PALETTE_FADE / 2 else self.palette_from

    def colors(self, now):
        t = _clamp((now - self.palette_at) / PALETTE_FADE)
        start, end = PALETTES[self.palette_from][1], PALETTES[self.palette][1]
        return tuple(_mix(a, b, t) for a, b in zip(start, end))

    def step(self, now, motion=None, bands=None):
        motion = motion or {}
        bands = list(bands or [])
        if self.last is not None and not 0 <= now - self.last <= RESET_GAP:
            self.reset()
        dt = 0. if self.last is None else min(.5, now - self.last)
        self.last = now
        pulse = _clamp(motion.get('pulse', 0.))
        energy = _clamp(motion.get('energy', _mean(bands)))
        if pulse - self.prev_pulse > .2 and pulse > .3:
            self.kicks = [k for k in self.kicks if now - k < KICK_RING_SECONDS] + [now]
            self.kick_count += 1
            if self.kick_count % KICKS_PER_PALETTE == 0:
                self.advance_palette(now)
        self.prev_pulse = pulse
        if dt:
            self.fast += (energy - self.fast) * (1 - math.exp(-dt / .4))
            self.slow += (energy - self.slow) * (1 - math.exp(-dt / 6.))
        else:
            self.fast = self.fast or energy
            self.slow = self.slow or energy
        # A breakdown (fast well under the long-run level) arms the next drop.
        if self.slow > .04 and self.fast < .6 * self.slow:
            self.armed = True
        if (self.armed and self.fast > max(.18, 1.6 * self.slow)
                and (self.drop_at is None or now - self.drop_at > DROP_COOLDOWN)):
            self.drop_at = now
            self.armed = False
            self.advance_palette(now)
        self.quiet_since = (self.quiet_since if self.quiet_since is not None else now) \
            if energy < QUIET_LEVEL else None
        level = _clamp(energy * 1.8)
        if level >= self.peak:
            self.peak, self.peak_at = level, now
        elif now - self.peak_at > .4:
            self.peak = max(level, self.peak - .8 * dt)
        return {
            'now': now, 'colors': self.colors(now), 'palette': PALETTES[self.current_index(now)][0],
            'pulse': pulse, 'level': level, 'peak': self.peak, 'kicks': list(self.kicks),
            'drop_at': self.drop_at, 'phase': motion.get('phase', 0.),
            'quiet': self.quiet_since is not None and now - self.quiet_since >= QUIET_AFTER,
            'bass': _mean(bands[:5]), 'mid': _mean(bands[5:14]),
            'treble': _clamp(motion.get('treble', _mean(bands[14:]))),
        }


# ---------------------------------------------------------------- underglow

def kick_rings(kicks, now, rgb, brightness=1.):
    """Each kick sends two waves from the wrist-rest center around the ring."""
    cells = {}
    half = len(RING) / 2
    for at in kicks:
        age = now - at
        if not 0 <= age < KICK_RING_SECONDS:
            continue
        front = min(1., age / (KICK_RING_SECONDS * .85)) * half
        fade = (1 - age / KICK_RING_SECONDS) ** 1.2
        color = _scaled(_mix(WHITE, rgb, min(1., age * 4)), brightness)
        for i, cell in enumerate(RING):
            d = min((i - KICK_ORIGIN) % len(RING), (KICK_ORIGIN - i) % len(RING))
            level = max(0., 1 - abs(d - front) / 2.5) * fade
            put(cells, cell, color, level)
    return cells


def top_sparkle(treble, now, rgb, brightness=1.):
    """Hi-hat glints along the top edge; density follows treble, ~10 changes a second."""
    cells = {}
    if treble <= .05:
        return cells
    tick, frac = divmod(now * 10, 1.)
    for c in range(COLS):
        if _noise(c, tick) < treble * .6:
            put(cells, (0, c), _scaled(_mix(rgb, WHITE, .6), brightness), .85 * (1 - frac))
    return cells


def vu_rest(level, peak, colors, brightness=1.):
    """Wrist-rest VU meter growing out from the center, with a falling peak marker."""
    cells = {}
    span = COLS / 2
    for c in range(COLS):
        d = abs(c - CENTER) + .5
        fill = _clamp(level * span - d + 1)
        rgb = _mix(colors[0], colors[1], _clamp(d / span))
        put(cells, (WRIST, c), _scaled(rgb, brightness * .08), .6)   # dark meter track
        put(cells, (WRIST, c), _scaled(rgb, brightness), .95 * fill)
        if peak > .02 and abs(d - peak * span) < .75:
            put(cells, (WRIST, c), _scaled(_mix(colors[2], WHITE, .5), brightness), 1.)
    return cells


def drop_burst(age, brightness=1.):
    """White flash over the whole grid, then a rainbow chase around the ring."""
    cells = {}
    if not 0 <= age < DROP_SECONDS:
        return cells
    if age < DROP_FLASH:
        alpha = 1 - .3 * age / DROP_FLASH
        for r in range(ROWS):
            for c in range(COLS):
                put(cells, (r, c), _scaled(WHITE, brightness), alpha)
        return cells
    fade = 1 - (age - DROP_FLASH) / (DROP_SECONDS - DROP_FLASH)
    for i, cell in enumerate(RING):
        hue = (i / len(RING) + age * 1.5) % 1
        rgb = tuple(v * 255 for v in colorsys.hsv_to_rgb(hue, .9, 1.))
        put(cells, cell, _scaled(rgb, brightness), fade)
    return cells


def quiet_glow(now, colors, brightness=1.):
    """An emote without music: a dim, slow palette glow instead of a dark board."""
    cells = {}
    for i, cell in enumerate(RING):
        level = .1 + .12 * (.5 + .5 * math.sin(now * 1.6 - i * .2))
        put(cells, cell, _scaled(gradient(colors, i / len(RING)), brightness), level)
    return cells


WHEEL_PLATE = (47, 48, 48)
WHEEL_GLYPH = (252, 253, 253)
WHEEL_KEYS = ((2, 5), (2, 6), (2, 7), (3, 8), (4, 7), (4, 6), (4, 5), (3, 4))


def wheel_spinner(now, brightness=1., path=RING):
    """Chase a white glyph around the given device path."""
    cells = {}
    head = (now / WHEEL_PERIOD % 1.) * len(path)
    width = max(1.5, 8 * len(path) / len(RING))
    for i, cell in enumerate(path):
        behind = (head - i) % len(path)
        put(cells, cell, _scaled(WHEEL_PLATE, brightness), .65)
        if behind <= width:
            put(cells, cell, _scaled(WHEEL_GLYPH, brightness),
                (1 - behind / width) ** 1.5 * .85)
    return cells


def wheel_peripherals(now, brightness=1.):
    mouse_rows = wheel_spinner(now, brightness, tuple((r, 0) for r in range(MOUSE_ROWS)))
    bungee_cols = wheel_spinner(now, brightness, tuple((0, c) for c in range(BUNGEE_COLS)))
    return ({(r, c): mouse_rows[r, 0] for r in range(MOUSE_ROWS) for c in range(MOUSE_COLS)},
            {(r, c): bungee_cols[0, c] for r in range(BUNGEE_ROWS) for c in range(BUNGEE_COLS)})


def underglow(state, brightness=1.):
    """All music layers for the Color grid, bottom to top."""
    now, colors = state['now'], state['colors']
    cells = {}

    def layer(extra):
        for cell, (*rgb, a) in extra.items():
            put(cells, cell, rgb, a)

    if state['quiet']:
        layer(quiet_glow(now, colors, brightness))
    layer(vu_rest(state['level'], state['peak'], colors, brightness))
    layer(top_sparkle(state['treble'], now, colors[1], brightness))
    layer(kick_rings(state['kicks'], now, colors[0], brightness))
    if state['drop_at'] is not None:
        layer(drop_burst(now - state['drop_at'], brightness))
    return cells


# ---------------------------------------------------------------- keys and peripherals

def drop_keys(state, brightness=1.):
    """A shockwave across the key canvas when the drop lands."""
    cells = {}
    if state['drop_at'] is None:
        return cells
    age = state['now'] - state['drop_at']
    if not 0 <= age < DROP_KEYS_SECONDS:
        return cells
    radius = age / DROP_KEYS_SECONDS * 12
    fade = 1 - age / DROP_KEYS_SECONDS
    rgb = _scaled(_mix(WHITE, state['colors'][0], min(1., age * 2)), brightness)
    for r in range(KEY_ROWS):
        for c in range(KEY_COLS):
            d = math.hypot((c - 10.5) * .55, r - 2.5)
            put(cells, (r, c), rgb, max(0., 1 - abs(d - radius) / 1.5) * fade)
    return cells


def mouse(state, brightness=1.):
    """The mouse fills from rear (row 8) to front (row 0) with the level; kicks brighten it."""
    cells = {}
    colors = state['colors']
    flash = state['drop_at'] is not None and 0 <= state['now'] - state['drop_at'] < .4
    for r in range(MOUSE_ROWS):
        height = (MOUSE_ROWS - 1 - r) / (MOUSE_ROWS - 1)
        fill = _clamp(state['level'] * MOUSE_ROWS - (MOUSE_ROWS - 1 - r))
        rgb = _mix(_mix(colors[0], colors[2], height), WHITE, .35 * state['pulse'])
        alpha = .2 + .65 * fill + .15 * state['pulse']
        if flash:
            rgb, alpha = WHITE, 1.
        for c in range(MOUSE_COLS):
            cells[(r, c)] = (*(round(v) for v in _scaled(rgb, brightness)), _clamp(alpha))
    return cells


def bungee(state, brightness=1.):
    """Left arc = bass, center = mids, right arc = treble, each in its palette color."""
    cells = {}
    colors = state['colors']
    for col, value in enumerate((state['bass'], state['mid'], state['treble'])):
        rgb = _scaled(_mix(colors[col], WHITE, .3 * state['pulse'] * (col == 0)), brightness)
        for r in range(BUNGEE_ROWS):
            cells[(r, col)] = (*(round(v) for v in rgb), _clamp(.15 + .85 * value))
    return cells


def apply_keys(pixels, cells):
    """Blend key cells over the 6x22 frame in place."""
    for (r, c), (*rgb, alpha) in cells.items():
        if 0 <= r < len(pixels) and 0 <= c < len(pixels[r]):
            alpha = _clamp(alpha)
            pixels[r][c] = tuple(round(b + (f - b) * alpha) for b, f in zip(pixels[r][c], rgb))
    return pixels
