"""Linux live memory (Transform from the Mods page): reads and writes a child process that looks like the game.
Written by frinimini (see CREDITS.md). Run on Linux: .build-venv/bin/python -m unittest discover -s tests -t . -v"""
import copy
import hashlib
import os
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch

import pokopia_live as live


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux procfs')
class LinuxLiveTests(unittest.TestCase):
    def test_attach_read_write_and_reject_wrong_build(self):
        code = '''
import ctypes, mmap, struct, sys
memory = mmap.mmap(-1, 0x4000000)
memory[:0x100] = b'T' * 0x100
struct.pack_into('<Q', memory, 0x3483AB8, 0x8000000 + 0x35618F0)
print('ready', flush=True)
sys.stdin.readline()
'''
        with subprocess.Popen([sys.executable, '-c', code], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True) as child:
            try:
                self.assertEqual(child.stdout.readline().strip(), 'ready')
                build = copy.copy(next(b for b in live.BUILDS if b.game == '2.0.x'))  # the stand-in's offsets
                build.head = hashlib.sha256(b'T' * 0x100).hexdigest()
                with patch.object(live, 'BY_HEAD', {build.head: build}):
                    game = live._attach_linux(child.pid, 'lichii')
                    self.assertIsNotNone(game)
                    try:
                        self.assertTrue(game.alive())
                        self.assertIs(game.build, build)
                        game.select(25)
                        self.assertEqual(game.u16(game.main + build.selected), 25)
                        with self.assertRaisesRegex(live.LiveError, 'Load into the world'):
                            game.transform(25)
                        holder = game.main + 0x3800000
                        player = game.main + 0x3900000
                        game.write(game.main + build.player_ptr, struct.pack('<Q', holder))
                        game.write(holder + build.player, struct.pack('<Q', player))
                        game.transform(25)
                        self.assertEqual(game.u16(game.main + build.form), 25)
                        self.assertEqual(game.u16(player + build.desired), 25)
                        self.assertEqual(game.u16(player + build.anim), live.ANIM_TRANSFORM)
                        self.assertEqual(game.read(player + build.go, 1), b'\x01')
                        game.transform(0)
                        self.assertEqual(game.u16(game.main + build.form), 0)
                        self.assertEqual(game.u16(player + build.desired), live.HUMAN)
                    finally:
                        game.close()
                self.assertIsNone(live._attach_linux(child.pid, 'lichii'))
            finally:
                child.stdin.write('\n')
                child.stdin.flush()
                child.wait(timeout=5)


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux procfs')
class LinuxConnectTests(unittest.TestCase):
    def test_denied_first_process_does_not_hide_supported_second(self):
        game = object()
        for error in (live.LiveError('access denied'), ProcessLookupError('process exited')):
            with self.subTest(error=type(error).__name__), \
                    patch.object(live, 'emulator_pids', return_value=[(11, 'lichii'), (22, 'eden')]), \
                    patch.object(live, '_attach_linux', side_effect=[error, game]) as attach:
                self.assertIs(live.connect(), game)
                self.assertEqual(attach.call_count, 2)

    def test_all_denied_reports_reason_after_trying_every_process(self):
        with patch.object(live, 'emulator_pids', return_value=[(11, 'lichii'), (22, 'eden')]), \
                patch.object(live, '_attach_linux', side_effect=live.LiveError('ptrace denied')) as attach:
            with self.assertRaisesRegex(live.LiveError, 'ptrace denied'):
                live.connect()
            self.assertEqual(attach.call_count, 2)

    def test_accessible_process_without_game_keeps_game_diagnostic(self):
        with patch.object(live, 'emulator_pids', return_value=[(11, 'lichii')]), \
                patch.object(live, '_attach_linux', return_value=None):
            with self.assertRaisesRegex(live.LiveError, 'Start the game first'):
                live.connect()
