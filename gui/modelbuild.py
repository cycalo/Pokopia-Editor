"""Getting the 3D view's game models ready: find the user's game files, build the models in the background (again when
the game update or the item -> model list changed) and load them, without ever blocking the window.

Where the game files come from, in order: the folder the user picked before (settings 'romfs'), then Recompia's own
setting (<drive>/Recomp Library/recompia/pkp.ini, "romfs = ..."). Emulator users play from a packed NSP / XCI file,
which has no folder to read: they dump it once (Eden: right-click the game, Dump RomFS) and pick that folder.
"""
import os
import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QFileDialog, QMessageBox

from gui import models3d as md

HELP = ('The 3D view can show placed objects as the game\'s own 3D models. They are built once from your own copy of '
        'the game (nothing is downloaded, the game files are only read), which takes about half a minute.\n\n'
        'Recompia: found by itself.\n'
        'Eden or another emulator: dump the game files once (Eden: right-click Pokopia, Dump RomFS; use the latest '
        'update) and pick that folder.\n\nPick the folder with the game files (romfs, or the dump folder holding it).')


class GameModels(QObject):
    """State of the game models. Signals: changed (state or text), ready (the loaded library changed)."""
    changed = Signal()
    ready = Signal()
    _progress = Signal(int, float, str)
    _finished = Signal(int, object, object)
    _early = Signal(int)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.state = 'idle'          # idle, building, loading, ready, missing, error
        self.text = ''
        self.fraction = 0.0          # how far a build is, 0..1
        self._job = 0
        self._cancel = False
        self._progress.connect(self._on_progress)
        self._finished.connect(self._on_finished)
        self._early.connect(lambda job: job == self._job and self.ready.emit())

    # ------------------------------------------------------------------ public
    def busy(self):
        return self.state in ('building', 'loading')

    def start(self, parent=None, ask=False):
        """Make sure the models are there and loaded: load them, build them first if needed or out of date.
        ask: when no game files are found, ask the user for them (else just say so)."""
        if self.busy():
            return
        import pokopia_models as pm
        romfs = pm.find_romfs(self.settings.get('romfs'))
        if romfs and (not md.built() or md.stale(romfs)):
            return self._build(romfs)
        if md.built():
            return self._load()
        if ask:
            return self.choose(parent)
        self._set('missing', 'Not built yet: pick your game files with the button below.')

    def choose(self, parent=None):
        """Ask for the game files folder, then build from it."""
        if self.busy():
            return
        import pokopia_models as pm
        box = QMessageBox(QMessageBox.Information, 'Game models', HELP, QMessageBox.Cancel, parent)
        pick = box.addButton('Choose folder…', QMessageBox.AcceptRole)
        box.exec()
        if box.clickedButton() is not pick:
            if not md.built():
                self._set('missing', 'Not built yet: pick your game files with the button below.')
            return
        start = self.settings.get('romfs') or os.path.expanduser('~')
        while True:
            path = QFileDialog.getExistingDirectory(parent, 'Folder with the Pokopia game files (romfs)', start)
            if not path:
                return
            romfs = pm.normalize(path)
            if romfs:
                break
            r = QMessageBox.warning(parent, 'Game models',
                                    f'No game files in that folder:\n{path}\n\nPick the romfs folder (it holds '
                                    'motor_asset_re and LI_C0_R.IDX), or the dump folder that holds it.',
                                    QMessageBox.Retry | QMessageBox.Cancel, QMessageBox.Retry)
            if r != QMessageBox.Retry:
                return
            start = path
        self.settings['romfs'] = romfs
        self._build(romfs)

    def rebuild(self, parent=None):
        """Build again from the known game files (or ask for them)."""
        import pokopia_models as pm
        romfs = pm.find_romfs(self.settings.get('romfs'))
        if romfs:
            self._build(romfs)
        else:
            self.choose(parent)

    def cancel(self):
        self._cancel = True

    # ------------------------------------------------------------------ work
    def _set(self, state, text):
        self.state, self.text = state, text
        self.changed.emit()

    def _build(self, romfs):
        self._job += 1
        job, self._cancel = self._job, False
        self.fraction = 0.0
        self._set('building', 'Building the game models… 0%')

        def work():
            import pokopia_models as pm
            if md.loaded() is None and md.built():
                # out of date but still usable: show the old models while the new ones are built
                if md.library() is not None:
                    self._early.emit(job)
            try:
                pm.build(romfs, md.models_dir(),
                                   lambda f, t: self._progress.emit(job, f, t), lambda: self._cancel)
                md.reset()
                if md.library() is None:
                    raise ValueError(md.error() or 'the built models could not be read')
                self._finished.emit(job, f'Built from {romfs}', None)
            except pm.Cancelled:
                self._finished.emit(job, None, 'cancelled')
            except Exception as ex:     # a bad dump, a full disk: say so, the editor goes on
                self._finished.emit(job, None, str(ex) or ex.__class__.__name__)
        threading.Thread(target=work, daemon=True).start()

    def _load(self):
        if md.loaded() is not None:
            lib = md.loaded()
            self._set('ready', f'Built from {lib.romfs}' if lib.romfs else 'Ready')
            self.ready.emit()
            return
        self._job += 1
        job = self._job
        self._set('loading', 'Loading the game models…')

        def work():
            lib = md.library()
            if lib is None:
                self._finished.emit(job, None, md.error() or 'the models could not be read')
            else:
                self._finished.emit(job, f'Built from {lib.romfs}' if lib.romfs else 'Ready', None)
        threading.Thread(target=work, daemon=True).start()

    def _on_progress(self, job, f, text):
        if job == self._job and self.state == 'building':
            self.fraction = max(0.0, min(1.0, f))
            self._set('building', f'{text}… {int(f * 100)}%')

    def _on_finished(self, job, ok, err):
        if job != self._job:
            return
        if err == 'cancelled':
            self._set('ready' if md.loaded() else 'missing', 'Build stopped.')
        elif err:
            self._set('ready' if md.loaded() else 'error', f'Could not build the game models: {err}')
        else:
            self._set('ready', ok)
        self.ready.emit()
