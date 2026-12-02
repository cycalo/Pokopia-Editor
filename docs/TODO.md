# To do

## Island Map

- **3D view: editing (stage 2).** The 3D view (`gui/view3d.py`, meshes in `gui/mesh3d.py`, shaders in `gui/shaders`
  built by `tools/build_shaders.py`) only looks around for now. Next: press / move / release take a hit
  (x, y, z, face, object) so the 2D tools work in 3D, hover outline, blocks put on the face clicked
  (`put_blocks`) and removed (`remove_blocks`), ground tools on the column hit, objects moved on their ground plane,
  ghosts for place / habitat / paste, then an in-game test save.
- **3D view: looks.** Block ids the game does not name (235, 144, 335, 2027, 2033: some carry liquid levels) are
  drawn as plain blocks, as on the 2D map. Stairs and slopes are full cubes. Big buildings with an item icon are a
  standing icon card; building parts without one are stone-coloured blocks over the cells they fill.
- **Check in game** (test save `test_saves/test_map_G_new_tools`, notes inside): blocks on one layer (floating
  platform, dug pit), bucket fill, paint on placed objects (the `extra` word holding the bag paint fields is a guess
  from real saves), copied house and habitat, a resident moved into a free habitat.
- Block paint: cells keep 5 bits (11-15) the game compares with paint, but natural blocks use them too (values up
  to 31), so painting blocks is left out until their meaning is known.
- Blocks with a direction (stairs, slopes) may need their direction bits turned when a blueprint is pasted turned.
- Adding residents who are not in the save yet (a new villager record) is not supported; residents already in the
  save can be moved into any finished habitat.
