"""The editor exits cleanly after Close -> Discard (the Linux AppImage crashed there with SIGBUS in QtCore).

Each case runs the real window in a process of its own (tests/exit_driver.py) and checks it ends with exit code 0.
Offscreen by default. With POKOPIA_TEST_SAVE pointing at a save folder, a temporary COPY of it is opened and edited
too (the original is never touched).

    QT_QPA_PLATFORM=offscreen python -m unittest tests.test_clean_exit -v
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE = os.environ.get('POKOPIA_TEST_SAVE')


def run_driver(*args):
    env = dict(os.environ)
    env.setdefault('QT_QPA_PLATFORM', 'offscreen')
    with tempfile.TemporaryDirectory() as home:
        # settings and models land in a throwaway home, never the user's
        env.update(XDG_CONFIG_HOME=os.path.join(home, 'config'), XDG_DATA_HOME=os.path.join(home, 'data'),
                   POKOPIA_MODELS=os.path.join(home, 'models'))
        r = subprocess.run([sys.executable, '-m', 'tests.exit_driver', *args], cwd=ROOT, env=env,
                           capture_output=True, text=True, timeout=180)
    return r.returncode, (r.stdout + r.stderr)[-3000:]


class CleanExitTests(unittest.TestCase):
    def test_discard_without_a_save(self):
        code, out = run_driver('-', 'discard')
        self.assertEqual(code, 0, out)

    @unittest.skipUnless(SAVE and os.path.isdir(SAVE), 'set POKOPIA_TEST_SAVE to a save folder (a copy is used)')
    def test_discard_with_a_save(self):
        for extra in ((), ('3d',), ('items',), ('blueprint',), ('3d', 'items', 'blueprint')):
            with self.subTest(view=extra or '2d'), tempfile.TemporaryDirectory() as d:
                copy = os.path.join(d, 'save')
                shutil.copytree(SAVE, copy)
                code, out = run_driver(copy, 'discard', *extra)
                self.assertEqual(code, 0, out)


if __name__ == '__main__':
    unittest.main()
