# Resident Battle Stadium

Pokémon battles with the residents you have befriended. Press **Y** at the front counter of a Pokémon Center: a stadium appears in the sky above the town and copies of your residents fight there. The real residents stay at home and lose nothing.

**Game 3.0.0 only.** On 2.0.x take it out.

## Install

- **Emulator (Eden, Yuzu and forks):** copy the `0400A3A01EE4C000` folder into the emulator's `load` folder (right-click the game → Open Mod Data Location), then tick **Resident Battle Stadium** in the game's Properties → Add-Ons.
- **Switch 2 with [kaiHEN](https://github.com/ouncebrew/kaihen) or [ns2jb-modloader](https://github.com/SebaaMG/ns2jb-modloader) (untested):** unzip onto the root of the SD card, start the loader, then the game. kaiHEN reads the `kaihen` folder, ns2jb-modloader the `ns2jb-modloader` folder. It holds two files, both are needed: `exefs_patches/Resident Battle Stadium/<build>.ips` and `contents/0400A3A01EE4C000/exefs/subsdk1`. [Steps and what to check](https://github.com/cycalo/Pokopia-Editor/blob/main/README.md#switch-2-sd-card).
  An `atmosphere` folder does nothing: Atmosphère does not run on a Switch 2.
- **Switch 1:** this mod does not work there.
- **Recompia (PC port):** use `recompia_battle_stadium-0.1.2.pkmod` instead ([install steps](../../recompia/battle-stadium/README.md)).

It works together with Play as Pokemon and Unlimited Storage Range.

## How to play

1. Go into a rebuilt Pokémon Center and stand at the front counter.
2. Press **Y**. A is still the game's own.
3. Choose Singles or Doubles, the difficulty and your team.
4. **Start**.

| Press | Does |
|---|---|
| **Up / Down, A** | Choose a move |
| **X** | Switch to another Pokémon |
| **Y** | Info: types, stat changes, your ability, item and moves |
| **B** (hold) | Plays the turn faster |
| **+** | Give up |
| **Y / X / L and R** on the team screen | Random team / sort by name or strength / page |

| Level | Opponents | Coins for a win |
|---|---|---|
| Easy | Weaker than your team | 50 |
| Normal | About as strong | 100 |
| Hard | Stronger, thinks a turn ahead | 200 |
| Champion | Much stronger, thinks far ahead, legendary Pokémon | 400 |

- Win streak: 10 % more for each win before, up to 50 %.
- The first win of the day pays double.
- Losing costs nothing but the streak.
- The [rules](../../recompia/battle-stadium/README.md#rules) are the same as in Recompia.

## Good to know

- Not in Link Play: the counter says so.
- The game does not save while you are in the stadium. Close it in the middle of a battle and you are back at your last save.
- Afterwards every block of the stadium is gone. Only the Life Coins stay.
- Streak, record and last team are in `pokopia_battle_stadium.txt` on the SD card (an emulator's `sdmc` folder), not in the save. Where the game may not write there, they last until you close it.
- The stadium needs empty sky above the town, near the Pokémon Center.
- Needs about 95 MB of the game's memory.
- Another mod that also brings a `subsdk1` file cannot be used with it.

## Tested

- In the game in an emulator (Eglantine, an Eden fork) on 3.0.0, handheld and docked: menus, singles and doubles, several battles in a row, the way home, with the other two mods on.
- A real Switch 2 was never tested. Version 0.1.0 could not work there: it expected `subsdk1` right behind the game's code, but a Switch 2 puts it somewhere else. 0.1.2 finds its place by itself (checked in a simulation with the distance measured on a real Switch 2).

## How it works

Two files do it: `subsdk1` is the mod itself, a module that the system loads beside the game's own. The small `.ips` sends the game there at 8 places in its code, and at the 18 places where it reads the controller. It does so through a table of addresses that the module fills in when it starts, so the module can be anywhere in memory; without the module the game runs as usual.

| File | Does |
|---|---|
| [`recompia/battle-stadium/src`](../../recompia/battle-stadium) | The mod, the same source as for Recompia |
| [src/switch/host.c](src/switch/host.c) | What Recompia does for its mods, done inside the game: memory, calls, controller, the record |
| [src/switch/draw.c](src/switch/draw.c) | Menus and HP bars, put on the game's finished picture |
| [src/switch/heap.c](src/switch/heap.c) | Memory for the battle engine |
| [src/build_emulator.py](src/build_emulator.py) | Builds both files and checks every place in the game it changes |

## Credits

Pokémon Showdown (battle simulator, MIT), Smogon usage statistics, QuickJS (MIT), Cascadia Mono (OFL 1.1). Licenses: `THIRD_PARTY_LICENSES.txt`. The mod itself is GPL-3.0-or-later.
