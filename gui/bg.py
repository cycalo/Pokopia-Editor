"""Background work for the window: plain Python threads that hand their results to the UI through Qt signals.

Every worker is started here and every result goes back through emit(). When the window closes, shutdown() stops
the hand-over first (no signal is sent to a Qt object that is being torn down; that crashed the Linux AppImage on
exit with SIGBUS in QtCore) and then waits a moment for the workers to finish.
"""
import threading
import time

_threads = set()
_lock = threading.Lock()
closing = False


def start(fn, *args, name=None):
    """Run fn(*args) on a daemon thread the window knows about."""
    def run():
        try:
            fn(*args)
        finally:
            with _lock:
                _threads.discard(threading.current_thread())
    t = threading.Thread(target=run, name=name, daemon=True)
    with _lock:
        _threads.add(t)
    t.start()
    return t


def emit(signal, *args):
    """signal.emit(*args) unless the window is closing (or the receiver is already gone)."""
    if closing:
        return
    try:
        signal.emit(*args)
    except RuntimeError:  # the C++ object behind the signal was deleted
        pass


def shutdown(timeout=3.0):
    """No more results to the UI; give the running workers up to timeout seconds in all to finish."""
    global closing
    closing = True
    end = time.monotonic() + timeout
    with _lock:
        threads = list(_threads)
    for t in threads:
        t.join(max(0.0, end - time.monotonic()))
