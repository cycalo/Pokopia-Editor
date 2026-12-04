# To do

## Island Map

- **3D view: looks.** Block ids the game does not name (235, 144, 335, 2027, 2033: some carry liquid levels) are
  drawn as plain blocks, as on the 2D map. Stairs and slopes are full cubes. Big buildings with an item icon are a
  standing icon card; building parts without one are stone-coloured blocks over the cells they fill.
- **3D view: game models.** Item -> model matches beyond the 55 checked by eye are about 80% right
  (`data/object_models.json`, scripts in `re/models`); the exact rule the game uses was not found (no table holds
  it). Dyeable furniture shows its grey base texture (paint not applied). The automatic build through Recompia's
  pkp.ini works in the built 1.10.0 exe (2026-12-04); a picked folder and the rebuild after a game update were tested
  from source only.
- **Check in game: 3D edits** (test save `test_saves/test_map_H_3d_edits`, notes inside): a wall, an overhang, a
  tunnel, a raised platform with objects on it (one dragged there in 3D) and a torch in the tunnel.
- **Check in game** (test save `test_saves/test_map_G_new_tools`, notes inside): blocks on one layer (floating
  platform, dug pit), bucket fill, paint on placed objects (the `extra` word holding the bag paint fields is a guess
  from real saves), copied house and habitat, a resident moved into a free habitat.
- Block paint: cells keep 5 bits (11-15) the game compares with paint, but natural blocks use them too (values up
  to 31), so painting blocks is left out until their meaning is known.
- Blocks with a direction (stairs, slopes) may need their direction bits turned when a blueprint is pasted turned.
- Adding residents who are not in the save yet (a new villager record) is not supported; residents already in the
  save can be moved into any finished habitat.
