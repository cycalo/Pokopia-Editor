# Credits and licenses

Pokopia Editor is made by cycalo and released under the GNU GPL v3 (`LICENSE`). Save data research builds on
berichan's [PokoHex](https://github.com/berichan/PokoHex).

## Linux

The Linux version builds on work by **frinimini** (pull request #10, November 2026): the Linux process scan and live
memory access, the bundled icon font and its code points, the AppImage packaging and license collection, and the
Linux tests. It was brought up to date with the editor's current version by cycalo.

## macOS

The macOS version builds on work by **AlexanderGatesDev** (pull request #17, December 2026): the Mac app bundle,
Metal shaders, the system fonts, finding NXNative saves and running emulators on a Mac, and a fix to the
self-test. It was brought up to date with the editor's current version by cycalo.

## Bundled components

- **Fluent System Icons** (Linux and macOS icon font): copyright (c) 2020 Microsoft Corporation, MIT.
  `data/fonts/LICENSE-FluentSystemIcons.txt`, source https://github.com/microsoft/fluentui-system-icons.
- **Modtopia headers**: MIT, `recompia/play-as-pokemon/include/modtopia/LICENSE`.
- The exe, the AppImage and the Mac app contain Python, PySide6 / Qt (LGPL v3), Shiboken, Pillow and PyInstaller under their own
  licenses. The AppImage carries their notices in `usr/share/doc/pokopia-editor`, the Mac app Qt's in
  `Contents/Resources/licenses`; see `packaging/SOURCES.md`.

Pokémon names, icons and other game assets belong to Nintendo, Game Freak and The Pokémon Company. This is a
fan-made tool, not affiliated with them.
