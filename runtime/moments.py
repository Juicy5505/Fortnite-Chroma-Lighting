"""Match-moment cues for the underglow, wrist rest, mouse and Bungee (0.2.26).

Each cue is driven by a gameplay event the controller already records in
``gameplay.history`` (HUD notices, HUD health / shield / magazine changes) or by
the current consumable action. Nothing here reads game memory. Renderers return
{(row, col): (r, g, b, alpha)} cells: underglow cells on the 8x24 Color grid,
mouse cells on 9x7 (row 0 front), Bungee cells on 5x3 (col 0 left arc).

Cues (layered by glow.Glow.frame):
- Victory Royale: 12 s of fireworks bursting around the ring, a slow gold and
  rainbow swirl, and the mouse and Bungee twinkling gold.
- Knocked down: a red siren, two arcs rotating around the ring.
- Eliminated (you): the ring turns red and drains toward the wrist-rest centre;
  the mouse and Bungee fade out with it.
- Reboot: mint light rising from the wrist rest to the top edge.
- Healing / shields: the wrist rest fills left to right in the item colour over
  its use time, with a soft matching tint rising behind it; a white glint
  finishes the bar.
- Reload: a glint crosses a full wrist-rest magazine in the weapon's rarity.
- Health damage: a red vignette on the ring that fades in about half a second.
- Shield hit: a blue ripple spreading from the centre of the grid.
"""
from __future__ import annotations
import colorsys
import math

from effects import HUD_HEALTH, HUD_SHIELD, RARITY_HUES, rarity_rgb
from music import RING, ROWS, COLS, WRIST, CENTER, MOUSE_ROWS, MOUSE_COLS, \
    BUNGEE_ROWS, BUNGEE_COLS, WHITE, put, _clamp, _mix, _scaled, _noise

GOLD = (255, 190, 40)
RED = (255, 18, 12)
MINT = (60, 255, 170)
SHIELD_BLUE = HUD_SHIELD
METER_SECONDS = 1.2

VICTORY_SECONDS = 12.
VICTORY_BURST_EVERY = .45     # A new firework about twice a second.
VICTORY_BURST_LIFE = .9
DOWNED_SECONDS = 2.
SIREN_PERIOD = 1.1            # One lap of the siren arcs.
ELIMINATED_SECONDS = 3.
REBOOT_SECONDS = 2.
RELOAD_SECONDS = .7
RELOAD_SEGMENTS = 8
DAMAGE_SECONDS = .55
SHIELD_HIT_SECONDS = .5
HEAL_GLINT = .35              # The white finish glint after the bar fills.

# Consumable use times and colours. Times match the keyboard effects in
# effects.EFFECTS; colours are chosen so shields read blue and heals read green.
CONSUMABLE_CUES = {
    'mini': (2.5, (60, 200, 255)),
    'big': (5.5, (30, 90, 255)),
    'slurp': (8., (40, 255, 200)),
    'splash': (1., (40, 230, 230)),
    'chug': (10., (20, 220, 210)),
    'bandage': (3.5, (255, 235, 210)),
    'medkit': (10., (70, 255, 90)),
    'medmist': (5., (120, 255, 140)),
    'food': (1.5, (255, 170, 120)),
}

def rarity_color(rarity):
    if rarity in RARITY_HUES and rarity != 'common':
        return rarity_rgb(rarity, 1., 1.)
    return (230, 230, 230)


def _rainbow(t):
    return tuple(round(v * 255) for v in colorsys.hsv_to_rgb(t % 1., 1., 1.))


def _ring_distance(i, j):
    n = len(RING)
    return min((i - j) % n, (j - i) % n)


# ----------------------------------------------------------------- underglow

REBOOT_PROMPT = (237, 255, 255)


def reboot_beacon(age, brightness=1.):
    """Two outward pulses along the wrist rest while the reboot prompt is visible."""
    cells = {}
    phase = age % 2.4
    for column in range(COLS):
        distance = abs(column - CENTER) / CENTER
        strength = max(max(0., 1 - abs(phase - start - .75 * distance) / .17)
                       for start in (.12, .52))
        put(cells, (WRIST, column), _scaled(REBOOT_PROMPT, brightness), .08 + .92 * strength)
    return cells


def victory(age, brightness=1.):
    """Fireworks around the ring over a slow gold/rainbow swirl."""
    if not 0 <= age < VICTORY_SECONDS:
        return {}
    cells = {}
    fade = min(1., (VICTORY_SECONDS - age) / 1.5)
    n = len(RING)
    for i, cell in enumerate(RING):
        # A clean gold shimmer underneath; the colour comes from the fireworks.
        sheen = .5 + .5 * math.sin(age * 5 - i * .45)
        put(cells, cell, _scaled(_mix(GOLD, WHITE, .35 * sheen), brightness), (.25 + .25 * sheen) * fade)
    first = int(max(0., age - VICTORY_BURST_LIFE) / VICTORY_BURST_EVERY)
    for k in range(first, int(age / VICTORY_BURST_EVERY) + 1):
        born = k * VICTORY_BURST_EVERY
        life = age - born
        if not 0 <= life < VICTORY_BURST_LIFE:
            continue
        origin = int(_noise(k, 1.) * n)
        color = _mix(WHITE, _rainbow(_noise(k, 2.)), min(1., life * 5))
        radius = life / VICTORY_BURST_LIFE * 7
        level = (1 - life / VICTORY_BURST_LIFE) ** 1.3 * fade
        for i, cell in enumerate(RING):
            d = _ring_distance(i, origin)
            put(cells, cell, _scaled(color, brightness), max(0., 1 - abs(d - radius) / 1.6) * level)
        put(cells, RING[origin], _scaled(WHITE, brightness), max(0., 1 - life * 4) * fade)
    return cells


def siren(age, brightness=1.):
    """Knocked down: two opposed red arcs rotating around the ring."""
    if not 0 <= age < DOWNED_SECONDS:
        return {}
    cells = {}
    n = len(RING)
    head = (age / SIREN_PERIOD) * n
    fade = min(1., (DOWNED_SECONDS - age) / .4)
    for i, cell in enumerate(RING):
        d = min(_ring_distance(i, int(head) % n), _ring_distance(i, int(head + n / 2) % n))
        put(cells, cell, _scaled(RED, brightness), max(.12, 1 - d / 6) * fade)
    return cells


def drain(age, brightness=1.):
    """Eliminated: red everywhere on the ring, draining to the wrist-rest centre."""
    if not 0 <= age < ELIMINATED_SECONDS:
        return {}
    cells = {}
    t = age / ELIMINATED_SECONDS
    reach = (1 - t) * (len(RING) / 2 + 1)          # Ring cells still lit on each side.
    origin = RING.index((WRIST, COLS // 2))
    for i, cell in enumerate(RING):
        d = _ring_distance(i, origin)
        level = _clamp(reach - d) * (1 - t) ** .6
        put(cells, cell, _scaled(RED, brightness), level)
    return cells


def reboot_rise(age, brightness=1.):
    """Reboot: mint light rising from the wrist rest to the top edge."""
    if not 0 <= age < REBOOT_SECONDS:
        return {}
    cells = {}
    front = (1 - age / REBOOT_SECONDS * 1.2) * (ROWS - 1)
    fade = min(1., (REBOOT_SECONDS - age) / .4)
    for r in range(ROWS):
        level = max(0., 1 - abs(r - front) / 1.5) * fade
        if level:
            for c in range(COLS):
                put(cells, (r, c), _scaled(MINT, brightness), level * .8)
    return cells


def heal_bar(mode, age, brightness=1.):
    """Consumable progress across the wrist rest, plus a rising tint behind it."""
    if mode not in CONSUMABLE_CUES or age < 0:
        return {}
    seconds, rgb = CONSUMABLE_CUES[mode]
    progress = _clamp(age / seconds)
    cells = {}
    if age < seconds:
        filled = progress * COLS
        for c in range(COLS):
            level = _clamp(filled - c)
            put(cells, (WRIST, c), _scaled(rgb, brightness), .15 + .75 * level)
        head = min(COLS - 1, int(filled))
        put(cells, (WRIST, head), _scaled(_mix(rgb, WHITE, .5), brightness), .9)
        rise = progress * (ROWS - 2)
        for r in range(ROWS - 1):
            level = _clamp(rise - (ROWS - 2 - r)) * .22
            if level:
                for c in range(COLS):
                    put(cells, (r, c), _scaled(rgb, brightness), level)
    elif age < seconds + HEAL_GLINT:
        glint = 1 - (age - seconds) / HEAL_GLINT
        for c in range(COLS):
            put(cells, (WRIST, c), _scaled(_mix(rgb, WHITE, glint), brightness), .9 * glint)
    return cells


def reload_bar(age, rarity, brightness=1.):
    """The confirmed magazine lights immediately, then a glint crosses the segments."""
    if not 0 <= age < RELOAD_SECONDS:
        return {}
    cells = {}
    rgb = _scaled(rarity_color(rarity), brightness)
    width = COLS / RELOAD_SEGMENTS
    head = age / RELOAD_SECONDS * RELOAD_SEGMENTS
    fade = min(1., (RELOAD_SECONDS - age) / (RELOAD_SECONDS * .3))
    for c in range(COLS):
        segment = int(c / width)
        gap = (c + 1) % round(width) == 0          # A dark notch between segments.
        glint = max(0., 1 - abs(segment - head))
        level = (.68 + .30 * glint) * fade * (.25 if gap else 1.)
        put(cells, (WRIST, c), rgb, level)
    return cells


def impact_meter(age, mode, change, brightness):
    """Hold the remaining HUD bar while the lost portion recedes toward its edge."""
    if not 0 <= age < METER_SECONDS or not change:
        return {}
    before, after = change
    if not 0 <= after < before <= 100:
        return {}
    rgb = HUD_HEALTH if mode == 'damage' else HUD_SHIELD
    remaining = COLS * after / 100
    trail = remaining + COLS * (before - after) / 100 * max(0., 1 - age / .45)
    fade = min(1., (METER_SECONDS - age) / .35)
    cells = {}
    for col in range(COLS):
        filled = _clamp(remaining - col)
        lost = _clamp(trail - col) - filled
        put(cells, (WRIST, col), _scaled(rgb, brightness), .85 * fade * filled)
        if lost > 0:
            put(cells, (WRIST, col), _scaled(_mix(rgb, WHITE, .65), brightness), fade * lost)
    return cells


def vignette(age, brightness=1., rgb=RED, seconds=DAMAGE_SECONDS):
    """Health damage: the whole ring flashes and fades."""
    if not 0 <= age < seconds:
        return {}
    cells = {}
    level = (1 - age / seconds) ** 1.5 * .85
    for cell in RING:
        put(cells, cell, _scaled(rgb, brightness), level)
    return cells


def shield_ripple(age, brightness=1.):
    """Shield hit: one blue ring spreading from the centre of the grid."""
    if not 0 <= age < SHIELD_HIT_SECONDS:
        return {}
    cells = {}
    radius = age / SHIELD_HIT_SECONDS * 13
    fade = 1 - age / SHIELD_HIT_SECONDS
    cy = (ROWS - 1) / 2
    for r in range(ROWS):
        for c in range(COLS):
            d = math.hypot((c - CENTER) * .55, (r - cy) * 1.4)
            level = min(1., max(0., 1 - abs(d - radius * .55) / 1.4) * fade * 1.3)
            if level:
                put(cells, (r, c), _scaled(SHIELD_BLUE, brightness), level)
    return cells


# ---------------------------------------------------------------- peripherals

def victory_mouse(age, brightness=1.):
    if not 0 <= age < VICTORY_SECONDS:
        return {}
    fade = min(1., (VICTORY_SECONDS - age) / 1.5)
    cells = {}
    for r in range(MOUSE_ROWS):
        for c in range(MOUSE_COLS):
            twinkle = _noise(r * 7 + c, math.floor(age * 8))
            rgb = WHITE if twinkle > .9 else _mix(GOLD, _rainbow(age * .2 + r / MOUSE_ROWS), .35)
            cells[(r, c)] = (*(round(v) for v in _scaled(rgb, brightness)), .9 * fade)
    return cells


def victory_bungee(age, brightness=1.):
    if not 0 <= age < VICTORY_SECONDS:
        return {}
    fade = min(1., (VICTORY_SECONDS - age) / 1.5)
    return {(r, c): (*(round(v) for v in _scaled(_rainbow(age * .3 + c / 3), brightness)), .9 * fade)
            for r in range(BUNGEE_ROWS) for c in range(BUNGEE_COLS)}


def fade_out(age, seconds, rgb, rows, cols, brightness=1.):
    """A device-wide colour that fades to dark (eliminated, downed)."""
    if not 0 <= age < seconds:
        return {}
    level = (1 - age / seconds) ** .8
    value = (*(round(v) for v in _scaled(rgb, brightness)), level)
    return {(r, c): value for r in range(rows) for c in range(cols)}


def latest_event(history, mode):
    """(at, entry) of the most recent history entry with this mode, or (None, None)."""
    best = None
    for entry in history or ():
        if entry.get('mode') == mode and (best is None or entry['at'] >= best['at']):
            best = entry
    return (best['at'], best) if best else (None, None)


def frame(now, history=(), action=None, brightness=1.):
    """All moment cues for one tick.

    ``action`` is (mode, started) for the current gameplay action, or None.
    Returns {'below': cells, 'above': cells, 'mouse': cells, 'bungee': cells}.
    'below' cues (heal bar, reload, shield ripple) sit over the heartbeat and
    under the shield split; 'above' cues (damage, downed, eliminated, reboot, victory) sit
    on top of everything except the follow-through flash.
    """
    below, above, mouse, bungee = {}, {}, {}, {}

    def layer(target, extra):
        for cell, (*rgb, alpha) in extra.items():
            put(target, cell, rgb, alpha)

    if action and action[0] in CONSUMABLE_CUES:
        layer(below, heal_bar(action[0], now - action[1], brightness))
    at, entry = latest_event(history, 'reload')
    if at is not None:
        layer(below, reload_bar(now - at, entry.get('rarity'), brightness))
    at, _ = latest_event(history, 'shield_hit')
    if at is not None:
        layer(below, shield_ripple(now - at, brightness))
    at, _ = latest_event(history, 'damage')
    if at is not None:
        layer(above, vignette(now - at, brightness))
    hits = (entry for entry in history or () if entry.get('mode') in ('damage', 'shield_hit', 'shield_break'))
    hit = max(hits, key=lambda entry: entry['at'], default=None)
    if hit:
        layer(above, impact_meter(now - hit['at'], hit['mode'], hit.get('stat_change'), brightness))
    at, _ = latest_event(history, 'downed')
    if at is not None:
        layer(above, siren(now - at, brightness))
        mouse.update(fade_out(now - at, DOWNED_SECONDS, RED, MOUSE_ROWS, MOUSE_COLS, brightness))
        bungee.update(fade_out(now - at, DOWNED_SECONDS, RED, BUNGEE_ROWS, BUNGEE_COLS, brightness))
    at, _ = latest_event(history, 'reboot')
    if at is not None:
        layer(above, reboot_rise(now - at, brightness))
    at, _ = latest_event(history, 'eliminated')
    if at is not None:
        layer(above, drain(now - at, brightness))
        mouse.update(fade_out(now - at, ELIMINATED_SECONDS, RED, MOUSE_ROWS, MOUSE_COLS, brightness))
        bungee.update(fade_out(now - at, ELIMINATED_SECONDS, RED, BUNGEE_ROWS, BUNGEE_COLS, brightness))
    at, _ = latest_event(history, 'victory')
    if at is not None:
        layer(above, victory(now - at, brightness))
        mouse.update(victory_mouse(now - at, brightness))
        bungee.update(victory_bungee(now - at, brightness))
    rnd = lambda cells: {k: (*(round(x) for x in v[:3]), v[3]) for k, v in cells.items()}
    return {'below': rnd(below), 'above': rnd(above), 'mouse': mouse, 'bungee': bungee}
