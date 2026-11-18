"""Numpad-only build previews, edit masks and evidence-gated placement shimmer."""
import json
import math
from pathlib import Path

MAP = json.loads((Path(__file__).resolve().parents[1]/'workshop/build-keypad-map.json').read_text())
KEYS = {k['id']:(k['sdk_row'],k['sdk_column']) for k in MAP['keys']}
SHAPES = {s['id']:s for s in MAP['shapes']}
BLUE = tuple(bytes.fromhex(MAP['blueprint'][1:]))
MATERIALS = {k:tuple(bytes.fromhex(v[1:])) for k,v in MAP['materials'].items()}
EDIT_GROUPS = {
    3: tuple((f'NUMPAD{k}',) for k in (7,8,9,4,5,6,1,2,3)),
    2: (('NUMPAD7','NUMPAD8','NUMPAD4'), ('NUMPAD9','NUMPAD_ADD','NUMPAD6'),
        ('NUMPAD1','NUMPAD0','NUMPAD2'), ('NUMPAD3','NUMPAD_DECIMAL','NUMPAD_ENTER')),
}


def shape_keys(piece):
    shape = SHAPES.get(piece)
    return frozenset(shape['outline']+shape['interior']) if shape else frozenset()


def color(rgb, scale):
    return tuple(round(max(0,min(255,c*scale))) for c in rgb)


class BuildPad:
    def __init__(self):
        self.piece = None
        self.last_piece = None
        self.active = False
        self.editing = False
        self.edit_wait = 0.
        self.cells = ()
        self.grid = 0
        self.edit_vote = None
        self.edit_votes = 0
        self.resource_vote = None
        self.resource_votes = 0
        self.resources = ()
        self.pending = []
        self.placed = None
        self.last_sequence = None
        self.last_observed = -1.
        self.last_place_input = -100.
        self.evidence = 'waiting for fresh match HUD'

    def clear(self):
        self.__init__()

    def tick(self, now, hud, *, enabled, blocked=False, moves=frozenset(),
             click=False, equip=False, switch=False):
        live = enabled and not blocked and hud.in_match and not hud.menu and 0 <= now-hud.observed <= 1.8
        if not live:
            self.clear()
            return
        # Spectators can mirror a visible edit panel, but camera controls cannot
        # imply the spectated player's held piece or placement.
        if hud.spectating:
            self.active = False
            self.piece = self.last_piece = None
            self.pending.clear()
            self.placed = None
        else:
            if equip or switch:
                self.active = False
                self.piece = None
                self.edit_wait = 0.
            pieces = [p for p in SHAPES if 'build_'+p in moves]
            if len(pieces) == 1:
                self.piece = self.last_piece = pieces[0]
                self.active = True
            elif len(pieces) > 1 or ('build' in moves and not pieces):
                # A trap or conflicting piece keys must not reuse a prior shape.
                self.piece = None
                self.active = False
            elif 'build_toggle' in moves:
                self.active = not self.active and self.last_piece is not None
                self.piece = self.last_piece if self.active else None
            if 'edit' in moves:
                self.edit_wait = now+.8
                self.placed = None
                self.pending.clear()
        if hud.sequence != self.last_sequence and hud.observed > self.last_observed:
            self.last_sequence, self.last_observed = hud.sequence, hud.observed
            self.editing = hud.edit_mode
            valid = (hud.edit_grid in EDIT_GROUPS and len(hud.edit_cells) == hud.edit_grid**2
                     and hud.edit_confidence >= .70)
            vote = (hud.edit_grid,tuple(hud.edit_cells)) if hud.edit_mode and valid else None
            self.edit_votes = self.edit_votes+1 if vote == self.edit_vote and vote else (1 if vote else 0)
            self.edit_vote = vote
            self.grid, self.cells = vote if vote and self.edit_votes >= 2 else (0,())
            if hud.edit_mode:
                self.edit_wait = 0.
                self.pending.clear()
                self.placed = None
            if not hud.spectating:
                self.observe_resources(hud.resources, hud.observed, now)
        if self.editing or now < self.edit_wait:
            self.evidence = 'visible edit panel; two-frame cell agreement' if self.cells else 'edit panel pending or cells uncertain'
            return
        if self.active and click and not hud.spectating and now-self.last_place_input >= .15:
            self.pending.append((now,self.piece,shape_keys(self.piece)))
            self.last_place_input = now
        self.pending = [p for p in self.pending if now-p[0] < 2.5]
        if self.placed and now-self.placed['at'] >= .95:
            self.placed = None
        self.evidence = ('resource decrease + place input' if self.placed else
                         'held piece from local build binding' if self.active else 'no known held build')

    def observe_resources(self, counts, observed, now):
        if len(counts) != 3 or any(type(v) is not int or not 0 <= v <= 999 for v in counts):
            self.resource_vote = None
            self.resource_votes = 0
            self.resources = ()
            return
        counts = tuple(counts)
        self.resource_votes = self.resource_votes+1 if counts == self.resource_vote else 1
        self.resource_vote = counts
        if self.resource_votes < 2:
            return
        previous = self.resources
        self.resources = counts
        if not previous or previous == counts or self.editing:
            return
        delta = tuple(a-b for a,b in zip(previous,counts))
        changed = [i for i,d in enumerate(delta) if d]
        if len(changed) != 1 or delta[changed[0]] not in (10,20,30,40,50):
            return
        candidates = [p for p in self.pending if 0 <= observed-p[0] <= 1.8 and p[1] and p[2]]
        if not candidates or len({(p[1],p[2]) for p in candidates}) != 1:
            return
        _,piece,keys = candidates[-1]
        self.placed = dict(at=now,piece=piece,keys=keys,material=('wood','brick','metal')[changed[0]])
        self.pending.clear()

    def overlay(self, now, brightness=1.):
        editing = self.editing or now < self.edit_wait
        if not (editing or self.active or self.placed):
            return {}
        # Mask the entire numpad so the silhouette/cut cells remain legible.
        # Only shape keys receive any light or shimmer. Other keyboard zones
        # (including hotbar 1-5) are not in this overlay.
        out = {coord:(0,0,0) for coord in KEYS.values()}
        if editing:
            if self.grid and self.cells:
                for keep,group in zip(self.cells,EDIT_GROUPS[self.grid]):
                    if keep is True:
                        for key in group:
                            out[KEYS[key]] = color(BLUE,brightness)
            return out
        if self.placed:
            elapsed = max(0,now-self.placed['at'])
            if elapsed < .95:
                material = MATERIALS[self.placed['material']]
                progress = elapsed/.95
                for key in self.placed['keys']:
                    row,col = KEYS[key]
                    height = (5-row)/4
                    filled = progress >= height*.70
                    rgb = material if filled else BLUE
                    intensity = .72 if filled else .35
                    # Stagger glints across only the saved placed silhouette.
                    phase = (elapsed*7+row*.43+col*.17)%1
                    if filled and phase < .16:
                        rgb = tuple(round(c*.55+255*.45) for c in material)
                        intensity = 1.
                    out[(row,col)] = color(rgb,intensity*brightness)
                return out
        shape = SHAPES.get(self.piece) if self.active else None
        if shape:
            for key in shape['outline']:
                out[KEYS[key]] = color(BLUE,brightness)
            for key in shape['interior']:
                out[KEYS[key]] = color(BLUE,.26*brightness)
        return out

    def snapshot(self):
        return dict(piece=self.piece,active=self.active,editing=self.editing,
                    edit_grid=self.grid,edit_cells=self.cells,edit_votes=self.edit_votes,
                    resources=self.resources,pending_places=len(self.pending),
                    placement=({k:v for k,v in self.placed.items() if k != 'keys'} if self.placed else None),
                    evidence=self.evidence,screen_calibrated=False)
