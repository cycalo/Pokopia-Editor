"""Finding saves and mod folders of yuzu-family emulators, in made-up folders (nothing real is read)."""
import os
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pokopia_extras as px
import pokopia_mods as pm
import pokopia_save as ps

PROFILE = '00112233445566778899AABBCCDDEEFF'


def make_save(nand, version):
    g = Path(nand, 'user', 'save', '0000000000000000', PROFILE, px.TITLE_ID, 'G00')
    g.mkdir(parents=True)
    (g / 'CMNDAT.BIN').write_bytes(struct.pack('<II', ps.MAGIC, version) + bytes(64))
    return os.path.normpath(g.parent)


class FindSaves(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.version = max(ps.LAYOUTS)
        for target, name, value in ((px, '_data_bases', lambda: [str(self.base)]), (px, 'portable_roots', lambda: []),
                                    (px, 'recompia_saves', lambda: []), (px, 'REMEMBERED_SAVES', []),
                                    (px, 'HIDDEN_SAVES', [])):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def found(self):
        return [(r['emulator'], r['folder']) for r in px.find_saves()]

    def test_eglantine(self):
        save = make_save(self.base / 'eglantine' / 'nand', self.version)
        self.assertEqual(self.found(), [('Eglantine', save)])
        self.assertIn(('eglantine', str(self.base / 'eglantine' / 'load')), pm.find_load_dirs())

    def test_a_fork_with_an_unknown_name(self):
        save = make_save(self.base / 'newfork' / 'nand', self.version)
        self.assertEqual(self.found(), [('Newfork', save)])
        self.assertIn(('newfork', str(self.base / 'newfork' / 'load')), pm.find_load_dirs())

    def test_portable_emudeck_install(self):
        root = self.base / 'EmuDeck' / 'Emulators' / 'eglantine_v1.0.1_windows-x86_64-pgo' / 'user'
        save = make_save(root / 'nand', self.version)
        self.assertEqual(self.found(), [('Eglantine', save)])
        if os.name == 'nt':
            self.assertEqual(pm.find_load_dirs(), [('eglantine', str(root / 'load'))])

    def test_moved_save_folder(self):
        (self.base / 'eden' / 'config').mkdir(parents=True)
        (self.base / 'eden' / 'config' / 'qt-config.ini').write_text(f'save_directory={(self.base / "moved").as_posix()}\n')
        save = make_save(self.base / 'moved', self.version)
        self.assertEqual(self.found(), [('Eden', save)])


if __name__ == '__main__':
    unittest.main()
