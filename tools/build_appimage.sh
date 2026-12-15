#!/usr/bin/env bash
# Build dist/PokopiaEditor-<version>-x86_64.AppImage on Linux (x86-64).
#
#   sudo apt install python3-venv libpython3-dev   # PyInstaller needs the shared libpython3.X of the build Python
#   python3 -m venv .build-venv && .build-venv/bin/pip install -r packaging/requirements-linux.txt
#   bash tools/build_appimage.sh
#
# Needs appimagetool (APPIMAGETOOL=path, else on PATH). The GitHub workflow .github/workflows/linux-appimage.yml runs
# this on Ubuntu 22.04, so the AppImage runs on that glibc and newer. Linux packaging by frinimini, see CREDITS.md.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-.build-venv/bin/python}"
APPIMAGETOOL="${APPIMAGETOOL:-appimagetool}"
version="$("$PYTHON" -c 'from version import VERSION_STR; print(VERSION_STR)')"
appdir="$PWD/build/PokopiaEditor.AppDir"

# one folder (not one file): an AppImage is already a single file, and this starts faster
"$PYTHON" -m PyInstaller --noconfirm --clean --onedir --windowed \
    --specpath build/linux --workpath build --distpath dist --name PokopiaEditor \
    --add-data "$PWD/data:data" --add-data "$PWD/mods:mods" --add-data "$PWD/LICENSE:." \
    --collect-submodules gui --hidden-import pokopia_models \
    --exclude-module tkinter --exclude-module unittest \
    pokopia_gui.py

rm -rf "$appdir"
mkdir -p "$appdir/usr/bin"
cp -a dist/PokopiaEditor "$appdir/usr/bin/"
cp packaging/AppRun "$appdir/AppRun"
chmod +x "$appdir/AppRun"
cp packaging/pokopia-editor.desktop "$appdir/"
cp data/app.png "$appdir/pokopia-editor.png"
mkdir -p "$appdir/usr/share/metainfo"
cp packaging/pokopia-editor.appdata.xml "$appdir/usr/share/metainfo/pokopia-editor.appdata.xml"

docdir="$appdir/usr/share/doc/pokopia-editor"
mkdir -p "$docdir/licenses"
cp LICENSE CREDITS.md packaging/SOURCES.md "$docdir/"
cp packaging/licenses/* "$docdir/licenses/"
"$PYTHON" tools/collect_dependency_licenses.py "$docdir/licenses"

output="dist/PokopiaEditor-${version}-x86_64.AppImage"
ARCH=x86_64 "$APPIMAGETOOL" "$appdir" "$output.tmp"
mv -f "$output.tmp" "$output"
(cd dist && sha256sum "$(basename "$output")" | tee "$(basename "$output").sha256")  # bare name: sha256sum -c works next to the download
