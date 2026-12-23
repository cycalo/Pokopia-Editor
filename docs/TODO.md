# To do

Updated 2026-12-23 (for 1.15.0).

## Game 3.0.0 / Dazzling Decorations: left out of 1.11.0
- Photo stickers and trendy pic scores.
- Cloud Islands.
- Ditto's current look.
- Accessory colours (Residents page shows which accessory, not its colour).
- **Item icons for 136 of the 334 new items** (sweet furniture, studio lights, stickers, prints, gifts, magazines…):
  their item record gives no sprite (`data/item_menuicon.bin` = 0), so the Bag shows placeholders. Find where the game
  takes their icons from.

## Island Map: bugs and checks
- **Placed beds, chairs, lights: gimmick flag.** Extra bit 28 (0x10000000) is set by the game when it registers the
  object's gimmick (main+0x774F80). Beds placed by the editor sleep fine without it (test_300_D), but other
  gimmicks may need it: check if a problem shows up.
- **Glass windows don't connect** when placed next to each other (issue 15): the game joins them when it places
  them; the editor does not.
- **Too many of some items crash the game on load** (issue 15, for example the Wireless Power Transmitter Switch).
  The reporter offered the save. Find the per-item limit and enforce it.
- Blocks with a direction (stairs, slopes) may need their direction bits turned when a blueprint is pasted turned.
- **Check in game:** `test_saves/test_map_H_3d_edits` (wall, overhang, tunnel, raised platform, torch in tunnel) and
  `test_saves/test_map_G_new_tools` (one-layer blocks, bucket fill, object paint, copied house and habitat, resident
  moved into a free habitat).

## Island Map: 3D view
- Block ids the game does not name (235, 144, 335, 2027, 2033) are plain blocks. Stairs and slopes are full cubes.
- Seven items have no 3D model yet: seashell seat, ghost smoke projector, snowflake party cooking pot, small stage, party
  ball and the two big Pokémon Center kits (not among the game's placeable models).
- Fences, railings and barriers always show the straight piece; the game picks end, corner, T and cross pieces by their
  neighbours (the model files hold them in the order post, end, corner, straight, T, cross).
- Patterns (paint 32 and up) are not drawn on items.

## Mod ideas
- **Animal Crossing furniture importer** (idea, 2026-12-20): the player points the editor at their own ACNH dump and
  it builds a local mod with ACNH furniture as new Pokopia items. No Nintendo files are ever shipped, only the
  converter.
  - Read: `Model/*.zs` (zstd SARC with BFRES + BNTX), names from `Message/` MSBT, data from `Bcsv/ItemParam.bcsv`.
  - Convert: LOD 0 mesh + scale to Pokopia blocks, BNTX -> G1T, write G1M from a Pokopia furniture G1M template.
  - Register: one of the 246 unused item IDs (item master entry, category, bag icon rendered from the model,
    collision shape with the solid bit).
  - Ship: RomFS layer (emulator/SD) or Recompia mod, built on the player's machine. Editor page to browse and pick.
  - Static furniture only at first (no TVs, doors, music players). Colour variants: dye or separate items.
  - **First step:** hand-convert one simple chair into an unused item slot and check it shows in game. Key unknown:
    can the game load a model that is not in its own file list?

## Feature requests
- **More languages** (2026-12-23): Japanese, Korean, French, German, Italian and Spanish have their game names in the game
  files already (`tools/extract_language_names.py`); the interface texts need translating (`data/lang`). The Chinese
  should be read by a native speaker (issue 23).
- **Community blueprints** (tester, 2026-12-21): a "Community" tab in the Blueprints tool to browse, preview and download
  blueprints from other players with one click, and to upload your own.
  - Each entry: name, thumbnail (the 3D view can draw it), size, creator, tags like "house" or "farm".
  - Hosting: Supabase (a table, file storage, row rules) or Cloudflare (Worker + R2 + D1). Both have a free tier; the
    repo and the exe must not hold any key that can write or delete for everyone.
  - Decide first: accounts or anonymous uploads, who moderates (report button, review before it shows), size limits
    and checks on upload (`Blueprint.from_dict` already refuses broken files), and what happens when the service is down.
  - A small first step without a server: a GitHub repository with the blueprint files and one index file; the tab reads
    it, uploads go through a pull request or an issue form.
- **Place water** (idea, 2026-12-19): a brush for water and the other liquids (mud, lava). `set_liquid` in
  `pokopia_island.py` already turns ground blocks into a one-deep pool, but nothing in the app calls it.
  - Check in game: an enclosed pool first, then water at an edge or on a slope (the game should work out the flow).
- **Issue 15, map suggestions:** all nine built 2026-12-14, released in 1.13.0. Replace blocks confirmed in game the same
  day. Left to check in game: the Walkable areas rules (steps, bridges, doors, roofs).
- **Issue 15:** let the regular Tangrowth move to the main islands.
- **Issue 16:** add a Pokémon straight to the residents list (a new villager record). Part of the record is not
  decoded yet; residents already in the save can be moved into any finished habitat.
