"""Extended keyboard frame for CHROMA_CUSTOM2 (Huntsman Elite underglow / wrist rest).

ABI (Razer RzChromaSDKTypes.h, Keyboard::v2):
    EFFECT_TYPE CHROMA_CUSTOM2 = 9   "Custom effects with keys using 8x24 grid"
    struct CUSTOM_EFFECT_TYPE { RZCOLOR Color[8][24]; RZCOLOR Key[6][22]; }

Key colors carrying KEY_FLAG override the Color grid at that key, so the 6x22
game frame keeps its exact key placement. Only the non-key LEDs (underglow ring
and wrist rest) read the Color grid. Razer does not document which Color cells
those are; the installed Windows matrix puts them on the left/right columns and
the top/bottom rows, so every effect here is a spatial field over the whole grid
(left-to-right = column, bottom = row 7) and lands correctly wherever the LEDs are.
Physical placement still needs the user's eyes.
"""
ROWS, COLS = 8, 24
KEY_ROWS, KEY_COLS = 6, 22
EFFECT_TYPE = 9
KEY_FLAG = 0x01000000
BUFFER_LENGTH = ROWS*COLS + KEY_ROWS*KEY_COLS


def rgb_int(rgb):
    r, g, b = rgb
    return int(r) | int(g) << 8 | int(b) << 16


def ambient(keys):
    """Spread the 6x22 frame onto 8x24 so the underglow follows the scene.

    Inner cells mirror the keys at offset (1,1). Border cells take the brighter
    of the nearest key and a lifted column average, at 80%, so a dark bottom
    key row does not leave the wrist rest black while the frame is lit.
    """
    means = [tuple(sum(keys[r][c][i] for r in range(KEY_ROWS))/KEY_ROWS for i in range(3))
             for c in range(KEY_COLS)]
    grid = []
    for r in range(ROWS):
        row = []
        for c in range(COLS):
            kr, kc = min(max(r-1, 0), KEY_ROWS-1), min(max(c-1, 0), KEY_COLS-1)
            near = keys[kr][kc]
            if 1 <= r <= KEY_ROWS and 1 <= c <= KEY_COLS:
                row.append(tuple(near))
            else:
                row.append(tuple(round(.8*max(a, min(255, b*1.5))) for a, b in zip(near, means[kc])))
        grid.append(row)
    return grid


def compose(keys, glow=None):
    """Ambient grid with an effect overlay drawn on top.

    Overlay cells are {(row, col): (r, g, b)} to replace the cell, or
    {(row, col): (r, g, b, alpha)} to blend over the ambient color.
    """
    grid = ambient(keys)
    for (r, c), value in (glow or {}).items():
        if not (0 <= r < ROWS and 0 <= c < COLS):
            continue
        if len(value) == 4:
            *rgb, alpha = value
            alpha = max(0., min(1., alpha))
            grid[r][c] = tuple(round(b + (f - b)*alpha) for b, f in zip(grid[r][c], rgb))
        else:
            grid[r][c] = tuple(value)
    return grid


def buffer(keys, grid):
    """Flatten into the C struct order: Color[8][24] then flagged Key[6][22]."""
    values = [rgb_int(grid[r][c]) for r in range(ROWS) for c in range(COLS)]
    values += [rgb_int(keys[r][c]) | KEY_FLAG for r in range(KEY_ROWS) for c in range(KEY_COLS)]
    return values
