"""Shared layout model for floorplan.py and scene3d.py.

Loads a layout JSON spec (see references/layout-spec.md), fills defaults and
converts everything to absolute plan coordinates (x right, y down, north up).
"""
import json
import math
import sys

SIDES = {
    # side: (tangent vector, inward normal)
    "N": ((1, 0), (0, 1)),
    "S": ((1, 0), (0, -1)),
    "W": ((0, 1), (1, 0)),
    "E": ((0, 1), (-1, 0)),
}

DEFAULT_HEIGHTS_CM = {"rug": 1, "item": 75, "fixture": 80}
KINDS = ("item", "rug", "stair", "fixture")
DEFAULT_COLORS = ["#c9b79c", "#a3b18a", "#b5838d", "#8d99ae", "#d4a373", "#9c6644", "#6d6875", "#e9c46a"]


def fail(msg):
    sys.exit(f"layout error: {msg}")


class Layout:
    def __init__(self, spec):
        self.spec = spec
        self.title = spec.get("title", "Layout")
        self.units = spec.get("units", "cm")
        if self.units not in ("cm", "in"):
            fail("units must be 'cm' or 'in'")
        cm = 1 if self.units == "cm" else 1 / 2.54  # 1 cm expressed in layout units
        self.wall = spec.get("wall_thickness", 12 * cm)
        self.ceiling = spec.get("ceiling_height", 260 * cm)
        self.cm = cm
        self.rooms = {}
        for r in spec.get("rooms", []):
            for k in ("name", "x", "y", "w", "h"):
                if k not in r:
                    fail(f"room missing '{k}': {r}")
            if r["name"] in self.rooms:
                fail(f"duplicate room name {r['name']!r}")
            self.rooms[r["name"]] = dict(r)
        if not self.rooms:
            fail("at least one room is required")

        self.openings = [self._opening(o) for o in spec.get("openings", [])]
        self.furniture = [self._furniture(f, i) for i, f in enumerate(spec.get("furniture", []))]

    # ---- openings -------------------------------------------------------
    def _opening(self, o):
        o = dict(o)
        o.setdefault("type", "door")
        if o["type"] not in ("door", "window", "opening"):
            fail(f"opening type must be door/window/opening: {o}")
        room = self.rooms.get(o.get("room"))
        if not room:
            fail(f"opening references unknown room {o.get('room')!r}")
        side = o.get("side")
        if side not in SIDES:
            fail(f"opening side must be N/S/E/W: {o}")
        o.setdefault("width", (85 if o["type"] == "door" else 120) * self.cm)
        o.setdefault("offset", 0)
        o.setdefault("swing", "in")
        o.setdefault("hinge", "start")
        o.setdefault("sill", (90 if o["type"] == "window" else 0) * self.cm)
        o.setdefault("head", 210 * self.cm)
        (tx, ty), (nx, ny) = SIDES[side]
        ox, oy = room["x"], room["y"]
        if side == "S":
            oy += room["h"]
        if side == "E":
            ox += room["w"]
        side_len = room["w"] if side in "NS" else room["h"]
        if o["offset"] < 0 or o["offset"] + o["width"] > side_len + 1e-6:
            fail(f"opening does not fit on {room['name']} {side} wall (length {side_len}): {o}")
        a = (ox + tx * o["offset"], oy + ty * o["offset"])
        b = (a[0] + tx * o["width"], a[1] + ty * o["width"])
        o["a"], o["b"] = a, b
        o["t"], o["n"] = (tx, ty), (nx, ny)
        o["axis"] = "h" if side in "NS" else "v"  # wall runs horizontally or vertically
        if o["type"] == "door":
            hinge, jamb = (a, b) if o["hinge"] == "start" else (b, a)
            s = (nx, ny) if o["swing"] == "in" else (-nx, -ny)
            leaf = (hinge[0] + s[0] * o["width"], hinge[1] + s[1] * o["width"])
            o["hinge_pt"], o["jamb_pt"], o["leaf_pt"] = hinge, jamb, leaf
            xs = [hinge[0], jamb[0], leaf[0]]
            ys = [hinge[1], jamb[1], leaf[1]]
            o["swing_box"] = (min(xs), min(ys), max(xs), max(ys))
        return o

    # ---- furniture ------------------------------------------------------
    def _furniture(self, f, i):
        f = dict(f)
        for k in ("name", "room", "x", "y", "w", "d"):
            if k not in f:
                fail(f"furniture missing '{k}': {f}")
        room = self.rooms.get(f["room"])
        if not room:
            fail(f"furniture {f['name']!r} references unknown room {f['room']!r}")
        f.setdefault("kind", "item")
        f.setdefault("facing", "S")
        if f["kind"] not in KINDS:
            fail(f"furniture kind must be one of {KINDS}: {f}")
        if f["kind"] == "stair":
            f.setdefault("h", self.ceiling)
        if f["facing"] not in SIDES:
            fail(f"furniture facing must be N/S/E/W: {f}")
        f.setdefault("h", DEFAULT_HEIGHTS_CM.get(f["kind"], 75) * self.cm)
        f.setdefault("elevation", 0)
        f.setdefault("color", DEFAULT_COLORS[i % len(DEFAULT_COLORS)])
        fw, fd = (f["w"], f["d"]) if f["facing"] in "NS" else (f["d"], f["w"])
        x0, y0 = room["x"] + f["x"], room["y"] + f["y"]
        f["box"] = (x0, y0, x0 + fw, y0 + fd)
        return f

    # ---- helpers --------------------------------------------------------
    def bounds(self):
        xs, ys = [], []
        for r in self.rooms.values():
            xs += [r["x"], r["x"] + r["w"]]
            ys += [r["y"], r["y"] + r["h"]]
        return min(xs), min(ys), max(xs), max(ys)

    def area(self, room):
        a = room["w"] * room["h"]
        if self.units == "cm":
            return a / 10000, "m²"
        return a / 144, "ft²"

    def openings_on_line(self, axis, coord, lo, hi, tol=1.0):
        """Openings lying on the wall line axis/coord that overlap [lo, hi]."""
        out = []
        for o in self.openings:
            if o["axis"] != axis:
                continue
            if axis == "h":
                c, s0, s1 = o["a"][1], min(o["a"][0], o["b"][0]), max(o["a"][0], o["b"][0])
            else:
                c, s0, s1 = o["a"][0], min(o["a"][1], o["b"][1]), max(o["a"][1], o["b"][1])
            if abs(c - coord) <= tol and s1 > lo and s0 < hi:
                out.append((max(s0, lo), min(s1, hi), o))
        return sorted(out, key=lambda t: t[0])


def load(path):
    with open(path, encoding="utf-8") as fh:
        try:
            spec = json.load(fh)
        except json.JSONDecodeError as e:
            fail(f"{path} is not valid JSON: {e}")
    return Layout(spec)


def box_gap(a, b):
    """Return (gap_x, gap_y) between two axis-aligned boxes; negative = overlap."""
    gx = max(a[0], b[0]) - min(a[2], b[2])
    gy = max(a[1], b[1]) - min(a[3], b[3])
    return gx, gy


def boxes_overlap(a, b, eps=0.5):
    gx, gy = box_gap(a, b)
    return gx < -eps and gy < -eps


def fmt_len(v, units):
    if units == "cm":
        return f"{v / 100:.2f} m" if v >= 100 else f"{v:.0f} cm"
    ft, inch = divmod(round(v), 12)
    return f"{ft}′{inch}″" if ft else f"{inch}″"


def angle(v):
    return math.degrees(math.atan2(v[1], v[0]))
