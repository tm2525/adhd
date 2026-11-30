# Layout spec (JSON) for floorplan.py and scene3d.py

One JSON file describes the plan. Coordinates are in plan view: **x to the right, y downward, north at the top**. All lengths use the file's `units`.

`assets/example-layout.json` is a complete, check-clean one-bed apartment — copy it as a starting point.

```json
{
  "title": "Name shown on drawings",
  "units": "cm",               // "cm" or "in"
  "wall_thickness": 12,         // default 12 cm
  "ceiling_height": 260,        // default 260 cm
  "rooms": [ ... ],
  "openings": [ ... ],
  "furniture": [ ... ]
}
```

## rooms

| field | meaning |
|---|---|
| `name` | unique; used by openings and furniture |
| `x`, `y` | top-left corner of the room's internal rectangle, absolute |
| `w`, `h` | width (along x) and depth (along y) |
| `floor` | optional hex colour for the floor finish |

Rooms are rectangles. Build L-shapes and open plans from several rectangles that share edges (e.g. "Living" + "Kitchen"); to show them as one open space, add an `"opening"` along the shared edge covering its whole length. Adjacent rooms should share exact edge coordinates so walls line up.

## openings

| field | meaning |
|---|---|
| `type` | `"door"`, `"window"` or `"opening"` (a doorless gap/archway) |
| `room` | room whose wall it is on (either room works for a shared wall) |
| `side` | `"N"`, `"S"`, `"E"`, `"W"` wall of that room |
| `offset` | distance from the wall's start — the **left** end for N/S walls, the **top** end for E/W walls |
| `width` | clear width (default 85 door, 120 window) |
| `swing` | doors: `"in"` (into `room`) or `"out"` (into the neighbour / outside) |
| `hinge` | doors: `"start"` (hinge at the offset end) or `"end"` |
| `sill`, `head` | heights; windows default sill 90, head 210; doors head 210 |

## furniture

| field | meaning |
|---|---|
| `name` | label on the plan |
| `room` | room it sits in; `x`, `y` are **relative to that room's top-left corner** |
| `x`, `y` | top-left of the piece's footprint as it sits on the plan |
| `w`, `d`, `h` | width (side to side as you face it), depth (front to back), height |
| `facing` | direction the front faces: `"S"` (default), `"N"`, `"E"`, `"W"`. For E/W the footprint is `d` wide along x and `w` along y |
| `kind` | `"item"` (default) or `"rug"` (drawn dashed, below furniture, ignored by collision checks) |
| `elevation` | height off the floor for wall-hung items (shelves, wall cabinets); elevated items skip floor collision checks |
| `color` | hex colour (defaults cycle through a neutral palette) |

The back of each item is drawn with a thick line, so orientation is readable on the plan. A sofa against the west wall faces east: `"facing": "E"`.

## Workflow tips

- Start from the room's measured internal dimensions; put the main room at `x: 0, y: 0`.
- Lay out big pieces first, run `--check`, then add small ones.
- Express typical clearances as gaps between footprints (see `dimensions-ergonomics.md`): e.g. 45 cm sofa ↔ coffee table.
- The check flags: furniture outside walls or overlapping (errors), blocked door swings (errors), pieces in door approach zones, tall pieces in front of windows, and passages narrower than 60 cm (warnings). A warning between pieces that are meant to be close and aren't a route (e.g. armchair beside a side table) can be ignored — but say why.
- Kitchens: model worktop runs as single long items; wall cabinets as items with `elevation` ≈ 145 cm.
