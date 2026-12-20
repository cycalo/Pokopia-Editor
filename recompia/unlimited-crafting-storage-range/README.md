# Unlimited Crafting Storage Range for Recompia

The [Unlimited Crafting Storage Range](../../mods/unlimited-crafting-storage-range/README.md) mod for
[Recompia](https://github.com/Dittobyte/Recompia), the PC port of Pokopia. Crafting stations use the items in **every**
storage box, chest and crate you have placed, at any distance, not only the boxes right next to them. Crafting takes the
materials out of whichever box holds them, and from your bag if the boxes run short.

**Cooking too (1.3.0):** the ingredient menu at cooking stations lists every ingredient from your bag and from all your
boxes together, one stack each. Cooking uses the boxes first, then the bag.

No buttons: install it, then craft and cook as usual. To cook from your bag only, switch off **Cook with ingredients from
storage** in the mod's settings.

**Game 3.0.0 and 2.0.1, with Recompia 0.25.4 or newer.** Recompia 0.25.0 to 0.25.3 can't load it on game 3.0.0: update Recompia first. Tested in game on 3.0.0. Windows and Linux (x86-64, glibc 2.17 or newer);
since 1.2.1 also Linux on ARM (64-bit), Mac (Apple silicon, macOS 13 or newer) and Android, which are untested in game so far.

## Install

1. Copy `recompia_unlimited_crafting_storage_range-1.3.0.pkmod` into Recompia's `mods` folder (on Windows, next to
   `pkp.exe`).
2. Open `PokopiaLauncher.exe`, go to **Mods**, and allow the new mod's code when it asks.
3. The mod adds new hook points, so the launcher rebuilds the game once before the next start (a few minutes). Then
   press **Play**.

The game log (`pkp.log`) should show
`[unlimited_crafting_storage_range] ready for game 3.0.0: crafting and cooking use every storage box, at any distance`.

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
- Cooking in Link Play: a guest cooks from their bag only, because the host checks what the guest's bag holds.
- Cooking was tested in game on 3.0.0 at a cooking pot. On 2.0.1 it passed the offline tests only.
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
