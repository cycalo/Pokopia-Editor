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

## Linux

- `bash tools/build_appimage.sh` builds the AppImage (see the script's header for what it needs). The
  **Linux AppImage** GitHub workflow builds it on Ubuntu 22.04 and attaches it to releases.
- When reporting a Linux result, give the distro, desktop (X11 or Wayland), GPU and emulator, and say whether it was
  a start-up check or a real test with a backed-up save.

## macOS

- `packaging/PokopiaEditor-macos.spec` builds `Pokopia Editor.app` (Apple Silicon). The **macOS app** GitHub workflow
  builds it on GitHub's macOS runner, zips it and attaches it to releases.
- When reporting a macOS result, give the macOS version, the Mac (M1, M2, ...) and the emulator.
