# Skills

## architect-interior-designer

A Claude skill for working like a senior architect and interior designer: it runs the client brief, plans spaces with real ergonomic clearances, picks palettes, materials and layered lighting, and produces drawings.

- `SKILL.md` covers the workflow (brief → analyse → concept → develop → visualise → deliver), professional boundaries and a quality checklist.
- `references/` holds the domain knowledge: dimensions and clearances, design principles (proportion, lighting, colour), styles and materials, space planning by room type, architecture basics and typical code figures, and the layout JSON spec.
- `scripts/floorplan.py` takes one JSON layout and draws a to-scale SVG floor plan (walls, doors with swings, windows, furniture, room areas, dimensions, scale bar, north arrow). With `--check` it also prints a room schedule and a clearance check (overlaps, blocked doors, tight passages, windows blocked by tall furniture).
- `scripts/scene3d.py` takes the same JSON and builds an interactive three.js 3D model (orbit, cut-away and plan views, labels).
- `assets/example-layout.json` is a worked one-bed apartment that passes the check.

```bash
python .claude/skills/architect-interior-designer/scripts/floorplan.py layout.json -o plan.svg --check
python .claude/skills/architect-interior-designer/scripts/scene3d.py layout.json -o model.html
```

Claude Code loads it automatically in any session on this repo (it lives in `.claude/skills/`). Elsewhere, upload `architect-interior-designer` as a skill in claude.ai (Settings → Capabilities → Skills), or copy the folder to `~/.claude/skills/` for Claude Code.

Projects using it: `designs/grange-hall-n16/` (rebuild its plans with the commands above, run from inside that folder with `../../.claude/skills/architect-interior-designer/scripts/...`).
