"""Pokopia Editor for the Recompia launcher: the save code without a window and without Qt. The pages are in launcher/web;
the launcher shows them and passes the messages on (wire.py).

    editor --save DIR --state DIR --romfs DIR [--language CODE]
    editor --check          loads every part of it, without a save (the launcher's build runs it)

  state   settings and 3D models, kept over editor versions
"""
import argparse
import json
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if not getattr(sys, 'frozen', False):
    sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]


def lines(fd=0):
    """The page's messages. os.read, not sys.stdin: a thread waiting inside that one stops Python from ending."""
    parts = []      # of a line that is not all here yet: a picture comes in one long line
    while data := os.read(fd, 65536):
        *whole, rest = data.split(b'\n')
        if whole:
            whole[0] = b''.join(parts) + whole[0]
            parts = []
        parts.append(rest)
        for line in whole:
            try:
                m = json.loads(line)
            except ValueError:
                print('not a message:', line[:200])
                continue
            if isinstance(m, dict):
                yield m


def check():
    import scene            # noqa: F401
    import session          # noqa: F401
    import pokopia_models   # noqa: F401
    if any(m.startswith('PySide6') for m in sys.modules):
        sys.exit('Qt was loaded: this version must not need it')
    from gui import i18n, scene3d
    i18n.set_language('de', qt=False)
    ok = i18n.tr('Whole area') != 'Whole area' and len(scene3d.new_lut()) == 2048 * 16
    print('ok' if ok else 'the data is not complete')
    return 0 if ok else 1


def main(argv=None):
    p = argparse.ArgumentParser()
    for name in ('save', 'state', 'romfs', 'language'):
        p.add_argument('--' + name, default='')
    p.add_argument('--check', action='store_true')
    a = p.parse_args(argv)
    if a.check:
        return check()
    if not (a.save and a.state and a.romfs):
        p.error('--save, --state and --romfs are needed')
    from wire import Wire
    wire = Wire()
    try:
        return run(a, wire)
    except Exception as e:
        traceback.print_exc()
        wire.message(t='failed', text=str(e) or type(e).__name__)
        return 1


def run(a, wire):
    os.makedirs(a.state, exist_ok=True)
    os.environ.setdefault('POKOPIA_MODELS', os.path.join(os.path.abspath(a.state), 'models'))
    if getattr(sys, 'frozen', False):
        # the package holds no names and pictures of the game: they are made from the player's game files, before the
        # modules below read them (the launcher's editor/host/gamedata.py)
        import gamedata
        gamedata.ensure(sys._MEIPASS, os.path.abspath(a.romfs), lambda done, total: wire.message(t='prepare', done=done, total=total))
    wire.message(t='starting')
    from gui import i18n
    from session import Session
    i18n.set_language(a.language or 'en', qt=False)
    s = Session(wire, a.save, a.state, a.romfs)
    wire.message(t='edited', edited=False)
    wire.message(t='ready')
    for m in lines():
        try:
            s.on(m)
        except (KeyError, TypeError, ValueError) as e:
            print('message not handled:', repr(e), m.get('t'))
    s.close()
    s.worker.join(3)
    return 0


if __name__ == '__main__':
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)      # not held up by a model build that is still running
