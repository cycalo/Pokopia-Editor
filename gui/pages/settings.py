"""Settings: everything about the editor itself (not the save) in one place."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup, QVBoxLayout

import pokopia_extras as px
import pokopia_save as ps
from gui import theme as T
from gui import widgets as W
from gui.pages.base import Page


class SettingsPage(Page):
    title, nav, glyph = 'Settings', 'Settings', T.G['settings']
    subtitle = 'How the editor looks, starts and finds your files'
    scrollable = True

    def build(self):
        lay = QVBoxLayout(self.root)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(14)
        a = self.app

        look = W.Card('Appearance', None, T.G['brush'])
        self.theme_btns = self._choice(look, 'THEME', (('dark', 'Dark'), ('light', 'Light')), a.set_theme)
        self.side = W.ToggleRow('Narrow sidebar', 'Icons only, so the pages get more room. Ctrl+B switches it anywhere.')
        self.side.toggle.toggled.connect(lambda on: on != bool(a.settings.get('sidebar_compact')) and a.toggle_sidebar())
        look.body.addWidget(self.side)
        lay.addWidget(look)

        start = W.Card('When the editor starts', None, T.G['open'])
        self.start_btns = self._choice(start, 'OPEN THIS SAVE', (
            ('emulator', 'Emulator save'), ('recompia', 'Recompia save'), ('last', 'Last opened')), self.set_start)
        tips = {'emulator': 'The newest save from Eden, Ryujinx or another emulator',
                'recompia': 'The newest save in <drive>\\Recomp Library\\recompia\\save\\account',
                'last': 'Whatever save you opened last, wherever it is'}
        for k, b in self.start_btns.items():
            b.setToolTip(tips[k])
        self.start_note = W.label('', 'small', wrap=True)
        start.body.addWidget(self.start_note)
        lay.addWidget(start)

        upd = W.Card('Updates', None, T.G['bell'])
        self.upd = W.ToggleRow('Check for new versions on GitHub', 'Checked each time the editor starts. Only asks '
                               'GitHub for the latest release; nothing about you or your save is sent.')
        self.upd.toggle.toggled.connect(a.set_check_updates)
        upd.body.addWidget(self.upd)
        lay.addWidget(upd)

        files = W.Card('Files and folders', None, T.G['folder'])
        files.body.addWidget(W.label('BACKUPS', 'caps'))
        self.backups = W.label('', sel=True, wrap=True)
        files.body.addWidget(self.backups)
        files.body.addWidget(W.label('Every save from the editor copies the whole save folder here first. '
                                     'The Backups page lists, compares and restores them.', 'small', wrap=True))
        files.body.addLayout(W.hbox(W.button('Open folder', T.G['folder'], self.open_backups),
                                    W.button('Backups page', T.G['history'], lambda: a.show_page('Backups')), None))
        files.body.addSpacing(6)
        files.body.addWidget(W.label('GAME FILES (FOR THE 3D VIEW\'S MODELS)', 'caps'))
        self.romfs = W.label('', sel=True, wrap=True)
        files.body.addWidget(self.romfs)
        files.body.addWidget(W.label('Your own dumped game files. The 3D view builds the game\'s models from them; '
                                     'nothing is shipped with the editor or downloaded.', 'small', wrap=True))
        self.romfs_btn = W.button('Choose folder…', T.G['folder'], self.choose_romfs)
        files.body.addLayout(W.hbox(self.romfs_btn, None))
        files.body.addSpacing(6)
        files.body.addWidget(W.label('EMULATOR FOR MODS', 'caps'))
        files.body.addWidget(W.label('Chosen on the Mods page, next to the mods it installs.', 'small', wrap=True))
        files.body.addLayout(W.hbox(W.button('Mods page', T.G['layers'], lambda: a.show_page('Mods')), None))
        lay.addWidget(files)

        keys = W.Card('Keyboard', None, T.G['grid'])
        keys.body.addWidget(W.label('F1 or Ctrl+/ shows every shortcut.', 'muted'))
        keys.body.addLayout(W.hbox(W.button('Show shortcuts', T.G['list'], a.show_shortcuts), None))
        lay.addWidget(keys)
        lay.addStretch(1)

    def _choice(self, card, caption, options, fn):
        card.body.addWidget(W.label(caption, 'caps'))
        row = W.hbox(spacing=6)
        grp = QButtonGroup(self)
        grp.setExclusive(True)
        out = {}
        for key, text in options:
            b = W.chip(text)
            b.clicked.connect(lambda _=False, k=key: fn(k))
            grp.addButton(b)
            row.addWidget(b)
            out[key] = b
        row.addStretch(1)
        card.body.addLayout(row)
        return out

    def set_start(self, key):
        self.app.settings['start_with'] = key
        self.app.write_settings()
        self.refresh()

    def open_backups(self):
        d = ps.default_backup_root()
        os.makedirs(d, exist_ok=True)
        os.startfile(d)

    def choose_romfs(self):
        m = self.app.pages.get('Island Map')
        if m is not None:
            m.game_models.choose(self)
        self.refresh()

    def refresh(self):
        a = self.app
        self.theme_btns[T.NAME].setChecked(True)
        self.side.toggle.set_quiet(bool(a.settings.get('sidebar_compact')))
        key = a.settings.get('start_with', 'emulator')
        self.start_btns.get(key, self.start_btns['emulator']).setChecked(True)
        if key == 'last':
            self.start_note.setText('Opens the save you used last time.')
        else:
            f = px.default_save(key)
            kind = 'Recompia' if key == 'recompia' else 'emulator'
            self.start_note.setText(f'Next start: {f}' if f else
                                    f'No {kind} save found; the other kind or the last save opens instead.')
        self.upd.toggle.set_quiet(a.settings.get('check_updates', True))
        self.backups.setText(ps.default_backup_root())
        r = a.settings.get('romfs')
        self.romfs.setText(r or 'Not chosen yet. The editor looks for Recompia\'s game files by itself first.')
