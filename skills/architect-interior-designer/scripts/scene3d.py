#!/usr/bin/env python3
"""Build a standalone, interactive 3D model (HTML + three.js) from a layout JSON spec.

Usage:
    python scene3d.py layout.json -o model.html

Open the HTML in a browser: drag to orbit, scroll to zoom, right-drag to pan.
Buttons switch between full walls, a cut-away "dollhouse" view and a top-down
plan view, and toggle furniture labels. three.js loads from the jsDelivr CDN.
"""
import argparse
import json
import os
import sys
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from layout import load  # noqa: E402


def to_m(L):
    return 0.01 if L.units == "cm" else 0.0254


def wall_boxes(L):
    """Split each room wall around openings; returns boxes in plan units.

    Each box: dict(x0, y0, x1, y1, z0, z1) where x/y are plan coords and z is height.
    Walls are inset half a thickness into their room so shared walls sit side by side.
    """
    t = L.wall / 2
    boxes = []
    for r in L.rooms.values():
        x0, y0, x1, y1 = r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]
        sides = [
            ("h", y0, x0, x1, (y0, y0 + t)),  # N
            ("h", y1, x0, x1, (y1 - t, y1)),  # S
            ("v", x0, y0, y1, (x0, x0 + t)),  # W
            ("v", x1, y0, y1, (x1 - t, x1)),  # E
        ]
        for axis, coord, lo, hi, (c0, c1) in sides:
            cursor = lo
            pieces = []
            for s0, s1, o in L.openings_on_line(axis, coord, lo, hi):
                if s0 > cursor:
                    pieces.append((cursor, s0, 0, L.ceiling))
                if o["type"] == "window" and o["sill"] > 0:
                    pieces.append((s0, s1, 0, o["sill"]))
                if o["head"] < L.ceiling:
                    pieces.append((s0, s1, o["head"], L.ceiling))
                cursor = max(cursor, s1)
            if cursor < hi:
                pieces.append((cursor, hi, 0, L.ceiling))
            for a, b, z0, z1 in pieces:
                if axis == "h":
                    boxes.append(dict(x0=a, x1=b, y0=c0, y1=c1, z0=z0, z1=z1))
                else:
                    boxes.append(dict(x0=c0, x1=c1, y0=a, y1=b, z0=z0, z1=z1))
    return boxes


def scene_data(L):
    m = to_m(L)
    bx0, by0, bx1, by1 = L.bounds()
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2

    def box(x0, y0, x1, y1, z0, z1, **extra):
        # three.js: x right, y up, z toward viewer (plan y maps to +z => north is -z)
        return dict(
            cx=round(((x0 + x1) / 2 - cx) * m, 4), cz=round(((y0 + y1) / 2 - cy) * m, 4),
            cy=round((z0 + z1) / 2 * m, 4),
            sx=round(abs(x1 - x0) * m, 4), sz=round(abs(y1 - y0) * m, 4), sy=round(max(z1 - z0, 0.5) * m, 4),
            **extra,
        )

    floors = [box(r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"], -1, 0,
                  color=r.get("floor", "#e8e0d2"), name=r["name"]) for r in L.rooms.values()]
    walls = [box(w["x0"], w["y0"], w["x1"], w["y1"], w["z0"], w["z1"], low=w["z0"] > 0) for w in wall_boxes(L)]
    glass = []
    for o in L.openings:
        if o["type"] != "window":
            continue
        (ax, ay), (bx, by) = o["a"], o["b"]
        th = L.wall * 0.15
        if o["axis"] == "h":
            glass.append(box(min(ax, bx), ay - th, max(ax, bx), ay + th, o["sill"], o["head"]))
        else:
            glass.append(box(ax - th, min(ay, by), ax + th, max(ay, by), o["sill"], o["head"]))
    furn = []
    for f in L.furniture:
        x0, y0, x1, y1 = f["box"]
        z0 = f.get("elevation", 0)
        if f["kind"] == "stair":
            n = max(int(round(f["h"] / (18 * L.cm))), 2)
            for i in range(n):
                a, b = i / n, (i + 1) / n
                zt = f["h"] * (i + 1) / n
                if f["facing"] == "N":
                    bx = (x0, y1 - (y1 - y0) * b, x1, y1 - (y1 - y0) * a)
                elif f["facing"] == "S":
                    bx = (x0, y0 + (y1 - y0) * a, x1, y0 + (y1 - y0) * b)
                elif f["facing"] == "E":
                    bx = (x0 + (x1 - x0) * a, y0, x0 + (x1 - x0) * b, y1)
                else:
                    bx = (x1 - (x1 - x0) * b, y0, x1 - (x1 - x0) * a, y1)
                furn.append(box(bx[0], bx[1], bx[2], bx[3], 0, zt, color=f["color"], name="", rug=True))
            continue
        furn.append(box(x0, y0, x1, y1, z0, z0 + f["h"], color=f["color"], name=f["name"], rug=f["kind"] == "rug"))
    span = max(bx1 - bx0, by1 - by0) * m
    return dict(title=L.title, floors=floors, walls=walls, glass=glass, furniture=furn,
                span=round(span, 3), ceiling=round(L.ceiling * m, 3))


HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__ — 3D model</title>
<style>
  :root { --bg:#f4f1ec; --ink:#2b2b2b; --panel:rgba(255,255,255,.85); }
  @media (prefers-color-scheme: dark) { :root { --bg:#1d1f22; --ink:#eee; --panel:rgba(30,32,36,.85); } }
  html,body { margin:0; height:100%; background:var(--bg); color:var(--ink); font:14px/1.4 system-ui,sans-serif; overflow:hidden; }
  #ui { position:absolute; top:12px; left:12px; right:12px; display:flex; flex-wrap:wrap; gap:6px; align-items:center;
        background:var(--panel); padding:8px 10px; border-radius:10px; backdrop-filter:blur(6px); max-width:calc(100% - 44px); }
  #ui h1 { font-size:15px; margin:0 10px 0 0; }
  button { font:inherit; border:1px solid #999; background:transparent; color:inherit; border-radius:6px; padding:4px 10px; cursor:pointer; }
  button.on { background:var(--ink); color:var(--bg); }
  .lbl { font-size:11px; padding:1px 5px; border-radius:4px; background:rgba(255,255,255,.85); color:#222; white-space:nowrap; pointer-events:none; }
  #hint { position:absolute; bottom:10px; left:12px; font-size:12px; opacity:.7; }
</style>
<script type="importmap">
{ "imports": {
  "three": "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js",
  "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"
} }
</script>
</head><body>
<div id="ui"><h1>__TITLE__</h1>
  <button id="full">Full walls</button><button id="cut" class="on">Cut-away</button><button id="plan">Plan view</button>
  <button id="labels" class="on">Labels</button></div>
<div id="hint">Drag to orbit · scroll to zoom · right-drag to pan</div>
<script type="module">
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';

const D = __DATA__;
const scene = new THREE.Scene();
scene.background = new THREE.Color(getComputedStyle(document.documentElement).getPropertyValue('--bg').trim() || '#f4f1ec');
const camera = new THREE.PerspectiveCamera(45, innerWidth / innerHeight, 0.05, 500);
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
document.body.appendChild(renderer.domElement);
const labelR = new CSS2DRenderer();
labelR.setSize(innerWidth, innerHeight);
Object.assign(labelR.domElement.style, { position: 'absolute', top: 0, pointerEvents: 'none' });
document.body.appendChild(labelR.domElement);

scene.add(new THREE.HemisphereLight(0xffffff, 0xb9a88f, 0.9));
const sun = new THREE.DirectionalLight(0xfff3e0, 1.6);
sun.position.set(D.span * 0.6, D.span * 1.2, D.span * 0.8);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -D.span, right: D.span, top: D.span, bottom: -D.span, far: D.span * 4 });
scene.add(sun);

function mk(b, mat) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(b.sx, b.sy, b.sz), mat);
  m.position.set(b.cx, b.cy, b.cz);
  m.castShadow = m.receiveShadow = true;
  scene.add(m);
  return m;
}
for (const f of D.floors) mk(f, new THREE.MeshStandardMaterial({ color: f.color, roughness: 0.85 }));
const wallMat = new THREE.MeshStandardMaterial({ color: 0xf2efe9, roughness: 0.95 });
const walls = D.walls.map(w => ({ mesh: mk(w, wallMat), data: w }));
const glassMat = new THREE.MeshStandardMaterial({ color: 0x9cc7e6, transparent: true, opacity: 0.35, roughness: 0.1 });
for (const g of D.glass) { const m = mk(g, glassMat); m.castShadow = false; walls.push({ mesh: m, data: g }); }
const labels = [];
for (const f of D.furniture) {
  const m = mk(f, new THREE.MeshStandardMaterial({ color: f.color, roughness: f.rug ? 1 : 0.7 }));
  if (f.rug) { m.castShadow = false; continue; }
  const div = document.createElement('div'); div.className = 'lbl'; div.textContent = f.name;
  const l = new CSS2DObject(div); l.position.set(0, f.sy / 2 + 0.08, 0); m.add(l); labels.push(l);
}

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.target.set(0, 0.6, 0);
const CUT = 1.0; // metres: cut-away wall height
function setWalls(mode) {
  for (const { mesh, data } of walls) {
    if (mode === 'full') { mesh.visible = true; mesh.scale.y = 1; mesh.position.y = data.cy; continue; }
    const top = data.cy + data.sy / 2, bot = data.cy - data.sy / 2;
    if (bot >= CUT) { mesh.visible = false; continue; }
    const nTop = Math.min(top, CUT);
    mesh.visible = true; mesh.scale.y = (nTop - bot) / data.sy; mesh.position.y = (nTop + bot) / 2;
  }
}
function view(mode) {
  for (const id of ['full', 'cut', 'plan']) document.getElementById(id).classList.toggle('on', id === mode);
  setWalls(mode === 'full' ? 'full' : 'cut');
  if (mode === 'plan') camera.position.set(0, D.span * 1.6, 0.001);
  else camera.position.set(D.span * 0.75, D.span * 0.85, D.span * 0.95);
  controls.target.set(0, mode === 'plan' ? 0 : 0.6, 0);
  controls.update();
}
document.getElementById('full').onclick = () => view('full');
document.getElementById('cut').onclick = () => view('cut');
document.getElementById('plan').onclick = () => view('plan');
document.getElementById('labels').onclick = e => {
  const on = e.target.classList.toggle('on'); for (const l of labels) l.visible = on;
};
view('cut');
addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight); labelR.setSize(innerWidth, innerHeight);
});
renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); labelR.render(scene, camera); });
</script></body></html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("layout")
    ap.add_argument("-o", "--output", required=True, help="HTML file to write")
    args = ap.parse_args()
    L = load(args.layout)
    data = json.dumps(scene_data(L), separators=(",", ":")).replace("</", "<\\/")
    html = HTML.replace("__TITLE__", escape(L.title)).replace("__DATA__", data)
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
