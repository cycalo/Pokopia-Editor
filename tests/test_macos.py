"""macOS checks: emulator scan, NXNative saves, fonts and icons, the Mods page note. The selftest check runs everywhere.
macOS support by AlexanderGatesDev (see CREDITS.md). Run: python -m unittest discover -s tests -t . -v"""
import os
import struct
import subprocess
import sys
import unittest
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import pokopia_extras as px
import pokopia_save as ps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@unittest.skipUnless(sys.platform == 'darwin', 'macOS only')
class MacTests(unittest.TestCase):
    def test_emulator_scan_reads_ps(self):
        out = '/Applications/Eden.app/Contents/MacOS/eden\n/usr/bin/login\n/Applications/Ryujinx.app/Contents/MacOS/Ryujinx\n'
        with patch.object(px.subprocess, 'run', return_value=SimpleNamespace(stdout=out, returncode=0)):
            self.assertEqual(px.running_emulators(), ['eden', 'ryujinx'])
        with patch.object(px.subprocess, 'run', side_effect=OSError('no ps')):
            self.assertEqual(px.running_emulators(), [])

    def test_nxnative_save_is_found(self):
        with TemporaryDirectory() as home:
            save = Path(home, 'Library', 'Application Support', 'NXNative', px.TITLE_ID, 'save')
            (save / 'G00').mkdir(parents=True)
            (save / 'G00' / 'CMNDAT.BIN').write_bytes(b'x')
            with patch.dict(os.environ, {'HOME': home}), patch.object(px, 'save_header', return_value=(True, 0)), \
                    patch.object(px, 'recompia_saves', return_value=[]):
                rows = px.find_saves()
            self.assertIn(('NXNative', os.path.normpath(str(save))), [(r['emulator'], r['folder']) for r in rows])

    def test_theme_uses_bundled_icons_and_mac_fonts(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from gui import theme as T
        self.assertTrue(T.BUNDLED_ICONS)
        self.assertEqual(T.EMOJI_FONT, 'Apple Color Emoji')
        self.assertTrue(T.available_icon_font())
        self.assertFalse(T.glyph_pixmap(T.G['save'], 18, '#ffffff').toImage().isNull())


class SelftestTests(unittest.TestCase):
    """pokopia_cli selftest on made-up saves of both game versions (from AlexanderGatesDev's PR #17)."""

    def cmndat(self, version, raw):
        header = bytearray(ps.HEADER_SIZE)
        payload = zlib.compress(bytes(raw))
        struct.pack_into('<5I', header, 0, ps.MAGIC, version, 0x40001, 1, len(header) + len(payload))
        return bytes(header) + payload

    def test_selftest_on_both_versions(self):
        resident = next(i for i, parts in ps.ACCESSORY_PARTS.items() if any(parts))
        for layout in (ps.V201, ps.V300):
            with self.subTest(game=layout.game), TemporaryDirectory() as folder:
                slot = Path(folder, 'G00')
                slot.mkdir()
                save = ps.CommonSave.from_data(bytes(layout.size), layout)
                save.data[resident * ps.VIL_SIZE + 1] = 1
                for move in (4, 5, 10):
                    save.learn_skill(move)
                if layout is ps.V201:   # every emote already learned: the selftest must still find one to test
                    for emote in save.emote_ids():
                        save.learn_reaction(emote)
                (slot / 'CMNDAT.BIN').write_bytes(self.cmndat(layout.version, save.data))
                r = subprocess.run([sys.executable, '-m', 'pokopia_cli', 'selftest', folder], cwd=ROOT,
                                   capture_output=True, text=True, timeout=300)
                self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-3000:])


if __name__ == '__main__':
    unittest.main()
