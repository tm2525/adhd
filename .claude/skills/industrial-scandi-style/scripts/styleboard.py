#!/usr/bin/env python3
"""Make a standalone HTML style board for an industrial scandi scheme.

Usage:
    python styleboard.py -o board.html [--title "Grange Hall"] [--ratio 70] [--items items.json]

items.json (optional) replaces the default piece list:
    [{"room": "Living", "item": "Sofa", "spec": "Cognac leather, 220 cm", "tone": "cognac"}, ...]
"tone" is one of the palette keys below and sets the item's colour dot.
"""
import argparse
import json
from html import escape

PALETTE = [
    ("chalk", "Warm chalk white", "#F1EEE8", "Walls & ceilings · matt"),
    ("stone", "Soft stone", "#E3DDD3", "North rooms, tall units · matt"),
    ("oat", "Linen oat", "#DCD3C4", "Upholstery, curtains, bedding"),
    ("oak", "Pale oak", "#C9A97E", "Floors, tables, shelving"),
    ("smoked", "Smoked oak", "#6E5240", "One or two contrast pieces"),
    ("concrete", "Concrete grey", "#A7A39C", "Worktops, microcement"),
    ("steel", "Black steel", "#232323", "Frames, legs, lights, glazing"),
    ("cognac", "Cognac leather", "#9A5B34", "Hero sofa or sling chair"),
    ("sage", "Muted sage", "#8A9278", "Kitchen fronts, one wall"),
    ("charcoal", "Charcoal wool", "#4A4A48", "Throws, rugs, accent chair"),
]
HEX = {k: h for k, _, h, _ in PALETTE}

DEFAULT_ITEMS = [
    {"room": "Living", "item": "Sofa", "spec": "Cognac leather or oat bouclé, 220 × 95 cm, black steel or oak legs", "tone": "cognac"},
    {"room": "Living", "item": "Coffee table", "spec": "Oak or concrete top on black steel base, 110 × 60 cm", "tone": "oak"},
    {"room": "Living", "item": "Rug", "spec": "Wool berber-style flatweave, all front legs on it", "tone": "oat"},
    {"room": "Living", "item": "Shelving", "spec": "Black steel frame, oak boards, 35 cm deep", "tone": "steel"},
    {"room": "Kitchen", "item": "Pendants", "spec": "Enamel dome pendants, black outside / white inside", "tone": "steel"},
    {"room": "Kitchen", "item": "Fronts & worktop", "spec": "Matt sage fronts, warm grey honed worktop, black bar handles", "tone": "sage"},
    {"room": "Dining", "item": "Table + chairs", "spec": "Oak top on black steel trestle; mix of bentwood and metal café chairs", "tone": "oak"},
    {"room": "Bedroom", "item": "Bed", "spec": "Upholstered linen headboard or slim black steel frame", "tone": "oat"},
    {"room": "Bedroom", "item": "Wall lights", "spec": "Black swing-arm readers, 2700K", "tone": "steel"},
    {"room": "Bathroom", "item": "Shower screen", "spec": "Black-framed grid glass, oak wall-hung vanity", "tone": "steel"},
    {"room": "Throughout", "item": "Textiles", "spec": "Washed linen curtains, chunky wool throws, sheepskin", "tone": "charcoal"},
]

MATERIALS = [
    ("Oak", "repeating-linear-gradient(92deg,#c9a97e 0 6px,#c19f73 6px 9px,#cfb088 9px 15px,#bf9c70 15px 17px)"),
    ("Concrete", "radial-gradient(circle at 20% 30%,#b3afa8 0 2px,transparent 3px),radial-gradient(circle at 70% 60%,#9b978f 0 1.5px,transparent 2.5px),radial-gradient(circle at 40% 80%,#b8b4ad 0 1px,transparent 2px),#a7a39c"),
    ("Black steel", "linear-gradient(135deg,#2c2c2c,#1b1b1b 55%,#333)"),
    ("Leather", "radial-gradient(circle at 30% 30%,#ad6a40,#9a5b34 60%,#7f4826)"),
    ("Wool", "repeating-linear-gradient(45deg,#dcd3c4 0 3px,#d2c8b7 3px 6px)"),
    ("Brick", "repeating-linear-gradient(0deg,#e9e3da 0 2px,transparent 2px 22px),repeating-linear-gradient(90deg,#e9e3da 0 2px,transparent 2px 46px),#a8644b"),
]


def build(title, ratio, items):
    sw = "".join(
        f'<div class="sw"><div class="chip" style="background:{h}"></div><b>{escape(n)}</b><span>{escape(u)}</span><code>{h}</code></div>'
        for _, n, h, u in PALETTE)
    mats = "".join(f'<div class="mat"><div class="tex" style="background:{bg}"></div><span>{escape(n)}</span></div>' for n, bg in MATERIALS)
    rows = "".join(
        f'<tr><td>{escape(i.get("room", ""))}</td><td><i class="dot" style="background:{HEX.get(i.get("tone", ""), "#999")}"></i>'
        f'{escape(i.get("item", ""))}</td><td>{escape(i.get("spec", ""))}</td></tr>' for i in items)
    ind = 100 - ratio
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} Style Board</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@100..125,600..800&family=Inter:wght@400;600&family=IBM+Plex+Mono&display=swap">
<style>
:root{{--bg:#f1eee8;--fg:#232323;--muted:#6b675f;--line:#d9d3c8;--card:#fbfaf7}}
@media (prefers-color-scheme:dark){{:root{{--bg:#1c1b19;--fg:#efebe4;--muted:#a59f94;--line:#3a3833;--card:#252421;color-scheme:dark}}}}
body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 Inter,system-ui,sans-serif;padding:32px max(16px,env(safe-area-inset-left,0px)) 48px}}
.wrap{{max-width:1000px;margin:0 auto;display:grid;gap:32px}}
h1{{font:800 clamp(2rem,6vw,3.2rem)/1.05 Archivo,sans-serif;font-stretch:115%;margin:0}}
h2{{font:700 1.2rem Archivo,sans-serif;font-stretch:110%;margin:0 0 12px}}
.label{{font:0.72rem 'IBM Plex Mono',monospace;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}}
.ratio{{display:flex;height:34px;border:1px solid var(--fg);font:600 .8rem 'IBM Plex Mono',monospace}}
.ratio div{{display:flex;align-items:center;padding:0 10px;white-space:nowrap;overflow:hidden}}
.sws{{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:14px}}
.sw{{display:grid;gap:4px;min-width:0}}.chip{{height:80px;border:1px solid var(--line)}}
.sw span{{color:var(--muted);font-size:.85rem}}.sw code{{font:.75rem 'IBM Plex Mono',monospace;color:var(--muted)}}
.mats{{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:14px}}
.mat{{display:grid;gap:6px}}.tex{{height:90px;border:1px solid var(--line);background-size:auto}}
.tw{{overflow-x:auto;border:1px solid var(--line);background:var(--card)}}
table{{border-collapse:collapse;width:100%;min-width:560px}}td,th{{padding:9px 12px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}
th{{font:.72rem 'IBM Plex Mono',monospace;text-transform:uppercase;letter-spacing:.07em;color:var(--muted)}}
.dot{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:8px;border:1px solid var(--line)}}
ul{{margin:0;padding-left:1.1em;display:grid;gap:6px}}
.rules{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:20px}}
</style></head><body><div class="wrap">
<header style="display:grid;gap:10px"><p class="label">Style board · industrial scandi</p><h1>{escape(title)}</h1>
<div class="ratio" role="img" aria-label="Scandi {ratio} percent, industrial {ind} percent">
<div style="width:{ratio}%;background:#dcd3c4;color:#232323">Scandi {ratio}</div><div style="width:{ind}%;background:#232323;color:#f1eee8">Industrial {ind}</div></div></header>
<section><h2>Palette</h2><div class="sws">{sw}</div></section>
<section><h2>Materials</h2><div class="mats">{mats}</div></section>
<section><h2>Pieces</h2><div class="tw"><table><thead><tr><th>Room</th><th>Item</th><th>Spec</th></tr></thead><tbody>{rows}</tbody></table></div></section>
<section class="rules"><div><h2>Do</h2><ul><li>Wood and textiles on big surfaces; steel on edges and frames.</li><li>One raw surface per room (brick or concrete or plaster).</li><li>Mix chair styles around one table.</li><li>Warm 2700K light on dimmers, several sources per zone.</li></ul></div>
<div><h2>Avoid</h2><ul><li>Black on more than ~10% of what you see.</li><li>Orange pine, chrome, high gloss.</li><li>Fake loft props and pipe shelving in period rooms.</li><li>Edison bulbs as the only light.</li></ul></div></section>
</div></body></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--title", default="Industrial Scandi")
    ap.add_argument("--ratio", type=int, choices=(80, 70, 60), default=70)
    ap.add_argument("--items", help="JSON file with a custom piece list")
    a = ap.parse_args()
    items = DEFAULT_ITEMS
    if a.items:
        with open(a.items, encoding="utf-8") as fh:
            items = json.load(fh)
    with open(a.output, "w", encoding="utf-8") as fh:
        fh.write(build(a.title, a.ratio, items))
    print(f"wrote {a.output}")


if __name__ == "__main__":
    main()
