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
Recompia **co-op worlds** are listed under Open: stop the co-op server, then pick a player at the top to edit their name, bag and coins.

> [!NOTE]
> If Windows shows *"Windows protected your PC"*, click **More info → Run anyway**.
> The warning appears because the app is new and unsigned.
>
> Windows Defender may also call it a trojan (*Wacatac.B!ml*). That name is a guess by its machine learning, and it often
> hits unsigned Python apps. Download only from this page, and compare the file's SHA-256 with the one on the release page.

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
| 📷 | **Photos** | Browse your in-game album, export full-size photos, and add your own pictures to show on photo frames and televisions in the game |
| 🛟 | **Backups** | Make, compare, restore and delete backups |
| 🎒 | **Bag** | Browse and search every item in the game by category, then drag or double-click it into your bag. Swap slots, copy with Ctrl, set amounts and colours. Expansion Pass and event items are tagged and can be filtered |
| 👕 | **Wardrobe** | Unlock any outfit or hairstyle, or all of them at once, including the Expansion Pass ones |
| ✨ | **Moves & Emotes** | Learn or unlearn with a click, then set up your move and emote wheels |
| 🗺️ | **Island Map** | Edit your islands in 2D or **3D**: move, place, grab, copy and paste objects, paint paths with brushes, boxes or a bucket fill, raise or flatten the ground, and build any of 277 habitats in one click, including the Dazzling Decorations ones. Place items in any of the 18 colours, part by part, with a 3D preview, or repaint the ones already there, and paint blocks too. In 3D, put blocks on any face for walls, bridges and overhangs, dig tunnels and drag objects onto platforms, with the game's own 3D models, sun shadows and moving water. Work one layer at a time for caves and floating islands, save builds as blueprints and whole islands as layouts, and see which way everything faces. Dye furniture and move residents between habitats <sub>(experimental)</sub>. Find any object, block, habitat or resident on the map, replace every block of one kind with another (in one sub area or all), and show water sources and where you can walk. Select an exact area by its X, Y and Z, clean up blueprints in 3D before you save them, and hide the items only a quest uses. Houses, machines, power poles and transmitters you move, copy or place work in the game, and **Repair** fixes ones that earlier versions broke. Export as PNG |
| 💛 | **Residents** | Set friendship, change the accessories they wear (game 3.0.0), see when you met each resident, find their home on the map, or give them another one on any island. Residents who vanished from the game come back that way |
| 📜 | **Quests** <sub>(experimental)</sub> | See where every quest stands and finish one that is stuck, for example after Link Play. Wasteland quest names mapped by MrGrangerplays |
| ⭐ | **Collection** | Complete the Pokédex, Habitat Dex, recipes, item list, Human Records, Ancient Artifacts, Highlight Reel, and photo frames and filters, one at a time or all at once, or lock Pokédex entries and habitats again. Turn on upgrades (including the drone camera) and set your Life Coins |
| 🧩 | **Mods** | Install game mods: Play as Pokemon, Resident Battle Stadium, Unlimited Storage Range |
| 🔧 | **Advanced** | Raw save flags and other values that aren't checked yet. Locked until you unlock it |

**Language**: the globe button at the top. English, Deutsch, Español, Français, Italiano, 日本語, 한국어, Português (Brasil), Русский, 简体中文 and 繁體中文; the first start follows your system. Pokémon, items and habitats have the game's own names (in English for Portuguese and Russian, which the game does not have). Wrong or odd text? [Tell us](https://github.com/cycalo/Pokopia-Editor/issues), no native speakers have checked them yet. [Add another one](CONTRIBUTING.md#translations).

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

| Mod | What it does | Game |
|---|---|---|
| [**Play as Pokemon**](#play-as-pokemon) <sub>(experimental)</sub> | Turn into any Pokémon and use its abilities: fly, swim, Grow, Burn, Water, Generate | 3.0.0, 2.0.x |
| [**Resident Battle Stadium**](#resident-battle-stadium) <sub>(experimental)</sub> | Pokémon battles with your residents, for Life Coins | 3.0.0 |
| [**Unlimited Storage Range**](#unlimited-storage-range) | Craft, cook and 3D print with everything in storage, at any distance | 3.0.0, 2.0.x |

All three work together. Something wrong? [Tell us](https://github.com/cycalo/Pokopia-Editor/issues).

### Install

| Where you play | How |
|---|---|
| **Emulator** | Editor's **Mods** page → **Install**, restart the game, tick the mod in Properties → Add-Ons.<br>Or unzip `z-<Mod>-emulator-<version>.zip` into the emulator's `load` folder |
| **Switch 2** with kaiHEN or ns2jb-modloader | Unzip `z-<Mod>-Switch2-SD-card-<version>.zip` to the SD card root (untested): [steps](#switch-2-sd-card) |
| **Recompia** 0.25.4+ | Copy `recompia_<mod>-<version>.pkmod` into Recompia's `mods` folder, then allow its code on the Mods page.<br>On Android, copy it into `Recompia/mods` by hand: the app has no mod browser yet |

Every file is in the [latest release](https://github.com/cycalo/Pokopia-Editor/releases/latest). Emulator versions are tested in Eglantine on 3.0.0. Recompia versions are tested on Windows and Android, and built for Linux and Mac.

### Switch 2 SD card

Not tested on a real console: [tell us](https://github.com/cycalo/Pokopia-Editor/issues) if it works for you. Modding a console can get it banned from online services.

1. You need a jailbroken Switch 2 that runs [kaiHEN](https://github.com/ouncebrew/kaihen) or [ns2jb-modloader](https://github.com/SebaaMG/ns2jb-modloader). Follow their own setup steps.
2. Close the game and unzip the mod to the root of the SD card. kaiHEN reads the `kaihen` folder, ns2jb-modloader the `ns2jb-modloader` folder; you can delete the other one.
3. Start kaiHEN or ns2jb-modloader (again after every reboot), then the game.

```
kaihen/exefs_patches/<Mod>/<build>.ips
kaihen/contents/0400A3A01EE4C000/exefs/subsdk1      (Resident Battle Stadium only)
```

- **Nothing happens on kaiHEN?** After starting the game, open `kaihen/layeredfs/status.txt` on the SD card: it says whether mods are on and which folder the game's mods came from.
- **Atmosphère does not run on a Switch 2**, so files in an `atmosphere` folder do nothing. Our zips named `SD-card` (without `Switch2`) had that layout: delete those files and use the new zip.
- **Cheat files don't work there.** Play as Pokemon starts as Cramorant; pick another with **ZL + D-pad Left / Right**.
- **Switch 1:** these zips don't work there. Pokopia is a Switch 2 game and only runs on a Switch 1 through a converter, which loads the game its own way. [PKP2NX](https://github.com/jerbanpls/pkp2nx-rw) has Unlimited Storage Range built in: Settings → Mods → Crafting range.

### Play as Pokemon

<img src="docs/transform_demo.gif" width="560" alt="Turning into Mewtwo, Lugia, Heracross and Flareon, then back into the player">

Turn into any Pokémon and play as it. In co-op / Link Play every player needs the mod.

| Press | Does |
|---|---|
| **ZL + L3** (left stick click) | Transform; again to turn back |
| **ZL + D-pad Left / Right** | Previous / next Pokémon (or pick one on the editor's Mods page → **Transform**) |
| **ZR** | Flying Pokémon: take off, hold to rise. Others: use the ability (also **ZL + D-pad Down**) |
| **ZL** while flying | Descend; hold on the ground to land |
| **ZL + ZR** while flying | Drop out of the air |
| **ZL** / **ZR** while swimming | Dive / rise |
| **L3** while moving | Sprint |
| **A** / **Y** | Doors, crafting, the bag, picking up, headbutting trees / Remove Accessories (3.0.0) |

- Pokémon new in 3.0.0 (Delibird, Turtwig, Alcremie, ...) need 3.0.0.
- Recompia: **F4** transforms, **F3** or **ZL + R3** opens the Pokémon list, **Walking speed** is in the mod's settings.
- Android: **ZL** is **L2** on most controllers. No reaction to it? Switch on **Be the Pokémon now** in the mod's settings instead.
- Without the editor you start as Ditto (on a Switch 2 as Cramorant): [change the Pokémon](mods/play-as-pokemon/README-standalone.md#change-the-pokémon).

[More details](mods/play-as-pokemon/)

### Resident Battle Stadium

<img src="docs/battle_stadium.gif" width="560" alt="Dragonite knocks out Magnezone with Earthquake, then the You won! screen with +200 Life Coins">

Press **Y** at a Pokémon Center's front counter. A stadium appears in the sky and copies of your residents battle there; the real ones stay home.

- Singles or Doubles, four difficulties, up to 400 Life Coins a win (first win of the day pays double).
- In battle: **A** move · **X** switch · **Y** info · hold **B** to speed up · **+** give up.
- Not in Link Play. The game doesn't save while you're in the stadium.
- Recompia: menus need a Recompia newer than 0.25.9. A real Switch 2 is untested.

[More details](mods/resident-battle-stadium/) · [Rules](recompia/battle-stadium/README.md#rules)

### Unlimited Storage Range

Craft, cook and 3D print with everything in your storage boxes, chests, crates and Portal Pods, from anywhere. Storage is used first, then your bag. No buttons.

- Was called Unlimited Crafting Storage Range: never have both on (the editor removes the old one).
- Not tested in multiplayer.

[More details](mods/unlimited-crafting-storage-range/)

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
| `V` `P` `T` `B` `H` `S` `I` | Select, Items, Habitat, Blocks, Height, Blueprints (paste), Pick | | `L` | One layer at a time on or off |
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

**Items.** Pick one and the box under the list shows it in 3D: drag to turn it. Its colours go on part by part (**1**,
**2**, **3**) or on **All** parts. **Repaint only** gives the colours to items already on the map instead: click or drag
over them, right-click for their own colour back. The tip of each entry says what tells it from others with the same
name (its colour, what it grows into); true copies, like the 100 numbered trophies, are one entry.

**An exact area.** `Shift`-drag a box in Select, then set where it starts and ends on each axis: type the numbers, or drag
the grips on its sides (in 3D also the top and bottom). Leave **All heights** off to take only some floors; the panel says
when a box would also take something deep underground. **Only items fully inside** leaves out what reaches over the edge.
**Clean up…** (Blueprints) shows the copy in 3D with the same camera: click or drag over parts to take them away,
right-click to put one back, or use the same exact area to take away or keep what is in it.

In the 3D view every tool works as on the map. Blocks offers **Put blocks** (on the face you click: on top to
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
with which item was worked out from the order the game stores them in and by comparing renders of every model with the
item icons (`data/object_models.json`): 1,459 of the 1,466 items you can place have one. The few without keep their icons
and boxes.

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
py -m pip install -r packaging/requirements-windows.txt
py -m PyInstaller PokopiaEditor.spec --noconfirm
py tools/check_windows_exe.py
```

The last line checks that the exe holds only this repo's files, the pip packages and Python. The **Windows exe** GitHub
workflow does the same on GitHub's Windows runner, with its own PyInstaller bootloader. Check an exe it built with
`gh attestation verify PokopiaEditor.exe --repo cycalo/Pokopia-Editor`.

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
