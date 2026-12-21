# Resident Battle Stadium for Recompia

Pokémon battles with the residents you have befriended, for [Recompia](https://github.com/Dittobyte/Recompia), the PC port of Pokopia. Press **Y** at the front counter of a Pokémon Center: a stadium appears in the sky above the town and copies of your residents fight there. The real residents stay at home and lose nothing.

**Game 3.0.0 only.** Tested on Windows and Android. The Linux (x86-64 and ARM) and Mac (Apple silicon) versions are built but untested.

Playing in an emulator or on a Switch? Use the [emulator and SD card version](../../mods/resident-battle-stadium/README.md).

## Install

1. Use a Recompia **newer than 0.25.9**: older ones work too, but show every menu as plain text.
2. Copy `recompia_battle_stadium-0.1.2.pkmod` into Recompia's `mods` folder.
3. In the launcher open **Mods** and allow its code, then **Set up again** if it asks (a few minutes, once).

## How to play

1. Go into a rebuilt Pokémon Center and stand at the front counter.
2. Press **Y** (keyboard: the key the prompt shows). A is still the game's own.
   - A message says where to go a few seconds after you start walking (0.1.2). Nothing else shows until you stand at the counter.
3. Choose Singles or Doubles, the difficulty and your team. The last team is remembered.
4. **Start**.

| Press | Does |
|---|---|
| **Up / Down, A** | Choose a move |
| **X** | Switch to another Pokémon |
| **Y** | Info: types, stat changes, your ability, item and moves |
| **B** (hold) | Plays the turn faster |
| **+** | Give up |
| **Y / X / L and R** on the team screen | Random team / sort by name or strength / page |

## Rules

- Battles follow Pokémon Champions, as [Pokémon Showdown](https://github.com/smogon/pokemon-showdown) plays them. No Mega Evolution.
- Singles: 3 Pokémon each. Doubles: 4 each, two at a time.
- Everyone is level 50. No Pokémon twice, no item twice on a team, only one foe asleep at a time.
- Every Pokémon has a ready made set of moves, item, ability and stats, one for singles and one for doubles.

| Level | Opponents | Coins for a win |
|---|---|---|
| Easy | Weaker than your team | 50 |
| Normal | About as strong | 100 |
| Hard | Stronger, thinks a turn ahead | 200 |
| Champion | Much stronger, thinks far ahead, legendary Pokémon | 400 |

- Win streak: 10 % more for each win before, up to 50 %.
- The first win of the day pays double.
- Losing costs nothing but the streak.

## Good to know

- Not in Link Play: the counter says so.
- The game does not save while you are in the stadium. Close it in the middle of a battle and you are back at your last save.
- The stadium needs empty sky above the town, near the Pokémon Center. Where there is none, the mod says so and nothing happens.
- Afterwards every block of the stadium is gone and every row of the save the copies used is put back. Only the Life Coins stay.
- Streak, record and last team are in the mod's own data folder, not in the save.
- Menus and HP bars need a Recompia newer than 0.25.9 (it draws for mods since [#1373](https://github.com/Dittobyte/Recompia/pull/1373)). Without it every screen is a text in Recompia's message box.

## How it works

| File | Does |
|---|---|
| `src/stadium.c` | Hooks and the steps from the counter to the reward |
| `src/stage.h` | Menus, choices, result, coins |
| `src/director.h` | Turns the battle's events into animations, effects and text |
| `src/actors.h` | The copies: make, move, animate, remove; keeps and puts back their save rows |
| `src/arena.h` | Builds and removes the stadium |
| `src/camera.h`, `src/hud.h`, `src/effects.h`, `src/sound.h` | Camera, drawing, the effects and sounds of each type, the ears |
| `src/engine.h`, `src/battle.h` | The battle engine on its own thread, and what it reports |
| `src/game.h` | Every address and structure of the game this uses |
| `engine/` | Showdown's simulator, the opponent and the team builder, in TypeScript |
| `data/builds.json` | The sets and strength of 398 Pokémon |

- The copies live in the game's 15 places for Pokémon that are not residents (numbers 0x400 to 0x40E). The save has 28 tables with a row for each of them: all are kept before and put back after. If one of these places is in use, or a table is not where it should be, the mod does not start a battle.
- `FN_MAY_PLAY` is not "has this animation": it also says no while the one playing cannot be broken off yet. `actor_break_off` goes back to standing first.
- Sound: the game hears from where the player stands and fades the music out between heights 100 and 116. In the stadium the ears follow whoever acts, and the music keeps its full volume (`src/sound.h`). The attacks' animations are silent, so each type plays one of the game's own hit sounds (`TYPE_SOUND` in `src/effects.h`).
- Music: the game holds every CD track three times, as a small player, a better one and in full (numbers 300, 398 and 496 and up). The battles use the full ones of "Battle! (Gym Leader Battle)", "Battle! (Gym Leader) 1" and "2". None of them is stereo.
- Contact moves run up to the target. Others strike from where the user stands, or are thrown (`AREA` in `engine/events.ts`).
- Models load only outdoors: a copy made inside the Pokémon Center never shows.

## Build

Needs [Node](https://nodejs.org), `esbuild`, a checkout of [pokemon-showdown](https://github.com/smogon/pokemon-showdown) (made with 71f3f31), the source of [QuickJS](https://github.com/quickjs-ng/quickjs) 0.18.0 in `build/quickjs`, and zig.

```
py tools/make_arena.py
node engine/bundle.mjs --showdown <pokemon-showdown> --esbuild <folder with node_modules/esbuild>
py build.py --windows-only --zig "<Recompia>\tools\build\zig\zig.exe"
```

- Recompia's zig has no Linux headers. For the Linux and Mac libraries too, use a full zig (`pip install ziglang`) and leave out `--windows-only`.
- The Android library is built with the Android NDK (r27 or newer): `--ndk`, else the one in the Android SDK.
- The emulator and SD card version is built from the same source by `mods/resident-battle-stadium/src/build_emulator.py` (the parts under `STADIUM_SWITCH`).
- `--test` adds the test commands in `src/devtest.h`. Never release that build.
- New sets: `tools/make_builds.mjs`, then `tools/rate_builds.mjs` (see the top of each).

## Credits

- [Pokémon Showdown](https://github.com/smogon/pokemon-showdown): battle simulator, data and texts (MIT)
- [Smogon](https://www.smogon.com/stats/) usage statistics: the sets
- [QuickJS](https://github.com/quickjs-ng/quickjs) (MIT), [Modtopia](https://github.com/Dittobyte/modtopia) (MIT)

Their licenses are in `THIRD_PARTY_LICENSES.txt`, which also ships in the `.pkmod`. The mod itself is GPL-3.0-or-later.
