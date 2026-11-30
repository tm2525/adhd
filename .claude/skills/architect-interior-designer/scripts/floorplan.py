#!/usr/bin/env python3
"""Render a to-scale SVG floor plan from a layout JSON spec, and check it.

Usage:
    python floorplan.py layout.json -o plan.svg            # draw
    python floorplan.py layout.json -o plan.svg --check    # draw + clearance report
    python floorplan.py layout.json --check                # report only

The check exits with status 1 if it finds errors (blocked doors, furniture
outside walls, overlaps), 0 otherwise. Warnings never change the exit status.
"""
import argparse
import os
import sys
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from layout import load, box_gap, boxes_overlap, fmt_len  # noqa: E402

INK = "#2b2b2b"
WALL = "#3a3a3a"
PAPER = "#fbfaf7"
FONT = "Helvetica, Arial, sans-serif"


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------
def is_solid(f):
    return f["kind"] not in ("rug", "stair") and f.get("elevation", 0) == 0


def space_finder(L):
    """Rooms joined by wide openings form one space. Returns find(room_name) -> space id."""
    wide = 120 * L.cm
    parent = {name: name for name in L.rooms}

    def find(n):
        while parent[n] != n:
            n = parent[n]
        return n

    for o in L.openings:
        if o["type"] == "opening" and o["width"] > wide:
            (ax, ay), (bx, by) = o["a"], o["b"]
            mx, my = (ax + bx) / 2, (ay + by) / 2
            for other, r in L.rooms.items():
                if other == o["room"]:
                    continue
                on_x = abs(mx - r["x"]) < 1 or abs(mx - r["x"] - r["w"]) < 1
                on_y = abs(my - r["y"]) < 1 or abs(my - r["y"] - r["h"]) < 1
                inside_x = r["x"] - 1 <= mx <= r["x"] + r["w"] + 1
                inside_y = r["y"] - 1 <= my <= r["y"] + r["h"] + 1
                if (on_x and inside_y) or (on_y and inside_x):
                    parent[find(other)] = find(o["room"])
    return find


def opening_zones(L):
    """Zones furniture should keep clear: (label, kind, box). kind: 'door swing' | 'approach' | 'window'."""
    c = L.cm
    wide = 120 * c
    out = []
    for o in L.openings:
        label = f"{o['type']} on {o['room']} {o['side']} wall"
        (ax, ay), (bx, by) = o["a"], o["b"]
        nx, ny = o["n"]
        if o["type"] == "window":
            px, py = nx * 15 * c, ny * 15 * c
            band = (min(ax, bx) - 1, min(ay, by) - 1, max(ax, bx) + 1, max(ay, by) + 1)
            band = (min(band[0], band[0] + px), min(band[1], band[1] + py),
                    max(band[2], band[2] + px), max(band[3], band[3] + py))
            out.append((label, "window", band, o))
            continue
        if o["type"] == "opening" and o["width"] > wide:
            continue  # wide openings just join two parts of one space
        if o["type"] == "door":
            out.append((label, "door swing", o["swing_box"], o))
        depth = 60 * c
        for sgn in (1, -1):
            px, py = nx * depth * sgn, ny * depth * sgn
            xs = [ax, bx, ax + px, bx + px]
            ys = [ay, by, ay + py, by + py]
            out.append((label, "approach", (min(xs), min(ys), max(xs), max(ys)), o))
    return out


def bounds_issue(L, f):
    r = L.rooms[f["room"]]
    x0, y0, x1, y1 = f["box"]
    if x0 < r["x"] - 0.5 or y0 < r["y"] - 0.5 or x1 > r["x"] + r["w"] + 0.5 or y1 > r["y"] + r["h"] + 0.5:
        return f"'{f['name']}' extends outside the walls of {r['name']}."
    return None


def pair_issues(L, a, b, find):
    """(errors, warnings) between two solid pieces."""
    if find(a["room"]) != find(b["room"]):
        return [], []
    if boxes_overlap(a["box"], b["box"]):
        return [f"'{a['name']}' overlaps '{b['name']}'."], []
    if a["kind"] == "fixture" and b["kind"] == "fixture":
        return [], []  # sanitaryware spacing isn't a walkway
    c = L.cm
    min_path = 60 * c
    gx, gy = box_gap(a["box"], b["box"])
    warns = []
    for gap, other in ((gx, gy), (gy, gx)):
        if 1 * c < gap < min_path and other < 0:
            warns.append(f"Only {fmt_len(gap, L.units)} between '{a['name']}' and '{b['name']}' "
                         f"— too tight to walk through (aim ≥ {fmt_len(min_path, L.units)}); fine if it isn't a route.")
    return [], warns


def zone_issues(L, f, zones):
    errs, warns = [], []
    for label, kind, z, o in zones:
        if kind == "window":
            if f["h"] > o["sill"] and boxes_overlap(f["box"], z, eps=0.5):
                warns.append(f"'{f['name']}' ({fmt_len(f['h'], L.units)} tall) stands in front of the {label} (sill {fmt_len(o['sill'], L.units)}).")
        elif boxes_overlap(f["box"], z, eps=1):
            (errs if kind == "door swing" else warns).append(f"'{f['name']}' blocks the {kind} of the {label}.")
    return errs, warns


def item_issues(L, f, find=None, zones=None):
    """All problems involving one piece (used by furniture-mover to score positions quickly)."""
    find = find or space_finder(L)
    zones = zones if zones is not None else opening_zones(L)
    errs, warns = [], []
    b = bounds_issue(L, f)
    if b:
        errs.append(b)
    if is_solid(f):
        for g in L.furniture:
            if g is f or not is_solid(g):
                continue
            e, w = pair_issues(L, f, g, find)
            errs += e
            warns += w
        e, w = zone_issues(L, f, zones)
        errs += e
        warns += w
    return errs, warns


def check(L):
    errors, warnings = [], []
    find = space_finder(L)
    zones = opening_zones(L)
    solid = [f for f in L.furniture if is_solid(f)]
    for f in L.furniture:
        b = bounds_issue(L, f)
        if b:
            errors.append(b)
    for i, a in enumerate(solid):
        for b in solid[i + 1:]:
            e, w = pair_issues(L, a, b, find)
            errors += e
            warnings += w
    for f in solid:
        e, w = zone_issues(L, f, zones)
        errors += e
        warnings += w
    # de-duplicate while keeping order
    return list(dict.fromkeys(errors)), list(dict.fromkeys(warnings))


def report(L, errors, warnings):
    lines = [f"# {L.title}", "", "Room schedule:"]
    total = 0
    for r in L.rooms.values():
        a, u = L.area(r)
        total += a
        lines.append(f"  - {r['name']}: {fmt_len(r['w'], L.units)} × {fmt_len(r['h'], L.units)} = {a:.1f} {u}")
    lines.append(f"  Total: {total:.1f} {u}")
    lines.append("")
    lines.append(f"Errors ({len(errors)}):" if errors else "Errors: none")
    lines += [f"  ✗ {e}" for e in errors]
    lines.append(f"Warnings ({len(warnings)}):" if warnings else "Warnings: none")
    lines += [f"  ! {w}" for w in warnings]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# SVG
def draw_stair(add, f, X, Y, s, L):
    """Treads perpendicular to the direction of travel; arrow points up the flight."""
    x0, y0, x1, y1 = f["box"]
    add(f'<rect x="{X(x0):.1f}" y="{Y(y0):.1f}" width="{(x1 - x0) * s:.1f}" height="{(y1 - y0) * s:.1f}" '
        f'fill="#f6f3ee" stroke="{INK}" stroke-width="1"/>')
    going = 25 * L.cm
    vertical = f["facing"] in "NS"
    length = (y1 - y0) if vertical else (x1 - x0)
    n = max(int(length // going), 2)
    for i in range(1, n):
        if vertical:
            yy = Y(y0 + i * length / n)
            add(f'<line x1="{X(x0):.1f}" y1="{yy:.1f}" x2="{X(x1):.1f}" y2="{yy:.1f}" stroke="#777" stroke-width="0.8"/>')
        else:
            xx = X(x0 + i * length / n)
            add(f'<line x1="{xx:.1f}" y1="{Y(y0):.1f}" x2="{xx:.1f}" y2="{Y(y1):.1f}" stroke="#777" stroke-width="0.8"/>')
    cx, cy = X((x0 + x1) / 2), Y((y0 + y1) / 2)
    half = (length * s) * 0.38
    dx, dy = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}[f["facing"]]
    sx_, sy_ = cx - dx * half, cy - dy * half
    ex, ey = cx + dx * half, cy + dy * half
    add(f'<line x1="{sx_:.1f}" y1="{sy_:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="{INK}" stroke-width="1.6"/>')
    px, py = -dy, dx
    add(f'<path d="M {ex:.1f} {ey:.1f} L {ex - dx * 8 + px * 4:.1f} {ey - dy * 8 + py * 4:.1f} '
        f'L {ex - dx * 8 - px * 4:.1f} {ey - dy * 8 - py * 4:.1f} Z" fill="{INK}"/>')
    fs = min(11, (x1 - x0) * s / max(len(f["name"]), 1) * 1.7)
    if fs >= 6.5:
        add(f'<text x="{sx_:.1f}" y="{sy_ + (fs + 2) * (1 if dy <= 0 else -1):.1f}" font-size="{fs:.1f}" text-anchor="middle" '
            f'fill="{INK}" stroke="#f6f3ee" stroke-width="3" paint-order="stroke">{escape(f["name"])}</text>')


# --------------------------------------------------------------------------
def render(L, target_width=1100):
    bx0, by0, bx1, by1 = L.bounds()
    W, H = bx1 - bx0, by1 - by0
    margin = 90
    s = (target_width - 2 * margin) / W  # px per unit
    title_h = 60
    width = target_width
    height = H * s + 2 * margin + title_h

    def X(v):
        return margin + (v - bx0) * s

    def Y(v):
        return margin + title_h + (v - by0) * s

    wall_px = max(L.wall * s, 3)
    out = []
    add = out.append
    add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
        f'viewBox="0 0 {width:.0f} {height:.0f}" font-family="{FONT}">')
    add(f'<rect width="100%" height="100%" fill="{PAPER}"/>')
    add(f'<text x="{margin}" y="42" font-size="22" font-weight="600" fill="{INK}">{escape(L.title)}</text>')
    total = sum(L.area(r)[0] for r in L.rooms.values())
    unit = L.area(next(iter(L.rooms.values())))[1]
    add(f'<text x="{margin}" y="64" font-size="13" fill="#666">Floor plan · total {total:.1f} {unit} · units: {L.units}</text>')

    # floors
    for r in L.rooms.values():
        add(f'<rect x="{X(r["x"]):.1f}" y="{Y(r["y"]):.1f}" width="{r["w"] * s:.1f}" height="{r["h"] * s:.1f}" '
            f'fill="{r.get("floor", "#efe9df")}"/>')

    # rugs then furniture
    for f in sorted(L.furniture, key=lambda f: (f["kind"] not in ("rug", "stair"), f.get("elevation", 0))):
        x0, y0, x1, y1 = f["box"]
        if f["kind"] == "stair":
            draw_stair(add, f, X, Y, s, L)
            continue
        is_rug = f["kind"] == "rug"
        op = "0.55" if is_rug else "0.92"
        dash = ' stroke-dasharray="6 4"' if is_rug else ""
        add(f'<rect x="{X(x0):.1f}" y="{Y(y0):.1f}" width="{(x1 - x0) * s:.1f}" height="{(y1 - y0) * s:.1f}" '
            f'rx="{2 if not is_rug else 0}" fill="{f["color"]}" fill-opacity="{op}" stroke="{INK}" stroke-width="1"{dash}/>')
        if not is_rug:
            # back edge marker (thicker line on the side opposite 'facing')
            back = {"S": (x0, y0, x1, y0), "N": (x0, y1, x1, y1), "E": (x0, y0, x0, y1), "W": (x1, y0, x1, y1)}[f["facing"]]
            add(f'<line x1="{X(back[0]):.1f}" y1="{Y(back[1]):.1f}" x2="{X(back[2]):.1f}" y2="{Y(back[3]):.1f}" '
                f'stroke="{INK}" stroke-width="3"/>')
        pw, ph = (x1 - x0) * s, (y1 - y0) * s
        fs = min(12, pw / max(len(f["name"]), 1) * 1.7, ph * 0.45)
        if fs >= 6.5:
            cx, cy = X((x0 + x1) / 2), Y((y0 + y1) / 2)
            ly = cy + fs * 0.35 if not is_rug else Y(y1) - 6
            add(f'<text x="{cx:.1f}" y="{ly:.1f}" font-size="{fs:.1f}" text-anchor="middle" fill="{INK}">{escape(f["name"])}</text>')

    # walls
    for r in L.rooms.values():
        add(f'<rect x="{X(r["x"]):.1f}" y="{Y(r["y"]):.1f}" width="{r["w"] * s:.1f}" height="{r["h"] * s:.1f}" '
            f'fill="none" stroke="{WALL}" stroke-width="{wall_px:.1f}" stroke-linejoin="miter"/>')

    # openings
    for o in L.openings:
        (ax, ay), (bx, by) = o["a"], o["b"]
        pad = wall_px / 2 + 1
        if o["axis"] == "h":
            gx, gy, gw, gh = X(min(ax, bx)), Y(ay) - pad, abs(bx - ax) * s, 2 * pad
        else:
            gx, gy, gw, gh = X(ax) - pad, Y(min(ay, by)), 2 * pad, abs(by - ay) * s
        add(f'<rect x="{gx:.1f}" y="{gy:.1f}" width="{gw:.1f}" height="{gh:.1f}" fill="{PAPER}"/>')
        if o["type"] == "window":
            for k in (-0.6, 0, 0.6):
                if o["axis"] == "h":
                    yy = Y(ay) + k * wall_px / 2
                    add(f'<line x1="{gx:.1f}" y1="{yy:.1f}" x2="{gx + gw:.1f}" y2="{yy:.1f}" stroke="#4a7fa7" stroke-width="1.3"/>')
                else:
                    xx = X(ax) + k * wall_px / 2
                    add(f'<line x1="{xx:.1f}" y1="{gy:.1f}" x2="{xx:.1f}" y2="{gy + gh:.1f}" stroke="#4a7fa7" stroke-width="1.3"/>')
            # jamb ticks
            for (px, py) in (o["a"], o["b"]):
                if o["axis"] == "h":
                    add(f'<line x1="{X(px):.1f}" y1="{Y(py) - pad:.1f}" x2="{X(px):.1f}" y2="{Y(py) + pad:.1f}" stroke="{WALL}" stroke-width="1.5"/>')
                else:
                    add(f'<line x1="{X(px) - pad:.1f}" y1="{Y(py):.1f}" x2="{X(px) + pad:.1f}" y2="{Y(py):.1f}" stroke="{WALL}" stroke-width="1.5"/>')
        elif o["type"] == "door":
            hx, hy = o["hinge_pt"]
            jx, jy = o["jamb_pt"]
            lx, ly = o["leaf_pt"]
            add(f'<line x1="{X(hx):.1f}" y1="{Y(hy):.1f}" x2="{X(lx):.1f}" y2="{Y(ly):.1f}" stroke="{INK}" stroke-width="2"/>')
            a = (jx - hx, jy - hy)
            b = (lx - hx, ly - hy)
            sweep = 1 if a[0] * b[1] - a[1] * b[0] > 0 else 0
            rpx = o["width"] * s
            add(f'<path d="M {X(jx):.1f} {Y(jy):.1f} A {rpx:.1f} {rpx:.1f} 0 0 {sweep} {X(lx):.1f} {Y(ly):.1f}" '
                f'fill="none" stroke="{INK}" stroke-width="1" stroke-dasharray="4 3"/>')

    # room labels
    for r in L.rooms.values():
        a, u = L.area(r)
        cx, cy = X(r["x"] + r["w"] / 2), Y(r["y"] + r["h"] / 2)
        fs = max(9, min(15, r["w"] * s / max(len(r["name"]), 1) * 1.4))
        add(f'<g text-anchor="middle" fill="{INK}" stroke="{PAPER}" stroke-width="3" stroke-opacity="0.85" paint-order="stroke">'
            f'<text x="{cx:.1f}" y="{cy - 4:.1f}" font-size="{fs:.1f}" font-weight="600" letter-spacing="1">{escape(r["name"].upper())}</text>'
            f'<text x="{cx:.1f}" y="{cy + fs:.1f}" font-size="{fs * 0.75:.1f}" fill="#555">'
            f'{fmt_len(r["w"], L.units)} × {fmt_len(r["h"], L.units)} · {a:.1f} {u}</text></g>')

    # overall dimension lines
    def dim(x1, y1, x2, y2, text, vertical=False):
        add(f'<g stroke="#777" stroke-width="1" fill="#555">'
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/>')
        tick = 6
        for (px, py) in ((x1, y1), (x2, y2)):
            add(f'<line x1="{px - tick:.1f}" y1="{py + tick:.1f}" x2="{px + tick:.1f}" y2="{py - tick:.1f}"/>')
        if vertical:
            mx, my = x1 - 8, (y1 + y2) / 2
            add(f'<text stroke="none" x="{mx:.1f}" y="{my:.1f}" font-size="12" text-anchor="middle" '
                f'transform="rotate(-90 {mx:.1f} {my:.1f})">{text}</text></g>')
        else:
            add(f'<text stroke="none" x="{(x1 + x2) / 2:.1f}" y="{y1 - 8:.1f}" font-size="12" text-anchor="middle">{text}</text></g>')

    dim(X(bx0), Y(by0) - 40, X(bx1), Y(by0) - 40, fmt_len(W, L.units))
    dim(X(bx0) - 40, Y(by0), X(bx0) - 40, Y(by1), fmt_len(H, L.units), vertical=True)

    # scale bar + north arrow
    unit_len = 100 if L.units == "cm" else 36
    label = "1 m" if L.units == "cm" else "3 ft"
    sx, sy = margin, height - 30
    add(f'<g fill="{INK}" font-size="11"><rect x="{sx}" y="{sy}" width="{unit_len * s:.1f}" height="6" fill="{INK}"/>'
        f'<rect x="{sx + unit_len * s:.1f}" y="{sy}" width="{unit_len * s:.1f}" height="6" fill="none" stroke="{INK}"/>'
        f'<text x="{sx}" y="{sy - 5}">0</text><text x="{sx + unit_len * s:.1f}" y="{sy - 5}" text-anchor="middle">{label}</text>'
        f'<text x="{sx + 2 * unit_len * s:.1f}" y="{sy - 5}" text-anchor="middle">{"2 m" if L.units == "cm" else "6 ft"}</text></g>')
    nx, ny = width - margin + 30, margin + title_h
    add(f'<g transform="translate({nx},{ny})"><path d="M0 -22 L9 10 L0 4 L-9 10 Z" fill="{INK}"/>'
        f'<text y="26" font-size="12" text-anchor="middle" font-weight="600">N</text></g>')
    add("</svg>")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("layout")
    ap.add_argument("-o", "--output", help="SVG file to write")
    ap.add_argument("--check", action="store_true", help="print room schedule and clearance check")
    ap.add_argument("--width", type=int, default=1100, help="SVG width in px")
    args = ap.parse_args()
    if not args.output and not args.check:
        ap.error("give -o OUTPUT and/or --check")
    L = load(args.layout)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(render(L, args.width))
        print(f"wrote {args.output}")
    if args.check:
        errors, warnings = check(L)
        print(report(L, errors, warnings))
        sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
