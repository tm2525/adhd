---
name: furniture-mover
description: Move, rotate, swap, add and remove furniture in a room or floor plan, find the best spot for a piece, and hand the user a drag-and-drop planner (works on phones) with live clearance checks — then explain whether the new arrangement works. Use this skill whenever the user wants to rearrange, reposition, shuffle, try out or "move around" furniture, asks "what if the sofa went here", "can the bed go under the window", "swap the desk and the dresser", "where's the best place for my piano", wants to drag furniture around themselves, or sends back an edited layout — even for a single piece, and even if no layout file exists yet.
---

# Furniture Mover

Help people try furniture arrangements fast and safely: every move is checked against walls, doors, windows and walkways, and the result is explained in plain words.

This skill uses the layout JSON format of the `architect-interior-designer` skill (rooms, openings, furniture; x right, y down, room-relative coordinates for furniture). `scripts/layout.py` and `scripts/floorplan.py` are copies of that skill's shared code so this skill also works on its own. If that skill is available, read its `references/layout-spec.md` for the format; the short version is below.

## 1. Get a layout

- **A layout JSON already exists** (e.g. from an earlier design): use it.
- **The user describes or photographs a room / sends a floor plan**: build one. Rooms are rectangles (`x, y, w, h`); doors/windows sit on a room's `N/S/E/W` wall at an `offset` from its left/top end; furniture has `name, room, x, y, w, d, h, facing` (`facing` = the way its front points; for E/W the footprint is `d` along x). Use `kind: "rug"`, `"stair"` or `"fixture"` (WC, basin, bath) where they apply. Estimate missing sizes from typical furniture dimensions and say so.
- **The user pastes JSON back from the planner**: save it over the layout (or as a new version) and continue from it.

## 2. Make the moves

Pick the route that fits the request:

**Precise moves (you do them)** — `scripts/move.py`:

```bash
python scripts/move.py layout.json list                                   # names, rooms, positions
python scripts/move.py layout.json -o new.json --before before.svg --svg after.svg \
    "move Sofa 120 40" "face Sofa N" "wall Bed N" "swap Desk with Dresser" \
    "nudge Armchair -20 0" "rotate Coffee table" "to Lamp Bedroom 10 10" "remove Pouf" \
    'add {"name":"Piano","room":"Living","x":0,"y":0,"w":150,"d":60,"h":110}'
python scripts/move.py layout.json "suggest Piano 5"                     # best spots, no change
```

Names don't need quotes and match by prefix; duplicates use `Nightstand@Bedroom 2` or `Nightstand#2`. Pieces are kept inside their room after every move, and the clearance check prints at the end (exit status 1 if errors remain).

**"Where should it go?"** — run `suggest`. It scores every position and orientation in the room (10 cm grid): no errors allowed, fewer warnings is better, backs against walls preferred, more open space in front preferred. Treat it as a shortlist: pick between the top results using design judgement (focal point, light, conversation distance, view from the door) and say why.

**"Let me try it myself"** — `scripts/editor.py layout.json -o planner.html` makes a standalone drag-and-drop planner: drag with a finger or mouse, Rotate/arrow buttons, undo, snap, live red/amber clearance warnings, and **Copy layout** to send the result back. Share it as a file or publish it as a page; it needs no internet. Ask the user to paste the copied layout back so you can review it, render it and keep it.

## 3. Check and explain

After any change:

1. Read the check output. **Errors** (overlap, outside walls, blocked door swing) must be fixed before you present the layout — fix them yourself with another move or explain why the idea doesn't fit. **Warnings** (tight passages under 60 cm, door approach, tall piece in front of a window) need a sentence each: fix it, or say why it's acceptable (e.g. 40 cm sofa-to-coffee-table is intentional reach distance, not a route).
2. Render before/after plans (`--before` / `--svg`) when the change is more than a nudge, so the user can see it. With the architect skill available, its `scene3d.py` makes a 3D view of the new layout.
3. Explain the result in terms of living in the room: "The bed now faces the window and you walk in past its foot; the wardrobe doors still open fully; the route to the balcony stays 90 cm wide."

## Good-arrangement habits

- Keep main routes ≥ 90 cm and secondary routes ≥ 60 cm; never block a door swing.
- Big pieces first (bed, sofa, table, wardrobe), then the pieces that relate to them (nightstands, coffee table, chairs), then small things.
- Anchor seating toward the focal point; keep conversation groups within ~3 m.
- Don't stand tall furniture in front of windows or radiators; beds with headboards on solid walls.
- When a user's idea fails the check, offer the nearest version that passes rather than just saying no.
