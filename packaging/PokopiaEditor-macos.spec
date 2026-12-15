# PyInstaller build of the Mac app (Apple Silicon). Run on a Mac:
#   python3 -m venv .build-venv && .build-venv/bin/pip install -r packaging/requirements-macos.txt
#   .build-venv/bin/python -m PyInstaller packaging/PokopiaEditor-macos.spec --noconfirm
# Output: dist/Pokopia Editor.app. The GitHub workflow .github/workflows/macos-app.yml runs this and zips the app.
# macOS packaging by AlexanderGatesDev, see CREDITS.md. The Windows exe is built by PokopiaEditor.spec.
import os
import sys

ROOT = os.path.dirname(SPECPATH)
sys.path.insert(0, ROOT)
from version import VERSION_STR
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.osx import macosx_version_min

a = Analysis(
    [os.path.join(ROOT, 'pokopia_gui.py')],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, 'data'), 'data'), (os.path.join(ROOT, 'mods'), 'mods'), (os.path.join(ROOT, 'LICENSE'), '.'),
           (os.path.join(ROOT, 'CREDITS.md'), '.'), (os.path.join(ROOT, 'packaging', 'licenses'), 'licenses')],  # Qt's licences
    hiddenimports=collect_submodules('gui') + ['pokopia_models'],
    excludes=['tkinter', 'unittest', 'pydoc', 'test'],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='PokopiaEditor', console=False, upx=False,
          target_arch='arm64')
coll = COLLECT(exe, a.binaries, a.datas, name='PokopiaEditor', upx=False)
# the oldest macOS every bundled library runs on
min_os = max((macosx_version_min(path) for _, path, kind in a.binaries if kind in ('BINARY', 'EXTENSION')), default=(11, 0))
app = BUNDLE(
    coll,
    name='Pokopia Editor.app',
    icon=os.path.join(ROOT, 'data', 'app.png'),
    bundle_identifier='io.github.cycalo.pokopia-editor',
    version=VERSION_STR,
    info_plist={'CFBundleVersion': VERSION_STR, 'CFBundleShortVersionString': VERSION_STR,
                'LSMinimumSystemVersion': '.'.join(map(str, min_os)), 'NSHighResolutionCapable': True},
)
