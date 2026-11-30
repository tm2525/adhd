#!/usr/bin/env python3
"""Move furniture around in a layout JSON, then re-check clearances.

Usage:
    python move.py layout.json list
    python move.py layout.json -o new.json "move Sofa 120 40" "face Sofa N" ...
    python move.py layout.json suggest "Sofa" [--top 5] [--room Living]
    python move.py layout.json -o new.json --svg new.svg --before before.svg "swap Sofa 'Dining table'"

Operations (quote each one; names with spaces go in inner quotes; coordinates are
room-relative, top-left of the footprint, in the layout's units):
    move NAME X Y           put the piece's top-left at X,Y in its room
    center NAME CX CY       put the piece's centre at CX,CY in its room
    nudge NAME DX DY        shift by DX,DY (negative = left/up)
    face NAME N|S|E|W       turn so its front faces that way (keeps the centre)
    rotate NAME [cw|ccw]    quarter-turn (keeps the centre)
    wall NAME N|S|E|W [OFF] back against that wall, OFF along it (default centred)
    to NAME ROOM X Y        move into another room
    swap A with B           exchange the two pieces' centres (or: swap 'A' 'B')
    remove NAME
    add JSON                add a piece, e.g. add '{"name":"Lamp","room":"Living","x":10,"y":10,"w":40,"d":40,"h":160}'
    suggest NAME [N]        list the N best positions for the piece (doesn't move it)

Names match exactly (case-insensitive), then by unique prefix or substring, and may
contain spaces without quotes (except in 'to'). For duplicates use NAME@ROOM and/or
NAME#2 (the second one, in file order). Pieces are kept inside their
room's walls after every move. The clearance check runs after the operations; the
exit status is 1 if the final layout has errors.
"""
import argparse
import copy
import json
import math
import os
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from layout import Layout, SIDES  # noqa: E402
import floorplan  # noqa: E402

OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}
CW = {"N": "E", "E": "S", "S": "W", "W": "N"}
CCW = {v: k for k, v in CW.items()}


class OpError(Exception):
    pass


# --------------------------------------------------------------------------
# helpers on the raw spec
# --------------------------------------------------------------------------
def footprint(f):
    """(width along x, depth along y) of a raw furniture dict."""
    return (f["w"], f["d"]) if f.get("facing", "S") in "NS" else (f["d"], f["w"])


def find_item(spec, name):
    items = spec.get("furniture", [])
    name, _, idx = name.partition("#")
    base, _, in_room = name.partition("@")
    if in_room:
        items = [f for f in items if f["room"].lower() == in_room.strip().lower()]
    low = base.strip().lower()
    for test in (lambda n: n == low, lambda n: n.startswith(low), lambda n: low in n):
        hits = [f for f in items if test(f["name"].lower())]
        if not hits:
            continue
        names = {h["name"] for h in hits}
        if len(names) > 1 and not idx:
            raise OpError(f"'{name}' matches several pieces: {', '.join(sorted(names))}. Use the full name.")
        if idx:
            k = int(idx) - 1
            if not 0 <= k < len(hits):
                raise OpError(f"there are only {len(hits)} pieces called '{hits[0]['name']}'")
            return hits[k]
        if len(hits) > 1:
            where = ", ".join(f"#{k} in {h['room']} (x {h['x']:g}, y {h['y']:g})" for k, h in enumerate(hits, 1))
            raise OpError(f"there are {len(hits)} pieces called '{hits[0]['name']}': {where}. "
                          f"Pick one with {hits[0]['name']}#N or {hits[0]['name']}@ROOM.")
        return hits[0]
    raise OpError(f"no piece called '{name}'. Run 'list' to see names.")


def room_of(spec, name):
    for r in spec["rooms"]:
        if r["name"].lower() == name.lower():
            return r
    raise OpError(f"no room called '{name}'")


def clamp(spec, f):
    r = room_of(spec, f["room"])
    fw, fd = footprint(f)
    f["x"] = round(min(max(f["x"], 0), max(r["w"] - fw, 0)), 1)
    f["y"] = round(min(max(f["y"], 0), max(r["h"] - fd, 0)), 1)


def center(f):
    fw, fd = footprint(f)
    return f["x"] + fw / 2, f["y"] + fd / 2


def set_center(f, cx, cy):
    fw, fd = footprint(f)
    f["x"], f["y"] = cx - fw / 2, cy - fd / 2


TRAILING = {"move": 2, "center": 2, "nudge": 2, "face": 1, "remove": 0}


def regroup(cmd, a):
    """Let names contain spaces without inner quotes: 'move Deep sofa 10 20'."""
    if cmd in TRAILING and len(a) > TRAILING[cmd] + 1:
        k = TRAILING[cmd]
        return [" ".join(a[:len(a) - k])] + a[len(a) - k:]
    if cmd == "rotate" and len(a) > 1:
        if a[-1].lower() in ("cw", "ccw"):
            return [" ".join(a[:-1]), a[-1]]
        return [" ".join(a)]
    if cmd == "wall" and len(a) > 2:
        if a[-1].upper() in SIDES:
            return [" ".join(a[:-1]), a[-1]]
        return [" ".join(a[:-2]), a[-2], a[-1]]
    if cmd == "swap" and "with" in [x.lower() for x in a]:
        i = [x.lower() for x in a].index("with")
        return [" ".join(a[:i]), " ".join(a[i + 1:])]
    if cmd == "to" and len(a) > 4:
        # to NAME... ROOM X Y — room must be quoted if it has spaces
        return [" ".join(a[:-3])] + a[-3:]
    return a


def num(v):
    try:
        return float(v)
    except ValueError:
        raise OpError(f"'{v}' is not a number")


# --------------------------------------------------------------------------
# operations
# --------------------------------------------------------------------------
def apply(spec, op):
    t = shlex.split(op)
    if not t:
        return None
    cmd, a = t[0].lower(), t[1:]
    a = regroup(cmd, a)

    def need(n, usage):
        if len(a) < n:
            raise OpError(f"usage: {usage}")

    if cmd == "move":
        need(3, "move NAME X Y")
        f = find_item(spec, a[0]); f["x"], f["y"] = num(a[1]), num(a[2])
    elif cmd == "center":
        need(3, "center NAME CX CY")
        f = find_item(spec, a[0]); set_center(f, num(a[1]), num(a[2]))
    elif cmd == "nudge":
        need(3, "nudge NAME DX DY")
        f = find_item(spec, a[0]); f["x"] += num(a[1]); f["y"] += num(a[2])
    elif cmd in ("face", "rotate"):
        need(1, "face NAME N|S|E|W  or  rotate NAME [cw|ccw]")
        f = find_item(spec, a[0])
        cx, cy = center(f)
        cur = f.get("facing", "S")
        if cmd == "face":
            need(2, "face NAME N|S|E|W")
            new = a[1].upper()
            if new not in SIDES:
                raise OpError("facing must be N, S, E or W")
        else:
            new = CCW[cur] if (len(a) > 1 and a[1].lower() == "ccw") else CW[cur]
        f["facing"] = new
        set_center(f, cx, cy)
    elif cmd == "wall":
        need(2, "wall NAME N|S|E|W [OFFSET]")
        f = find_item(spec, a[0])
        side = a[1].upper()
        if side not in SIDES:
            raise OpError("wall must be N, S, E or W")
        f["facing"] = OPPOSITE[side]
        r = room_of(spec, f["room"])
        fw, fd = footprint(f)
        along = r["w"] - fw if side in "NS" else r["h"] - fd
        off = num(a[2]) if len(a) > 2 else along / 2
        if side == "N":
            f["x"], f["y"] = off, 0
        elif side == "S":
            f["x"], f["y"] = off, r["h"] - fd
        elif side == "W":
            f["x"], f["y"] = 0, off
        else:
            f["x"], f["y"] = r["w"] - fw, off
    elif cmd == "to":
        need(4, "to NAME ROOM X Y")
        f = find_item(spec, a[0]); room_of(spec, a[1])
        f["room"] = room_of(spec, a[1])["name"]; f["x"], f["y"] = num(a[2]), num(a[3])
    elif cmd == "swap":
        need(2, "swap A B")
        f, g = find_item(spec, a[0]), find_item(spec, a[1])
        rf, rg = room_of(spec, f["room"]), room_of(spec, g["room"])
        fcx, fcy = center(f); gcx, gcy = center(g)
        # absolute centres, so swaps across rooms work too
        fa, ga = (fcx + rf["x"], fcy + rf["y"]), (gcx + rg["x"], gcy + rg["y"])
        f["room"], g["room"] = g["room"], f["room"]
        set_center(f, ga[0] - rg["x"], ga[1] - rg["y"])
        set_center(g, fa[0] - rf["x"], fa[1] - rf["y"])
        clamp(spec, g)
        clamp(spec, f)
        return (f"swap: {f['name']} → {f['room']} x {f['x']:g}, y {f['y']:g}; "
                f"{g['name']} → {g['room']} x {g['x']:g}, y {g['y']:g}")
    elif cmd == "remove":
        need(1, "remove NAME")
        f = find_item(spec, a[0]); spec["furniture"].remove(f)
        return f"removed {f['name']}"
    elif cmd == "add":
        need(1, "add JSON")
        try:
            f = json.loads(" ".join(a))
        except json.JSONDecodeError as e:
            raise OpError(f"add needs a JSON object: {e}")
        room_of(spec, f.get("room", ""))
        spec["furniture"].append(f)
    else:
        raise OpError(f"unknown operation '{cmd}'")
    clamp(spec, f)
    return f"{cmd}: {f['name']} → room {f['room']}, x {f['x']:g}, y {f['y']:g}, facing {f.get('facing', 'S')}"


# --------------------------------------------------------------------------
# suggest
# --------------------------------------------------------------------------
def suggest(spec, name, top=5, room=None, step=None):
    target = find_item(spec, name)
    rooms = [room_of(spec, room)] if room else [room_of(spec, target["room"])]
    idx = spec["furniture"].index(target)
    L = Layout(spec)
    f = L.furniture[idx]
    find = floorplan.space_finder(L)
    zones = floorplan.opening_zones(L)
    unit_cm = L.cm
    step = step or 10 * unit_cm
    tol = 3 * unit_cm
    results = []
    for r in rooms:
        rr = L.rooms[r["name"]]
        for facing in "NSEW":
            fw, fd = (target["w"], target["d"]) if facing in "NS" else (target["d"], target["w"])
            if fw > rr["w"] or fd > rr["h"]:
                continue
            nx = int((rr["w"] - fw) // step) + 1
            ny = int((rr["h"] - fd) // step) + 1
            xs = sorted(set([i * step for i in range(nx)] + [rr["w"] - fw]))
            ys = sorted(set([j * step for j in range(ny)] + [rr["h"] - fd]))
            for x in xs:
                for y in ys:
                    x0, y0 = rr["x"] + x, rr["y"] + y
                    f["box"] = (x0, y0, x0 + fw, y0 + fd)
                    f["facing"], f["room"] = facing, rr["name"]
                    errs, warns = floorplan.item_issues(L, f, find, zones)
                    if errs:
                        continue
                    # back edge against a wall?
                    back = {"S": y0 - rr["y"], "N": rr["y"] + rr["h"] - (y0 + fd),
                            "E": x0 - rr["x"], "W": rr["x"] + rr["w"] - (x0 + fw)}[facing]
                    against = back <= tol
                    # room in front of it (to the opposite wall)
                    front = {"S": rr["y"] + rr["h"] - (y0 + fd), "N": y0 - rr["y"],
                             "E": rr["x"] + rr["w"] - (x0 + fw), "W": x0 - rr["x"]}[facing]
                    score = -15 * len(warns) + (25 if against else 0) + min(front, 200 * unit_cm) / (20 * unit_cm)
                    results.append((score, rr["name"], x, y, facing, against, warns))
    results.sort(key=lambda t: -t[0])
    picked = []
    for res in results:
        _, rn, x, y, fc, _, _ = res
        if any(p[1] == rn and p[4] == fc and math.hypot(p[2] - x, p[3] - y) < 40 * unit_cm for p in picked):
            continue
        picked.append(res)
        if len(picked) == top:
            break
    return target, picked


# --------------------------------------------------------------------------
def run_check(spec):
    L = Layout(spec)
    return floorplan.check(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("layout")
    ap.add_argument("ops", nargs="+", help="operations, each quoted")
    ap.add_argument("-o", "--output", help="write the new layout here (default: don't save)")
    ap.add_argument("--svg", help="render the new plan to this SVG")
    ap.add_argument("--before", help="render the original plan to this SVG")
    ap.add_argument("--top", type=int, default=5, help="suggest: how many positions")
    ap.add_argument("--room", help="suggest: search this room instead of the piece's own")
    args = ap.parse_args()

    with open(args.layout, encoding="utf-8") as fh:
        spec = json.load(fh)
    original = copy.deepcopy(spec)

    if args.ops[0].lower() == "list":
        for i, f in enumerate(spec.get("furniture", [])):
            fw, fd = footprint(f)
            print(f"  {f['name']:<28} {f['room']:<20} x {f['x']:>6g}  y {f['y']:>6g}  "
                  f"{fw:g}×{fd:g}  facing {f.get('facing', 'S')}  {f.get('kind', 'item')}")
        return

    first = shlex.split(args.ops[0])
    if first and first[0].lower() == "suggest":
        if len(first) < 2:
            sys.exit("usage: suggest NAME [N]")
        rest = first[1:]
        top = args.top
        if len(rest) > 1 and rest[-1].isdigit():
            top = int(rest.pop())
        try:
            target, picks = suggest(spec, " ".join(rest), top=top, room=args.room)
        except OpError as e:
            sys.exit(f"error: {e}")
        print(f"Best positions for '{target['name']}' (now at {target['room']} x {target['x']:g}, y {target['y']:g}, facing {target.get('facing', 'S')}):")
        if not picks:
            print("  none without errors — the piece doesn't fit anywhere in this room as things stand.")
        for k, (score, rn, x, y, fc, against, warns) in enumerate(picks, 1):
            why = "back to a wall" if against else "free-standing"
            w = f"; {len(warns)} warning(s): " + " | ".join(warns) if warns else "; no warnings"
            print(f"  {k}. move \"{target['name']}\" {x:g} {y:g} + face {fc}   [{rn}, {why}{w}]")
        return

    try:
        for op in args.ops:
            msg = apply(spec, op)
            if msg:
                print(msg)
    except OpError as e:
        sys.exit(f"error: {e}")

    errors, warnings = run_check(spec)
    L = Layout(spec)
    print()
    print(f"Errors ({len(errors)}):" if errors else "Errors: none")
    for e in errors:
        print(f"  ✗ {e}")
    print(f"Warnings ({len(warnings)}):" if warnings else "Warnings: none")
    for w in warnings:
        print(f"  ! {w}")
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(spec, fh, indent=1, ensure_ascii=False)
        print(f"wrote {args.output}")
    if args.before:
        with open(args.before, "w", encoding="utf-8") as fh:
            fh.write(floorplan.render(Layout(original)))
    if args.svg:
        with open(args.svg, "w", encoding="utf-8") as fh:
            fh.write(floorplan.render(L))
        print(f"wrote {args.svg}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
