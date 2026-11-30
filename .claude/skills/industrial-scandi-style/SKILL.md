---
name: industrial-scandi-style
description: Curate and apply the industrial Scandinavian ("industrial scandi") interior style — the warm, light, natural-wood calm of Scandinavian design layered with the raw edge of industrial lofts (black steel, concrete, exposed brick, leather, factory lighting). Picks palettes, materials, furniture, lighting, textiles and accessories, sets the Scandi-to-industrial ratio for a specific home, makes style boards and shopping lists, and recolours layout files to the style. Use this skill whenever the user mentions industrial scandi, Scandi industrial, Nordic industrial, warm industrial, urban Scandinavian, loft style with light wood, black metal and oak, Crittall plus oak, concrete and timber, or asks to "pick out" furniture, finishes or a look that mixes Scandinavian and industrial — even if they just say "make it industrial but cosy" or "Scandi but edgier".
---

# Industrial Scandi Style

Industrial Scandi pairs two traditions that share honesty about materials:

- **Scandinavian**: light, warm wood, soft textiles, pale walls, simple functional forms, daylight, hygge.
- **Industrial**: raw and structural finishes (black steel, concrete, brick, exposed bulbs, leather, reclaimed timber).

Done well, it feels calm and liveable with a confident edge. Done badly, it turns either into a cold warehouse or into catalogue-generic beige. Your job is to keep it balanced for *this* home and *these* people.

If the `architect-interior-designer` skill is available, use it alongside this one for layout, clearances and drawings. This skill decides *what things look like*. That skill decides *where they go*.

## Core rule: set the ratio first

Choose a Scandi : industrial ratio before choosing anything else, and say it out loud to the user. The ratio is the single decision that keeps every later choice coherent.

| Ratio | Feel | When it suits |
|---|---|---|
| **80 : 20** | Soft Scandi with industrial accents (black frames, one factory pendant, a leather chair) | Small or dark rooms, period homes, families, people who say "cosy" |
| **70 : 30** (default) | Balanced: oak and linen dominate; steel, concrete and leather punctuate | Most homes |
| **60 : 40** | Loft-leaning: concrete/brick surfaces, metal-framed furniture, more black | Large, bright, high-ceilinged spaces; warehouse conversions; new builds that need character |

Industrial elements go on **structure and edges** (frames, legs, lights, hardware, glazing, one raw surface). Scandi elements go on **large surfaces and anything you touch or sit on** (floors, walls, upholstery, textiles). This is why it stays warm.

## Process

1. **Read the home**: period or modern? Light levels, ceiling height, existing floors, brick, fireplaces, glazing. Original features are free character — expose or echo them rather than faking industrial finishes.
2. **Pick the ratio** (above) and **the palette** from `references/palette-materials.md`. Usually: warm white walls, one wood tone dominant, black steel as the line, one leather or cognac accent, one muted green or blue.
3. **Choose hero pieces**, one per room, that carry the style. Examples: a cognac leather sofa, an oak-and-steel dining table, a Crittall-style glazed screen, an enamel factory pendant cluster.
4. **Layer** textures: wool, linen, sheepskin and jute against steel, concrete and glass. Aim for three or more textures per room.
5. **Light it**: factory/enamel or dome pendants, black adjustable task lights, warm 2700K bulbs, and a few exposed-filament lamps used sparingly. See `references/furniture-lighting.md`.
6. **Run the balance check** below, then deliver.

Room recipes, ready to adapt, live in `references/room-recipes.md`. Read it when designing a specific room.

## Balance check (run before delivering)

- **Warmth**: is wood or textile the dominant surface in every room? If black metal or concrete dominates a room, it reads cold. Swap a metal piece for oak, or add a rug.
- **Black count**: black should outline, not fill. Roughly 5–10% of what you see. More than about 3 large black pieces in one room is too much.
- **One raw surface per room, maximum**: brick *or* concrete *or* raw plaster, not all of them. A second one makes it look like a theme.
- **Wood tones**: one dominant tone (pale oak) plus at most one contrasting tone (smoked oak or walnut). Avoid five near-miss oaks.
- **Softness**: every seat has a cushion or throw, every hard floor has a rug where people sit or stand still.
- **Light**: more than one source per zone, nothing above 3000K in living spaces, exposed bulbs dimmed.
- **Authenticity**: no fake "loft" signage, no fake pipe shelving in a Georgian room, no distressed-metal props bought as decoration. Everything should be useful.

## Deliverables

Pick what the request needs:

- **Style sheet**: the ratio, palette (hex + description + finish), materials list, hero pieces, lighting, do/don't.
- **Style board**: run `scripts/styleboard.py` to make a standalone HTML board (palette swatches, material textures, piece list, ratio bar). Pass `--title`, `--ratio` and optionally a JSON of custom items (see the script's docstring).
- **Restyled layout**: if a layout JSON exists (from the architect skill), run `scripts/restyle.py layout.json -o styled.json` to recolour floors and furniture to the industrial scandi palette by item name. Then render the plan and 3D model with the architect skill's scripts to show the look in place.
- **Shopping list**: item, size, material/finish, why it fits the style, budget band. Describe pieces generically (e.g. "oak trestle table on black steel legs, 180 × 90 cm") rather than inventing product links or prices you can't verify. Classic designs (e.g. enamel factory pendants, bentwood or Windsor chairs, leather sling chairs) can be named as *types*.

Explain choices in plain language: "the black steel frames on the glazing give the edge; the oak floor and wool rug keep it warm."
