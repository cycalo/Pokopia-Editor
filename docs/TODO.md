# To do

## Island Map

- **3D viewer (later, maybe an editor).** Show an island in 3D: the voxel grid (`pokopia_island.Island.d`, 3-byte
  cells, block textures from the item icons as in `gui/maprender.py`) plus placed objects as boxes or icons. Start
  as a read-only viewer of one area around the cursor (a few chunks), since a whole island is up to 2048 × 128 × 2048
  cells. Editing could reuse the one-layer tools (`put_blocks`, `remove_blocks`) by clicking faces.
- **Check in game** (test save `test_saves/test_map_G_new_tools`, notes inside): blocks on one layer (floating
  platform, dug pit), bucket fill, paint on placed objects (the `extra` word holding the bag paint fields is a guess
  from real saves), copied house and habitat, a resident moved into a free habitat.
- Block paint: cells keep 5 bits (11-15) the game compares with paint, but natural blocks use them too (values up
  to 31), so painting blocks is left out until their meaning is known.
- Blocks with a direction (stairs, slopes) may need their direction bits turned when a blueprint is pasted turned.
- Adding residents who are not in the save yet (a new villager record) is not supported; residents already in the
  save can be moved into any finished habitat.
