# Contributing

Issues and pull requests: https://github.com/cycalo/Pokopia-Editor. Keep existing author and license notices;
contributions must be GPL v3 compatible, and added third-party code or assets need their source and license noted
in `CREDITS.md`.

**Never test on your only save.** Work on a copy; the editor backs up before every save, but a copy is safer.

## Run from source

```sh
py -m pip install PySide6-Essentials pillow        # Windows
py pokopia_gui.py
```

Linux: see the README (`Running from source`) and `packaging/requirements-linux.txt`. macOS:
`packaging/requirements-macos.txt`.

## Tests

```sh
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -t . -v
```

Linux-only and macOS-only tests skip elsewhere. `POKOPIA_TEST_SAVE=<a save folder>` also runs the clean-exit test on a temporary copy
of that save.

## Translations

- One file per language: `data/lang/<code>.json` with `name` (the language's own name) and `strings` (English text to
  translation). A new file shows up in the language menu by itself; a text without a translation stays English.
- Keep `{0}`, `{1}`, line breaks and the `  ·  ` between parts. `{0} {0|cambio|cambios}` picks the word that goes with the
  number (Russian has three forms). `"Back|button"` is the word "Back" on a button only.
- `python tools/check_translations.py <code>` lists what is missing (add `--json` for a list to fill in).
- `data/lang/names/<code>.json` holds the game's own names (Pokemon, items, habitats), made from your own game files with
  `python tools/extract_language_names.py <romfs folder> <code>` (ja, fr, it, de, es, ko, zh-Hans, zh-Hant).
- To try one: `python pokopia_gui.py --language <code>`.
- Fixing a wrong text: edit it in the JSON file, no code needed. New texts in the program need all languages: a test
  fails when one is missing.

## Linux

- `bash tools/build_appimage.sh` builds the AppImage (see the script's header for what it needs). The
  **Linux AppImage** GitHub workflow builds it on Ubuntu 22.04 and attaches it to releases.
- When reporting a Linux result, give the distro, desktop (X11 or Wayland), GPU and emulator, and say whether it was
  a start-up check or a real test with a backed-up save.

## macOS

- `packaging/PokopiaEditor-macos.spec` builds `Pokopia Editor.app` (Apple Silicon). The **macOS app** GitHub workflow
  builds it on GitHub's macOS runner, zips it and attaches it to releases.
- When reporting a macOS result, give the macOS version, the Mac (M1, M2, ...) and the emulator.
