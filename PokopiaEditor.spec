# PyInstaller build for the single-file Windows release.
#   .build-venv\Scripts\python -m PyInstaller PokopiaEditor.spec --noconfirm
#   .build-venv\Scripts\python tools\check_windows_exe.py
# Output: dist\PokopiaEditor.exe. The GitHub workflow .github/workflows/windows-exe.yml runs this on a clean machine.
from PyInstaller.utils.win32.versioninfo import (VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable,
                                                 StringStruct, VarFileInfo, VarStruct)

import sys
sys.path.insert(0, SPECPATH)
from version import VERSION as _APP_VERSION  # single source, also used by the update check

VERSION = tuple(_APP_VERSION) + (0,)
VERSION_STR = '.'.join(map(str, VERSION[:3]))

version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=VERSION, prodvers=VERSION),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('FileDescription', 'Pokopia Editor'),
            StringStruct('ProductName', 'Pokopia Editor'),
            StringStruct('FileVersion', VERSION_STR),
            StringStruct('ProductVersion', VERSION_STR),
            StringStruct('OriginalFilename', 'PokopiaEditor.exe'),
        ])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])]),
    ],
)

a = Analysis(
    ['pokopia_gui.py'],
    pathex=['.'],
    datas=[('data', 'data'), ('mods', 'mods'), ('LICENSE', '.')],
    hiddenimports=[
        'gui.pages.overview', 'gui.pages.bag', 'gui.pages.residents', 'gui.pages.moves',
        'gui.pages.wardrobe', 'gui.pages.collection', 'gui.pages.map', 'gui.pages.photos', 'gui.pages.backups', 'gui.pages.advanced', 'gui.pages.mods', 'gui.pages.quests', 'gui.pages.welcome', 'gui.pages.settings',
        'gui.view3d', 'gui.mesh3d', 'gui.models3d', 'gui.modelbuild', 'gui.tour3d', 'gui.bpclean', 'pokopia_models',
    ],
    excludes=['tkinter', 'unittest', 'pydoc', 'test'],
)
# a mod's build folder (git-ignored) is not part of the app
a.datas = [d for d in a.datas if '/src/build/' not in d[0].replace('\\', '/')]
# PyInstaller looks for DLLs on PATH: it packed Git's unsigned OpenSSL and a JDK's copy of the Windows C runtime.
# Qt uses Windows' own TLS (qschannelbackend), and Windows 10 and newer have the C runtime.
_STRAY = ('api-ms-win-', 'ucrtbase.dll', 'libcrypto-3-x64', 'libssl-3-x64')   # Python's own OpenSSL has no -x64
a.binaries = [b for b in a.binaries
              if not b[0].lower().startswith(_STRAY) and not b[0].lower().endswith('qopensslbackend.dll')]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name='PokopiaEditor',
    icon='data/app.ico',
    version=version_info,
    console=False,
    upx=False,
)
