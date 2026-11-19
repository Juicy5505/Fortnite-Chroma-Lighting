"""Numpad-only build previews, edit masks and evidence-gated placement shimmer."""
import json
import math
from pathlib import Path

MAP = json.loads((Path(__file__).resolve().parents[1]/'workshop/build-keypad-map.json').read_text())
KEYS = {k['id']:(k['sdk_row'],k['sdk_column']) for k in MAP['keys']}
SHAPES = {s['id']:s for s in MAP['shapes']}
BLUE = tuple(bytes.fromhex(MAP['blueprint'][1:]))
MATERIALS = {k:tuple(bytes.fromhex(v[1:])) for k,v in MAP['materials'].items()}
PLACEMENT_SECONDS = .95
SCAN_SECONDS = 1.6     # Held blueprint: one interior scanline pass along the build path.
ECHO_SECONDS = .22     # Place-tap echo: brief interior pulse when the place input lands.
COMBO_GAP = 1.6        # Confirmed placements this close together extend a combo.
COMBO_HOLD = 1.4       # Wrist-rest combo meter holds, then fades over COMBO_FADE.
COMBO_FADE = .4
COMBO_FULL = 5
SWEEP_SECONDS = .6     # Underglow material sweep, left to right, on confirmed placement.
UNDERGLOW_ROWS, UNDERGLOW_COLS = 8, 24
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


def construction_stage(piece, row, col):
    """Position along the construction path, from the first key to the last."""
    height = (5-row)/4
    if piece == 'floor':
        return (col-18)/2  # 4 across the center panels to 6.
    if piece == 'cone':
        return (4-row)*.4 + (1-abs(col-19))*.2  # Base corners to the peak.
    if piece == 'stair':
        return .5*(height + (col-18)/3)
    return height  # Wall courses rise across the full rectangle.


def stage_span(piece):
    stages = [construction_stage(piece,*KEYS[k]) for k in shape_keys(piece)]
    return (min(stages), max(stages)) if stages else (0., 1.)


def mix(a, b, t):
    return tuple(round(x+(y-x)*t) for x,y in zip(a,b))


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
        self.cell_votes = ()
        self.resource_vote = None
        self.resource_votes = 0
        self.resource_first_observed = None
        self.resources = ()
        self.pending = []
        self.placed = None
        self.last_sequence = None
        self.last_observed = -1.
        self.last_place_input = -100.
        self.placements = []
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
            self.observe_edit(hud)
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
        if self.placed and now-self.placed['at'] >= PLACEMENT_SECONDS:
            self.placed = None
        self.evidence = ('resource decrease + place input' if self.placed else
                         'held piece from local build binding' if self.active else 'no known held build')

    def observe_edit(self, hud):
        """Confirm each cell independently; changed/occluded cells go dark now.

        One uncertain cell must not erase the other eight confirmed cells.
        Call only once per distinct, increasing capture timestamp.
        """
        valid = (hud.edit_mode and hud.edit_grid in EDIT_GROUPS
                 and len(hud.edit_cells) == hud.edit_grid**2
                 and hud.edit_confidence >= .70
                 and all(v is None or type(v) is bool for v in hud.edit_cells))
        vote = (hud.edit_grid,tuple(hud.edit_cells)) if valid else None
        previous = self.edit_vote
        self.edit_votes = self.edit_votes+1 if vote and vote == previous else (1 if vote else 0)
        self.edit_vote = vote
        if vote is None:
            self.grid, self.cells, self.cell_votes = 0,(),()
            return
        same_grid = previous is not None and previous[0] == vote[0]
        prior = self.cell_votes if same_grid else (0,)*len(vote[1])
        self.cell_votes = tuple(0 if value is None else
                                min(2,prior[i]+1) if same_grid and value is previous[1][i] else 1
                                for i,value in enumerate(vote[1]))
        cells = tuple(value if count >= 2 else None for value,count in zip(vote[1],self.cell_votes))
        self.grid, self.cells = (vote[0],cells) if any(v is not None for v in cells) else (0,())

    def observe_resources(self, counts, observed, now):
        if len(counts) != 3 or any(type(v) is not int or not 0 <= v <= 999 for v in counts):
            self.resource_vote = None
            self.resource_votes = 0
            self.resource_first_observed = None
            self.resources = ()
            return
        counts = tuple(counts)
        if counts == self.resource_vote:
            self.resource_votes = min(2,self.resource_votes+1)
        else:
            self.resource_votes = 1
            self.resource_first_observed = observed
        self.resource_vote = counts
        if self.resource_votes < 2:
            return
        previous = self.resources
        self.resources = counts
        if previous == counts:
            return
        first = self.resource_first_observed
        # A second matching capture confirms the count, not the timing of the
        # deduction. Only an input BEFORE the first lower capture can support it.
        candidates = [p for p in self.pending if 0 < first-p[0] <= 1.8 and p[1] and p[2]]
        # Retire inputs belonging to this count transition even if it is rejected.
        # Later inputs can still support the next separate deduction (turbo build).
        self.pending = [p for p in self.pending if p[0] > first]
        if not previous or self.editing or not 0 <= now-first <= 1.8:
            return
        delta = tuple(a-b for a,b in zip(previous,counts))
        changed = [i for i,d in enumerate(delta) if d]
        if len(changed) != 1 or delta[changed[0]] not in (10,20,30,40,50):
            return
        if not candidates or len({(p[1],p[2]) for p in candidates}) != 1:
            return
        input_at,piece,keys = candidates[-1]
        self.placed = dict(at=now,piece=piece,keys=keys,material=('wood','brick','metal')[changed[0]],
                           input_at=input_at,capture_at=first,confirmed_at=observed)
        self.placements = [p for p in self.placements if now-p[0] <= COMBO_GAP*COMBO_FULL][-COMBO_FULL*2:]
        self.placements.append((now,self.placed['material']))

    def combo(self, now):
        """Length of the chain of confirmed placements ending at the latest one."""
        chain, later = 0, None
        for at,_ in reversed(self.placements):
            if at > now or (later is not None and later-at > COMBO_GAP):
                break
            chain, later = chain+1, at
        return chain

    def held_pixels(self, piece, now, brightness=1.):
        """Blueprint: exact outline, interior with a slow scanline and place-tap echo."""
        shape = SHAPES[piece]
        low, high = stage_span(piece)
        sweep = (now % SCAN_SECONDS)/SCAN_SECONDS*1.5-.25
        since = now-self.last_place_input
        echo = .34*max(0., 1-since/ECHO_SECONDS) if 0 <= since else 0.
        out = {KEYS[key]:color(BLUE,brightness) for key in shape['outline']}
        for key in shape['interior']:
            row,col = KEYS[key]
            s = (construction_stage(piece,row,col)-low)/((high-low) or 1)
            scan = max(0., 1-abs(sweep-s)/.22)
            out[(row,col)] = color(BLUE,min(.9,.26+.2*scan+echo)*brightness)
        return out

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
            if elapsed < PLACEMENT_SECONDS:
                kind = self.placed['material']
                material = MATERIALS[kind]
                piece = self.placed['piece']
                progress = elapsed/PLACEMENT_SECONDS
                # Only blend to a blueprint that the player is still holding.
                blend = max(0., (progress-.80)/.20) if self.active and self.piece == piece else 0.
                held = self.held_pixels(piece,now,brightness) if blend else {}
                # Lock-in: filled keys flash toward white just before the hand-off.
                lock = math.sin(math.pi*(progress-.70)/.10) if .70 < progress < .80 else 0.
                for key in self.placed['keys']:
                    row,col = KEYS[key]
                    height = (5-row)/4
                    x = (col-18)/3
                    stagger = (x*.12 if kind == 'wood' else
                               ((row+col)%2)*.06 if kind == 'brick' else
                               (height+x)*.07)
                    threshold = construction_stage(piece,row,col)*.56 + stagger
                    filled = progress >= threshold
                    rgb = material if filled else BLUE
                    intensity = .72 if filled else .35
                    phase = ((progress*3.5-height+x*.24)%1 if kind == 'wood' else
                             (progress*4+row*.33+(col%2)*.12)%1 if kind == 'brick' else
                             (progress*2.8-height*.7-x*.65)%1)
                    # Glints soften at the end instead of blinking off at full white.
                    glint = max(0,1-phase/.18)*min(1,(1-progress)*5) if filled else 0
                    if glint:
                        rgb = tuple(round(c*(1-.45*glint)+255*.45*glint) for c in material)
                        intensity += .28*glint
                    if filled and lock:
                        rgb = mix(rgb,(255,255,255),.4*lock)
                        intensity += .2*lock
                    lit = color(rgb,intensity*brightness)
                    if blend:
                        # Hand off to the live (animated) blueprint, not a frozen frame.
                        lit = mix(lit,held[(row,col)],blend)
                    out[(row,col)] = lit
                return out
        if self.active and self.piece in SHAPES:
            out.update(self.held_pixels(self.piece,now,brightness))
        return out

    def underglow(self, now, brightness=1.):
        """8x24 Color-grid cells for the Huntsman underglow ring / wrist rest.

        A confirmed placement sweeps its material left to right through every
        column. Chained placements fill a material meter along the bottom row
        (wrist-rest side) that holds briefly and then fades. Key LEDs, including
        the numpad, are untouched: the flagged key layer overrides this grid.
        """
        if not self.placements or brightness <= 0:
            return {}
        last_at, material = self.placements[-1]
        idle = now-last_at
        if idle < 0:
            return {}
        out = {}
        combo = self.combo(now)
        if combo >= 2 and idle < COMBO_HOLD+COMBO_FADE:
            fade = 1. if idle <= COMBO_HOLD else 1-(idle-COMBO_HOLD)/COMBO_FADE
            fill = min(1., combo/COMBO_FULL)*UNDERGLOW_COLS
            full = combo >= COMBO_FULL
            rgb = mix(MATERIALS[material],(255,255,255),.35) if full else MATERIALS[material]
            pulse = .85+.15*math.sin(now*12) if full else .8
            for c in range(UNDERGLOW_COLS):
                level = max(0., min(1., fill-c))
                if level:
                    out[(UNDERGLOW_ROWS-1,c)] = color(rgb,level*pulse*fade*brightness)
        if idle < SWEEP_SECONDS:
            head = idle/SWEEP_SECONDS*(UNDERGLOW_COLS+6)-3
            for c in range(UNDERGLOW_COLS):
                d = head-c
                # Bright head three columns wide, with a short fading ember trail.
                level = max(0., 1-abs(d)/3) if d <= 3 else .25*max(0., 1-(d-3)/8)
                if level <= 0:
                    continue
                rgb = color(mix(MATERIALS[material],(255,255,255),.25*max(0., 1-abs(d))),level*brightness)
                for r in range(UNDERGLOW_ROWS):
                    prior = out.get((r,c),(0,0,0))
                    out[(r,c)] = tuple(max(a,b) for a,b in zip(prior,rgb))
        return out

    def snapshot(self):
        return dict(piece=self.piece,active=self.active,editing=self.editing,
                    edit_grid=self.grid,edit_cells=self.cells,edit_votes=self.edit_votes,
                    edit_cell_votes=self.cell_votes,
                    resources=self.resources,resource_votes=self.resource_votes,
                    resource_first_observed=self.resource_first_observed,pending_places=len(self.pending),
                    placement=({k:v for k,v in self.placed.items() if k != 'keys'} if self.placed else None),
                    combo=self.combo(self.placements[-1][0]) if self.placements else 0,
                    evidence=self.evidence,screen_calibrated=False)
