#!/usr/bin/env python3
"""Recolour a layout JSON (architect-interior-designer format) to the industrial scandi palette.

Usage:
    python restyle.py layout.json -o styled.json [--ratio 70] [--title-suffix " · industrial scandi"]

Matching is by keywords in each furniture item's name and kind, and by room name for
floors. The ratio picks the hero sofa colour: 80 → oat bouclé, 70/60 → cognac leather.
Prints a table of what changed so the colour logic can be explained to the user.
"""
import argparse
import json
import sys

P = {
    "chalk": "#F1EEE8", "stone": "#E3DDD3", "oat": "#DCD3C4", "concrete": "#A7A39C",
    "oak": "#C9A97E", "oak_floor": "#D4B88F", "smoked": "#6E5240", "steel": "#232323",
    "cognac": "#9A5B34", "sage": "#8A9278", "ink": "#2F3A45", "charcoal": "#4A4A48",
    "berber": "#CFC6B6", "white": "#FFFFFF", "glass": "#CFD6D8", "green": "#6B7F5A",
    "paving": "#B9B5AD", "tile": "#C9C6C0",
}

# (keywords, palette key, reason) — first match wins, so order matters
RULES = [
    (("rug",), "berber", "wool berber-style rug"),
    # outdoor and specific items first, so 'Planter bed' isn't bedding and 'Bistro table' isn't indoor oak
    (("planter", "plant"), "green", "planting"),
    (("bistro", "outdoor", "garden"), "steel", "black steel outdoor set"),
    (("refuse", "bin store"), "charcoal", "bin store"),
    (("stair",), "oak", "oak treads, black steel balustrade"),
    (("island",), "sage", "sage island fronts"),
    (("worktop", "sink", "hob", "oven", "counter"), "concrete", "concrete-look worktop"),
    (("fridge", "tower", "tall unit"), "stone", "flush stone-white tall units"),
    (("sofa", "couch"), "SOFA", "hero sofa"),
    (("armchair", "reading chair", "lounge chair", "chair"), "charcoal", "charcoal wool accent chair"),
    (("stool",), "steel", "black steel stools"),
    (("bookcase", "shelf", "shelving"), "steel", "black steel and oak shelving"),
    (("console", "media", "sideboard", "tv"), "smoked", "smoked oak storage"),
    (("coffee table", "side table", "dining table", "round table", "table", "desk"), "oak", "pale oak top on black steel"),
    (("bed",), "oat", "washed linen bedding / upholstered headboard"),
    (("nightstand", "bedside"), "oak", "oak bedside"),
    (("wardrobe", "closet"), "stone", "flush fronts with leather pulls"),
    (("bench",), "oak", "oak bench, steel frame"),
    (("shower",), "glass", "black-framed glass screen"),
    (("bath", "basin", "wc", "toilet"), "white", "white sanitaryware, matt black taps"),
    (("washer", "utility", "store"), "stone", "flush utility fronts"),
    (("lamp",), "steel", "black steel lamp"),
]


def floor_for(room_name):
    n = room_name.lower()
    if any(k in n for k in ("bath", "shower", "wc", "utility")):
        return P["tile"], "warm grey tile / microcement"
    if any(k in n for k in ("courtyard", "garden", "terrace", "balcony", "patio")):
        return P["paving"], "pale grey paving"
    return P["oak_floor"], "pale oak boards"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("layout")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--ratio", type=int, choices=(80, 70, 60), default=70, help="Scandi share: 80, 70 or 60")
    ap.add_argument("--title-suffix", default=" · industrial scandi")
    args = ap.parse_args()
    with open(args.layout, encoding="utf-8") as fh:
        spec = json.load(fh)
    sofa = (P["oat"], "oat bouclé sofa on oak legs") if args.ratio == 80 else (P["cognac"], "cognac leather sofa")
    changes = []
    for r in spec.get("rooms", []):
        r["floor"], why = floor_for(r["name"])
        changes.append((f"floor: {r['name']}", why))
    for f in spec.get("furniture", []):
        name = f"{f.get('name', '')} {f.get('kind', '')}".lower()
        for keys, key, why in RULES:
            if any(k in name for k in keys):
                if key == "SOFA":
                    f["color"], why = sofa
                else:
                    f["color"] = P[key]
                changes.append((f.get("name", "?"), why))
                break
        else:
            changes.append((f.get("name", "?"), "unchanged (no style rule matched)"))
    spec["title"] = spec.get("title", "Layout") + args.title_suffix
    spec["style"] = {"name": "industrial scandi", "ratio": f"{args.ratio}:{100 - args.ratio}"}
    with open(args.output, "w", encoding="utf-8") as fh:
        json.dump(spec, fh, indent=1, ensure_ascii=False)
    width = max(len(c[0]) for c in changes) if changes else 10
    for item, why in changes:
        print(f"  {item:<{width}}  {why}")
    print(f"wrote {args.output} (ratio {args.ratio}:{100 - args.ratio})", file=sys.stderr)


if __name__ == "__main__":
    main()
