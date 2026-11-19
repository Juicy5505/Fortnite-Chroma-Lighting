"""Foreground client HUD observations. Keeps semantic values, never recordings.

OCR and inventory colors are estimates, not an Epic game-event API. Ambiguous
selection, missing values and unsupported layouts deliberately return unknown.
"""
from __future__ import annotations
import asyncio
import ctypes as C
from ctypes import wintypes as W
import re
from difflib import SequenceMatcher
import threading
import time

from gameplay import Hud, CONSUMABLES
from effects import visible_event
from capture import ClientCapture
from build_vision import edit_context, edit_grid, resource_counts


def normalize(text):
    return re.sub(r'[^a-z0-9/ ]', ' ', text.lower())


def runs(values):
    start = None
    for i, value in enumerate(list(values) + [False]):
        if value and start is None:
            start = i
        elif not value and start is not None:
            yield start, i
            start = None


def selected_slot(image, diagnostics=None):
    """Find a white square border or the current HUD's white selected footer.

    A footer must be a wide solid strip with a slot-sized colored area above
    it. Both forms reject terrain colors without a selected-slot marker.
    Coordinates are normalized and quantized to tolerate one-pixel changes.
    """
    import numpy as np
    w, h = image.size
    crop = image.crop((int(w*.61), int(h*.77), w, int(h*.985)))
    scale = min(1., 700/crop.width)
    if scale < 1:
        crop = crop.resize((round(crop.width*scale), round(crop.height*scale)))
    rgb = np.asarray(crop.convert('RGB'), dtype=np.int16)
    white = (rgb.min(axis=2) > 202) & (rgb.max(axis=2)-rgb.min(axis=2) < 40)
    height, width = white.shape
    minimum, maximum = max(16, int(w*.014*scale)), max(25, int(w*.055*scale))
    candidates = []
    for y in range(max(0, height-minimum)):
        for x, end in runs(white[y]):
            size = end-x
            if not minimum <= size <= maximum or x < max(1,int(w*.145*scale)) or end >= width-1:
                continue
            for side in (size, round(size*.85), round(size*1.15)):
                bottom = y+side
                if bottom >= height:
                    continue
                left = white[y:bottom+1, max(0,x-2):x+3].any(axis=1).mean()
                right = white[y:bottom+1, end-3:min(width,end+2)].any(axis=1).mean()
                edge = white[max(y,bottom-2):min(height,bottom+3), x:end].any(axis=0).mean()
                score = min(left,right) * .7 + edge*.3
                if min(left,right) >= .55 and edge >= .45:
                    candidates.append((score,x,y,end,bottom))
    # Current Fortnite quickbar: the selected tile is raised and has a white
    # ammo/count footer, rather than a complete white square outline.
    for y in range(max(0, int((h*.85-h*.77)*scale)), height):
        for x,end in runs(white[y]):
            size=end-x
            if not minimum <= size <= maximum or x < max(1,int(w*.145*scale)) or end >= width-1:
                continue
            coverage=white[:,x:end].mean(axis=1)
            top=bottom=y
            while top > 0 and coverage[top-1] >= .55: top-=1
            while bottom+1 < height and coverage[bottom+1] >= .55: bottom+=1
            footer_height=bottom-top+1
            if not .07*size <= footer_height <= .40*size:
                continue
            tile_top=bottom-size
            if tile_top < 0 or top-tile_top < size*.5:
                continue
            marker_score=min(1.,float(coverage[top:bottom+1].mean())/.75)
            candidates.append((marker_score,x,tile_top,end,top))
    if diagnostics is not None:
        diagnostics['slot_candidates']=sorted(set(candidates),reverse=True)[:12]
    if not candidates:
        return None, None, 0.
    # A count glyph interrupts the footer, creating shorter runs inside the
    # same tile. Prefer the complete footer before testing for another tile.
    candidates.sort(key=lambda candidate:(candidate[0],candidate[3]-candidate[1]),reverse=True)
    score,x,y,end,bottom = candidates[0]
    # Two different white squares can indicate an open inventory/menu.
    if any(other[0] >= score-.08 and
           abs((other[1]+other[3])/2-(x+end)/2) > (end-x)*.7
           for other in candidates[1:]):
        return None, None, 0.
    pixels = rgb[y+round((bottom-y)*.72):bottom-3, x+4:end-4].astype(float)/255
    if pixels.size == 0:
        return None, None, 0.
    mx, mn = pixels.max(axis=2), pixels.min(axis=2)
    delta = mx-mn
    sat = delta/(mx+1e-8)
    hue = np.zeros_like(mx)
    for channel, offset in ((0,0),(1,2),(2,4)):
        mask = (pixels[:,:,channel] == mx) & (delta > .001)
        a,b = ((1,2),(2,0),(0,1))[channel]
        hue[mask] = ((pixels[:,:,a]-pixels[:,:,b])/(delta+1e-8)+offset)[mask]
    hue = (hue/6)%1
    masks = {
        'uncommon':(hue >= .22)&(hue < .44),
        'exotic':(hue >= .44)&(hue < .52),
        'rare':(hue >= .52)&(hue < .69),
        'epic':(hue >= .69)&(hue < .88),
        'legendary':(hue >= .045)&(hue < .115),
        'mythic':(hue >= .115)&(hue < .20),
    }
    valid = (sat > .42)&(mx > .20)
    fractions = {key:float((mask&valid).mean()) for key,mask in masks.items()}
    rarity, fraction = max(fractions.items(), key=lambda pair:pair[1])
    if fraction < .45:
        # Common gray requires a bright neutral background; a dark empty slot
        # does not establish rarity.
        fraction = float(((sat < .15)&(mx > .30)&(mx < .80)).mean())
        rarity = 'common' if fraction >= .65 else None
    confidence = min(1., score*fraction) if rarity else 0.
    selection = (round((x/scale+w*.61)/w*200), round((y/scale+h*.77)/h*200),
                 round((end-x)/scale/w*200))
    return selection, rarity, round(confidence,3)


# Quickbar geometry measured at 1920x1080 on 2026-11-17. The HUD is anchored to
# the bottom-right corner and scales with height. Unselected tiles never move;
# the selected tile is raised and wider in place.
SLOT_LEFT, SLOT_PITCH = 1537, 71          # slot 1 tile left edge, tile spacing
RAISED_LEFT, RAISED_PITCH = 1461, 71.2    # selected (raised) tile left, slot 0 = pickaxe
RARITY_BANDS = (('uncommon',.22,.44),('exotic',.44,.52),('rare',.52,.69),('epic',.69,.88),
                ('legendary',.045,.115),('mythic',.115,.20))


def _hud_x(x, w, h):
    return w-(1920-x)*h/1080


def _hsv(rgb):
    import numpy as np
    pixels = rgb.astype(float)/255
    mx, mn = pixels.max(axis=2), pixels.min(axis=2)
    delta = mx-mn
    hue = np.zeros_like(mx)
    for channel, offset in ((0,0),(1,2),(2,4)):
        mask = (pixels[:,:,channel] == mx) & (delta > .001)
        a,b = ((1,2),(2,0),(0,1))[channel]
        hue[mask] = ((pixels[:,:,a]-pixels[:,:,b])/(delta+1e-8)+offset)[mask]
    return (hue/6)%1, delta/(mx+1e-8), mx


def slot_index(selection, size):
    """Quickbar slot of a selected_slot result: 0 = pickaxe, 1-5, or None."""
    if not selection:
        return None
    w, h = size
    position = (selection[0]/200*w-_hud_x(RAISED_LEFT,w,h))/(RAISED_PITCH*h/1080)
    index = round(position)
    return index if 0 <= index <= 5 and abs(position-index) <= .4 else None


def scan_slots(image):
    """Rarity of each quickbar slot 1-5 from its tile color, else None.

    A filled tile has a solid rarity strip along its bottom edge and the same
    hue in its upper body. Empty translucent tiles over grass or water fail the
    strip test (measured sat <= .61, value <= .83). Common gray tiles cannot be
    told from empty ones and the selected tile has a white footer, so both
    return None; Gameplay learns those from the selected-slot reading.
    """
    import numpy as np
    w, h = image.size
    s = h/1080
    left = int(_hud_x(SLOT_LEFT,w,h))
    top = int(972*s)
    crop = np.asarray(image.crop((left, top, min(w, int(_hud_x(SLOT_LEFT+SLOT_PITCH*4+62,w,h))+1),
                                  int(1027*s)+1)).convert('RGB'))
    hue, sat, val = _hsv(crop)
    found = []
    for k in range(5):
        x0, x1 = round((k*SLOT_PITCH+6)*s), round((k*SLOT_PITCH+56)*s)
        body = (slice(0, max(1,round(8*s))), slice(x0,x1))
        strip = (slice(round(50*s), round(55*s)+1), slice(x0,x1))
        solid = ((sat[strip] >= .80) & (val[strip] >= .68)) | ((sat[strip] >= .55) & (val[strip] >= .88))
        vivid = (sat[body] >= .50) & (val[body] >= .55)
        rarity = None
        for name, low, high in RARITY_BANDS:
            # Mythic tiles are pale gold (live median RGB 224,198,95):
            # saturation ~.57/value ~.88 fails the vivid legendary threshold.
            # Relax only gold, retaining agreement with the filled tile body.
            tile_solid = ((sat[strip] >= .48) & (val[strip] >= .68)) if name == 'mythic' else solid
            if (tile_solid & (hue[strip] >= low) & (hue[strip] < high)).mean() >= .6 and \
               (vivid & (hue[body] >= low) & (hue[body] < high)).mean() >= .4:
                rarity = name
                break
        found.append(rarity)
    return tuple(found)


def stat_bars(image):
    """Locate filled green/blue rectangles in the local player's HUD region.

    parse_hud also requires aligned numeric OCR before returning a stat value.
    """
    import numpy as np
    w,h = image.size
    # The squad list is above this region. Its long bars must never establish
    # our own health or shield, even when the local bars are partially empty.
    crop = image.crop((int(w*.025),int(h*.885),int(w*.19),int(h*.98)))
    rgb = np.asarray(crop.convert('RGB'),dtype=np.int16)
    red,green,blue = rgb[:,:,0],rgb[:,:,1],rgb[:,:,2]
    masks = {'health':(green > 115)&(green > red*1.10)&(green > blue*1.15),
             'shield':(blue > 140)&(blue > red*1.30)&(green > 75)&(green < blue*1.15)}
    found = {}
    for kind,mask in masks.items():
        candidates = []
        for y in range(mask.shape[0]):
            for x,end in runs(mask[y]):
                if end-x < max(18,w*.018):
                    continue
                # A filled stat bar is a thin, solid rectangle, not a patch.
                top=max(0,y-2); bottom=min(mask.shape[0],y+3)
                if mask[top:bottom,x:end].mean() < .85:
                    continue
                vertical = mask[:,x+(end-x)//2]
                a=y
                while a > 0 and vertical[a-1]: a-=1
                b=y
                while b+1 < len(vertical) and vertical[b+1]: b+=1
                if 3 <= b-a+1 <= max(28,h*.04):
                    candidates.append((end-x,x,a,b))
        if candidates:
            _,x,a,b=max(candidates)
            found[kind]=(x/w+.025,(a+b)/2/h+.885)
    return found


def empty_shield_row(bars):
    """A fully depleted shield has no blue fill to locate its readout."""
    if 'shield' not in bars and 'health' in bars:
        return bars['health'][1] - .025
    return None


def magazine_text(text):
    """Read only the separate magazine/reserve crop, never slot item counts."""
    # The current HUD puts the weapon caption on the next OCR line inside
    # this crop. Accept that caption, but never a third bare inventory count.
    match=re.fullmatch(r'\s*([0-9]{1,3}|[Oo])\s*(?:[/|]|\s)\s*([0-9]{1,4})\s*(?:[A-Za-z][A-Za-z0-9 .-]*)?\s*',text)
    if not match:
        return None
    return 0 if match[1].lower() == 'o' else int(match[1])


WEAPON_PATTERNS = (
    ('shotgun',r'\bshotguns?\b'),('smg',r'\b(smgs?|submachine)\b'),('sniper',r'\bsniper\b'),
    ('rifle',r'\b(rifle|dmr|ar)\b'),('pistol',r'\b(pistols?|revolver|hand cannon|sidearm)\b'),
    ('explosive',r'\b(launcher|crossbow|bow)\b'))
# OCR misreads seen live: "SUBMACÆNE GUN" (2026-11-17). Fuzzy match long
# keywords only; short ones (ar, smg, bow) must match exactly.
# Live 2026-11-17: "ASAULT MVLE" loses the rifle keyword completely.
# The assault caption is a rifle cue; exact SMG/shotgun names still win first.
WEAPON_WORDS = (('shotgun','shotgun'),('submachine','smg'),('sniper','sniper'),('rifle','rifle'),
                ('pistol','pistol'),('revolver','pistol'),('launcher','explosive'),('crossbow','explosive'),
                ('assault','rifle'))


def weapon_class(text):
    """Classify the held weapon caption, tolerating single-glyph OCR errors."""
    lower = normalize(text)
    exact = next((name for name,pattern in WEAPON_PATTERNS if re.search(pattern,lower)),None)
    if exact:
        return exact
    # A non-ASCII glyph is one unreadable character, so "submacæne" stays one word.
    words = re.sub(r'[^a-z0-9#/ ]',' ',re.sub(r'[^\x00-\x7f]','#',text.lower())).split()
    words += [a+b for a,b in zip(words,words[1:])]
    # Length within one keeps "launch" (Launch Pad) away from "launcher".
    best = max(((SequenceMatcher(None,word,key).ratio(),name) for word in words
                for key,name in WEAPON_WORDS if abs(len(word)-len(key)) <= 1), default=(0,None))
    return best[1] if best[0] >= .8 else None


def parse_hud(sequence, observed, center, item_text, stats_text, bars=None,
              selection=None, rarity=None, confidence=0., capture_ms=0, ammo_text='',
              slot=None, slot_scan=(), spectator_text='', resources=(), edit_scan=(0,(),0.)):
    center, lower = normalize(center), normalize(item_text)
    menu = bool(re.search(r'\b(resume game|return to lobby|settings menu|report player|leave match)\b', center))
    selected = visible_event(lower)
    words=lower.split()
    harvest_label=bool(re.search(r'\b(pickaxe|harvesting tool)\b',lower)) or any(
        following == 'tool' and SequenceMatcher(None,word,'harvesting').ratio() >= .70
        for word,following in zip(words,words[1:]))
    item = selected if selected in CONSUMABLES else ('harvest' if harvest_label else None)
    weapon = weapon_class(item_text)
    # Multiple item names generally mean an inventory or pickup tooltip. Fail
    # closed instead of firing in a consumable or inventing an equipped item.
    if item:
        weapon = None
    ammo_match = re.search(r'(?<!\d)(\d{1,3})\s*/\s*(\d{1,4})(?!\d)',lower)
    dedicated_ammo=magazine_text(ammo_text)
    if dedicated_ammo is None:
        dedicated_ammo=magazine_text(item_text)
    if selection and (ammo_match or dedicated_ammo is not None) and not item:
        weapon = weapon or 'weapon'
    ammo = (dedicated_ammo if dedicated_ammo is not None else int(ammo_match[1]) if ammo_match else None) if weapon else None
    values = {}
    # stats_text is a list of OCR lines with normalized bounding boxes. A plain
    # string is accepted for diagnostics but cannot authorize damage detection.
    bars = bars or {}
    stat_lines = stats_text if isinstance(stats_text, list) else []
    for kind,position in bars.items():
        aligned=[]
        for text,x,y in stat_lines:
            match = re.fullmatch(r'\s*(100|[1-9]?\d)\s*',text)
            if match and abs(y-position[1]) < .012 and abs(x-position[0]) < .16:
                aligned.append((abs(y-position[1]),int(match[1])))
        if aligned:
            values[kind]=min(aligned)[1]
    empty_row = empty_shield_row(bars)
    if 'health' in values and empty_row is not None and any(
        text.strip() == '0' and .166 <= x <= .19 and abs(y-empty_row) < .010
        for text, x, y in stat_lines
    ):
        values['shield'] = 0
    in_match = bool(values) or bool(selection and weapon and ammo is not None)
    notice = next((name for name,pattern in (
        ('victory',r'\bvictory royale\b'),('eliminated',r'\byou placed\b|\beliminated by\b'),
        ('downed',r'\byou are down\b|\bknocked down\b'),('elimination',r'\beliminated\s+[a-z]'),
        ('reboot',r'\brebooting\b')) if re.search(pattern,center)),None)
    banner = normalize(spectator_text)
    eliminated = bool(re.search(r'\beliminated by\b', banner))
    watching = bool(re.search(r'\bspectating\b', banner))
    reboot_wait = bool(re.search(r'\bwaiting to be rebooted\b', center)
                       or (eliminated and re.search(r'\breboot\b', center))
                       or (watching and re.search(r'\breboot card\b', center)))
    return Hud(sequence=sequence,observed=observed,in_match=in_match,menu=menu,item=item,weapon=weapon,
               rarity=rarity if selection else None,rarity_confidence=confidence if selection else 0.,
               selection=selection,ammo=ammo,health=values.get('health'),shield=values.get('shield'),
               storm=bool(re.search(r'\byou (?:are|re) in the storm\b',center)),
               emote=bool(re.search(r'\b(stop emoting|stop emote|cancel emote)\b',lower+' '+center)),
               notice=notice,capture_ms=capture_ms,slot=slot if selection else None,
               slot_scan=tuple(slot_scan) if selection else (),
               spectating=not menu and watching,
               reboot_wait=not menu and reboot_wait,
               edit_mode=not menu and edit_context(center),
               edit_grid=edit_scan[0] if edit_context(center) and not menu else 0,
               edit_cells=tuple(edit_scan[1]) if edit_context(center) and not menu else (),
               edit_confidence=edit_scan[2] if edit_context(center) and not menu else 0.,
               resources=tuple(resources) if in_match and not menu else ())


class Observer:
    def __init__(self, foreground):
        self.foreground = foreground
        self.hud = Hud()
        self.status = 'Starting foreground HUD observer'
        self.diagnostics = {}
        self.stop_event = threading.Event()
        threading.Thread(target=lambda:asyncio.run(self.run()),daemon=True).start()

    async def run(self):
        try:
            from winrt.windows.media.ocr import OcrEngine
            from winrt.windows.globalization import Language
            from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
            from winrt.windows.storage.streams import DataWriter
            engine = OcrEngine.try_create_from_language(Language('en-US'))
            if engine is None:
                raise RuntimeError('English Windows OCR language is unavailable')
            user32=C.windll.user32
            user32.GetForegroundWindow.restype=W.HWND
            user32.GetClientRect.argtypes=[W.HWND,C.POINTER(W.RECT)]
            user32.ClientToScreen.argtypes=[W.HWND,C.POINTER(W.POINT)]
            async def read(image,origin=(0,0),whole=(1,1),lines=False,scale=1):
                if scale != 1:
                    image=image.resize((image.width*scale,image.height*scale))
                image=image.convert('RGBA')
                writer=DataWriter()
                writer.write_bytes(image.tobytes('raw','BGRA'))
                bitmap=SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(),BitmapPixelFormat.BGRA8,image.width,image.height,BitmapAlphaMode.IGNORE)
                try:
                    result=await engine.recognize_async(bitmap)
                    if not lines:
                        return result.text
                    return [(word.text,(origin[0]+word.bounding_rect.x/scale)/whole[0],
                             (origin[1]+(word.bounding_rect.y+word.bounding_rect.height/2)/scale)/whole[1]) for line in result.lines for word in line.words]
                finally:
                    bitmap.close(); writer.close()
            sequence=0
            capture=ClientCapture()
            while not self.stop_event.is_set():
                if not self.foreground():
                    self.hud=Hud()
                    self.status='Waiting for foreground Fortnite'
                    capture.close()
                    await asyncio.sleep(.35)
                    continue
                started=time.monotonic()
                try:
                    hwnd=user32.GetForegroundWindow()
                    rect=W.RECT(); point=W.POINT(0,0)
                    if not user32.GetClientRect(hwnd,C.byref(rect)) or not user32.ClientToScreen(hwnd,C.byref(point)):
                        raise RuntimeError('Cannot locate Fortnite client')
                    w,h=rect.right,rect.bottom
                    if w < 640 or h < 400:
                        raise RuntimeError('Fortnite client is minimized or too small')
                    shot,captured_at=capture.grab((point.x,point.y,point.x+w,point.y+h))
                    # Exclude minimap and inventory squares from event text.
                    center=await read(shot.crop((int(w*.20),int(h*.14),int(w*.82),int(h*.79))))
                    spectator=await read(shot.crop((int(w*.20),0,int(w*.80),int(h*.14))))
                    item=await read(shot.crop((int(w*.56),int(h*.875),int(w*.753),int(h*.94))),scale=4)
                    bars=stat_bars(shot)
                    stats=[]
                    rows = [row for _, row in bars.values()]
                    empty_row = empty_shield_row(bars)
                    if empty_row is not None:
                        rows.append(empty_row)
                    for row in rows:
                        x,y=int(w*.166),int(h*(row-.012))
                        stats.extend(await read(shot.crop((x,y,int(w*.19),int(h*(row+.012)))),(x,y),(w,h),True,scale=4))
                    ammo=await read(shot.crop((int(w*.704),int(h*.892),int(w*.741),int(h*.925))),scale=4)
                    resource_origin=(int(w*.78),int(h*.68))
                    resource_words=await read(shot.crop((*resource_origin,w,int(h*.88))),resource_origin,(w,h),True,scale=2)
                    resources=resource_counts(resource_words,(w,h))
                    edit_scan=edit_grid(shot,edit_context(center))
                    slot_diagnostics={}
                    selection,rarity,confidence=selected_slot(shot,slot_diagnostics)
                    slot,slot_scan=slot_index(selection,(w,h)),scan_slots(shot)
                    sequence+=1
                    observed=time.monotonic()
                    if hwnd != user32.GetForegroundWindow() or not self.foreground():
                        self.hud=Hud()
                        continue
                    self.diagnostics={'item_text':item[:500], 'ammo_text':ammo[:100],
                                      'stats':stats, 'bars':bars, 'client_size':(w,h), 'slot_scan':slot_scan,
                                      'resource_words':resource_words, 'resources':resources,
                                      'edit_scan':edit_scan, 'edit_context':edit_context(center),
                                      **slot_diagnostics}
                    self.hud=parse_hud(sequence,captured_at,center,item,stats,bars,selection,rarity,confidence,
                                       round((observed-started)*1000),ammo_text=ammo,slot=slot,slot_scan=slot_scan,
                                       spectator_text=spectator,resources=resources,edit_scan=edit_scan)
                    current=self.hud
                    self.status=f'DirectX HUD: {"match" if current.in_match else "waiting for match HUD"}; {current.item or current.weapon or "item unknown"}; rarity {current.rarity or "unknown"} ({current.rarity_confidence:.0%})'
                except Exception as exc:
                    self.hud=Hud()
                    self.status=f'HUD capture unavailable: {str(exc)[:160]}'
                await asyncio.sleep(max(.10,.35-(time.monotonic()-started)))
            capture.close()
        except Exception as exc:
            self.status=f'Automatic HUD detection unavailable: {exc}'
