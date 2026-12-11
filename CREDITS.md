# Credits and licenses

Pokopia Editor is made by cycalo and released under the GNU GPL v3 (`LICENSE`). Save data research builds on
berichan's [PokoHex](https://github.com/berichan/PokoHex).

## Linux

The Linux version builds on work by **frinimini** (pull request #10, November 2026): the Linux process scan and live
memory access, the bundled icon font and its code points, the AppImage packaging and license collection, and the
Linux tests. It was brought up to date with the editor's current version by cycalo.

## Bundled components

- **Fluent System Icons** (Linux icon font): copyright (c) 2020 Microsoft Corporation, MIT.
  `data/fonts/LICENSE-FluentSystemIcons.txt`, source https://github.com/microsoft/fluentui-system-icons.
- **Modtopia headers**: MIT, `recompia/play-as-pokemon/include/modtopia/LICENSE`.
- The exe and the AppImage contain Python, PySide6 / Qt (LGPL v3), Shiboken, Pillow and PyInstaller under their own
  licenses. The AppImage carries their notices in `usr/share/doc/pokopia-editor`; see `packaging/SOURCES.md`.

Pokémon names, icons and other game assets belong to Nintendo, Game Freak and The Pokémon Company. This is a
fan-made tool, not affiliated with them.
