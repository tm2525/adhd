# Skills

Three skills that work together on one layout format (JSON: rooms, doors/windows, furniture). Claude Code loads them automatically in any session on this repo because they live in `.claude/skills/`. To use them on claude.ai, upload each `.skill` package under Settings → Capabilities → Skills.

## architect-interior-designer

Works like a senior architect and interior designer. It runs the brief, plans spaces with real clearances, picks palettes, materials and layered lighting, and produces drawings.

```bash
python .claude/skills/architect-interior-designer/scripts/floorplan.py layout.json -o plan.svg --check
python .claude/skills/architect-interior-designer/scripts/scene3d.py layout.json -o model.html
```

## furniture-mover

Moves furniture and checks every change against walls, doors, windows and walkways.

```bash
M=.claude/skills/furniture-mover/scripts
python $M/move.py layout.json list
python $M/move.py layout.json -o new.json --before before.svg --svg after.svg "move Sofa 120 40" "face Sofa N" "swap Desk with Dresser"
python $M/move.py layout.json "suggest Piano 5"        # best spots for a piece
python $M/editor.py layout.json -o planner.html          # drag-and-drop planner, works on phones and offline
```

## industrial-scandi-style

Curates the industrial Scandinavian look: sets the Scandi-to-industrial ratio, then picks palette, materials, furniture, lighting and textiles, with room recipes and a balance check.

```bash
S=.claude/skills/industrial-scandi-style/scripts
python $S/restyle.py layout.json -o styled.json --ratio 70     # recolour a layout to the style
python $S/styleboard.py -o board.html --title "My flat" --ratio 70
```

`furniture-mover/scripts/layout.py` and `floorplan.py` are copies of the architect skill's scripts, so each skill also works when uploaded on its own. If you change one copy, change the other too.

Projects: `designs/grange-hall-n16/`.
