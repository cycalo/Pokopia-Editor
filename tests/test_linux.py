"""Linux checks: emulator scan, mod folders, folder buttons, Launch emulator. Run on Linux:

    .build-venv/bin/python -m unittest discover -s tests -t . -v
"""
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import pokopia_extras as px
import pokopia_mods as pm


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux only')
class LinuxTests(unittest.TestCase):
    def test_emulator_scan_skips_other_and_exited_processes(self):
        with TemporaryDirectory() as d:
            paths = []
            for i, name in enumerate(('eden', 'bash', 'ryujinx', 'Lichii')):
                p = Path(d) / str(i) / 'comm'
                p.parent.mkdir()
                p.write_text(name + '\n')
                paths.append(str(p))
            paths.append(str(Path(d) / '99' / 'comm'))  # exited before it was read
            with patch.object(px.glob, 'glob', return_value=paths):
                self.assertEqual(px.running_emulators(), ['eden', 'lichii', 'ryujinx'])

    def test_appimage_mount_helper_is_skipped(self):
        with TemporaryDirectory() as d:
            p = Path(d) / '5' / 'comm'
            p.parent.mkdir()
            p.write_text('AppRun\n')
            with patch.object(px.glob, 'glob', return_value=[str(p)]), \
                    patch.object(px.os, 'readlink', return_value='/home/me/Eden.AppImage'):
                self.assertEqual(px.linux_emulator_pids(), [])

    def test_mod_folder_is_data_home_not_config(self):
        with TemporaryDirectory() as home:
            data, conf = Path(home, 'share'), Path(home, 'config')
            (data / 'eden').mkdir(parents=True)
            (conf / 'eden').mkdir(parents=True)
            env = {'XDG_DATA_HOME': str(data), 'XDG_CONFIG_HOME': str(conf)}
            with patch.dict(os.environ, env), patch.object(pm.px, 'YUZU_FAMILY', ('eden',)):
                self.assertEqual(pm.find_load_dirs(), [('eden', str(data / 'eden' / 'load'))])
                (conf / 'eden' / 'qt-config.ini').write_text('load_directory=/games/load\n')
                self.assertEqual(pm.find_load_dirs(), [('eden', '/games/load')])

    def test_open_path_uses_a_file_url(self):
        from gui import widgets as W
        with patch('PySide6.QtGui.QDesktopServices.openUrl') as open_url:
            W.open_path('/tmp/save with spaces')
            self.assertEqual(open_url.call_args.args[0].toLocalFile(), '/tmp/save with spaces')

    def test_launch_emulator_drops_the_appimage_libraries(self):
        from gui.app import App
        app = SimpleNamespace(emulator_process=None, settings={}, write_settings=lambda: None, toast=lambda *a: None)
        with patch('gui.app.sys.frozen', True, create=True), \
                patch('gui.app.sys._MEIPASS', '/bundle', create=True), \
                patch.dict(os.environ, {'LD_LIBRARY_PATH': '/bundle', 'LD_LIBRARY_PATH_ORIG': '/system/lib',
                                        'QT_PLUGIN_PATH': '/bundle/qt/plugins'}), \
                patch('gui.app.subprocess.Popen') as popen:
            App.launch_emulator(app, '/tmp/eden.AppImage')
            env = popen.call_args.kwargs['env']
            self.assertEqual(env['LD_LIBRARY_PATH'], '/system/lib')
            self.assertNotIn('QT_PLUGIN_PATH', env)
            self.assertEqual(app.settings['emulator_executable'], '/tmp/eden.AppImage')

    def test_settings_live_in_xdg_config(self):
        import gui.app as A
        self.assertTrue(A.SETTINGS.endswith(os.path.join('pokopia-editor', 'settings.json')))


if __name__ == '__main__':
    unittest.main()
