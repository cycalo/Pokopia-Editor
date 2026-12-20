<div align="center">

<img src="data/app.png" width="128" alt="Pokopia Editor icon">

# Pokopia Editor + Mods

**Edit your Pokopia save: bag, residents, moves, emotes, wardrobe, collection and your islands. Install game mods.**

[![Download](https://img.shields.io/github/v/release/cycalo/Pokopia-Editor?label=Download&style=for-the-badge&color=2ecc71)](https://github.com/cycalo/Pokopia-Editor/releases/latest)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?style=for-the-badge&logo=windows&logoColor=white)
![Pokopia](https://img.shields.io/badge/Pokopia-2.0.x%20%7C%203.0.0-e74c3c?style=for-the-badge)

<img src="docs/screenshots/island-3d-hero.png" width="49%" alt="The Island Map in 3D, with the game's own models">
<img src="docs/charizard_fly.gif" width="49%" alt="Play as Pokemon: flying around town as Charizard">

</div>

---

## 🚀 Getting started

1. **[Download `PokopiaEditor.exe`](https://github.com/cycalo/Pokopia-Editor/releases/latest)**. There's nothing to install.
2. **Close your emulator.**
3. **Double-click the exe.** It finds your save on its own.

Supported emulators: **Eden · Eglantine · Lichii · Yuzu · Suyu · Sudachi · Citron · Torzu · Ryujinx**.
If your save isn't found, click **Open → Browse for a folder**; the editor remembers it.
[Recompia](https://github.com/Dittobyte/Recompia) saves are found automatically too; choose which one opens at start on the Overview page.

> [!NOTE]
> If Windows shows *"Windows protected your PC"*, click **More info → Run anyway**.
> The warning appears because the app is new and unsigned.

### 🐧 Linux <sub>(experimental)</sub>

1. Download `PokopiaEditor-<version>-x86_64.AppImage` from the [latest release](https://github.com/cycalo/Pokopia-Editor/releases/latest).
2. `chmod +x PokopiaEditor-*.AppImage`, then run it. x86-64, Ubuntu 22.04 or newer (or a distro of the same age).

- Saves, mods and the 3D view work as on Windows. Settings are in `~/.config/pokopia-editor`.
- **Transform** on the Mods page needs the editor to start the emulator: press **Launch emulator** there and pick it.
  Linux only lets a program read the memory of programs it started.
- Supported emulators as above. Linux support builds on work by frinimini ([credits](CREDITS.md)).

### 🍎 macOS <sub>(experimental)</sub>

1. Download `PokopiaEditor-<version>-macOS-arm64.zip` from the [latest release](https://github.com/cycalo/Pokopia-Editor/releases/latest). Apple Silicon (M1 or newer), macOS 15 or newer.
2. Unzip it and drag **Pokopia Editor** into **Applications**.
3. The app is unsigned, so macOS blocks it the first time: open it once, then go to **System Settings → Privacy & Security** and click **Open Anyway**.
   Or run `xattr -dr com.apple.quarantine "/Applications/Pokopia Editor.app"` in Terminal.

- Saves, mods and the 3D view (Metal) work as on Windows. Settings are in `~/Library/Application Support/Pokopia Editor`.
- **Transform** from the Mods page is not available: macOS does not let the editor reach the emulator. Use the button combos in the game.
- Supported emulators as above, plus NXNative. macOS support builds on work by AlexanderGatesDev ([credits](CREDITS.md)).

---

## ✨ What you can do

The pages are grouped by what you want to change: your **Save**, your **Player**, your **Island**, and **Extras**.

| | Page | |
|:-:|---|---|
| 🏠 | **Overview** | Rename your player, see your stats, choose which save opens (emulator or Recompia), and use one-click actions: max friendship, learn every emote, unlock the wardrobe |
| 📷 | **Photos** | Browse your in-game album and export full-size photos |
| 🛟 | **Backups** | Make, compare, restore and delete backups |
| 🎒 | **Bag** | Browse and search every item in the game by category, then drag or double-click it into your bag. Swap slots, copy with Ctrl, set amounts and colours. Expansion Pass and event items are tagged and can be filtered |
| 👕 | **Wardrobe** | Unlock any outfit or hairstyle, or all of them at once, including the Expansion Pass ones |
| ✨ | **Moves & Emotes** | Learn or unlearn with a click, then set up your move and emote wheels |
| 🗺️ | **Island Map** | Edit your islands in 2D or **3D**: move, place, grab, copy and paste objects, paint paths with brushes, boxes or a bucket fill, raise or flatten the ground, and build any of 277 habitats in one click, including the Dazzling Decorations ones. Paint blocks in any of the 18 colours. In 3D, put blocks on any face for walls, bridges and overhangs, dig tunnels and drag objects onto platforms, with the game's own 3D models, sun shadows and moving water. Work one layer at a time for caves and floating islands, save builds as blueprints and whole islands as layouts, and see which way everything faces. Dye furniture and move residents between habitats <sub>(experimental)</sub>. Find any object, block, habitat or resident on the map, replace every block of one kind with another (in one sub area or all), and show water sources and where you can walk. Clean up blueprints before you save them, and hide the items only a quest uses. Houses, machines, power poles and transmitters you move, copy or place work in the game, and **Repair** fixes ones that earlier versions broke. Export as PNG |
| 💛 | **Residents** | Set friendship, change the accessories they wear (game 3.0.0), see when you met each resident, and find their home on the map |
| 📜 | **Quests** <sub>(experimental)</sub> | See where every quest stands and finish one that is stuck, for example after Link Play. Wasteland quest names mapped by MrGrangerplays |
| ⭐ | **Collection** | Complete the Pokédex, Habitat Dex, recipes, item list, Human Records, Ancient Artifacts, Highlight Reel, and photo frames and filters, one at a time or all at once, or lock Pokédex entries and habitats again. Turn on upgrades (including the drone camera) and set your Life Coins |
| 🧩 | **Mods** | Install game mods: Play as Pokemon, Unlimited Storage Range (game 3.0.0 and 2.0.x) |
| 🔧 | **Advanced** | Raw save flags and other values that aren't checked yet. Locked until you unlock it |

Theme, narrow sidebar (`Ctrl+B`), update checks, the backup and game-file folders, and help are on the **Settings** page (bottom of the sidebar, `Ctrl+,`).

<table>
  <tr>
    <td><img src="docs/screenshots/island-3d.png" alt="Island Map in 3D"></td>
    <td><img src="docs/screenshots/island-map.png" alt="Island Map in 2D"></td>
  </tr>
  <tr>
    <td align="center"><b>Island Map: 3D</b></td>
    <td align="center"><b>Island Map: 2D</b></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/bag.png" alt="Bag"></td>
    <td><img src="docs/screenshots/wardrobe.png" alt="Wardrobe"></td>
  </tr>
  <tr>
    <td align="center"><b>Bag</b></td>
    <td align="center"><b>Wardrobe</b></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/residents.png" alt="Residents"></td>
    <td><img src="docs/screenshots/moves.png" alt="Moves & Emotes"></td>
  </tr>
  <tr>
    <td align="center"><b>Residents</b></td>
    <td align="center"><b>Moves & Emotes</b></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/collection.png" alt="Collection"></td>
    <td><img src="docs/screenshots/mods.png" alt="Mods"></td>
  </tr>
  <tr>
    <td align="center"><b>Collection</b></td>
    <td align="center"><b>Mods</b></td>
  </tr>
</table>

---

## 🧩 Mods

> **The mods work on game 3.0.0 and 2.0.x.** Recompia needs version **0.25.4 or newer**. The emulator versions were tested in Eglantine (an Eden fork) on 3.0.0. Something wrong? [Tell us](https://github.com/cycalo/Pokopia-Editor/issues).

<img src="docs/transform_demo.gif" width="600" alt="Turning into Mewtwo, Lugia, Heracross and Flareon, then back into the player">

### Play as Pokemon <sub>(experimental)</sub>

Turn into any Pokémon in Pokopia. Use their abilities: flying Pokémon can fly, and Grow, Burn, Water and Generate Pokémon can use their ability. Works in co-op / Link Play: every player needs the mod installed.

1. On the editor's **Mods** page, press **Install**.
2. Restart the game and tick **Play as Pokemon** in its Properties → Add-Ons.
3. In the game, press **ZL + L3**. To choose the Pokémon, pick one on the Mods page and press **Transform**, or use ZL + D-pad.

| Press | Does |
|---|---|
| **ZL + L3** (left stick click) | Transform; press again to turn back |
| **ZL + D-pad Left / Right** | Previous / next Pokémon (not while holding an object: they rotate it) |
| **ZR** as a flying Pokémon | Take off, hold to rise |
| **ZL** while flying | Descend; hold on the ground to land |
| **ZL + ZR** while flying | Drop out of the air |
| **ZR** (Pokémon that can't fly) or **ZL + D-pad Down** | Use the Pokémon's ability: Grow, Burn, Water or Generate |
| **A** | Open doors, craft, open boxes and the bag, pick things up, build and headbutt fruit trees, as a Pokémon too |
| **ZL** / **ZR** while swimming | Dive / rise again |
| **Y** facing a resident with accessories | Remove Accessories, as a Pokémon too (game 3.0.0) |
| **Left stick click** while moving | Sprint; click again or let the stick go to stop |

- For game 3.0.0 and 2.0.x (update 655360). The Pokémon new in 3.0.0 (Delibird, Swirlix, Doduo, Turtwig, Fennekin, Alcremie, ...) need 3.0.0.
- **Transform** on the Mods page needs the emulator on the same PC. On a console, pick the Pokémon before installing.
- Slow Pokémon are faster than in the game, and sprinting is 1.4 times as fast, never faster than the game's fastest Pokémon. Recompia: **Walking speed** in the mod's settings (Original, Balanced, Fast).
- Tilt the left stick all the way to fly or swim fast. A Pokémon doesn't drown, and Dive works while you're transformed.
- **Experimental forms**, below the Pokémon list, turn you into things like the Master Ball.

**Without the editor:** `z-PlayAsPokemon-emulator-1.9.10.zip` from the [latest release](https://github.com/cycalo/Pokopia-Editor/releases/latest) (unzip into the emulator's `load` folder) or `z-PlayAsPokemon-SD-card-1.9.10.zip` (Atmosphère, untested). You start as Ditto; [how to start as another Pokémon](mods/play-as-pokemon/README-standalone.md#change-the-pokémon).

**Recompia:** copy `recompia_play_as_pokemon-1.9.9.pkmod` (from the [latest release](https://github.com/cycalo/Pokopia-Editor/releases/latest)) into Recompia's `mods` folder. F4 or ZL + L3 transforms and turns back; F3 or ZL + R3 opens the Pokémon list; ZR or ZL + D-pad Down uses the Pokémon's ability (Grow, Burn, Water, Generate). The game no longer runs out of graphics memory at 4K. Windows, Linux, Mac and Android (Mac, Android and ARM Linux untested). [Install steps](recompia/play-as-pokemon/README.md).

More details: [mods/play-as-pokemon](mods/play-as-pokemon/).

### Unlimited Storage Range

Craft, cook and 3D print with everything in your storage boxes, chests, crates and Portal Pods, at any distance. Items come from storage first, then your bag. No buttons.

1. On the editor's **Mods** page, press **Install**.
2. Restart the game and tick **Unlimited Storage Range** in its Properties → Add-Ons.

- For game 3.0.0 and 2.0.x (update 655360). Works together with Play as Pokemon.
- Was called Unlimited Crafting Storage Range. Never have both on: the editor removes the old one, by hand delete its folder first.
- Not tested in multiplayer.

**Without the editor:** `z-UnlimitedStorageRange-emulator-1.4.0.zip` from the [latest release](https://github.com/cycalo/Pokopia-Editor/releases/latest) or `z-UnlimitedStorageRange-SD-card-1.4.0.zip` (Atmosphère, untested).

**Recompia:** copy `recompia_unlimited_crafting_storage_range-1.4.0.pkmod` (from the [latest release](https://github.com/cycalo/Pokopia-Editor/releases/latest)) into Recompia's `mods` folder. Windows, Linux, Mac and Android (Mac, Android and ARM Linux untested). [Install steps](recompia/unlimited-crafting-storage-range/README.md).

More details: [mods/unlimited-crafting-storage-range](mods/unlimited-crafting-storage-range/).

---

## 🛡️ Your save is safe

- 💾 **Automatic backup** before every save, in `Documents\Pokopia_Save_Backups`
- 👀 **See every change** before it's written
- ↩️ **Undo / redo** everything, or restore any backup from the Backups page
- ⚠️ **Emulator check**: you get a warning if the emulator is still running
- 🔄 If the game saves while the editor is open, press **F5** to reload

---

## ⌨️ Shortcuts

| Keys | Action | | Keys | Action |
|---|---|---|---|---|
| `Ctrl+O` | Open a save | | `Ctrl+Z` | Undo |
| `Ctrl+S` | Save | | `Ctrl+Y` | Redo |
| `Ctrl+F` | Search | | `F5` | Reload |
| `Ctrl+1`–`9` | Switch page | | `Ctrl+,` | Settings |

On the Island Map:

| Keys | Action | | Keys | Action |
|---|---|---|---|---|
| `V` `P` `T` `B` `H` `S` `I` | Select, Place, Habitat, Paint, Height, Blueprints (paste), Pick | | `L` | One layer at a time on or off |
| `Ctrl+C` / `Ctrl+X` / `Ctrl+V` | Copy, cut, paste (works across islands) | | `Page Up` / `Page Down` | Layer up or down (raise or lower a paste) |
| `Shift`-drag | Box-select a build (with its walls and floors) | | `Alt` + wheel | Layer up or down |
| `Shift`-click | Paint a straight line | | `[` `]` | Brush size |
| `R` | Turn | | `Esc` | Stop, or clear the selection |
| `3` | 3D view on or off | | Right-click an object | Grab, copy or find it, or go to its layer |
| `Ctrl+F` | Find on the map (`Enter`: next, `Esc`: stop) | | Right-click a block | Go to its layer, build with it, find or replace it |
| Arrows | Move the selection one block (in 3D: as you look at it) | | `Page Up` / `Page Down` | With a selection: higher or lower |

The tools are on the left with the options of the one in use beside them (the arrow at the bottom hides the options for
a wider map). Above the map, **View** holds what the map shows and the 3D settings, **Island** the layouts, Replace
blocks, the PNG export and, when objects need it, Repair.

- **Walkable areas** (2D, under View): green is ground you can stand on, blue is water, red is blocked by an object,
  and a red line is a step of two or more blocks, too high to jump. It looks at the surface the map shows, so use Look
  inside for rooms and caves.
- **Water sources** (under View): every water, mud or lava block in the save except the open sea. The save only holds the
  blocks water comes from; the game works out where it flows.

In the 3D view every tool works as on the map. Paint offers **Put blocks** (on the face you click: on top to
build up, on a side to build out), **Remove blocks** (the block you click) and **Paint blocks** (on a wall or cliff
side the brush lies flat on that side); a stroke or box stays at the height it started at, and right-click does the
opposite. Objects are placed where you point (also in caves and on platforms) and dragged along the height they stand
at. Middle-drag turns the camera in any tool (or drag in Select), right-drag or `Shift` + middle-drag moves it, wheel
to zoom towards the pointer, double-click to look at a spot
(Select), `W` `A` `S` `D` and `Q` `E` to move (`Shift` faster; so `S` does not pick Blueprints there), `Home` to see
the whole area.

**Game models.** The 3D view draws placed objects as the game's own 3D models. They are not part of the editor: it
builds them once from your own copy of the game, in the background (about 30 seconds; nothing is downloaded and the
game files are only read), and again by itself after a game update.

- **Recompia:** nothing to do, the editor finds your game files through Recompia's settings.
- **Eden or another emulator:** an NSP / XCI file has no folder to read, so dump it once (Eden: right-click Pokopia,
  **Dump RomFS**, with the latest update installed), then pick that folder when the editor asks, or later with
  **Game files…** in the View panel.

The **Game models** switch turns them off (icons and boxes, as before). The models are kept in
`%APPDATA%\Pokopia Editor\models` (`models_cache` when running from source). Which model goes
with which item was worked out by comparing renders of every model with the item icons (`data/object_models.json`):
the most placed items were checked by eye; the rest are right about half the time. Items without a model
(grass, flowers, loose materials and some building parts) keep their icons and boxes.

---

<details>
<summary><b>🛠️ Running from source</b></summary>

<br>

Requires Python 3.

```bash
py -m pip install PySide6-Essentials pillow
py pokopia_gui.py
```

Command line tool: `py pokopia_cli.py --help`

Build the exe:

```bash
py -m pip install pyinstaller
py -m PyInstaller PokopiaEditor.spec --noconfirm
```

The exe stores its settings in `%APPDATA%\Pokopia Editor`.

Linux: `sudo apt install python3-venv libpython3-dev`, `python3 -m venv .build-venv && .build-venv/bin/pip install -r packaging/requirements-linux.txt`, then
`bash tools/build_appimage.sh` (needs [appimagetool](https://github.com/AppImage/appimagetool)). The
**Linux AppImage** GitHub workflow builds it on Ubuntu 22.04 and attaches it to each release.

macOS: `python3 -m venv .build-venv && .build-venv/bin/pip install -r packaging/requirements-macos.txt`, then
`.build-venv/bin/python -m PyInstaller packaging/PokopiaEditor-macos.spec --noconfirm`. The **macOS app** GitHub
workflow builds it on GitHub's macOS runner (Apple Silicon) and attaches it to each release.

</details>

<div align="center">
<sub>Save editor built with data from <a href="https://github.com/berichan/PokoHex">PokoHex</a>
</div>
<div align="center">
<sub>Released under the <a href="LICENSE">GNU General Public License v3.0</a>. Pokémon names, icons and other game assets belong to Nintendo, Game Freak and The Pokémon Company. Fan-made tool, not affiliated with them.</sub>
</div>
