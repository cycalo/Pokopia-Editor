"""Run by tests/test_clean_exit.py in a process of its own: open the window (with a copy of a save, or with none and a
stand-in for unsaved edits), close it, answer the "Unsaved edits" prompt with Discard and exit the way the real app
does. The test checks that the process then ends cleanly (exit code 0, no crash while Qt and Python shut down).

usage: python -m tests.exit_driver SAVE_COPY|- [discard|clean] [3d] [items] [blueprint]
  3d: show the 3D view first; items: open the Items tool (its preview draws in a hidden window); blueprint: open and
  close the blueprint clean-up window (a 3D view of its own)
"""
import sys
from types import SimpleNamespace

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from gui import app as A


def run():
    folder = None if sys.argv[1] == '-' else sys.argv[1]
    mode = sys.argv[2] if len(sys.argv) > 2 else 'discard'
    with_3d, items, blueprint = (k in sys.argv[3:] for k in ('3d', 'items', 'blueprint'))
    asked = []

    def question(*a, **k):
        asked.append(a[2] if len(a) > 2 else '')
        return QMessageBox.Discard                                           # the user picks Discard
    QMessageBox.question = staticmethod(question)
    A.App.write_settings = lambda self: None                                 # never touch the user's settings
    A.App.read_settings = lambda self: {'whats_new_seen': A.VERSION_STR, 'check_updates': False}

    def drive():
        win = next(w for w in QApplication.topLevelWidgets() if isinstance(w, A.App))
        if mode == 'discard':
            if win.save is None:   # no save: a stand-in that says it has unsaved edits
                win.save = SimpleNamespace(edited=True, folder='')
            else:
                c = win.save.common
                win.do('Rename player', lambda: setattr(c, 'player_name', (c.player_name or 'Player') + 'T'))
            if not win.save.edited:
                print('edit not staged', flush=True)
                return QApplication.instance().exit(4)
        if with_3d and win.save is not None and hasattr(win.save, 'common') and 'Island Map' in win.pages:
            win.show_page('Island Map')
            QTimer.singleShot(800, lambda: win.pages['Island Map'].toggle_3d(True))
        if (items or blueprint) and 'Island Map' in win.pages:
            win.show_page('Island Map')
            page = win.pages['Island Map']

            def clean():
                import pokopia_blueprint as pbp
                isl = page.isl()
                bp = pbp.capture(isl, [o.handle for o in isl.objects[:40]], name='test')
                QTimer.singleShot(1500, lambda: QApplication.activeModalWidget() and
                                  QApplication.activeModalWidget().reject())
                page.clean_blueprint(bp)
                print('cleaned', flush=True)
            if items:
                QTimer.singleShot(1500, lambda: page.set_tool('place'))
            if blueprint:
                QTimer.singleShot(2500, clean)
        QTimer.singleShot(6500 if items or blueprint else 2500 if with_3d else 300, win.close)

    QApplication.instance() or QApplication(sys.argv[:1])  # timers need the application first; main() reuses it
    QTimer.singleShot(1200, drive)
    code = A.main(([folder] if folder else []) + ['--theme', 'dark'])
    if mode == 'discard' and not asked:
        print('the Unsaved edits prompt was not shown', flush=True)
        code = code or 5
    return code


if __name__ == '__main__':
    rc = run()
    print('exec returned', rc, flush=True)
    sys.exit(rc)
