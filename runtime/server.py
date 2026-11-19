"""Razer MCP: bounded diagnostics, backed-up app settings, and local RGB control."""
from __future__ import annotations
import asyncio
from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Annotated, Literal
import uuid
import winreg
from mcp.server.fastmcp import FastMCP
from pydantic import Field
from effects import HUD_HEALTH, HUD_SHIELD, HUD_RARITY, EFFECTS, frame, compose, slot_overlay, bungee_overlay, held_rarity
from music import WHEEL_PLATE, WHEEL_GLYPH
from moments import REBOOT_PROMPT
from gameplay import Gameplay
from sdk import Chroma, DEVICES
from layouts import device_layouts
import appstate

ROOT = Path(os.environ.get('FORTNITE_CHROMA_HOME', str(Path(__file__).resolve().parents[1])))
APPS = r'SOFTWARE\WOW6432Node\Razer Chroma SDK\Apps'
STATE = ROOT / 'state.json'
BACKUPS = ROOT / 'backups'
INBOX = ROOT / 'commands'
for directory in (BACKUPS, INBOX): directory.mkdir(exist_ok=True)
MUTATION = asyncio.Lock()
READ = {'readOnlyHint':True,'destructiveHint':False,'idempotentHint':True,'openWorldHint':False}
WRITE = {'readOnlyHint':False,'destructiveHint':False,'idempotentHint':False,'openWorldHint':False}
mcp = FastMCP('razer_mcp', instructions='Control only the local Razer SDK and Fortnite Chroma controller. SDK acceptance does not verify physical LEDs. Read capabilities before claiming automatic game events. Registry writes are backed up. No game memory, injection, or game input automation.')

def controller_state():
    try:
        result=json.loads(STATE.read_text())
        result['fresh']=0 <= time.time()-result['timestamp'] < 4
        return result
    except (OSError,ValueError,KeyError):
        return {'fresh':False,'output_armed':False,'physical_verified':False}

def apps():
    result=[]
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, APPS) as parent:
        i=0
        while True:
            try: name=winreg.EnumKey(parent,i)
            except OSError: break
            i+=1
            with winreg.OpenKey(parent,name) as child:
                row={'executable':name}
                for key in ('Title','Path','Enable','DevicesSupported','Category'):
                    try: row[key]=winreg.QueryValueEx(child,key)[0]
                    except OSError: pass
                result.append(row)
        settings={}
        for key in ('Enable','PriorityList','Active'):
            try: settings[key]=winreg.QueryValueEx(parent,key)[0]
            except OSError: pass
    return {'settings':settings,'apps':result}

def powershell(script):
    done=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],capture_output=True,text=True,timeout=20,creationflags=subprocess.CREATE_NO_WINDOW)
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[:1000] or 'Windows diagnostic command failed')
    return json.loads(done.stdout) if done.stdout.strip() else []

def snapshot_registry(target, name):
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,target) as key:
        previous,kind=winreg.QueryValueEx(key,name)
    record={'target':target,'name':name,'previous':previous,'kind':kind,'timestamp':time.time()}
    backup=BACKUPS / f'{time.time_ns()}-{uuid.uuid4().hex[:8]}.json'
    backup.write_text(json.dumps(record,indent=2))
    return record,backup

def set_registry(target,name,value,kind):
    record,backup=snapshot_registry(target,name)
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,target,0,winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key,name,0,kind,value)
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,target) as key:
        actual=winreg.QueryValueEx(key,name)[0]
    return {'previous':record['previous'],'actual':actual,'backup':str(backup),'restart_or_refresh_may_be_required':True}

@mcp.tool(annotations=READ)
async def razer_get_status() -> dict:
    """Read local Razer services, processes, SDK installation, and controller heartbeat. Running services and zero SDK return codes are not proof of visible lighting."""
    try:
        diagnostics=await asyncio.to_thread(powershell,"$services=@(Get-Service -Name '*Razer*','*Chroma*' -ErrorAction SilentlyContinue | Select-Object Name,@{n='status';e={$_.Status.ToString()}}); $processes=@(Get-Process -Name '*Razer*','FortniteClient-Win64-Shipping' -ErrorAction SilentlyContinue | Select-Object ProcessName,Id); @{services=$services;processes=$processes}|ConvertTo-Json -Depth 4 -Compress")
        diagnostics['available']=True
    except (subprocess.TimeoutExpired, OSError, RuntimeError, ValueError) as error:
        # A slow Windows service query must not hide the renderer's own heartbeat.
        diagnostics={'available':False,'error':str(error)[:1000]}
    core=Path(os.environ['SystemRoot'])/'System32'/'RzChromatic64.dll'
    flags=appstate.read_flags('pythonw.exe')
    problem=appstate.problem(flags)
    return {'windows':diagnostics,'sdk_installed':core.exists(),
            'sdk_backend':'RzChromatic64 Unicode core','sdk_path':str(core),
            'chroma_apps':apps()['settings'],'renderer_app':flags,
            'warnings':[problem] if problem else [],'controller':controller_state()}

@mcp.tool(annotations=READ)
async def razer_list_devices() -> dict:
    """List currently present Razer USB devices from Windows Plug and Play. USB presence does not establish Chroma output ownership or per-LED capability."""
    rows=await asyncio.to_thread(powershell,"@(Get-PnpDevice -PresentOnly -ErrorAction Stop | Where-Object {$_.InstanceId -like 'USB\\VID_1532*'} | Select-Object FriendlyName,Status,InstanceId)|ConvertTo-Json -Depth 3 -Compress")
    return {'devices':rows,'render_targets':{k:{'rows':v[2],'columns':v[3]} for k,v in DEVICES.items()}}

@mcp.tool(annotations=READ)
def razer_get_device_layouts() -> dict:
    """Read installed device LED maps, frame geometry and fresh connection evidence without opening an SDK session. Installed maps and accepted commands do not verify physical lighting."""
    return device_layouts(controller=controller_state())

@mcp.tool(annotations=READ)
def razer_list_chroma_apps() -> dict:
    """Read installed Chroma app enable flags and priority order, including Fortnite. Use exact executable names from this result in setting tools."""
    return apps()

@mcp.tool(annotations=WRITE)
async def razer_set_app_enabled(executable: Annotated[str,Field(min_length=1,max_length=160,pattern=r'^[A-Za-z0-9_. -]+\.exe$')], enabled: bool) -> dict:
    """Enable/disable one existing Chroma app; back up its previous flag and verify readback. Does not change the executable, game files, or other apps. An elevated SDK installation may reject writes."""
    async with MUTATION:
        existing={x['executable'] for x in apps()['apps']}
        if executable not in existing: raise ValueError('App not registered; call razer_list_chroma_apps for exact executable names.')
        return set_registry(APPS+'\\'+executable,'Enable',int(enabled),winreg.REG_DWORD)

@mcp.tool(annotations=WRITE)
async def razer_set_app_priority(executables: Annotated[list[str],Field(min_length=1,max_length=100)]) -> dict:
    """Set ordered Chroma priority for existing apps, preserving omitted entries. Back up and verify the registry value. Choose the custom Python app first only when testing custom output; Fortnite first favors its native integration."""
    async with MUTATION:
        current=apps(); existing={x['executable'] for x in current['apps']}
        if len(set(executables))!=len(executables) or any(x not in existing for x in executables):
            raise ValueError('Provide unique exact executable names from razer_list_chroma_apps.')
        prior=[x for x in current['settings'].get('PriorityList','').split(';') if x]
        order=executables+[x for x in prior if x not in executables]
        return set_registry(APPS,'PriorityList',';'.join(order),winreg.REG_SZ)

@mcp.tool(annotations=WRITE)
async def razer_name_custom_app() -> dict:
    """Give this controller's registered pythonw.exe Chroma app its friendly title. Backs up and verifies the title only; does not alter Razer binaries or Studio profiles. Other Python Chroma integrations share this executable registration."""
    async with MUTATION:
        current=next((x for x in apps()['apps'] if x['executable']=='pythonw.exe'),None)
        if current is None: raise ValueError('Start controller output once to register pythonw.exe first.')
        expected=Path(sys.base_prefix)/'pythonw.exe'
        if Path(current.get('Path','')).resolve()!=expected.resolve():
            raise ValueError('Registered pythonw.exe belongs to another Python installation; leaving it unchanged.')
        return set_registry(APPS+'\\pythonw.exe','Title','Fortnite Chroma Custom Lighting',winreg.REG_SZ)

@mcp.tool(annotations=READ)
def razer_list_effects() -> dict:
    """Return the complete effect catalog, durations in seconds, native device geometries, and exact event-detection limits. A listed effect is not automatically detected gameplay."""
    return {'catalog_version':(Path(__file__).resolve().parents[1] / 'VERSION').read_text().strip(),
            'hud_rgb':{'health':HUD_HEALTH, 'shield':HUD_SHIELD, 'rarities':HUD_RARITY,
                       'wheel_plate':WHEEL_PLATE, 'wheel_glyph':WHEEL_GLYPH, 'reboot_prompt':REBOOT_PROMPT},
            'effects':{name:asdict(effect) for name,effect in EFFECTS.items()},'device_targets':list(DEVICES),
            'detection':{
                'provider':'foreground local HUD + input inference, not native Fortnite telemetry',
                'storm':'specific English in-storm warning; fresh observations only; burst overlays return to purple while the cue remains visible',
                'consumables':'selected item OCR plus held use input; cancels on release or item change; layout dependent',
                'harvesting':'middle-click equip tracking or pickaxe HUD, then center-out burst per left click; held cadence estimated at 0.65s; material independent',
                'firing':'selected weapon/ammo HUD plus click or magazine decrease; center burst uses rarity after two confident selected-slot readings; unknown stays neutral',
                'damage':'numeric health/shield OCR aligned with HUD bars; shield-break requires observed zero, missing is unknown',
                'reload':'magazine increases with same selected slot; indicates refill completion, not reload start',
                'notifications':'specific victory, placed, eliminated, downed and reboot text after recognized match HUD',
                'dj':'emote keybinds (Locker emote 1-8, Replay Last Emote, or the emote wheel plus a click or hold-release) or a visible stop-emote cue start the real system-output audio FFT; movement, clicks, build/jump/slot keys or 90 s end it; input inference, not emote telemetry',
                'quickbar':'keys 1-5 show slot rarities learned from unselected tile colors (two matching scans) and the stable selected rarity; the mouse front shows the previous slot, its center the held item, and the rear the next; the bungee keeps previous/held/next steady across its full left arc/front center/full right arc, skipping empty slots and wrapping through the pickaxe; common and empty tiles read as unknown',
                'other_actions':'build/edit/sprint/jump/slide/interact use local keybind inference; weakpoint/glide/swim/vehicle and standalone rarity swatches are manual previews only',
                'calibration':'health, shield, four quickbar rarities, wheel plate and glyphs, and reboot prompt sampled from local recorded gameplay; storm interior and material colors remain provisional',
                'reboot_wait':'fresh center reboot prompt with elimination or spectator banner, or explicit waiting-to-be-rebooted text; paired wrist-rest pulses',
                'impact_meter':'numeric loss draws remaining health or shield on the wrist rest; the lost portion recedes over 0.45 seconds'},
            'privacy':'screen crops processed locally; output audio loopback only; no microphone, game memory access, injection, or stored screenshots/audio',
            'physical_verified':False}

@mcp.tool(annotations=WRITE)
async def razer_open_controller() -> dict:
    """Show the local Fortnite Chroma window, including a controller started in the background. Reuses a live controller without changing its lighting settings; a new controller starts with output off. Returns its heartbeat, not visual verification of the window."""
    async with MUTATION:
        if controller_state()['fresh']: return await queue({'action':'show'})
        pythonw=Path(sys.executable).with_name('pythonw.exe')
        with (ROOT/'controller.log').open('a',encoding='utf-8') as log:
            process=subprocess.Popen([str(pythonw),str(ROOT/'runtime'/'controller.py')],cwd=ROOT,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(450):
            state=controller_state()
            if state['fresh']: return state
            if process.poll() is not None: break
            await asyncio.sleep(.1)
        raise RuntimeError('Controller did not publish a heartbeat. Inspect controller.log with razer_read_log.')

async def queue(command):
    if not controller_state()['fresh']: raise ValueError('Controller is not running. Call razer_open_controller first.')
    token=uuid.uuid4().hex
    command.update(id=token,timestamp=time.time())
    path=INBOX/f'{time.time_ns()}-{token}.json'
    temp=path.with_suffix('.tmp'); temp.write_text(json.dumps(command)); temp.replace(path)
    for _ in range(35):
        state=controller_state()
        if token in state.get('acknowledged',[]): return {'acknowledged':True,'controller':state,'physical_verified':False}
        await asyncio.sleep(.1)
    path.unlink(missing_ok=True)
    raise RuntimeError('Controller did not acknowledge within 3.5 seconds. Check its heartbeat before retrying.')

@mcp.tool(annotations=WRITE)
async def razer_control_lighting(
    action: Literal['start','stop','effect','configure'], effect: str | None=None,
    brightness: Annotated[float | None,Field(ge=0,le=1)]=None,
    allow_outside_fortnite: bool | None=None, automatic_hud: bool | None=None,
    harvest_mode: Literal['off','equipped','held'] | None=None,
    pickaxe_key: Literal['MiddleMouse','1','F','Mouse4','Mouse5'] | None=None,
    dj_scale: Annotated[float | None,Field(ge=.25,le=3)]=None,
    dj_decay: Annotated[float | None,Field(ge=.05,le=1.5)]=None,
    dj_background: bool | None=None,
    keyboard_extended: bool | None=None,
) -> dict:
    """Control the running local renderer. Start sends frames whenever the Fortnite game process is running, including loading and Alt-Tab, unless allow_outside_fortnite is used for a test. HUD/input inference stays foreground-only. Closing the game or Stop releases the SDK. Automatic startup resumes on the next game launch. Effect IDs come from razer_list_effects; DJ/storm persist until reset to idle. DJ scale controls bar height; decay is the time in seconds to fall to 1/e; background enables the reactive rainbow behind bars. keyboard_extended selects the 8x24 CHROMA_CUSTOM2 keyboard frame that also drives the Huntsman Elite underglow/wrist rest (default on; false returns to the 6x22 key-only frame; the SDK falls back by itself if the extended frame is rejected). Settings last for this controller session. Acknowledgement means software processing, not visible LEDs. Harvesting uses equip-key tracking and input-inferred swing timing; held mode treats all left clicks as swings."""
    if effect is not None and effect not in EFFECTS: raise ValueError('Unknown effect. Call razer_list_effects for valid IDs.')
    if action=='effect' and effect is None: raise ValueError('effect is required when action is effect')
    command={'action':action}
    if effect is not None: command['mode']=effect
    if brightness is not None: command['brightness']=brightness
    if allow_outside_fortnite is not None: command['allow_preview']=allow_outside_fortnite
    if automatic_hud is not None: command['automatic']=automatic_hud
    if harvest_mode is not None: command['harvest']=harvest_mode
    if pickaxe_key is not None: command['pickaxe_key']=pickaxe_key
    if dj_scale is not None: command['dj_scale']=dj_scale
    if dj_decay is not None: command['dj_decay']=dj_decay
    if dj_background is not None: command['dj_background']=dj_background
    if keyboard_extended is not None: command['keyboard_extended']=keyboard_extended
    async with MUTATION: return await queue(command)

@mcp.tool(annotations=WRITE)
async def razer_preview_effect(effect: str='mini', seconds: Annotated[float,Field(ge=.2,le=15)]=3, brightness: Annotated[float,Field(ge=0,le=1)]=.5) -> dict:
    """Briefly send a chosen effect directly to all six Chroma device categories, then release the SDK. Requires controller output stopped. DJ preview is silent because audio capture belongs to the controller. Returns per-device SDK codes; zero does not prove connected devices or physical lighting."""
    if effect not in EFFECTS: raise ValueError('Unknown effect. Call razer_list_effects.')
    if controller_state().get('sdk_initialized'): raise ValueError('Stop controller lighting first with razer_control_lighting(action="stop").')
    def render():
        sdk=Chroma(); frames=0
        try:
            sdk.start()
            started=time.monotonic()
            while time.monotonic()-started<seconds:
                sdk.send(frame(effect,time.monotonic()-started,brightness=brightness)); frames+=1
                time.sleep(.05)
            return {'effect':effect,'frames_sent':frames,'sdk_results':sdk.last,'physical_verified':False,'sdk_released':True}
        finally: sdk.stop()
    async with MUTATION: return await asyncio.to_thread(render)

@mcp.tool(annotations=READ)
def razer_get_gameplay() -> dict:
    """Read what the running controller currently infers from the Fortnite HUD and input: base scene (idle/storm/dj), active effect, remembered quickbar rarities per slot 1-5, selected slot, emote/emote-wheel state, the latest tile-color scan and recent effect history. Inference only, not game telemetry; 'fresh' is false when the controller heartbeat is older than 4 s."""
    state=controller_state()
    if 'gameplay' not in state:
        raise ValueError('No controller heartbeat. Call razer_open_controller, or razer_get_status to diagnose.')
    diagnostics=state.get('observer_diagnostics') or {}
    return {'fresh':state['fresh'],'controller_version':state.get('controller_version'),
            'foreground_fortnite':state.get('foreground_fortnite'),'mode':state.get('mode'),
            'observer':state.get('observer'),'gameplay':state['gameplay'],
            'lighting':state.get('lighting'),'build_pad':state.get('build_pad'),
            'build_scan':{'resources':diagnostics.get('resources'),'edit_scan':diagnostics.get('edit_scan')},
            'slot_scan':diagnostics.get('slot_scan'),'keybinds':state.get('keybinds'),
            'physical_verified':False}

Rarity = Literal['common','uncommon','rare','epic','legendary','mythic','exotic']

@mcp.tool(annotations=WRITE)
async def razer_preview_quickbar(
    slots: Annotated[dict[int,Rarity],Field(description='Quickbar slot 1-5 -> rarity; omit empty slots. Example {1:"legendary",2:"rare",4:"epic"}')],
    current: Annotated[int,Field(ge=0,le=5,description='Selected slot; 0 is the pickaxe')]=1,
    seconds: Annotated[float,Field(ge=.2,le=15)]=4, brightness: Annotated[float,Field(ge=0,le=1)]=.8) -> dict:
    """Preview the quickbar overlay without a match: keys 1-5 in slot rarity colors (selected pulses), mouse scroll wheel = previous slot, logo/underglow = next slot, over the idle scene. Requires controller output stopped (razer_control_lighting action=stop), then releases the SDK. Returns the computed neighbors and per-device SDK codes; zero does not prove physical LEDs."""
    if any(not 1 <= slot <= 5 for slot in slots): raise ValueError('Slots must be 1-5; slot 0 is always the pickaxe.')
    if controller_state().get('sdk_initialized'): raise ValueError('Stop controller lighting first with razer_control_lighting(action="stop").')
    game=Gameplay(); game.slots=dict(slots)
    view={'current':current,'slots':dict(slots),'previous':game.neighbor(current,-1),'next':game.neighbor(current,1)}
    def render():
        sdk=Chroma(); frames=0
        try:
            sdk.start()
            started=time.monotonic()
            while time.monotonic()-started<seconds:
                now=time.monotonic()-started
                pixels=compose('idle',now,None,None,brightness,now,equipped_rarity=held_rarity(view))
                keyboard,mouse=slot_overlay(view,now,brightness)
                for (r,c),rgb in keyboard.items(): pixels[r][c]=rgb
                sdk.send(pixels,{'mouse':mouse,'bungee':bungee_overlay(view,brightness)}); frames+=1
                time.sleep(.05)
            return {'view':{**view,'slots':{str(k):v for k,v in view['slots'].items()}},'frames_sent':frames,
                    'sdk_results':sdk.last,'physical_verified':False,'sdk_released':True}
        finally: sdk.stop()
    async with MUTATION: return await asyncio.to_thread(render)

@mcp.tool(annotations=READ)
def razer_read_log(log: Literal['controller','sdk_python','sdk_service','sdk_server','sdk_apps']='controller', lines: Annotated[int,Field(ge=1,le=150)]=40) -> dict:
    """Read a bounded tail from a fixed Razer/controller diagnostic log. No arbitrary file access. SDK logs may report SynapseOnline, Access, and ActivePID; these distinguish API acceptance from output ownership."""
    directory=Path(os.environ.get('ProgramFiles(x86)',r'C:\Program Files (x86)'))/'Razer Chroma SDK'/'logs'
    paths={'controller':ROOT/'controller.log','sdk_python':directory/'pythonw.exe.log','sdk_service':directory/'RzSDKService.exe.log','sdk_server':directory/'RzSDKServer.exe.log','sdk_apps':directory/'RzAppManager.log'}
    path=paths[log]
    if not path.exists(): return {'path':str(path),'exists':False}
    with path.open('rb') as stream:
        size=stream.seek(0,2); offset=max(0,size-65536); stream.seek(offset-offset%2); raw=stream.read(65536)
    encoding='utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else ('utf-16-le' if b'\x00' in raw[:100] else 'utf-8')
    return {'path':str(path),'exists':True,'tail':raw.decode(encoding,errors='replace').splitlines()[-lines:]}

if __name__=='__main__':
    mcp.run(transport='stdio')
