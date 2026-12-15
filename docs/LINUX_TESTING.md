# Linux build: build and test checklist

Branch `linux-support`. Built against the editor as of 1.10.0. Not tested on Linux yet.

## 1. Get the AppImage

**Easiest:** GitHub → Actions → **Linux AppImage** → the latest run on `linux-support` → download the
`PokopiaEditor-AppImage` artifact (zip with the AppImage and its sha256). That run also passed the Linux unit tests
and a 20-second start check, or it shows which step failed.

**Or build it yourself** (x86-64, Ubuntu 22.04 or newer):

```sh
git clone -b linux-support https://github.com/cycalo/Pokopia-Editor.git && cd Pokopia-Editor
sudo apt install python3-venv libpython3-dev libxcb-cursor0 libegl1 fonts-dejavu-core
python3 -m venv .build-venv && .build-venv/bin/pip install -r packaging/requirements-linux.txt
QT_QPA_PLATFORM=offscreen .build-venv/bin/python -m unittest discover -s tests -t . -v
curl -fsSLo appimagetool https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
chmod +x appimagetool && APPIMAGETOOL=./appimagetool bash tools/build_appimage.sh
```

`libpython3-dev` brings the shared `libpython3.X.so` of the system Python; PyInstaller stops without it (or install
`libpython3.X` for the exact version, e.g. `libpython3.13` on Debian 13).

Result: `dist/PokopiaEditor-1.10.0-x86_64.AppImage` (+ `.sha256`).

## 2. Test it

**Use a copy of a save, never the only one.** Report each line as pass / fail, plus the distro, desktop (X11 or
Wayland) and GPU.

| # | Check | Expected |
|---|---|---|
| 1 | Run the AppImage | Window opens, icons show (not empty boxes), text readable |
| 2 | Open → a copy of a save folder | All pages open: Overview, Photos, Backups, Bag, Wardrobe, Moves & Emotes, Island Map, Residents, Quests, Collection, Mods, Advanced, Settings |
| 3 | Edit something small (rename the player), Save | Save works, a backup appears on the Backups page |
| 4 | Open folder buttons (Overview, Backups, Settings, Blueprints) | The file manager opens the right folder |
| 5 | Island Map → 3D | The island draws in 3D; turn and zoom work |
| 6 | 3D → Game files… → a dumped RomFS folder | Game models build (30-90 s) and show; kept in `~/.local/share/pokopia-editor/models` |
| 7 | Mods page with Eden/Lichii installed | Its `load` folder is found (`~/.local/share/<emulator>/load`, or the one set in its qt-config.ini); Install puts the files there |
| 8 | Mods → **Launch emulator** → pick the emulator, start Pokopia (2.0.x or 3.0.0) with Play as Pokemon, load into the island, pick a Pokémon → **Transform** | You turn into it; Turn back works |
| 9 | Same, but emulator started outside the editor | Transform shows a clear message about starting it from the Mods page (Linux blocks access otherwise) |
| 10 | Settings | Stored in `~/.config/pokopia-editor/settings.json`; theme switch works |
| 11 | Close with unsaved edits | "Discard?" prompt, no crash |

## 3. What changed for Linux (for reading the code)

- `gui/theme.py`: DejaVu Sans; icons from `data/fonts/FluentSystemIcons-Regular.ttf` (`data/fonts/icons.json` maps names).
- `gui/widgets.py` `open_path`: folders open through Qt (`os.startfile` was Windows only).
- `gui/app.py`: settings in `~/.config/pokopia-editor`; `launch_emulator` (Linux only button on the Mods page).
- `gui/models3d.py`: models in `~/.local/share/pokopia-editor/models` for the AppImage.
- `pokopia_extras.py` / `pokopia_live.py`: emulator scan through `/proc`, live memory through `/proc/<pid>/mem`.
- `pokopia_mods.py`: Linux mod folder is the data folder, not `~/.config/<emulator>/load`.
- Packaging: `tools/build_appimage.sh`, `packaging/`, `.github/workflows/linux-appimage.yml`. Tests: `tests/`.
