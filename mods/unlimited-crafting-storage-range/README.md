# Unlimited Storage Range

Craft, cook and 3D print with everything in your storage, at any distance.

- **Crafting:** stations use every storage box, chest, crate and Portal Pod you have placed, not only the ones right
  next to them.
- **Cooking (new in 1.4):** the ingredient menu lists your bag and all your storage together, one stack each.
- **3D printer (new in 1.4):** Pokémetal and rare Pokémetal come from your storage too.
- Items come from storage first, then your bag.
- No buttons: install it and play as usual.

## Install

- **Pokopia Editor (1.14.1 or newer):** open **Mods** and press **Install**, then tick **Unlimited Storage Range** in the
  game's Properties → Add-Ons.
- **Emulator (Eden, Yuzu and forks):** copy the `0400A3A01EE4C000` folder into the emulator's `load` folder
  (right-click the game → Open Mod Data Location), then tick **Unlimited Storage Range** in the game's
  Properties → Add-Ons.
- **Switch 2 with [kaiHEN](https://github.com/ouncebrew/kaihen) or [ns2jb-modloader](https://github.com/SebaaMG/ns2jb-modloader) (untested):** unzip onto the root of the SD card, start the loader, then the game. kaiHEN reads the `kaihen` folder, ns2jb-modloader the `ns2jb-modloader` folder. [Steps and what to check](https://github.com/cycalo/Pokopia-Editor/blob/main/README.md#switch-2-sd-card).
  An `atmosphere` folder does nothing: Atmosphère does not run on a Switch 2.
- **Switch 1:** these files do not work there. [PKP2NX](https://github.com/jerbanpls/pkp2nx-rw) has this mod built in: Settings → Mods → Crafting range.
- **Recompia (PC port):** use `recompia_unlimited_crafting_storage_range-1.4.0.pkmod` instead
  ([install steps](../../recompia/unlimited-crafting-storage-range/README.md)).

It works together with Play as Pokemon.

**Coming from an older version?** Up to 1.2 this mod was called **Unlimited Crafting Storage Range** (and Craft from Storage
before that). The two must not be on at the same time. Installing from the editor removes the old one; by hand, delete the old
`Unlimited Crafting Storage Range` folder first (in the emulator's `load/0400A3A01EE4C000`, or in `exefs_patches` on
the SD card).

## Notes

- For game 3.0.0 (build 24B7F2793553D9D2) and 2.0.x (update 655360, build 76A489F3BD3642FA); the files for both are
  installed side by side. On other versions it is not applied.
- Version 1.4 was tested in the game in an emulator (Eglantine, an Eden fork) on 3.0.0 and 2.0.1: crafting, cooking and printing.
  A real Switch 2 was never tested.
- Counts storage boxes, chests, crates, big storage boxes and Portal Pods. Other furniture with slots is left alone.
- Game 3.0.0 adds no storage for crafting materials: things on iron racks, industrial shelves, wall-mounted shelves and
  partition shelves are placed objects, and accessory cases only hold accessories, which no recipe uses.
- Cooking: a stack in the menu shows at most 99, but all of it can be used.
- Link Play (not tested): a guest cooks and prints from their own bag only, because the host checks what the guest's bag holds.
- While you use a crafting station, a box far away may show as in use.

## How it works

The game's code is changed in 21 places, which call about 2.5 KB of new code in the unused end of its last code page. It does the
same as the [Recompia mod](../../recompia/unlimited-crafting-storage-range/README.md#how-it-works), where the details are. The code is
[src/storage.c](src/storage.c), built for both game versions by [src/build_emulator.py](src/build_emulator.py).
