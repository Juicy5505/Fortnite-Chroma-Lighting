"""Read Alex's Battle Royale keyboard binds from Fortnite's local settings.

Fortnite stores binds in the binary ClientSettings.Sav as FortActionKeyMapping
records grouped per sub-game. Only the ESubGame::Athena (Battle Royale) table is
used. Parsing is read-only and best effort: any failure falls back to the binds
verified on ALEXPC on 2026-11-17, so lighting never depends on the file.
"""
import os
import re
import struct
from pathlib import Path

SAVE = Path(os.path.expandvars(r'%LOCALAPPDATA%\FortniteGame\Saved\Config\ClientSettings.Sav'))

# Unreal key names -> Windows virtual-key codes (only what roles can use).
VK = {'LeftMouseButton':1,'RightMouseButton':2,'MiddleMouseButton':4,'ThumbMouseButton':5,
      'ThumbMouseButton2':6,'BackSpace':8,'Tab':9,'Enter':0x0D,'LeftShift':0xA0,'RightShift':0xA1,
      'LeftControl':0xA2,'RightControl':0xA3,'LeftAlt':0xA4,'RightAlt':0xA5,'CapsLock':0x14,
      'Escape':0x1B,'SpaceBar':0x20,'Zero':0x30,'One':0x31,'Two':0x32,'Three':0x33,'Four':0x34,
      'Five':0x35,'Six':0x36,'Seven':0x37,'Eight':0x38,'Nine':0x39,'Tilde':0xC0,'Slash':0xBF,
      'Backslash':0xDC,'Equals':0xBB,'Hyphen':0xBD,'Semicolon':0xBA,'Comma':0xBC,'Period':0xBE}
VK.update({chr(c):c for c in range(ord('A'),ord('Z')+1)})
VK.update({f'F{n}':0x6F+n for n in range(1,13)})
VK.update({f'NumPad{name}':0x60+n for n,name in enumerate(
    ('Zero','One','Two','Three','Four','Five','Six','Seven','Eight','Nine'))})

# Role -> Fortnite action names. Build pieces use the Building-group hotbar keys.
ROLES = {'jump':('Jump',),'sprint':('Sprint',),'crouch':('Crouch',),'use':('Use',),
         'edit':('PerformBuildingEditInteraction',),'pickaxe':('HotbarKey1',),
         'build':('HotbarKeyF1','HotbarKeyF2','HotbarKeyF3','HotbarKeyF4','HotbarKeyF5'),
         'slots':('HotbarKey2','HotbarKey3','HotbarKey4','HotbarKey5','HotbarKey6'),
         'build_toggle':('SwitchQuickbar',),
         'build_wall':('HotbarKeyF1',),'build_floor':('HotbarKeyF2',),
         'build_stair':('HotbarKeyF3',),'build_cone':('HotbarKeyF4',),
         # Emote keys start an emote directly; the picker (wheel) needs a selection.
         'emote':tuple(f'LockerEmote{n}' for n in range(1,9))+('ReplayLastEmote',),
         'emote_picker':('EmotePicker',)}
# Tab/Escape/Enter already block input (inventory, menus, chat); never a role key.
RESERVED = frozenset((9,0x0D,0x1B))

# Verified from ClientSettings.Sav (Athena table + ConfigCustom_Athena profile).
ALEX_DEFAULTS = {'jump':('SpaceBar',),'sprint':('LeftControl',),'crouch':('ThumbMouseButton',),
                 'use':('E',),'edit':('G',),'pickaxe':('MiddleMouseButton','N'),
                 'build':('CapsLock','F','LeftShift','ThumbMouseButton2','T'),
                 'slots':('One','Two','Three','Four','Five'),'build_toggle':('Q',),
                 'emote':('NumPadOne','NumPadTwo','NumPadThree','NumPadFour','NumPadFive',
                          'NumPadSix','NumPadSeven','NumPadEight','Backslash'),
                 'emote_picker':('B',),
                 'build_wall':('CapsLock',),'build_floor':('F',),
                 'build_stair':('LeftShift',),'build_cone':('ThumbMouseButton2',)}


def _fstring(data, start):
    for off in range(start, min(start+40, len(data)-4)):
        size = struct.unpack_from('<i', data, off)[0]
        end = off+4+size
        if 1 <= size <= 80 and end <= len(data) and data[end-1] == 0:
            text = data[off+4:end-1]
            if all(32 <= ch < 127 for ch in text):
                return text.decode()
    return None


def parse_records(data):
    """Yield dicts with action, group and key names from FortActionKeyMapping records."""
    records, current = [], None
    for match in re.finditer(rb'(ActionName|ActionGroup|KeyBind1|KeyBind2)\x00', data):
        tag = match.group(1).decode()
        if tag == 'ActionName':
            at = data.find(b'NameProperty\x00', match.end(), match.end()+40)
            current = {'action': _fstring(data, at+13) if at >= 0 else None, 'offset': match.start()}
            records.append(current)
        elif current is None:
            continue
        elif tag == 'ActionGroup':
            at = data.find(b'EFortInputActionGroup::', match.end(), match.end()+200)
            if at >= 0:
                current['group'] = data[at+23:data.find(b'\x00', at)].decode(errors='replace')
        else:
            at = data.find(b'KeyName\x00', match.end(), match.end()+200)
            at = data.find(b'NameProperty\x00', at, at+40) if at >= 0 else -1
            current[tag] = _fstring(data, at+13) if at >= 0 else None
    return records


def athena_records(data):
    marker = data.find(b'ESubGame::Athena\x00')
    while marker >= 0 and data.find(b'UserActionBindings\x00', marker, marker+80) < 0:
        marker = data.find(b'ESubGame::Athena\x00', marker+1)
    if marker < 0:
        return []
    following = data.find(b'UserActionBindings\x00', data.find(b'UserActionBindings\x00', marker)+1)
    stop = following if following >= 0 else len(data)
    return [r for r in parse_records(data[marker:stop]) if r.get('action')]


def resolve(records):
    """Map each role to a frozenset of virtual-key codes (last keyboard bind wins)."""
    names = {}
    for record in records:
        keys = tuple(k for k in (record.get('KeyBind1'), record.get('KeyBind2'))
                     if k and k not in ('None', 'Invalid') and not k.startswith('Gamepad'))
        if keys:
            names.setdefault(record['action'], {})[record.get('group')] = keys
    binds = {}
    for role, actions in ROLES.items():
        found = []
        for action in actions:
            groups = names.get(action, {})
            # Prefer the in-match group (combat/building) over menu-wide AllModes.
            chosen = next((groups[g] for g in groups if g != 'AllModes'), groups.get('AllModes', ()))
            found.extend(chosen)
        binds[role] = found
    return binds


def to_codes(named):
    return {role: frozenset(VK[k] for k in keys if k in VK and VK[k] not in RESERVED)
            for role, keys in named.items()}


def load(path=SAVE):
    """Return (role -> frozenset(vk), source description)."""
    try:
        named = resolve(athena_records(Path(path).read_bytes()))
        codes = to_codes(named)
        if codes.get('jump') and codes.get('build'):
            return codes, f'Fortnite settings ({Path(path).name})'
    except (OSError, ValueError, struct.error):
        pass
    return to_codes(ALEX_DEFAULTS), 'built-in ALEXPC binds'
