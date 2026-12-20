# Unlimited Storage Range for Recompia

Craft, cook and 3D print with everything in your storage, at any distance. For
[Recompia](https://github.com/Dittobyte/Recompia), the PC port of Pokopia.

- **Crafting:** stations use every storage box, chest, crate and Portal Pod you have placed, not only the ones right
  next to them.
- **Cooking (new):** the ingredient menu lists your bag and all your storage together, one stack each.
- **3D printer (new):** Pokémetal and rare Pokémetal come from your storage too.
- Items come from storage first, then your bag.
- No buttons. Cooking and 3D printing can each be switched off in the mod's settings.

Up to 1.2.1 this mod was called **Unlimited Crafting Storage Range**. The file name and the mod's id keep the old name, so
updates and settings carry over. The [emulator version](../../mods/unlimited-crafting-storage-range/README.md) is for crafting only and
keeps the old name too.

**Game 3.0.0 and 2.0.1, with Recompia 0.25.4 or newer.** Recompia 0.25.0 to 0.25.3 can't load it on game 3.0.0: update Recompia first. Tested in game on 3.0.0. Windows and Linux (x86-64, glibc 2.17 or newer);
since 1.2.1 also Linux on ARM (64-bit), Mac (Apple silicon, macOS 13 or newer) and Android, which are untested in game so far.

## Install

1. Remove the old version, if you have one, and copy `recompia_unlimited_crafting_storage_range-1.4.0.pkmod` into Recompia's `mods` folder (on Windows, next to
   `pkp.exe`).
2. Open `PokopiaLauncher.exe`, go to **Mods**, and allow the new mod's code when it asks.
3. The mod adds new hook points, so the launcher rebuilds the game once before the next start (a few minutes). Then
   press **Play**.

The game log (`pkp.log`) should show
`[unlimited_crafting_storage_range] ready for game 3.0.0: crafting, cooking and 3D printing use every storage box, at any distance`.

It works together with Play as Pokemon.

### Android

Needs Recompia 0.25.8 or newer. Untested on a phone so far.

1. Copy the `.pkmod` file into `Recompia/mods` on the phone.
2. In the Recompia app open **Mods** and choose **Allow its code**.
3. Choose **Set up again** when the page asks for it. Saves and shaders are kept.

## Notes

- Counts storage boxes, chests, crates, big storage boxes and Portal Pods (1.1). Other furniture with slots is left alone.
- Game 3.0.0 adds no storage for crafting materials: things on iron racks, industrial shelves, wall-mounted shelves and
  partition shelves are placed objects, and accessory cases only hold accessories, which no recipe uses.
- Cooking: a stack in the menu shows at most 99 (more with a mod that makes stacks bigger), but all of it can be used.
- Link Play: a guest cooks and prints from their bag only, because the host checks what the guest's bag holds.
- Cooking and the 3D printer were tested in game on 3.0.0, on Windows. On 2.0.1 they passed the offline tests only.
- While you use a crafting station, a box far away may show as in use.
- Not tested in Link Play. The mod changes gameplay, so every player in a session should have it.

## How it works

The emulator version is an IPS patch, for crafting only. Recompia runs the game as native code, so that does not work there. This version
is a Modtopia code mod (`mod.dll` / `mod.so`): each of the IPS's four code patches is a `take_over` hook point at the
same game instruction (`mod.toml` lists them with the instruction each one expects).

- `scan_local` / `scan_shared`: right after the game's scan of the blocks around the station, the station's box list
  is turned into "every box of this kind" entries, and one box of a kind is added when none stands next to the station.
- `range_count` / `range_take`: the two functions that turn a list entry into item slots give the slots of every
  placed box of the kind for those entries.

Cooking has no box list in the game, only the bag, so it works another way (the `cook_` points):

- The ingredient menu is the bag screen in a "pick one" mode. While the cooking menu has it open, the mod answers the
  screen's "what is in slot N?" with a list of its own: the ingredients in the bag and the boxes. The bag itself is not
  touched, and no other bag screen sees the list.
- The number of dishes you can make counts the boxes too, and each ingredient is taken from the boxes before the game
  takes the rest from the bag.

The 3D printer also knows only the bag (the `print_` points): the boxes are added to each of its five counts, and the
payment is taken from the boxes before the game takes the rest from the bag.

One library runs on both game versions: `mod.toml` lists the hook points for each, and `src/layout.h` holds the other
places that differ, chosen by the game version the host reports.

The source is `src/unlimited_crafting_storage_range.c`.

## Build

```bash
py recompia\unlimited-crafting-storage-range\build.py --zig "C:\path\to\recompia\tools\build\zig\zig.exe" --clang "C:\path\to\llvm-mingw\bin\clang.exe"
```

It writes `mod.toml`, compiles `mod.dll` with zig and `mod.so` for Linux (with zig if it has Linux headers, else with
clang + ld.lld), for ARM Linux and Mac with a zig that has their headers (`pip install ziglang`, or `--full-zig`) and for Android with the Android NDK (r27 or newer: `--ndk`, else the one in the Android SDK), and packs `dist/recompia_unlimited_crafting_storage_range-<version>.pkmod` with a `.sha256` file and a
`.zip` (the package and this README) beside it. It reuses the build helpers of `../play-as-pokemon/build.py`, and takes the same
`--launcher-0.25` for the package for game 3.0.0 (`-game3.0.0` in its name).
