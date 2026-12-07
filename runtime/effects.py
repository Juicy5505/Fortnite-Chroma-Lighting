"""Deterministic Chroma animations; event names do not imply automatic detection."""
from dataclasses import dataclass
import colorsys
import math
import re

@dataclass(frozen=True)
class Effect:
    label: str
    hue: float
    pattern: str
    duration: float = 0

# Median RGB from the recorded HUD bar interiors and inventory tile footers.
HUD_HEALTH = (45, 182, 53)
HUD_SHIELD = (7, 145, 220)
HUD_RARITY = {
    'uncommon': (110, 190, 20),
    'rare': (25, 169, 238),
    'epic': (200, 92, 247),
    'exotic': (33, 230, 190),
}
HUD_SHIELD_HSV = colorsys.rgb_to_hsv(*(v / 255 for v in HUD_SHIELD))
HUD_HSV = {name: colorsys.rgb_to_hsv(*(v / 255 for v in rgb))
           for name, rgb in HUD_RARITY.items()}
RARITY_HUES = {'common': 0., 'legendary': .085, 'mythic': .14,
               **{name: hsv[0] for name, hsv in HUD_HSV.items()}}

EFFECTS = {
    'idle': Effect('Island idle - blue violet tide', .56, 'idle'),
    'mini': Effect('Mini shield - cyan bubbles', .49, 'bubble', 2.5),
    'big': Effect('Big pot - deep blue fill', .61, 'fill', 5.5),
    'slurp': Effect('Slurp Juice - green cyan waves', .43, 'wave', 8),
    'splash': Effect('Chug Splash - aqua burst', .48, 'ripple', 1),
    'chug': Effect('Chug Jug - turquoise fill', .46, 'fill', 10),
    'bandage': Effect('Bandage - warm white pulse', .02, 'heal', 3.5),
    'medkit': Effect('Medkit - green recovery', .32, 'fill', 10),
    'medmist': Effect('Med Mist - green mist', .36, 'wave', 5),
    'food': Effect('Food - peach ripple', .04, 'ripple', 1.5),
    'storm': Effect('Storm - purple warning', .77, 'storm'),
    'dj': Effect('Emote DJ - audio rainbow equalizer', 0, 'dj'),
    'harvest': Effect('Pickaxe - center outward light burst', .50, 'center_burst', .65),
    'fire': Effect('Fire - center burst in equipped rarity color', 0, 'center_burst', .55),
    'weakpoint': Effect('Weak point - white gold spark', .14, 'burst', .5),
    'rifle': Effect('Rifle - orange muzzle pulse', .07, 'burst', .18),
    'shotgun': Effect('Shotgun - red orange blast', .025, 'burst', .4),
    'smg': Effect('SMG - yellow strobe', .13, 'burst', .12),
    'pistol': Effect('Pistol - amber pop', .09, 'burst', .2),
    'sniper': Effect('Sniper - violet tracer', .73, 'sweep', .6),
    'explosive': Effect('Explosive - orange shockwave', .045, 'ripple', 1),
    'reload': Effect('Reload complete - rarity magazine sweep', .12, 'magazine', .7),
    'damage': Effect('Health damage - red flash', 0, 'burst', .55),
    'shield_hit': Effect('Shield damage - blue ripple', .59, 'ripple', .5),
    'shield_break': Effect('Shield break - falling cyan shards', .50, 'shatter', 1),
    'downed': Effect('Downed - red warning', 0, 'storm'),
    'eliminated': Effect('Eliminated - red fade', 0, 'fade', 3),
    'elimination': Effect('Elimination - gold comet', .13, 'comet', 2),
    'victory': Effect('Victory Royale - gold rainbow celebration', .13, 'victory', 12),
    'build': Effect('Build - blue grid', .58, 'grid', .7),
    'edit': Effect('Edit - cyan grid', .48, 'grid', .7),
    'sprint': Effect('Sprint - lime chase', .25, 'sweep', 1),
    'jump': Effect('Jump - mint lift', .41, 'fill', .7),
    'slide': Effect('Slide - orange chase', .07, 'sweep', 1),
    'glide': Effect('Gliding - sky blue waves', .55, 'wave'),
    'swim': Effect('Swimming - aqua waves', .52, 'wave'),
    'vehicle': Effect('Vehicle - amber chase', .11, 'sweep'),
    'interact': Effect('Interact - gold ripple', .14, 'ripple', 1.2),
    'reboot': Effect('Reboot - mint fill', .39, 'fill', 8),
    **{f'rarity_{name}': Effect(f'Loot rarity - {name}', hue, 'rarity', 1)
       for name,hue in RARITY_HUES.items()},
}
MODES = tuple(EFFECTS)

def visible_event(text):
    text = re.sub(r'[^a-z0-9 ]', ' ', text.lower())
    patterns = [('storm',r'you are in the storm|you re in the storm'),
                ('victory',r'victory royale'),('slurp',r'slurp juice'),
                ('mini',r'small shield potion|mini shield'),('big',r'shield potion|big pot'),
                ('splash',r'chug splash|slurp splash'),('chug',r'chug jug'),
                ('medmist',r'med mist'),('medkit',r'medkit|med kit'),('bandage',r'bandage'),
                # Held hotbar foods. "Fishing rod/spot" is not food, hence \bfish\b.
                ('food',r'flopper|small fry|slurp ?fish|shield fish|jelly ?fish|\bfish\b|'
                        r'\b(?:apples?|bananas?|coconuts?|mushrooms?|peppers?|cabbages?|meat)\b')]
    return next((mode for mode,pattern in patterns if re.search(pattern,text)),None)

# Weapon-class shapes. Gameplay passes the equipped rarity, or 'unknown' when it
# is not yet stable (neutral white). A catalog preview passes None and keeps the
# effect's own signature hue.
WEAPON_MODES = frozenset(('rifle','shotgun','smg','pistol','sniper','explosive'))

def weapon_color(mode, rarity, hue, sat):
    if mode not in WEAPON_MODES or rarity is None:
        return hue, sat
    if rarity in RARITY_HUES and rarity != 'common':
        return RARITY_HUES[rarity], min(sat, HUD_HSV.get(rarity, (0., 1., 1.))[1])
    return hue, 0.

def frame(mode, elapsed, bands=None, brightness=.65, rarity=None, *, dj_background=True, dj_motion=None):
    effect=EFFECTS[mode]
    t=max(0.,elapsed)
    brightness=max(0.,min(1.,brightness))
    bands=list(bands or [0.]*22)
    bands=(bands+[0.]*22)[:22]
    audio_energy=sum(max(0.,min(1.,v)) for v in bands)/22
    result=[]
    for r in range(6):
        line=[]
        for c in range(22):
            hue=effect.hue; sat=.95; value=.08
            p=effect.pattern
            if p=='idle':
                tide=.5+.5*math.sin(t*1.8-c*.32-r*.35)
                hue=.56+.19*(.5+.5*math.sin(t*.75-c*.12))
                value=.16+.38*tide
                if (r,c) in ((2,3),(3,2),(3,3),(3,4)):
                    value=min(1.,value+.18)
            elif p=='bubble':
                # Rising cyan bubbles with a pale sparkling crest.
                bubble=max(0.,math.sin(t*4+r*.95-c*.85))**6
                hue=.48+.025*math.sin(c*.5+t)
                sat=.9-.65*bubble
                value=.1+.86*bubble
            elif p=='fill':
                # Retain a moving liquid surface even when the fill completes.
                level=min(6.,t/max(.1,effect.duration)*6)
                depth=5-r
                filled=max(0.,min(1.,level-depth))
                flow=.5+.5*math.sin(c*.55-r*.7-t*3)
                crest=max(0.,1-abs(depth-level+.5))
                hue=(hue+.025*math.sin(c*.25-t*1.4))%1
                sat=.92-.55*crest*filled
                value=.035+filled*(.35+.35*flow+.22*crest)
            elif p=='wave':
                flow=.5+.5*math.sin(t*3+c*.45+r*.7)
                cross=.5+.5*math.sin(t*2-c*.32+r*.9)
                hue=(hue+.035*math.sin(c*.3-t*2))%1
                if mode=='slurp':
                    hue=.32+.19*cross
                elif mode=='medmist':
                    hue=.32+.06*cross
                sat=.93-.35*flow**8
                value=.12+.55*flow+.23*cross
            elif p=='heal':
                sat=.12+.08*math.sin(c*.3+t)**2
                value=.18+.65*(.5+.5*math.sin(t*3-r*.6))
            elif p=='storm':
                cloud=.5+.5*math.sin(t*1.8-c*.32-r*.65)
                edge=(abs(c-10.5)/10.5)**2
                hue=(.72+.11*cloud+.025*edge) if mode=='storm' else .005
                value=.15+.4*cloud+.15*edge*(.5+.5*math.sin(t*2.5))
                sat=.88 if mode=='storm' else .98
            elif p=='dj':
                motion=dj_motion or {}
                phase=motion.get('phase',0.)
                pulse=max(0.,min(1.,motion.get('pulse',0.)))
                treble=max(0.,min(1.,motion.get('treble',0.)))
                hue=(c/22+phase)%1
                background=.015 + .14*audio_energy*(.5+.5*math.sin(phase*40-c*.3-r*.5)) if dj_background else 0.
                # Fractional bar edges avoid six-row jumps on a keyboard.
                height=max(0.,min(1.,bands[c]))*6
                edge=max(0.,min(1.,height-(5-r)))
                value=background+(.90-background)*edge
                # Bass blooms spread from the center as each attack decays.
                distance=math.hypot((c-10.5)*.5,r-2.5)
                bloom=max(0.,1-abs(distance-(1-pulse)*7)/1.5)*pulse if pulse else 0.
                value=max(value,.7*bloom)
                # Treble accents stay within lit bars; no independent strobe.
                crest=edge*treble*max(0.,math.sin(c*2.3+r*1.7-phase*50))**10
                value=min(1.,value+.1*crest)
                sat=max(.45,.95-.4*bloom-.25*crest)
            elif p=='magazine':
                # The HUD reports refill completion, never reload start or capacity.
                # A short upward cartridge sweep ends with a central latch pulse.
                progress=min(1.,t/effect.duration)
                rising=(1-progress/.72)*7-1
                stripe=.4+.6*(c%3==1)
                lift=max(0.,1-abs(r-rising)/1.25)*stripe
                latch=max(0.,1-abs(progress-.76)/.24)*max(0.,1-abs(c-10.5)/11)
                value=.025+max(.9*lift,.85*latch)*max(0.,1-progress)**.35
                if rarity is not None:
                    hue=RARITY_HUES.get(rarity,0.)
                    sat=.95 if rarity in RARITY_HUES and rarity!='common' else 0.
            elif p=='shatter':
                # A pale central fracture separates into falling cyan fragments.
                progress=min(1.,t/effect.duration)
                distance=abs(c-10.5)*.52
                crack=max(0.,1-abs(distance-progress*7)/1.1)
                lane=(c*7)%5
                falling=((lane+progress*(3+lane*.6))%9)-1.5
                shard=max(0.,1-abs(r-falling)/.85)*(.35+.65*(c%3!=0))
                value=.025+max(.92*crack,.7*shard*min(1.,progress*5))*(1-progress)**.65
                hue=.51+.045*progress
                sat=.18+.65*progress
            elif p=='comet':
                # One gold head crosses the board, with a curved sparkling wake.
                progress=min(1.,t/effect.duration)
                head=-2+29*progress
                behind=head-c
                path=2.5+1.2*math.sin(c*.24)
                ribbon=max(0.,1-abs(r-path)/1.6)
                tail=max(0.,1-behind/9) if 0<=behind<=9 else 0.
                core=max(0.,1-math.hypot((c-head)*.65,r-path)/1.7)
                sparkle=max(0.,math.sin(c*2.3+r*1.7-t*9))**14
                value=.025+max(.98*core,tail*ribbon*(.5+.45*sparkle))*(1-progress**3)
                sat=.83-.55*core
            elif p=='center_burst':
                distance=math.hypot((c-10.5)*.55,r-2.5)
                ring=max(0,1-abs(distance-t*(8/effect.duration))/1.2)
                value=.025+.975*ring*max(0,1-t/effect.duration)
                if mode=='fire':
                    hue=RARITY_HUES.get(rarity,0.)
                    sat=.95 if rarity in RARITY_HUES and rarity!='common' else 0.
                else:
                    sat=min(.85,t*3)
            elif p in ('ripple','burst'):
                distance=math.hypot((c-10.5)*.55,r-2.5)
                # Travel across the whole canvas during each effect's lifetime.
                progress=min(1.,t/max(.1,effect.duration))
                ring=max(0,1-abs(distance-progress*8)/1.35)
                decay=max(0,1-t/max(.1,effect.duration))
                value=.035+.95*max(ring, max(0,1-t*12) if p=='burst' else 0)*decay
                # White muzzle flash, then color. Weapons are short, so they
                # reach their rarity color within about one frame.
                if p=='burst': sat=min(.95,t*(25 if mode in WEAPON_MODES else 6))
                if mode=='shield_hit':
                    hue, sat, peak = HUD_SHIELD_HSV
                    value *= peak
                elif mode=='shotgun':
                    # Pellet spread: scattered sparks across the board, not one ring.
                    pellet=max(0.,math.sin(c*3.1+r*2.3)*math.sin(c*1.7-r*3.9))**6
                    value=max(value,.9*pellet*decay)
                elif mode=='smg':
                    # Rapid stutter: the ring strobes twice inside its short life.
                    value*=.55+.45*(math.cos(t*80)>0)
                elif mode=='pistol':
                    # Single tight muzzle flash around the center keys.
                    value*=max(0.,1-distance/5)
                elif mode=='explosive':
                    # Blast core lingers behind the shockwave.
                    value=max(value,.85*max(0.,1-distance/(1+progress*4))*decay)
                hue,sat=weapon_color(mode,rarity,hue,sat)
            elif p=='sweep':
                value=.035+.9*max(0,1-abs(c-(t*25)%28+3)/3)
                hue=(hue+.025*math.sin(r*.8-t*2))%1
                if mode=='sniper':
                    # Tracer line: one bright row through the scope height.
                    value*=1. if r in (2,3) else .25
                hue,sat=weapon_color(mode,rarity,hue,sat)
            elif p=='grid':
                trace=max(0.,math.cos(c*.8-r*.9-t*6))**8
                value=.05+.8*trace
                sat=.65 if mode=='edit' else .95
            elif p=='fade': value=max(.025,1-t/max(1,effect.duration))
            elif p=='victory':
                hue=.13 if r<2 else (c/22+t*.3)%1
                sparkle=max(0.,math.sin(c*2.3+r*1.7-t*5))**12
                value=.35+.35*(.5+.5*math.sin(t*2+c*.3))+.28*sparkle
            elif p=='rarity':
                sat=.02 if mode=='rarity_common' else .95
                value=.65
            tint = mode[7:] if p == 'rarity' else rarity
            if tint in HUD_HSV and (mode in WEAPON_MODES or p in ('rarity', 'magazine') or mode == 'fire'):
                hue, saturation, peak = HUD_HSV[tint]
                sat = min(sat, saturation)
                value *= peak
            rgb=colorsys.hsv_to_rgb(hue,sat,max(0,min(1,value))*brightness)
            line.append(tuple(round(v*255) for v in rgb))
        result.append(line)
    return result


def compose(base, elapsed, action=None, bands=None, brightness=.65, now=None, *, dj_background=True, equipped_rarity=None, equip_cue=None, dj_motion=None, slot_keys=None):
    """Layer a short action over the persistent scene; priority is in Gameplay.

    Black/near-black animation pixels are transparent. This preserves storm
    lighting between the moving rings instead of replacing it with idle.
    """
    scene=frame(base,elapsed,bands,brightness,dj_background=dj_background,dj_motion=dj_motion)
    # The equipped slot sets the island scene palette even between shots.
    # Storm, DJ and action palettes retain their own meaning. Keys remain brighter.
    if base == 'idle' and equipped_rarity in RARITY_HUES:
        for r in range(6):
            for c in range(22):
                level=.22+.30*(.5+.5*math.sin(elapsed*1.8-c*.32-r*.35))
                scene[r][c]=rarity_rgb(equipped_rarity,level,brightness)
    if action is None:
        if base == 'idle' and equip_cue is not None:
            scene=selection_ripple(scene,*equip_cue,brightness,slot_keys=slot_keys)
        return scene
    elapsed=max(0.,now-action.started)
    overlay=frame(action.mode,elapsed,bands,brightness,action.rarity,dj_background=dj_background)
    for r in range(6):
        for c in range(22):
            pixel=overlay[r][c]
            alpha=max(0.,min(1.,(max(pixel)/max(1,255*brightness)-.035)/.4))
            scene[r][c]=tuple(round(bg*(1-alpha)+fg*alpha) for bg,fg in zip(scene[r][c],pixel))
    return scene

def device_pixels(pixels,rows,cols):
    """Resample the keyboard canvas for other Chroma device geometries."""
    return [pixels[round(r*5/(rows-1)) if rows>1 else 3][round(c*21/(cols-1)) if cols>1 else 10]
            for r in range(rows) for c in range(cols)]

# Quickbar rarity overlay. Keyboard keys 1-5 sit at row 1, columns 2-6.
SLOT_KEYS = {k:(1,1+k) for k in range(1,6)}

class SelectionRipple:
    """One cue per observed slot change, never on startup or focus return."""
    def __init__(self):
        self.selection=None
        self.context=None
        self.started=None
        self.rarity='unknown'

    def observe(self, view, now, *, enabled=True, context=None):
        if not enabled or not view:
            self.selection=None
            self.context=None
            self.started=None
            return None
        if context != self.context:
            self.selection=None
            self.started=None
            self.context=context
        selected=view.get('current')
        if selected != self.selection:
            previous=self.selection
            self.selection=selected
            self.started=None
            rarity=held_rarity(view)
            if previous is not None and selected in SLOT_KEYS and rarity in RARITY_HUES:
                self.started=now
                self.rarity=rarity
        if self.started is not None and 0 <= now-self.started < .75:
            return self.selection,self.rarity,now-self.started
        return None

def selection_ripple(scene, slot, rarity, age, brightness, *, slot_keys=None):
    """A fading rarity wave from the selected number key; preserve the input."""
    slot_keys = SLOT_KEYS if slot_keys is None else slot_keys
    if slot not in slot_keys or rarity not in RARITY_HUES or not 0 <= age < .75:
        return scene
    origin_row,origin_col=slot_keys[slot]
    progress=age/.75
    radius=24*progress
    color=rarity_rgb(rarity,.98,brightness)
    result=[]
    for row,line in enumerate(scene):
        output=[]
        for col,pixel in enumerate(line):
            distance=math.hypot(col-origin_col,(row-origin_row)*1.7)
            ring=max(0.,1-abs(distance-radius)/1.7)
            alpha=.85*ring*(1-progress)**.65
            output.append(tuple(round(bg*(1-alpha)+fg*alpha) for bg,fg in zip(pixel,color)))
        result.append(output)
    return result

# Mamba Elite side strips have seven physical LEDs: 3 previous / 1 current / 3 next.
# One center LED is 33% of each neighboring band, the nearest LED to a 35% target.
MOUSE_PREVIOUS = ((2,3),)+tuple((r,c) for r in range(1,4) for c in (0,6))
MOUSE_CURRENT = ((4,0),(4,3),(4,6))
MOUSE_NEXT = ((7,3),)+tuple((r,c) for r in range(5,8) for c in (0,6))+tuple((8,c) for c in range(1,6))
MOUSE_ZONES = {'previous': MOUSE_PREVIOUS, 'held': MOUSE_CURRENT, 'next': MOUSE_NEXT}

def held_rarity(view):
    if view.get('current') == 0:
        return 'pickaxe'
    return view.get('slots',{}).get(view.get('current'),'unknown')

# Bungee V3 Chroma ring, viewed from above with the front nearest the user.
# Physical LEDs 7/6/5 wrap down the left arc; 1/2/3 wrap down the right.
# LED 4 is the front center and LED 0 is the rear center.
BUNGEE_PREVIOUS = ((1,0),(2,0),(3,0))
BUNGEE_CURRENT = ((0,1),(4,1))
BUNGEE_NEXT = ((1,2),(2,2),(3,2))

def bungee_overlay(view, brightness=.65):
    """Steady previous / held / next across the left arc, center and right arc.

    Columns cover each entire side, including the front-left and front-right
    LEDs. The front center always keeps the held rarity after weapon changes.
    Unmapped matrix cells are filled too for the generic SDK matrix.
    """
    if not view:
        return {}
    colors={}
    for col,rarity in ((0,(view.get('previous') or (None,'unknown'))[1]),
                      (1,held_rarity(view)),
                      (2,(view.get('next') or (None,'unknown'))[1])):
        rgb=rarity_rgb(rarity,.9,brightness)
        colors.update(((row,col),rgb) for row in range(5))
    return colors

def rarity_rgb(rarity, value, brightness):
    """Rarity color at a relative value; the pickaxe and common items are dim white."""
    if rarity in HUD_RARITY:
        level = max(0., min(1., value)) * max(0., min(1., brightness))
        return tuple(round(v * level) for v in HUD_RARITY[rarity])
    if rarity == 'pickaxe':
        hue,sat,value = 0.,0.,value*.45
    elif rarity in RARITY_HUES and rarity != 'common':
        hue,sat = RARITY_HUES[rarity],.95
    else:
        hue,sat = 0.,0.
    level=max(0.,min(1.,value))*max(0.,min(1.,brightness))
    return tuple(round(v*255) for v in colorsys.hsv_to_rgb(hue,sat,level))

def slot_overlay(view, now, brightness=.65, *, slot_keys=None, mouse_zones=None):
    """Return ({keyboard (r,c): rgb}, {mouse (r,c): rgb}) for Gameplay.slot_view()."""
    if not view:
        return {},{}
    slot_keys = SLOT_KEYS if slot_keys is None else slot_keys
    mouse_zones = MOUSE_ZONES if mouse_zones is None else mouse_zones
    keyboard={}
    current=view.get('current')
    for slot,rarity in view.get('slots',{}).items():
        if slot in slot_keys:
            value=.96+.04*math.sin(now*4) if slot == current else .78
            keyboard[slot_keys[slot]]=rarity_rgb(rarity,value,brightness)
    mouse={}
    for role in ('previous', 'next'):
        neighbor = view.get(role)
        if neighbor:
            rgb=rarity_rgb(neighbor[1],.9,brightness)
            mouse.update((cell,rgb) for cell in mouse_zones[role])
    rgb=rarity_rgb(held_rarity(view),.9,brightness)
    mouse.update((cell,rgb) for cell in mouse_zones['held'])
    return keyboard,mouse


def lighting_summary(view, brightness=1.):
    """Describe the palette sent to the SDK without claiming physical output."""
    if not view:
        return {'active':False}
    def item(slot, rarity):
        return {'slot':slot,'rarity':rarity,'rgb':rarity_rgb(rarity,.9,brightness)}
    current=view.get('current')
    return {'active':True,'held':item(current,held_rarity(view)),
            'scroll_up':item(*(view.get('previous') or (None,'unknown'))),
            'scroll_down':item(*(view.get('next') or (None,'unknown'))),
            'mouse_order':'front / middle / rear',
            'bungee_order':'left arc / front center / right arc',
            'bungee_front_mode':'steady held rarity',
            'bungee_leds':{'scroll_up':[7,6,5],'held':[0,4],'scroll_down':[1,2,3]},
            'physical_verified':False}
