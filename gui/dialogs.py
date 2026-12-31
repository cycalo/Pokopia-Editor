"""Dialogs: pick a save, review pending changes."""
import html, os
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QHeaderView, QMessageBox, QTextBrowser, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QApplication)

import pokopia_extras as px
from gui import i18n, theme as T
from gui import widgets as W


def short_path(p):
    """C:\\Users\\me\\AppData\\Roaming\\eden\\... -> %APPDATA%\\eden\\... for display."""
    for var in ('APPDATA', 'LOCALAPPDATA', 'USERPROFILE'):
        base = os.environ.get(var)
        if base and os.path.normcase(p).startswith(os.path.normcase(base) + os.sep):
            return f'%{var}%' + p[len(base):]
    return p


class Dialog(QDialog):
    def __init__(self, app, title, w, h):
        super().__init__(app)
        self.app = app
        self.setWindowTitle(title)
        self.resize(w, h)
        self.setModal(True)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(22, 18, 22, 18)
        self.lay.setSpacing(10)

    def showEvent(self, e):
        super().showEvent(e)
        T.dark_titlebar(self, T.NAME == 'dark')


class SavePicker(Dialog):
    """Lists the Pokopia saves found in the usual emulator folders, with Browse for anything else."""

    def __init__(self, app):
        super().__init__(app, 'Open a save', 960, 460)
        self.result_folder, self.found = None, []
        self.lay.addWidget(W.label('Open a save', 'h2'))
        self.info = W.label('', 'muted', wrap=True)
        self.lay.addWidget(self.info)
        self.tv = QTreeWidget()
        self.tv.setRootIsDecorated(False)
        self.tv.setHeaderLabels(['Save', 'Last saved', 'Status', 'Folder'])
        self.tv.setAlternatingRowColors(False)
        h = self.tv.header()
        for i, w in enumerate((170, 140, 150)):
            self.tv.setColumnWidth(i, w)
        h.setSectionResizeMode(3, QHeaderView.Stretch)
        self.tv.itemDoubleClicked.connect(lambda *_: self.ok())
        self.tv.itemSelectionChanged.connect(self.update_buttons)
        self.lay.addWidget(self.tv, 1)
        self.b_open = W.button('Open', T.G['open'], self.ok, accent=True)
        self.b_remove = W.button('Remove from list', T.G['delete'], self.remove,
                                 tip='Not listed or opened automatically any more · the save itself stays · '
                                     'Browse to it to bring it back')
        row = W.hbox(W.button('Browse for a folder…', T.G['folder'], self.browse),
                     W.button('Search again', T.G['refresh'], self.scan), self.b_remove, None,
                     W.button('Cancel', slot=self.reject), self.b_open)
        self.lay.addLayout(row)
        self.scan()

    def pick(self):
        self.exec()
        return self.result_folder

    def fill(self, rows):
        self.found = rows
        self.tv.clear()
        current = os.path.normcase(self.app.save.folder) if self.app.save else None
        for e in rows:
            state = 'Supported' if e['supported'] else 'Other game version'
            if current == os.path.normcase(e['folder']):
                state += '  (open)'
            if e.get('remembered'):
                state += '  (picked by you)'
            kind = f"Co-op: {e['profile']}" if e['coop'] else e['emulator']
            it = QTreeWidgetItem([kind, f"{e['saved']:%d %b %Y  %H:%M}", state, short_path(e['folder'])])
            it.setToolTip(3, e['folder'])
            if not e['supported']:
                it.setForeground(2, T.c('warn'))
            self.tv.addTopLevelItem(it)
        if rows:
            self.tv.setCurrentItem(self.tv.topLevelItem(0))

    def scan(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            rows = px.find_saves()
        finally:
            QApplication.restoreOverrideCursor()
        self.fill(rows)
        if rows:
            self.info.setText(f'Found {len(rows)} Pokopia save{"s" if len(rows) != 1 else ""}, newest first  ·  '
                              'Not listed? Browse for it once and it stays')
        else:
            self.info.setText(W.bullet_text(['No Pokopia save found in the usual folders',
                                             f'Browse for the folder that holds G00 (named {px.TITLE_ID})']))
        self.update_buttons()

    def update_buttons(self):
        self.b_open.setEnabled(self.tv.currentItem() is not None)
        self.b_remove.setEnabled(self.tv.currentItem() is not None)

    def remove(self):
        it = self.tv.currentItem()
        if it is None:
            return
        e = self.found[self.tv.indexOfTopLevelItem(it)]
        self.app.forget_save(e['folder'], e.get('remembered', False))
        self.scan()

    def ok(self):
        it = self.tv.currentItem()
        if it is not None:
            self.result_folder = self.found[self.tv.indexOfTopLevelItem(it)]['folder']
            self.accept()

    def browse(self):
        start = self.app.save.folder if self.app.save else os.path.expanduser('~')
        d = QFileDialog.getExistingDirectory(self, 'Select the save folder (the one containing G00)', start)
        if not d:
            return
        d = os.path.normpath(d)
        if os.path.basename(d).upper() in ('G00', 'B00', 'S00'):
            d = os.path.dirname(d)
        if not px.save_header(d):  # an emulator or parent folder: look inside it
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                hits = px.find_saves([d], defaults=False)
            finally:
                QApplication.restoreOverrideCursor()
            if not hits:
                return QMessageBox.critical(self, 'No save there',
                                            f'No Pokopia save (a folder containing G00\\CMNDAT.BIN) was found in\n{d}')
            if len(hits) > 1:
                self.fill(hits)
                self.info.setText(f'Found {len(hits)} saves inside {d}. Pick one.')
                return
            d = hits[0]['folder']
        self.app.remember_save(d)
        self.result_folder = d
        self.accept()


def change_html(lines):
    """Colour the 'old -> new' parts of change lines."""
    out = []
    for ln in lines:
        ln = i18n.tr_change(ln)
        head, sep, tail = ln.partition(': ')
        if not sep:
            head, sep, tail = ln.partition('：')
        if sep and ' -> ' in tail:
            old, _, new = tail.partition(' -> ')
            out.append(f'<div style="margin:3px 0"><b>{html.escape(i18n.tr(head))}</b>&nbsp;&nbsp;'
                       f'<span style="color:{T.P["muted"]}">{html.escape(old)}</span>'
                       f'<span style="color:{T.P["faint"]}">&nbsp;&nbsp;→&nbsp;&nbsp;</span>'
                       f'<span style="color:{T.P["accent"]};font-weight:600">{html.escape(new)}</span></div>')
        elif sep:
            out.append(f'<div style="margin:3px 0"><b>{html.escape(i18n.tr(head))}</b>: {html.escape(tail)}</div>')
        else:
            out.append(f'<div style="margin:3px 0">{html.escape(ln)}</div>')
    return i18n.Raw(''.join(out))


class ChangesDialog(Dialog):
    def __init__(self, app, title, lines, confirm=None):
        super().__init__(app, title, 680, 520)
        self.lay.addWidget(W.label(title, 'h2'))
        self.lay.addWidget(W.label(f'{len(lines)} difference{"s" if len(lines) != 1 else ""} from the save as it was '
                                   'opened.' + (' A full backup of the save folder is made before writing.' if confirm else ''),
                                   'muted', wrap=True))
        tb = QTextBrowser()
        tb.setHtml(change_html(lines) if lines else f'<span style="color:{T.P["muted"]}">Nothing has been changed.</span>')
        self.lay.addWidget(tb, 1)
        if confirm:
            row = W.hbox(None, W.button('Cancel', slot=self.reject), W.button(confirm, T.G['save'], self.accept, accent=True))
        else:
            row = W.hbox(None, W.button('Close', slot=self.reject))
        self.lay.addLayout(row)

    def run(self):
        return self.exec() == QDialog.Accepted


class WhatsNew(Dialog):
    """Shown once, the first time a new version is opened."""

    def __init__(self, app, version, items, page=None):
        super().__init__(app, "What's new", 560, 10)
        self.open_page = None
        self.page = page
        self.lay.addWidget(W.label(f"What's new in Pokopia Editor {version}", 'h2'))
        for title, text in items:
            self.lay.addWidget(W.label(f'<b>{html.escape(title)}</b><br>{html.escape(text)}', wrap=True, rich=True))
        self.lay.addSpacing(6)
        row = W.hbox(None, W.button('Close', slot=self.accept))
        if app.save and page:
            row.addWidget(W.button(f'Open {page}', T.G[{'Island Map': 'map', 'Photos': 'camera'}.get(page, 'layers')], self.go, accent=True))
        self.lay.addLayout(row)

    def showEvent(self, e):
        super().showEvent(e)
        self.setMinimumHeight(self.heightForWidth(self.width()))      # else a text of two lines is cut off

    def go(self):
        self.open_page = self.page
        self.accept()


class ShortcutSheet(Dialog):
    """Every keyboard shortcut on one page (F1 or Ctrl+/)."""

    def __init__(self, app):
        super().__init__(app, 'Keyboard shortcuts', 760, 640)
        self.lay.addWidget(W.label('Keyboard shortcuts', 'h2'))
        from gui.app import page_classes
        navs = [cls.nav for _, cl in page_classes() for cls in cl][:9]
        try:
            from gui.pages.map import TOOLS
        except Exception:
            TOOLS = []
        groups = [
            ('Anywhere', [('Ctrl+O', 'Open a save'), ('Ctrl+S', 'Save (a backup is made first)'),
                          ('Ctrl+Shift+S', 'Save a copy to another folder'), ('Ctrl+Z / Ctrl+Y', 'Undo / redo'),
                          ('F5', 'Reload the save from disk'), ('Ctrl+F', 'Search on this page'),
                          ('Ctrl+B', 'Narrow / wide sidebar'), ('Ctrl+,', 'Settings'), ('F1, Ctrl+/', 'This list')]
                         + [(f'Ctrl+{n}', n_) for n, n_ in enumerate(navs, 1)]),
            ('Bag', [('Click, Ctrl / Shift-click', 'Select slots'), ('Drag a slot onto another', 'Swap (Ctrl: copy)'),
                     ('Del', 'Empty the selected slots'), ('+ / −', 'Change the amount'),
                     ('Ctrl+C / Ctrl+V', 'Copy / paste slots')]),
            ('Island Map', [(sc, name) for _, name, sc in TOOLS] + [
                ('3', '2D map / 3D view'), ('L', 'One layer / all heights'), ('PgUp / PgDn', 'Layer up / down'),
                ('Ctrl+F', 'Find on the map (Enter: next, Esc: stop)'),
                ('[ / ]', 'Smaller / bigger brush'), ('R', 'Turn (placing, habitats, selection)'),
                ('Del', 'Remove the selection'), ('G', 'Selection onto the ground'),
                ('Ctrl+D', 'Duplicate the selection'), ('Arrows', 'Move the selection one block (3D: as you look at it)'),
                ('Ctrl+C / X / V', 'Copy, cut, paste a build'), ('Esc', 'Back to Select / clear the selection'),
                ('+ / − / 0', 'Zoom in / out / fit'), ('Space + drag', 'Pan the map'),
                ('Right-click an object', 'Grab, copy or find it, or go to its layer'),
                ('Right-click a block', 'Go to its layer, build with it, find or replace it'),
                ('3D: right + left drag', 'Turn the camera'),
                ('3D: W A S D, Q / E', 'Fly the camera (Shift: faster)')]),
        ]
        rows = []
        for title, items in groups:
            rows.append(f'<tr><td colspan="2" style="padding:12px 0 4px 0; color:{T.P["muted"]}; font-weight:700;">'
                        f'{html.escape(i18n.tr(title).upper())}</td></tr>')
            for k, v in items:
                rows.append(f'<tr><td style="padding:3px 18px 3px 0; white-space:nowrap;"><b>{html.escape(k)}</b></td>'
                            f'<td style="padding:3px 0;">{html.escape(v)}</td></tr>')
        tb = QTextBrowser()
        tb.setHtml(f'<table cellspacing="0">{"".join(rows)}</table>')
        self.lay.addWidget(tb, 1)
        self.lay.addLayout(W.hbox(None, W.button('Close', slot=self.accept)))
