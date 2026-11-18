"""Export a standalone, SDK-free preview using the actual numpad renderer."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'runtime'))
from builds import BuildPad, MAP, SHAPES, KEYS, MATERIALS, PLACEMENT_SECONDS, shape_keys


def pixels(pad, now):
    frame=pad.overlay(now)
    return [frame.get(KEYS[key['id']],(0,0,0)) for key in MAP['keys']]


def preview_data():
    data=dict(version=(ROOT/'VERSION').read_text().strip(),keys=MAP['keys'],
              seconds=PLACEMENT_SECONDS,frames=61,shapes={},edits={})
    for piece in SHAPES:
        pad=BuildPad()
        pad.active=True
        pad.piece=piece
        record=dict(held=pixels(pad,0),materials={})
        for material in MATERIALS:
            pad.placed=dict(at=0,piece=piece,keys=shape_keys(piece),material=material)
            record['materials'][material]=[pixels(pad,i*PLACEMENT_SECONDS/60) for i in range(61)]
        data['shapes'][piece]=record
    for side in (2,3):
        data['edits'][side]=[]
        for cell in range(side*side):
            values=[False]*(side*side)
            values[cell]=True
            pad=BuildPad()
            view=SimpleNamespace(edit_mode=True,edit_grid=side,edit_cells=values,edit_confidence=1.)
            pad.observe_edit(view)
            pad.observe_edit(view)
            pad.editing=True
            data['edits'][side].append(pixels(pad,0))
    return data


PAGE=r'''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fortnite Chroma · Build lighting preview</title>
<style>
:root{color-scheme:dark;font:16px/1.5 system-ui,sans-serif;background:#10151f;color:#edf3ff}
*{box-sizing:border-box}body{margin:0;padding:32px 20px}main{max-width:1000px;margin:auto}
h1{font-size:clamp(26px,4vw,40px);line-height:1.15;margin:0 0 10px}p{color:#aebbd0;margin:8px 0 20px}
.panels{display:grid;grid-template-columns:minmax(250px,1fr) minmax(280px,1fr);gap:24px;margin:28px 0}
.panel{background:#182130;border:1px solid #2b394e;border-radius:18px;padding:24px}
.badge{color:#bfd9ff;font-size:13px;letter-spacing:.05em;margin-bottom:18px}
#pad{display:grid;grid-template-columns:repeat(4,1fr);grid-template-rows:repeat(5,62px);gap:9px;max-width:350px;margin:12px auto}
.key{border:1px solid #3b485b;border-radius:9px;display:flex;align-items:center;justify-content:center;
background:#080d14;color:#626e82;font-weight:600;transition:color .04s,box-shadow .04s}
label{display:block;font-size:13px;color:#b4c3dc;margin-bottom:5px}select,button{font:inherit;color:#edf3ff;background:#222f43;
border:1px solid #465b79;border-radius:8px;padding:9px 12px;min-height:42px}select{width:100%;margin-bottom:18px}
button{cursor:pointer}button:hover{background:#304563}button:focus-visible,select:focus-visible,input:focus-visible{outline:3px solid #9dcaff;outline-offset:3px}
button:disabled{opacity:.45;cursor:default}#play{min-width:100px;background:#315f9d}.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
input[type=range]{width:100%;margin:16px 0;accent-color:#a7b4d1}#status{font-variant-numeric:tabular-nums;color:#bfd1ec;font-size:14px}
#editButtons{display:grid;gap:6px;margin:0 0 16px}#editButtons button{min-height:45px}.keep{background:#53647f}.cut{background:#0b1018}.unknown{background:#4c3a23}
.hint{font-size:13px;margin:16px 0 0}.footer{font-size:14px;border-top:1px solid #2b394e;padding-top:18px}
[hidden]{display:none!important}@media(max-width:700px){.panels{grid-template-columns:1fr}body{padding:24px 14px}.panel{padding:20px}}
@media(prefers-reduced-motion:reduce){.key{transition:none}}
</style>
<main><div class="badge" id="version"></div><h1>Build lighting preview</h1>
<p>Explore the numpad shapes, edit cells and construction shimmer without opening Fortnite.</p>
<div class="panels"><section class="panel" aria-label="Numpad lighting"><div id="pad"></div>
<p class="hint">Only the numpad is pictured. Your number-row hotbar, mouse and bungee keep their rarity colors.</p></section>
<section class="panel" aria-label="Preview controls">
<label for="mode">View</label><select id="mode"><option value="held">Held build</option><option value="placement">Placement shimmer</option><option value="edit">Edit grid</option></select>
<div id="buildControls"><label for="piece">Build shape</label><select id="piece"><option value="wall">Wall</option><option value="stair">Stair</option><option value="floor">Floor</option><option value="cone">Cone</option></select></div>
<div id="placementControls" hidden><label for="material">Material</label><select id="material"><option value="wood">Wood · staggered planks</option><option value="brick">Brick · stacked courses</option><option value="metal">Metal · diagonal sweep</option></select>
<div class="row"><button id="play" type="button">Play</button><output id="status" aria-live="polite"></output></div>
<label for="time" class="hint">Scrub the animation</label><input id="time" type="range" min="0" max="60" value="0" step="1"></div>
<div id="editControls" hidden><label for="side">Grid</label><select id="side"><option value="3">3 × 3 · wall</option><option value="2">2 × 2 · floor</option></select>
<div id="editButtons" aria-label="Simulated edit cells"></div><button id="reset" type="button">Restore all cells</button>
<p class="hint">Click a cell: keep → remove → uncertain. Removed and uncertain sections stay dark. This shows a settled mask; live cells require two fresh agreeing captures before relighting.</p></div>
</section></div>
<p class="footer">Frames come from the same Python renderer used by the controller. This local simulation does not connect to Razer or control the game. Live edit colors, construction timing and physical LED appearance still need calibration.</p>
</main><script id="frames" type="application/json">__DATA__</script><script>
'use strict';
const data=JSON.parse(document.getElementById('frames').textContent);
const el=id=>document.getElementById(id), pad=el('pad');
let playing=false,started=0,cells=[],nodes=[];
el('version').textContent=`FORTNITE CHROMA ${data.version} · OFFLINE RENDERER PREVIEW`;
for(const key of data.keys){const node=document.createElement('div');node.className='key';node.textContent=key.label;
node.style.gridColumn=`${key.x+1} / span ${key.width}`;node.style.gridRow=`${key.y+1} / span ${key.height}`;
node.title=`${key.id} · SDK ${key.sdk_row},${key.sdk_column}`;pad.append(node);nodes.push(node)}
function stop(){playing=false;el('play').textContent='Play'}
function editControls(){const side=+el('side').value;cells=Array(side*side).fill(true);const grid=el('editButtons');grid.replaceChildren();grid.style.gridTemplateColumns=`repeat(${side},1fr)`;
cells.forEach((_,i)=>{const button=document.createElement('button');button.type='button';button.onclick=()=>{cells[i]=cells[i]===true?false:cells[i]===false?null:true;render()};grid.append(button)});render()}
function render(){const mode=el('mode').value;el('buildControls').hidden=mode==='edit';el('placementControls').hidden=mode!=='placement';el('editControls').hidden=mode!=='edit';
let frame=data.shapes[el('piece').value].held;
if(mode==='placement'){const index=+el('time').value;frame=data.shapes[el('piece').value].materials[el('material').value][index];el('status').textContent=`${(index/60*data.seconds).toFixed(2)} / ${data.seconds.toFixed(2)} s`}
if(mode==='edit'){const side=+el('side').value;frame=data.keys.map(()=>[0,0,0]);cells.forEach((value,i)=>{
const button=el('editButtons').children[i];button.textContent=value===true?'Keep':value===false?'Remove':'Uncertain';button.className=value===true?'keep':value===false?'cut':'unknown';button.setAttribute('aria-label',`Cell ${i+1}: ${button.textContent}`);
if(value===true)data.edits[side][i].forEach((rgb,k)=>{if(rgb.some(Boolean))frame[k]=rgb})})}
frame.forEach((rgb,i)=>{const lit=rgb.some(Boolean),color=`rgb(${rgb.join(',')})`;nodes[i].style.color=lit?color:'#626e82';nodes[i].style.borderColor=lit?color:'#3b485b';nodes[i].style.boxShadow=lit?`inset 0 0 24px ${color.replace('rgb(','rgba(').replace(')',',.25)')},0 0 14px ${color.replace('rgb(','rgba(').replace(')',',.17)')}`:'none'})}
function step(now){if(!playing)return;const t=Math.min(1,(now-started)/(data.seconds*1000));el('time').value=Math.floor(t*60);render();if(t===1)stop();else requestAnimationFrame(step)}
el('play').onclick=()=>{if(playing){stop();return}playing=true;el('play').textContent='Pause';if(+el('time').value===60)el('time').value=0;started=performance.now()-(+el('time').value/60)*data.seconds*1000;requestAnimationFrame(step)};
for(const id of ['mode','piece','material'])el(id).onchange=()=>{stop();el('time').value=0;render()};
el('time').oninput=()=>{stop();render()};el('side').onchange=()=>{stop();editControls()};el('reset').onclick=editControls;
editControls();
</script></html>'''


def main():
    output=ROOT/'workshop/build-renderer-preview.html'
    payload=json.dumps(preview_data(),separators=(',',':')).replace('<','\\u003c')
    output.write_text(PAGE.replace('__DATA__',payload),encoding='utf8')
    print(json.dumps({'preview':str(output),'bytes':output.stat().st_size,
                      'source':'runtime/builds.py','sdk_initialized':False}))


if __name__=='__main__':
    main()
