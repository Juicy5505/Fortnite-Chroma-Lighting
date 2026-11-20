"""Event policy independent of capture and Chroma. Unknown HUD state stays unknown."""
from dataclasses import dataclass, asdict
import time
from effects import EFFECTS

EFFECT_SECONDS = {mode:effect.duration for mode,effect in EFFECTS.items()}

CONSUMABLES = frozenset(('mini','big','slurp','splash','chug','medkit','medmist','bandage','food'))
RARITIES = ('common','uncommon','rare','epic','legendary','mythic','exotic')
WEAPON_CLASSES = frozenset(('rifle','shotgun','smg','pistol','sniper','explosive'))
# Automatic classes repeat while the trigger is held (seconds between flashes).
AUTO_CADENCE = {'rifle':.2,'smg':.13}
BUILD_IDLE = 10.  # build mode is forgotten after this long without build input
SLOT_MEMORY = 45.  # quickbar rarities are forgotten after this long without a visible quickbar
EMOTE_MAX = 90.    # an inferred emote ends after this long even without other input
PICKER_TIMEOUT = 8.
PICKER_HUD_GRACE = 1.5
# Inputs that end an emote (or close the emote wheel) in Fortnite.
EMOTE_CANCEL = frozenset(('jump','crouch','build','build_toggle','edit','use','pickaxe','slots'))

def fire_effect(weapon, stable_rarity):
    """Weapon-class shape colored by equipped rarity; generic 'fire' when unclassified."""
    if weapon in WEAPON_CLASSES:
        return weapon, stable_rarity or 'unknown'
    return 'fire', stable_rarity

@dataclass(frozen=True)
class Hud:
    sequence: int = 0
    observed: float = 0.
    in_match: bool = False
    menu: bool = False
    item: str | None = None
    weapon: str | None = None
    rarity: str | None = None
    rarity_confidence: float = 0.
    selection: tuple | None = None
    ammo: int | None = None
    health: int | None = None
    shield: int | None = None
    storm: bool = False
    emote: bool = False
    notice: str | None = None
    capture_ms: int = 0
    slot: int | None = None       # selected quickbar slot: 0 pickaxe, 1-5
    slot_scan: tuple = ()         # rarity per slot 1-5 read from tile colors, None unknown
    spectating: bool = False      # explicit visible SPECTATING banner, not local input
    edit_mode: bool = False
    edit_grid: int = 0
    edit_cells: tuple = ()       # row-major retained=True, removed=False, unknown=None
    edit_confidence: float = 0.
    resources: tuple = ()        # visible wood/brick/metal counts, else unknown
    reboot_wait: bool = False

@dataclass
class Action:
    mode: str
    started: float
    until: float
    priority: int
    evidence: str
    rarity: str | None = None

class Gameplay:
    def __init__(self):
        self.hud = Hud()
        self.previous = Hud()
        self.action = None
        self.pickaxe = False
        self.pickaxe_selection = None
        self.last_click = False
        self.last_swing = -100.
        self.last_notice = None
        self.history = []
        self.enabled_last_tick = False
        self.stable_rarity = None
        self.rarity_samples = 0
        self.input_blocked = False
        self.base = 'idle'
        self.last_match = -100.
        self.last_player_match = float('-inf')
        self.equip_pending_until = 0.
        self.building = False
        self.last_build_input = -100.
        self.last_move = {}
        self.slots = {}           # quickbar slot 1-5 -> remembered rarity
        self.slot_votes = {}
        self.slots_seen = -100.
        self.last_slot = None
        self.emoting_since = None
        self.picker_since = None  # emote wheel open
        self.picker_held = False
        self.swallow_click = False

    def trigger(self, mode, now, duration, priority, evidence, rarity=None, *, stat_change=None):
        if self.action and now < self.action.until and self.action.priority > priority:
            return
        self.action = Action(mode,now,now+duration,priority,evidence,rarity)
        event = dict(mode=mode, evidence=evidence, rarity=rarity, at=round(now, 3))
        if stat_change is not None:
            event['stat_change'] = stat_change
        self.history = (self.history + [event])[-16:]

    def update(self, hud, now):
        if hud.sequence == self.hud.sequence or now-hud.observed > 1.8 or hud.observed > now:
            return
        previous = self.hud
        if hud.spectating != previous.spectating:
            # A new HUD subject must not inherit the player's action or loadout.
            previous = Hud()
            self.action = None
            self.slots.clear(); self.slot_votes.clear(); self.last_slot = None
            self.pickaxe = False
            self.pickaxe_selection = None
            self.equip_pending_until = 0.
            self.building = False
            self.emoting_since = self.picker_since = None
            self.picker_held = False
            self.last_notice = None
        self.previous, self.hud = previous, hud
        same_selection = hud.selection is not None and hud.selection == previous.selection
        if hud.rarity and hud.rarity_confidence >= .7 and same_selection and hud.rarity == previous.rarity:
            self.rarity_samples += 1
        else:
            self.rarity_samples = 1 if hud.rarity and hud.rarity_confidence >= .7 else 0
        self.stable_rarity = hud.rarity if self.rarity_samples >= 2 else None
        if hud.item == 'harvest':
            self.pickaxe = True
            self.pickaxe_selection = hud.selection
        elif now >= self.equip_pending_until:
            if hud.weapon or hud.item or (self.pickaxe_selection and hud.selection and hud.selection != self.pickaxe_selection):
                self.pickaxe = False
        elif self.pickaxe and not hud.weapon and hud.item not in CONSUMABLES:
            self.pickaxe_selection = hud.selection
        if hud.in_match and not hud.menu:
            self.last_match = now
        if hud.notice and not hud.menu and (hud.in_match or now-self.last_match < 4) and hud.notice != self.last_notice:
            duration,priority = {'victory':(12,100),'eliminated':(3,95),'downed':(2,90),'elimination':(2,70),'reboot':(2,65)}[hud.notice]
            self.trigger(hud.notice,now,duration,priority,'specific HUD notification')
        self.last_notice = hud.notice
        if not hud.in_match or hud.menu:
            if self.action and (hud.menu or self.action.priority < 90):
                self.action = None
            return
        self.remember_slots(hud,now)
        # Never compare across a lobby/menu or an observation gap.
        continuous = previous.in_match and not previous.menu and 0 < hud.observed-previous.observed < 1.8
        if continuous:
            if hud.health is not None and previous.health is not None and hud.health < previous.health:
                self.trigger('damage',now,.55,80,'HUD health decreased',
                             stat_change=(previous.health, hud.health))
            if hud.shield is not None and previous.shield is not None and hud.shield < previous.shield:
                broken = hud.shield == 0 and previous.shield > 0
                self.trigger('shield_break' if broken else 'shield_hit',now,1 if broken else .5,85 if broken else 75,'HUD shield decreased',
                             stat_change=(previous.shield, hud.shield))
            if same_selection and hud.weapon and not self.input_blocked and hud.ammo is not None and previous.ammo is not None:
                if hud.ammo < previous.ammo and now-self.last_swing > .11:
                    mode, rarity = fire_effect(hud.weapon,self.stable_rarity)
                    self.trigger(mode,now,EFFECT_SECONDS.get(mode,.55),55,'HUD magazine decreased',rarity)
                    self.last_swing = now
                    self.building = False
                elif hud.ammo > previous.ammo:
                    self.trigger('reload',now,EFFECT_SECONDS['reload'],35,'HUD magazine refilled',self.stable_rarity or 'unknown')

    def tick(self, now, foreground, automatic, hud, click=False, equip=False, switch=False,
             blocked=False, harvest='equipped', moves=frozenset(), moving=False, held=frozenset()):
        """moves: roles newly pressed this tick (keybinds.ROLES); held: roles held now;
        moving: WASD held."""
        enabled = foreground and automatic
        self.input_blocked = blocked
        if not enabled:
            self.action = None
            self.pickaxe = False
            self.pickaxe_selection = None
            self.hud = Hud()
            self.stable_rarity = None
            self.rarity_samples = 0
            self.last_click = click
            self.base = 'idle'
            self.last_notice = None
            self.last_match = -100.
            self.last_player_match = float('-inf')
            self.last_swing = -100.
            self.equip_pending_until = 0.
            self.building = False
            self.emoting_since = None
            self.picker_since = None
            self.picker_held = False
            self.enabled_last_tick = False
            return
        self.enabled_last_tick = True
        self.update(hud,now)
        if self.slots and now-self.slots_seen > SLOT_MEMORY:
            self.slots.clear(); self.slot_votes.clear(); self.last_slot = None
        fresh = 0 <= now-self.hud.observed <= 1.8
        live = fresh and self.hud.in_match and not self.hud.menu and not blocked
        if self.action and now >= self.action.until:
            self.action = None
        if not click:
            self.swallow_click = False
        emote_blocked = blocked or (fresh and (self.hud.menu or self.hud.spectating))
        if emote_blocked:
            self.last_player_match = float('-inf')
            self.emoting_since = self.picker_since = None
            self.picker_held = False
        else:
            if live:
                self.last_player_match = self.hud.observed
            allow_wheel = now - self.last_player_match <= PICKER_HUD_GRACE
            # The emote wheel can hide both the health and quickbar HUD.
            if self.emoting_since is not None and now-max(self.last_match, self.emoting_since) > PICKER_TIMEOUT:
                self.emoting_since = None
            if live or allow_wheel or self.picker_since is not None or self.emoting_since is not None:
                if self.emote(now, moves, held, moving, click and not self.last_click,
                              allow_direct=live, allow_wheel=allow_wheel):
                    self.swallow_click = True
        # Emote music wins over the storm scene; the player chose to dance.
        emoting = not emote_blocked and (self.emoting_since is not None or (fresh and self.hud.emote))
        self.base = ('dj' if emoting else
                     'storm' if fresh and self.hud.storm and not self.hud.menu else 'idle')
        if not live:
            # Notification effects may appear after HUD disappears (Victory/Placed).
            if self.action and self.action.priority < 90:
                self.action = None
            self.last_click = click
            return
        if self.hud.spectating:
            # Camera controls belong to the viewer. HUD deltas above still drive
            # the spectated player's fire, refill, damage, rarity and hotbar.
            self.last_click = click
            return
        if equip:
            self.pickaxe = True
            self.pickaxe_selection = None
            self.equip_pending_until = now+1.2
        if switch:
            self.pickaxe = False
        if equip or switch or now-self.last_build_input > BUILD_IDLE:
            self.building = False
        if 'build' in moves or 'build_toggle' in moves:
            self.building = 'build' in moves or not self.building
            self.last_build_input = now
            if self.building:
                self.pickaxe = False
        self.movement(now,moves,moving)
        # A click that picks from the emote wheel is not a weapon or item use.
        firing = click and not self.swallow_click and self.picker_since is None
        edge = firing and not self.last_click
        if firing and self.hud.item in CONSUMABLES:
            if not self.action or self.action.mode != self.hud.item:
                self.trigger(self.hud.item,now,30,60,'selected consumable HUD + use input')
        elif self.action and self.action.mode in CONSUMABLES:
            self.action = None
        swinging = harvest == 'held' or (harvest == 'equipped' and self.pickaxe)
        if self.building and firing and self.hud.item not in CONSUMABLES:
            if edge or now-self.last_swing >= .3:
                self.trigger('build',now,.7,50,'build key + place input (keybind inference)')
                self.last_swing = now
                self.last_build_input = now
        elif firing and swinging and not self.hud.weapon and self.hud.item not in CONSUMABLES and (edge or now-self.last_swing >= .65):
            self.trigger('harvest',now,.65,55,'equip tracking + swing input (estimated held cadence)')
            self.last_swing = now
        elif firing and not self.pickaxe and self.hud.weapon and self.hud.item not in CONSUMABLES:
            cadence = AUTO_CADENCE.get(self.hud.weapon)
            if edge or (cadence and self.hud.ammo != 0 and now-self.last_swing >= cadence):
                mode, rarity = fire_effect(self.hud.weapon,self.stable_rarity)
                evidence = 'selected weapon HUD + fire input' if edge else 'selected automatic weapon HUD + held fire'
                self.trigger(mode,now,EFFECT_SECONDS.get(mode,.55),55,evidence,rarity)
                self.last_swing = now
        self.last_click = click

    def movement(self, now, moves, moving):
        """Low-priority keybind effects; combat and HUD events always win."""
        def once(mode, duration, priority, evidence, gap):
            if now-self.last_move.get(mode,-100.) >= gap:
                self.last_move[mode] = now
                self.trigger(mode,now,duration,priority,evidence)
        if 'edit' in moves:
            self.last_build_input = now
            once('edit',.7,50,'edit key (keybind inference)',.25)
        if 'jump' in moves:
            once('jump',.7,30,'jump key (keybind inference)',.35)
        if 'crouch' in moves and moving:
            once('slide',1.,30,'crouch while moving (keybind inference)',.6)
        if 'sprint' in moves and moving:
            once('sprint',1.,25,'sprint key while moving (keybind inference)',1.5)
        if 'use' in moves:
            once('interact',1.2,25,'use key (keybind inference)',1.)

    def remember_slots(self, hud, now):
        """Learn quickbar rarities: the selected tile once stable, others from tile color."""
        if hud.selection is None or hud.slot is None or self.building:
            return
        self.slots_seen = now
        self.last_slot = hud.slot
        if hud.slot > 0 and self.stable_rarity:
            self.slots[hud.slot] = self.stable_rarity
        for slot,seen in enumerate(hud.slot_scan,1):
            if slot == hud.slot:
                continue
            previous,count = self.slot_votes.get(slot,(False,0))
            count = count+1 if previous == seen else 1
            self.slot_votes[slot] = (seen,count)
            if seen and count >= 2:
                self.slots[slot] = seen
            elif seen is None and count >= 3 and self.slots.get(slot) not in (None,'common'):
                # The colored tile is gone: dropped, emptied, or swapped for a common item.
                del self.slots[slot]

    def neighbor(self, current, step):
        """Scroll order skips unknown (empty) slots and wraps through the pickaxe (0)."""
        for distance in range(1,6):
            slot = (current+step*distance)%6
            if slot == 0:
                return 0,'pickaxe'
            if slot in self.slots:
                return slot,self.slots[slot]
        return None

    def slot_view(self, now):
        """Remembered quickbar rarities for the key/mouse overlay; None hides it."""
        fresh = 0 <= now-self.hud.observed <= 1.8
        if (not self.enabled_last_tick or now-self.last_match > 3 or (fresh and self.hud.menu)
                or self.base == 'dj' or not (self.slots or self.last_slot is not None)):
            return None
        current = None if self.building else (self.hud.slot if fresh and self.hud.slot is not None else self.last_slot)
        return {'current':current,'slots':dict(self.slots),
                'previous':self.neighbor(current,-1) if current is not None else None,
                'next':self.neighbor(current,1) if current is not None else None}

    def start_emote(self, now, evidence):
        self.emoting_since = now
        self.history = (self.history+[dict(mode='dj',evidence=evidence,rarity=None,at=round(now,3))])[-16:]

    def emote(self, now, moves, held, moving, edge, *, allow_direct, allow_wheel):
        """Emote keybind inference. Returns True when this click picked from the wheel."""
        picked = False
        if self.picker_since is not None and (now-self.picker_since > PICKER_TIMEOUT or moves & EMOTE_CANCEL):
            self.picker_since = None
        if allow_direct and 'emote' in moves:
            self.picker_since = None
            self.start_emote(now,'emote key (keybind inference)')
        elif 'emote_picker' in moves:
            # Tap toggles the wheel; a second tap closes it without an emote.
            self.picker_since = now if allow_wheel and self.picker_since is None else None
        elif self.picker_since is not None:
            if edge:
                picked = True
                self.picker_since = None
                self.start_emote(now,'emote wheel + select click (keybind inference)')
            elif self.picker_held and 'emote_picker' not in held and now-self.picker_since >= .4:
                self.picker_since = None
                self.start_emote(now,'emote wheel hold + release (keybind inference)')
        self.picker_held = 'emote_picker' in held
        if self.emoting_since is not None and self.emoting_since < now:
            if moving or (edge and not picked) or moves & EMOTE_CANCEL or now-self.emoting_since > EMOTE_MAX:
                self.emoting_since = None
        return picked

    def snapshot(self):
        data = asdict(self.hud)
        data['age_ms'] = round(max(0,time.monotonic()-self.hud.observed)*1000) if self.hud.observed else None
        return {'base':self.base,'action':asdict(self.action) if self.action else None,'hud':data,
                'pickaxe_selected':self.pickaxe,'building':self.building,
                'slots':{str(k):v for k,v in sorted(self.slots.items())},'slot':self.last_slot,
                'emoting':self.emoting_since is not None,'emote_wheel_open':self.picker_since is not None,'stable_rarity':self.stable_rarity,'recent_events':self.history,
                'telemetry_provider':'local HUD + input inference','native_game_event_feed':False}
