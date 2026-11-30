#!/usr/bin/env python3
"""Build a drag-and-drop furniture planner (one standalone HTML file) from a layout JSON.

Usage:
    python editor.py layout.json -o planner.html

In the planner: drag pieces (mouse or finger), tap to select, Rotate / arrow buttons
(or R and arrow keys; Shift = 10× step), Undo (Ctrl/Cmd+Z), Reset. Pieces dropped in
another room move into it. Clearance problems show live: red = error (overlap,
outside walls, blocked door swing), amber = warning (tight passage, door approach,
tall piece in front of a window). "Copy layout" puts the updated JSON on the
clipboard; "Download" saves it (works when the file is opened locally). Paste the
JSON back to Claude, or save it over the layout file, to keep the new arrangement.
No external libraries; works offline.
"""
import argparse
import json
import os
import sys
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from layout import load  # noqa: E402
import floorplan  # noqa: E402


def data_for(L):
    find = floorplan.space_finder(L)
    rooms = [dict(name=r["name"], x=r["x"], y=r["y"], w=r["w"], h=r["h"],
                  floor=r.get("floor", "#efe9df"), space=find(r["name"])) for r in L.rooms.values()]
    openings = []
    for o in L.openings:
        d = dict(type=o["type"], axis=o["axis"], a=o["a"], b=o["b"], width=o["width"])
        if o["type"] == "door":
            d.update(hinge=o["hinge_pt"], jamb=o["jamb_pt"], leaf=o["leaf_pt"])
        openings.append(d)
    zones = [dict(label=label, kind=kind, box=box, sill=o["sill"]) for label, kind, box, o in floorplan.opening_zones(L)]
    return dict(title=L.title, units=L.units, cm=L.cm, wall=L.wall, rooms=rooms, openings=openings,
                zones=zones, furniture=L.spec.get("furniture", []), spec=L.spec)


HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>__TITLE__ — furniture planner</title>
<style>
:root{--bg:#f3f2ee;--fg:#24251f;--muted:#6a6c62;--panel:#ffffff;--line:#d8d8d0;--accent:#3d5a80;--err:#c0392b;--warn:#d68910;--paper:#fbfaf7}
@media (prefers-color-scheme:dark){:root{--bg:#1a1b18;--fg:#ecece6;--muted:#a2a498;--panel:#24251f;--line:#3a3b35;--accent:#8fb3e0;--err:#ff7a6b;--warn:#f5b041;color-scheme:dark}}
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:var(--bg);color:var(--fg);font:14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif}
.app{display:grid;grid-template-columns:minmax(0,1fr) 300px;height:100%}
@media (max-width:820px){.app{grid-template-columns:1fr;grid-template-rows:minmax(0,1fr) auto}}
.stage{position:relative;overflow:hidden;padding:max(8px,env(safe-area-inset-top,0px)) max(8px,env(safe-area-inset-right,0px)) 8px max(8px,env(safe-area-inset-left,0px))}
svg{width:100%;height:100%;display:block;touch-action:none;user-select:none;-webkit-user-select:none;background:var(--paper);border:1px solid var(--line);border-radius:6px}
aside{background:var(--panel);border-left:1px solid var(--line);display:flex;flex-direction:column;min-height:0;padding:12px max(12px,env(safe-area-inset-right,0px)) max(12px,env(safe-area-inset-bottom,0px)) 12px;gap:10px}
@media (max-width:820px){aside{border-left:0;border-top:1px solid var(--line);max-height:50vh;overflow:auto}}
h1{font-size:15px;margin:0}
.sel{font-weight:600}
aside>*{flex-shrink:0} aside>ul{flex-shrink:1}
.sel small{display:block;font-weight:400;color:var(--muted);font-variant-numeric:tabular-nums}
.tools{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}
button{font:inherit;padding:8px 6px;border:1px solid var(--line);border-radius:6px;background:transparent;color:inherit;cursor:pointer;min-height:40px}
button:hover{border-color:var(--fg)} button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
button.primary{background:var(--fg);color:var(--bg);border-color:var(--fg)}
button:disabled{opacity:.4;cursor:default}
.wide{grid-column:span 2}
.status{font-weight:600}
.status.ok{color:#2e7d32} .status.bad{color:var(--err)}
@media (prefers-color-scheme:dark){.status.ok{color:#7bd389}}
ul{list-style:none;margin:0;padding:0;overflow:auto;min-height:0;flex:1;display:grid;gap:6px;align-content:start}
li{padding:6px 8px;border-radius:6px;border-left:3px solid var(--warn);background:color-mix(in srgb,var(--warn) 10%,transparent);font-size:13px}
li.e{border-color:var(--err);background:color-mix(in srgb,var(--err) 10%,transparent)}
.hint{color:var(--muted);font-size:12px}
.toast{position:absolute;left:50%;bottom:20px;transform:translateX(-50%);background:var(--fg);color:var(--bg);padding:8px 14px;border-radius:6px;opacity:0;transition:opacity .2s;pointer-events:none}
.toast.on{opacity:1}
</style></head><body>
<div class="app">
  <div class="stage"><svg id="plan" aria-label="Floor plan; drag furniture to move it"></svg><div class="toast" id="toast"></div></div>
  <aside>
    <h1>__TITLE__</h1>
    <div class="sel" id="sel">Tap a piece to select it, then drag.</div>
    <div class="tools">
      <button id="rot" title="Rotate (R)">⟳ Rotate</button>
      <button id="up" aria-label="Nudge up">↑</button>
      <button id="undo" title="Undo (Ctrl+Z)">Undo</button>
      <button id="reset">Reset</button>
      <button id="left" aria-label="Nudge left">←</button>
      <button id="down" aria-label="Nudge down">↓</button>
      <button id="right" aria-label="Nudge right">→</button>
      <button id="snap" title="Snap step">Snap 5</button>
      <button id="copy" class="primary wide">Copy layout</button>
      <button id="dl" class="wide">Download</button>
    </div>
    <div class="status" id="status"></div>
    <ul id="issues"></ul>
    <p class="hint">Drag to move · R rotates · arrows nudge (Shift ×10) · drop into another room to move it there. Red = must fix, amber = check.</p>
  </aside>
</div>
<script>
const D = __DATA__;
const U = D.cm;                     // one centimetre in layout units
const svg = document.getElementById('plan');
const NS = 'http://www.w3.org/2000/svg';
const OPP = {N:'S',S:'N',E:'W',W:'E'}, CW = {N:'E',E:'S',S:'W',W:'N'};
let items = D.furniture.map((f,i) => ({...f, _id:i, kind:f.kind||'item', facing:f.facing||'S', h:f.h ?? (f.kind==='rug'?1*U:(f.kind==='stair'?250*U:75*U)), elevation:f.elevation||0}));
const initial = JSON.stringify(items);
const history = [];
let selected = null, snapStep = 5;
const roomBy = Object.fromEntries(D.rooms.map(r => [r.name, r]));

// ---------- geometry ----------
const fp = f => (f.facing==='N'||f.facing==='S') ? [f.w,f.d] : [f.d,f.w];
function box(f){ const r = roomBy[f.room], [w,d] = fp(f); return [r.x+f.x, r.y+f.y, r.x+f.x+w, r.y+f.y+d]; }
const gap = (a,b) => [Math.max(a[0],b[0]) - Math.min(a[2],b[2]), Math.max(a[1],b[1]) - Math.min(a[3],b[3])];
const overlap = (a,b,eps=0.5) => { const [gx,gy] = gap(a,b); return gx < -eps && gy < -eps; };
const solid = f => f.kind!=='rug' && f.kind!=='stair' && !f.elevation;
function fmt(v){ if (D.units==='cm') return v>=100 ? (v/100).toFixed(2)+' m' : Math.round(v)+' cm';
  const t=Math.round(v), ft=Math.floor(t/12), i=t%12; return ft ? `${ft}′${i}″` : `${i}″`; }
function clamp(f){ const r = roomBy[f.room], [w,d] = fp(f);
  f.x = Math.round(Math.min(Math.max(f.x,0), Math.max(r.w-w,0))*10)/10;
  f.y = Math.round(Math.min(Math.max(f.y,0), Math.max(r.h-d,0))*10)/10; }

// ---------- checks (mirror of floorplan.py) ----------
function check(){
  const errs=[], warns=[], bad={};
  const mark = (f,lvl) => { if (bad[f._id] !== 'e') bad[f._id] = lvl; };
  for (const f of items){ const r = roomBy[f.room], b = box(f);
    if (b[0] < r.x-0.5 || b[1] < r.y-0.5 || b[2] > r.x+r.w+0.5 || b[3] > r.y+r.h+0.5){ errs.push(`'${f.name}' extends outside the walls of ${r.name}.`); mark(f,'e'); } }
  const S = items.filter(solid);
  for (let i=0;i<S.length;i++) for (let j=i+1;j<S.length;j++){
    const a=S[i], b=S[j]; if (roomBy[a.room].space !== roomBy[b.room].space) continue;
    const A=box(a), B=box(b);
    if (overlap(A,B)){ errs.push(`'${a.name}' overlaps '${b.name}'.`); mark(a,'e'); mark(b,'e'); continue; }
    if (a.kind==='fixture' && b.kind==='fixture') continue;
    const [gx,gy] = gap(A,B);
    for (const [g,o] of [[gx,gy],[gy,gx]]) if (g > 1*U && g < 60*U && o < 0){ warns.push(`Only ${fmt(g)} between '${a.name}' and '${b.name}'.`); mark(a,'w'); mark(b,'w'); }
  }
  for (const f of S){ const b = box(f);
    for (const z of D.zones){
      if (z.kind==='window'){ if (f.h > z.sill && overlap(b,z.box,0.5)){ warns.push(`'${f.name}' stands in front of the ${z.label}.`); mark(f,'w'); } }
      else if (overlap(b,z.box,1)){ (z.kind==='door swing'?errs:warns).push(`'${f.name}' blocks the ${z.kind} of the ${z.label}.`); mark(f, z.kind==='door swing'?'e':'w'); }
    } }
  return {errs:[...new Set(errs)], warns:[...new Set(warns)], bad};
}

// ---------- drawing ----------
const xs = D.rooms.flatMap(r=>[r.x,r.x+r.w]), ys = D.rooms.flatMap(r=>[r.y,r.y+r.h]);
const minX=Math.min(...xs), minY=Math.min(...ys), maxX=Math.max(...xs), maxY=Math.max(...ys);
const pad = 40*U;
svg.setAttribute('viewBox', `${minX-pad} ${minY-pad} ${maxX-minX+2*pad} ${maxY-minY+2*pad}`);
svg.setAttribute('preserveAspectRatio','xMidYMid meet');
const el = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); (parent||svg).appendChild(e); return e; };
const font = Math.max(10*U, (maxX-minX)/70);

function drawStatic(){
  const g = el('g',{});
  for (const r of D.rooms) el('rect',{x:r.x,y:r.y,width:r.w,height:r.h,fill:r.floor},g);
  for (const r of D.rooms) el('rect',{x:r.x,y:r.y,width:r.w,height:r.h,fill:'none',stroke:'#3a3a3a','stroke-width':D.wall},g);
  for (const o of D.openings){
    const [a,b] = [o.a,o.b], p = D.wall/2+1*U;
    if (o.axis==='h') el('rect',{x:Math.min(a[0],b[0]),y:a[1]-p,width:Math.abs(b[0]-a[0]),height:2*p,fill:'#fbfaf7'},g);
    else el('rect',{x:a[0]-p,y:Math.min(a[1],b[1]),width:2*p,height:Math.abs(b[1]-a[1]),fill:'#fbfaf7'},g);
    if (o.type==='window') el('line',{x1:a[0],y1:a[1],x2:b[0],y2:b[1],stroke:'#4a7fa7','stroke-width':3*U},g);
    if (o.type==='door'){
      el('line',{x1:o.hinge[0],y1:o.hinge[1],x2:o.leaf[0],y2:o.leaf[1],stroke:'#2b2b2b','stroke-width':2*U},g);
      const v1=[o.jamb[0]-o.hinge[0],o.jamb[1]-o.hinge[1]], v2=[o.leaf[0]-o.hinge[0],o.leaf[1]-o.hinge[1]];
      const sweep = (v1[0]*v2[1]-v1[1]*v2[0]) > 0 ? 1 : 0;
      el('path',{d:`M ${o.jamb[0]} ${o.jamb[1]} A ${o.width} ${o.width} 0 0 ${sweep} ${o.leaf[0]} ${o.leaf[1]}`,fill:'none',stroke:'#2b2b2b','stroke-width':1*U,'stroke-dasharray':`${4*U} ${3*U}`},g);
    }
  }
  for (const r of D.rooms){ const t = el('text',{x:r.x+r.w/2,y:r.y+r.h/2,'text-anchor':'middle','font-size':font*0.9,fill:'#8a8a80','font-weight':600,'letter-spacing':1,'pointer-events':'none'},g); t.textContent = r.name.toUpperCase(); }
}
drawStatic();
const layer = el('g',{});

function draw(){
  const res = check();
  layer.replaceChildren();
  const order = [...items].sort((a,b) => (solid(a)?1:0) - (solid(b)?1:0));
  for (const f of order){
    const b = box(f), lvl = res.bad[f._id], isSel = selected===f._id;
    const g = el('g',{class:'piece','data-id':f._id,style:'cursor:grab'},layer);
    const stroke = isSel ? 'var(--accent)' : lvl==='e' ? 'var(--err)' : lvl==='w' ? 'var(--warn)' : '#2b2b2b';
    const sw = (isSel||lvl) ? 3*U : 1*U;
    el('rect',{x:b[0],y:b[1],width:b[2]-b[0],height:b[3]-b[1],rx:2*U,fill:f.color||'#c9b79c','fill-opacity':f.kind==='rug'?0.5:(f.kind==='stair'?0.35:0.9),stroke,'stroke-width':sw,'stroke-dasharray':f.kind==='rug'?`${6*U} ${4*U}`:'none'},g);
    if (f.kind!=='rug' && f.kind!=='stair'){
      const back = {S:[b[0],b[1],b[2],b[1]],N:[b[0],b[3],b[2],b[3]],E:[b[0],b[1],b[0],b[3]],W:[b[2],b[1],b[2],b[3]]}[f.facing];
      el('line',{x1:back[0],y1:back[1],x2:back[2],y2:back[3],stroke:'#2b2b2b','stroke-width':4*U,'pointer-events':'none'},g);
    }
    const wpx = b[2]-b[0], hpx = b[3]-b[1], fs = Math.min(font, wpx/Math.max(f.name.length,1)*1.7, hpx*0.45);
    if (fs > font*0.45){ const t = el('text',{x:(b[0]+b[2])/2,y:(b[1]+b[3])/2+fs*0.35,'text-anchor':'middle','font-size':fs,fill:'#222','pointer-events':'none'},g); t.textContent = f.name; }
  }
  const st = document.getElementById('status');
  st.className = 'status ' + (res.errs.length ? 'bad' : 'ok');
  st.textContent = res.errs.length ? `${res.errs.length} problem(s) to fix · ${res.warns.length} to check` : `No errors · ${res.warns.length} warning(s)`;
  const ul = document.getElementById('issues'); ul.replaceChildren();
  for (const e of res.errs){ const li = document.createElement('li'); li.className='e'; li.textContent = e; ul.appendChild(li); }
  for (const w of res.warns){ const li = document.createElement('li'); li.textContent = w; ul.appendChild(li); }
  const sel = document.getElementById('sel'), f = items.find(i=>i._id===selected);
  sel.innerHTML = '';
  if (f){ const [w,d] = fp(f); sel.textContent = f.name; const sm = document.createElement('small');
    sm.textContent = `${f.room} · x ${f.x}, y ${f.y} · ${fmt(w)} × ${fmt(d)} · facing ${f.facing}`; sel.appendChild(sm); }
  else sel.textContent = 'Tap a piece to select it, then drag.';
  for (const id of ['rot','up','down','left','right']) document.getElementById(id).disabled = !f;
  document.getElementById('undo').disabled = !history.length;
}

// ---------- interaction ----------
function pt(evt){ const p = svg.createSVGPoint(); p.x = evt.clientX; p.y = evt.clientY; return p.matrixTransform(svg.getScreenCTM().inverse()); }
const snapV = v => Math.round(v/(snapStep*U))*(snapStep*U);
function save(){ history.push(JSON.stringify(items)); if (history.length > 200) history.shift(); }
let drag = null;
svg.addEventListener('pointerdown', e => {
  const g = e.target.closest('.piece'); if (!g){ selected = null; draw(); return; }
  const f = items.find(i => i._id === +g.dataset.id); selected = f._id;
  const p = pt(e), b = box(f); save();
  drag = {f, dx:p.x-b[0], dy:p.y-b[1], moved:false};
  svg.setPointerCapture(e.pointerId); draw();
});
svg.addEventListener('pointermove', e => {
  if (!drag) return; const p = pt(e), f = drag.f, r = roomBy[f.room];
  f.x = snapV(p.x - drag.dx - r.x); f.y = snapV(p.y - drag.dy - r.y); drag.moved = true; draw();
});
function endDrag(){
  if (!drag) return; const f = drag.f;
  if (!drag.moved){ history.pop(); drag = null; draw(); return; }
  const b = box(f), cx = (b[0]+b[2])/2, cy = (b[1]+b[3])/2;
  const target = D.rooms.find(r => cx >= r.x && cx <= r.x+r.w && cy >= r.y && cy <= r.y+r.h);
  if (target && target.name !== f.room){ f.x = b[0]-target.x; f.y = b[1]-target.y; f.room = target.name; toast(`Moved into ${target.name}`); }
  clamp(f); drag = null; draw();
}
svg.addEventListener('pointerup', endDrag); svg.addEventListener('pointercancel', endDrag);

function cur(){ return items.find(i=>i._id===selected); }
function rotate(){ const f = cur(); if (!f) return; save(); const b = box(f), cx=(b[0]+b[2])/2, cy=(b[1]+b[3])/2, r = roomBy[f.room];
  f.facing = CW[f.facing]; const [w,d] = fp(f); f.x = cx - w/2 - r.x; f.y = cy - d/2 - r.y; clamp(f); draw(); }
function nudge(dx,dy,big){ const f = cur(); if (!f) return; save(); const s = (big?10:1)*U; f.x += dx*s; f.y += dy*s; clamp(f); draw(); }
document.getElementById('rot').onclick = rotate;
document.getElementById('up').onclick = () => nudge(0,-1);
document.getElementById('down').onclick = () => nudge(0,1);
document.getElementById('left').onclick = () => nudge(-1,0);
document.getElementById('right').onclick = () => nudge(1,0);
document.getElementById('undo').onclick = () => { if (history.length){ items = JSON.parse(history.pop()); draw(); } };
document.getElementById('reset').onclick = () => { save(); items = JSON.parse(initial); selected = null; draw(); toast('Back to the original layout'); };
document.getElementById('snap').onclick = e => { snapStep = snapStep===5 ? 10 : snapStep===10 ? 1 : 5; e.target.textContent = 'Snap ' + snapStep; };
addEventListener('keydown', e => {
  if ((e.ctrlKey||e.metaKey) && e.key.toLowerCase()==='z'){ e.preventDefault(); document.getElementById('undo').click(); return; }
  if (e.target.closest('button') && (e.key===' '||e.key==='Enter')) return;
  const k = {ArrowUp:[0,-1],ArrowDown:[0,1],ArrowLeft:[-1,0],ArrowRight:[1,0]}[e.key];
  if (k && cur()){ e.preventDefault(); nudge(k[0],k[1],e.shiftKey); }
  if (e.key.toLowerCase()==='r' && cur()){ e.preventDefault(); rotate(); }
});

function exportSpec(){
  const spec = JSON.parse(JSON.stringify(D.spec));
  spec.furniture = items.map(({_id, ...f}) => { const o = D.furniture[_id] || {}; const out = {...o, name:f.name, room:f.room, x:f.x, y:f.y, facing:f.facing}; return out; });
  return JSON.stringify(spec, null, 1);
}
function toast(msg){ const t = document.getElementById('toast'); t.textContent = msg; t.classList.add('on'); clearTimeout(toast._t); toast._t = setTimeout(()=>t.classList.remove('on'), 1800); }
document.getElementById('copy').onclick = () => {
  const txt = exportSpec();
  const fallback = () => { const ta = document.createElement('textarea'); ta.value = txt; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); toast('Layout copied'); } catch { toast('Select and copy the text manually'); } ta.remove(); };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(()=>toast('Layout copied — paste it to Claude'), fallback); else fallback();
};
document.getElementById('dl').onclick = () => {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([exportSpec()],{type:'application/json'}));
  a.download = 'layout.json'; document.body.appendChild(a); a.click(); a.remove(); toast('Downloading layout.json');
};
draw();
</script></body></html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("layout")
    ap.add_argument("-o", "--output", required=True)
    args = ap.parse_args()
    L = load(args.layout)
    data = json.dumps(data_for(L), separators=(",", ":")).replace("</", "<\\/")
    html = HTML.replace("__TITLE__", escape(L.title)).replace("__DATA__", data)
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
