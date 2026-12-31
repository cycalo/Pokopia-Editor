"""Main window: sidebar, header, status bar, pages, and all save / undo / file handling."""
import datetime, gc, json, os, subprocess, sys

import shiboken6

from PySide6.QtCore import QByteArray, QEvent, QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication, QKeySequence, QShortcut, QPalette, QColor
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
                               QMenu, QMessageBox, QFileDialog, QAbstractSpinBox, QStackedWidget, QVBoxLayout, QWidget,
                               QSizePolicy)

import pokopia_extras as px
import pokopia_save as ps
from gui import bg, i18n, theme as T
from gui import widgets as W
from gui.assets import Assets, app_icon, set_app_id
from gui.updates import UpdateChecker
from version import VERSION_STR, WHATS_NEW, WHATS_NEW_PAGE

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if sys.platform.startswith('linux'):  # Linux keeps them in ~/.config/pokopia-editor (from source too)
    _USER_DIR = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'pokopia-editor')
    os.makedirs(_USER_DIR, exist_ok=True)
    SETTINGS = os.path.join(_USER_DIR, 'settings.json')
elif sys.platform == 'darwin' and getattr(sys, 'frozen', False):  # the Mac app: ~/Library/Application Support
    _USER_DIR = os.path.expanduser('~/Library/Application Support/Pokopia Editor')
    os.makedirs(_USER_DIR, exist_ok=True)
    SETTINGS = os.path.join(_USER_DIR, 'settings.json')
elif getattr(sys, 'frozen', False):  # the exe keeps its settings in %APPDATA%\Pokopia Editor
    _APPDATA = os.environ.get('APPDATA') or os.path.expanduser('~')
    _USER_DIR = os.path.join(_APPDATA, 'Pokopia Editor')
    _OLD_DIR = os.path.join(_APPDATA, 'Pokopia Save Editor')  # name before 1.2
    if not os.path.isdir(_USER_DIR) and os.path.isdir(_OLD_DIR):
        try:
            os.rename(_OLD_DIR, _USER_DIR)
        except OSError:
            _USER_DIR = _OLD_DIR
    os.makedirs(_USER_DIR, exist_ok=True)
    SETTINGS = os.path.join(_USER_DIR, 'settings.json')
else:
    SETTINGS = os.path.join(HERE, 'settings.json')


class Bridge(QObject):
    """Results from worker threads, delivered on the GUI thread."""
    done = Signal(str, object, object, object)


def page_classes():
    from gui.pages.overview import OverviewPage
    from gui.pages.bag import BagPage
    from gui.pages.residents import ResidentsPage
    from gui.pages.moves import MovesPage
    from gui.pages.wardrobe import WardrobePage
    from gui.pages.collection import CollectionPage
    from gui.pages.map import MapPage
    from gui.pages.photos import PhotosPage
    from gui.pages.backups import BackupsPage
    from gui.pages.advanced import AdvancedPage
    from gui.pages.mods import ModsPage
    from gui.pages.quests import QuestsPage
    # grouped by what the player wants to change: the save itself, their character, their island, and extras
    return [('Save', [OverviewPage, PhotosPage, BackupsPage]),
            ('Player', [BagPage, WardrobePage, MovesPage]),
            ('Island', [MapPage, ResidentsPage, QuestsPage, CollectionPage]),
            ('Extras', [ModsPage, AdvancedPage])]


SIDE_WIDE, SIDE_COMPACT = 232, 68


class App(QMainWindow):
    def __init__(self, folder=None, theme=None, persist=True, language=None):
        super().__init__()
        self.persist = persist  # False for screenshot runs, which must not change the user's settings
        self.settings = self.read_settings()
        T.set_theme(theme or self.settings.get('theme', 'dark'))
        i18n.set_language(language or self.settings.get('language') or i18n.system_language())
        QApplication.instance().setFont(T.font(10))
        self.save, self.album, self.album_state = None, None, 'none'
        self.map_cache, self.emus, self.adv_unlocked = {}, [], False
        self.assets = Assets()
        self.bridge = Bridge()
        self.bridge.done.connect(self.on_result)
        self.current = 'Overview'
        self.setWindowTitle('Pokopia Editor')
        self.setWindowIcon(app_icon())
        self.setMinimumSize(1180, 760)
        self.restore_geometry()
        self.build_ui()
        self.shortcuts()
        QGuiApplication.instance().applicationStateChanged.connect(self.on_app_state)
        self.emu_timer = QTimer(self, interval=20000, timeout=self.check_emulators)
        self.emu_timer.start()
        px.REMEMBERED_SAVES[:] = self.settings.get('save_folders', [])
        px.HIDDEN_SAVES[:] = self.settings.get('hidden_saves', [])
        last = self.settings.get('last_folder')
        last = last if last and px.save_header(last) else None
        pref = self.settings.get('start_with', 'emulator')
        start = folder or (last if pref == 'last' else None) or px.default_save(pref if pref != 'last' else 'emulator') or last
        if start:
            self.load(start, quiet=True)
            if self.save and start != last and not folder:
                QTimer.singleShot(400, lambda: self.toast(f'Found your save automatically:\n{start}', 'info'))
        self.check_emulators()
        self.updates = UpdateChecker(self.settings, self)
        self.updates.found.connect(self.on_update)
        if persist:  # not in screenshot runs
            QTimer.singleShot(2500, self.updates.start)
            if self.settings.get('whats_new_seen') != VERSION_STR:
                QTimer.singleShot(700, self.show_whats_new)

    def show_whats_new(self):
        """Once per version: a short list of what changed."""
        from gui.dialogs import WhatsNew
        d = WhatsNew(self, VERSION_STR, WHATS_NEW, WHATS_NEW_PAGE)
        d.exec()
        self.settings['whats_new_seen'] = VERSION_STR
        self.write_settings()
        if d.open_page and self.save:
            self.show_page(d.open_page)

    # ---------- updates ----------
    def on_update(self, tag, url):
        self.update_url = url
        self.st_update.setText(f'Update available: {tag}')
        self.st_update.setToolTip(f'{tag} is out. Click to open the download page.')
        self.st_update.show()
        if self.settings.get('update_toasted') != tag:
            self.settings['update_toasted'] = tag
            self.toast(f'Pokopia Editor {tag} is available.\n'
                       'Click "Update available" at the bottom right to download it.', 'info')

    def open_update(self):
        QDesktopServices.openUrl(QUrl(getattr(self, 'update_url', None) or 'https://github.com/cycalo/Pokopia-Editor/releases/latest'))

    def set_check_updates(self, on):
        self.settings['check_updates'] = bool(on)
        if on:
            self.updates.start(force=True)
        else:
            self.st_update.hide()
        self.write_settings()

    # ---------- settings ----------
    def read_settings(self):
        try:
            with open(SETTINGS, encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}

    def write_settings(self):
        if not self.persist:
            return
        self.settings['theme'] = T.NAME
        self.settings['last_folder'] = self.save.folder if self.save else self.settings.get('last_folder')
        self.settings['qt_geometry'] = bytes(self.saveGeometry().toBase64()).decode('ascii')
        try:
            with open(SETTINGS, 'w', encoding='utf-8') as f:
                json.dump(self.settings, f, indent=1)
        except OSError:
            pass

    def restore_geometry(self):
        g = self.settings.get('qt_geometry')
        if g and self.restoreGeometry(QByteArray.fromBase64(g.encode('ascii'))):
            return
        scr = QGuiApplication.primaryScreen().availableGeometry()
        w, h = min(1440, int(scr.width() * 0.92)), min(920, int(scr.height() * 0.9))
        self.resize(w, h)
        self.move(scr.x() + (scr.width() - w) // 2, scr.y() + (scr.height() - h) // 2)

    # ---------- layout ----------
    def build_ui(self):
        app = QApplication.instance()
        app.setStyleSheet(T.stylesheet())
        pal = app.palette()
        for role, key in ((QPalette.Window, 'bg'), (QPalette.Base, 'card2'), (QPalette.Text, 'text'),
                          (QPalette.WindowText, 'text'), (QPalette.Highlight, 'accent'), (QPalette.ToolTipBase, 'card'),
                          (QPalette.ToolTipText, 'text'), (QPalette.Button, 'card2'), (QPalette.ButtonText, 'text'),
                          (QPalette.PlaceholderText, 'faint')):
            pal.setColor(role, QColor(T.P[key]))
        app.setPalette(pal)
        old = self.centralWidget()
        root = QWidget()
        root.setObjectName('Root')
        self.setCentralWidget(root)
        if old is not None:
            old.deleteLater()
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.build_sidebar())
        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        outer.addLayout(main, 1)
        main.addWidget(self.build_header())
        self.stack = QStackedWidget()
        body = QHBoxLayout()
        body.setContentsMargins(24, 4, 24, 18)
        body.addWidget(self.stack)
        main.addLayout(body, 1)
        main.addWidget(self.build_status())
        self.pages = {}
        for _, classes in page_classes():
            for cls in classes:
                p = cls(self)
                self.pages[cls.nav] = p
                self.stack.addWidget(p)
        from gui.pages.settings import SettingsPage
        sp = SettingsPage(self)
        self.pages['Settings'] = sp
        self.stack.addWidget(sp)
        from gui.pages.welcome import WelcomePage
        self.welcome = WelcomePage(self)
        self.stack.addWidget(self.welcome)
        self.toasts = W.ToastHost(root)
        if self.save:       # built again (theme, language) with a save open: the new pages have to know it
            for p in self.pages.values():
                if hasattr(p, 'save_changed'):
                    p.save_changed()
        T.dark_titlebar(self, T.NAME == 'dark')
        self.show_page(self.current)
        self.update_chrome()

    def build_sidebar(self):
        compact = bool(self.settings.get('sidebar_compact'))
        side = QFrame()
        side.setObjectName('Sidebar')
        side.setFixedWidth(SIDE_COMPACT if compact else SIDE_WIDE)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(10 if compact else 14, 18, 10 if compact else 14, 14)
        lay.setSpacing(2)
        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(self.assets.app(40))
        logo.setToolTip('Pokopia Editor')
        brand.addWidget(logo, 0, Qt.AlignHCenter if compact else Qt.AlignLeft)
        if not compact:
            names = QVBoxLayout()
            names.setSpacing(0)
            names.addWidget(W.label('Pokopia', 'h2'))
            names.addWidget(W.label('Editor', 'small'))
            brand.addLayout(names, 1)
        lay.addLayout(brand)
        lay.addSpacing(10)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.navb = {}
        n = 0
        for section, classes in page_classes():
            if compact:
                lay.addSpacing(6)
                lay.addWidget(W.hline())
                lay.addSpacing(6)
            else:
                cap = W.label(i18n.Raw(i18n.tr(section, 'section').upper()), 'caps')
                cap.setContentsMargins(12, 10, 0, 4)
                lay.addWidget(cap)
            for cls in classes:
                n += 1
                lay.addWidget(self._nav_button(cls.nav, cls.glyph, compact, f'Ctrl+{n}' if n <= 9 else None))
        lay.addStretch(1)
        # player mini card (just the avatar when the sidebar is narrow)
        self.side_card = QFrame()
        self.side_card.setObjectName('SubCard')
        sc = QHBoxLayout(self.side_card)
        m = 6 if compact else 10
        sc.setContentsMargins(m, m, m, m)
        self.side_avatar = QLabel()
        self.side_avatar.setPixmap(self.assets.villager(78, 34, circle=True))
        sc.addWidget(self.side_avatar, 0, Qt.AlignHCenter)
        self.side_name = W.label('No save open', 'h3')
        self.side_info = W.label('Open a save folder', 'small', wrap=True)
        if compact:
            self.side_name.hide()
            self.side_info.hide()
        else:
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(self.side_name)
            col.addWidget(self.side_info)
            sc.addLayout(col, 1)
        lay.addWidget(self.side_card)
        lay.addSpacing(6)
        # settings, theme and the narrow / wide switch
        lay.addWidget(self._nav_button('Settings', T.G['settings'], compact, 'Ctrl+,'))
        dark = T.NAME == 'dark'
        tb = W.button('', T.G['sun'] if dark else T.G['moon'], self.toggle_theme, flat=True, glyph_color='muted',
                      tip='Switch to the light theme' if dark else 'Switch to the dark theme')
        cb = W.button('', T.G['next'] if compact else T.G['back'], self.toggle_sidebar, flat=True, glyph_color='muted',
                      tip=('Wide sidebar' if compact else 'Narrow sidebar: more room for the pages') + '  (Ctrl+B)')
        if compact:
            lay.addWidget(tb, 0, Qt.AlignHCenter)
            lay.addWidget(cb, 0, Qt.AlignHCenter)
        else:
            lay.addLayout(W.hbox(tb, None, cb))
        self.sidebar = side
        return side

    def _nav_button(self, nav, glyph, compact, key):
        b = W.QPushButton('' if compact else '  ' + nav.replace('&', '&&'))
        b.setProperty('nav', 'true')
        if compact:
            b.setProperty('navcompact', 'true')
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.setIcon(T.glyph_icon(glyph, 'muted', 18, active_key='accent'))
        b.setIconSize(QSize(18, 18))
        b.setToolTip(f'{nav}  ({key})' if key else nav)
        b.clicked.connect(lambda _=False, n=nav: self.show_page(n))
        self.nav_group.addButton(b)
        self.navb[nav] = b
        return b

    def toggle_sidebar(self):
        self.settings['sidebar_compact'] = not self.settings.get('sidebar_compact')
        old = self.sidebar
        new = self.build_sidebar()
        self.centralWidget().layout().replaceWidget(old, new)
        old.hide()
        old.setParent(None)
        old.deleteLater()
        self.update_chrome()
        self.show_page(self.current)
        self.write_settings()
        if 'Settings' in self.pages:
            self.pages['Settings'].dirty = True

    def build_header(self):
        head = QFrame()
        head.setObjectName('Header')
        lay = QHBoxLayout(head)
        lay.setContentsMargins(24, 18, 24, 12)
        lay.setSpacing(8)
        tcol = QVBoxLayout()
        tcol.setSpacing(0)
        self.h_title = W.label('', 'h1')
        self.h_sub = W.ElidedLabel('muted')
        tcol.addWidget(self.h_title)
        tcol.addWidget(self.h_sub)
        lay.addLayout(tcol, 1)
        # co-op worlds only: whose name, bag and coins the pages show
        self.b_player = W.button('', T.G['people'], None)
        self.b_player.setMenu(QMenu(self.b_player))
        self.b_player.setStyleSheet('QPushButton::menu-indicator { width: 0; image: none; }')
        self.b_player.hide()
        self.b_open = W.button('Open', T.G['open'], self.open_dialog, tip='Open another save (Ctrl+O)')
        self.b_undo = W.button('Undo', T.G['undo'], self.undo)
        self.b_redo = W.button('Redo', T.G['redo'], self.redo)
        self.b_save = W.button('Save', T.G['save'], self.save_inplace, accent=True)
        self.b_save.setMinimumWidth(112)
        # the rarer ways to save live in a menu next to Save
        self.b_savemenu = W.button('', T.G['down'], None, tip='More ways to save')
        m = QMenu(self.b_savemenu)
        m.addAction(T.glyph_icon(T.G['list']), 'Review changes…', self.review)
        m.addAction(T.glyph_icon(T.G['saveas']), 'Save a copy to another folder…   Ctrl+Shift+S', self.save_new)
        m.addSeparator()
        m.addAction(T.glyph_icon(T.G['refresh']), 'Reload from disk   F5', self.reload)
        self.b_savemenu.setMenu(m)
        self.b_savemenu.setStyleSheet('QPushButton::menu-indicator { width: 0; image: none; }')
        for b in (self.b_player, self.b_open, self.b_undo, self.b_redo, self.b_save, self.b_savemenu):
            b.setProperty('big', 'true')
            b.setIconSize(QSize(18, 18))
        lay.addWidget(self.b_player, 0, Qt.AlignVCenter)
        lay.addWidget(self.build_language_button(), 0, Qt.AlignVCenter)
        lay.addWidget(self.b_open, 0, Qt.AlignVCenter)
        lay.addSpacing(6)
        for b in (self.b_undo, self.b_redo):
            lay.addWidget(b, 0, Qt.AlignVCenter)
        lay.addSpacing(6)
        lay.addLayout(W.hbox(self.b_save, self.b_savemenu, spacing=2))
        return head

    def show_player(self):
        """The player button of a co-op world: whose name, bag and coins are shown, and a menu to pick another."""
        s = self.save
        me = s.player if s else None
        self.b_player.setVisible(bool(me))
        if not me:
            return
        self.b_player.setText(i18n.Raw(W.elide(self.b_player, s.common.player_name, 130) + '  ▾'))
        self.b_player.setToolTip(f'Co-op player: whose name, bag and coins you edit\nWorld: {W.plain_tip(s.world.name)}')
        m = self.b_player.menu()
        m.clear()
        m.addAction('Edit the name, bag and coins of').setEnabled(False)
        for p in s.world.players:
            name = s.common.player_name if p is me else p.name
            bag = f'{p.stacks} bag item{"s" if p.stacks != 1 else ""}' if p.bag is not None else 'no bag yet'
            seen = f'played {p.seen:%d %b %Y, %H:%M}' if p.seen else ''
            a = m.addAction(i18n.Raw('   ·   '.join(x for x in (name, i18n.tr(bag), i18n.tr(seen)) if x)))
            a.setCheckable(True)
            a.setChecked(p is me)
            a.triggered.connect(lambda _=False, u=p.uuid: QTimer.singleShot(0, lambda: self.set_player(u)))

    def set_player(self, uuid):
        """Show another player of the open co-op world. Unsaved edits are saved or dropped first, as the user says."""
        s = self.save
        if not s or not s.player or s.player.uuid == uuid:
            return self.show_player()
        if s.edited:
            box = QMessageBox(QMessageBox.Question, 'Unsaved edits', 'Save your edits before you switch the player?',
                              QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, self)
            box.setDefaultButton(QMessageBox.Save)
            r = box.exec()
            if r != QMessageBox.Discard and (r != QMessageBox.Save or not self.save_inplace()):
                return self.show_player()       # the menu had already ticked the other one
        self.settings.setdefault('coop_players', {})[os.path.normcase(s.folder)] = uuid
        self.load(s.folder, quiet=True)
        if self.save.player:
            self.toast(f'Now editing {self.save.common.player_name}', 'info')

    def build_language_button(self):
        """A globe with the language's own name, so it can be found by someone who does not read the current one."""
        languages = i18n.available()
        b = self.b_lang = W.button(i18n.Raw(dict(languages)[i18n.LANG]), T.G['globe'], flat=True, glyph_color='muted')
        b.setToolTip(i18n.Raw('Language' if i18n.LANG == i18n.ENGLISH else f'{i18n.tr("Language")}  ·  Language'))
        b.setProperty('big', 'true')
        b.setIconSize(QSize(18, 18))
        m = QMenu(b)
        for code, name in languages:
            a = m.addAction(i18n.Raw(name))
            a.setCheckable(True)
            a.setChecked(code == i18n.LANG)
            # the menu closes first: the window it belongs to is built again
            a.triggered.connect(lambda _=False, code=code: QTimer.singleShot(0, lambda: self.set_language(code)))
        b.setMenu(m)
        b.setStyleSheet('QPushButton::menu-indicator { width: 0; image: none; }')
        return b

    def build_status(self):
        bar = QFrame()
        bar.setObjectName('StatusBar')
        bar.setFixedHeight(34)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(18, 0, 18, 0)
        lay.setSpacing(10)
        self.st_state = W.label('', 'small')
        self.st_dot = W.label('·', 'small')
        self.st_path = W.label('', 'small')
        self.st_path.setCursor(Qt.PointingHandCursor)
        self.st_path.mousePressEvent = lambda e: self.open_save_folder()
        self.st_emu = W.Pill('')
        self.st_update = W.button('', T.G['down'], self.open_update, accent=True, small=True)
        self.st_update.hide()
        lay.addWidget(self.st_state)
        lay.addWidget(self.st_dot)
        lay.addWidget(self.st_path, 1)
        lay.addWidget(self.st_update)
        lay.addWidget(self.st_emu)
        return bar

    def open_save_folder(self):
        if self.save:
            W.open_path(self.save.folder)

    def shortcuts(self):
        for seq, fn in (('Ctrl+O', self.open_dialog), ('Ctrl+S', self.save_inplace), ('Ctrl+Shift+S', self.save_new),
                        ('Ctrl+Z', self.undo_key), ('Ctrl+Y', self.redo_key), ('Ctrl+Shift+Z', self.redo_key),
                        ('F5', self.reload), ('Ctrl+F', self.focus_search), ('Ctrl+B', self.toggle_sidebar),
                        ('F1', self.show_shortcuts), ('Ctrl+/', self.show_shortcuts),
                        ('Ctrl+,', lambda: self.show_page('Settings'))):
            QShortcut(QKeySequence(seq), self, activated=fn)
        for n in range(1, 10):
            QShortcut(QKeySequence(f'Ctrl+{n}'), self, activated=lambda n=n: self.nav_index(n - 1))

    def nav_index(self, n):
        names = [cls.nav for _, cl in page_classes() for cls in cl]
        if 0 <= n < len(names) and self.save:
            self.show_page(names[n])

    def focus_search(self):
        p = self.pages.get(self.current)
        if p and self.save:
            p.focus_search()

    def undo_key(self):
        fw = QApplication.focusWidget()
        if isinstance(fw, QLineEdit) and fw.isUndoAvailable():
            return fw.undo()
        self.undo()

    def redo_key(self):
        fw = QApplication.focusWidget()
        if isinstance(fw, QLineEdit) and fw.isRedoAvailable():
            return fw.redo()
        self.redo()

    def show_shortcuts(self):
        from gui.dialogs import ShortcutSheet
        ShortcutSheet(self).exec()

    def set_theme(self, name):
        if name != T.NAME:
            self.toggle_theme()

    def set_language(self, code):
        if code == i18n.LANG:
            return
        i18n.set_language(code)
        self.settings['language'] = i18n.LANG
        QApplication.instance().setFont(T.font(10))
        self.rebuild()

    def toggle_theme(self):
        T.set_theme('light' if T.NAME == 'dark' else 'dark')
        self.rebuild()

    def rebuild(self):
        """Build the whole window again, for another theme or language."""
        T.clear_icon_cache()
        self.assets._pm.clear()
        for d in self.map_cache.values():
            getattr(d, 'composed', {}).clear()
        self.setUpdatesEnabled(False)
        self.build_ui()
        # the old widgets go now and the whole window repaints: on X11 the old theme stayed until the next event
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.setUpdatesEnabled(True)
        self.repaint()
        self.write_settings()

    def show_page(self, name):
        if not self.save and name != 'Settings':
            self.stack.setCurrentWidget(self.welcome)
            self.h_title.setText('Welcome')
            self.h_sub.setText('Open a Pokopia save to start editing')
            self.nav_group.setExclusive(False)
            for n, b in self.navb.items():
                b.setChecked(False)
                b.setEnabled(n == 'Settings')
            self.nav_group.setExclusive(True)
            return
        for n, b in self.navb.items():
            b.setEnabled(bool(self.save) or n == 'Settings')
        self.current = name
        page = self.pages[name]
        if name == 'Settings':
            page.dirty = True           # settings can change from elsewhere (theme, sidebar, game files)
        self.navb[name].setChecked(True)
        self.stack.setCurrentWidget(page)
        self.h_title.setText(page.title)
        self.h_sub.setText(page.subtitle_text())
        if page.dirty:
            page.dirty = False
            page.refresh()

    def update_chrome(self):
        c = self.save.common if self.save else None
        edited = bool(self.save and self.save.edited)
        self.setWindowTitle(i18n.Raw(('● ' if edited else '') + 'Pokopia Editor' + (f'  —  {c.player_name}' if c else '')))
        n = len(self.save.order) if self.save else 0
        self.b_save.setEnabled(edited)
        self.b_save.setText(f'Save  ·  {n}' if edited and n else 'Save')
        # Save stands out only while there is something to save
        if self.b_save.property('accent') != ('true' if edited else 'false'):
            self.b_save.setProperty('accent', 'true' if edited else 'false')
            self.b_save.setIcon(T.glyph_icon(T.G['save'], 'onaccent' if edited else 'text', 18))
            self.b_save.style().unpolish(self.b_save)
            self.b_save.style().polish(self.b_save)
        self.b_save.setToolTip((f'{n} unsaved edit{"s" if n != 1 else ""}: write them to the save (Ctrl+S).\n'
                                if edited else 'Nothing to save yet (Ctrl+S).\n')
                               + 'A full backup of the folder is made first.')
        self.b_undo.setEnabled(bool(self.save and self.save.order))
        self.b_redo.setEnabled(bool(self.save and self.save.redo_order))
        for b, what, key, label in ((self.b_undo, 'Undo', 'Ctrl+Z', self.save and self.save.next_undo()),
                                    (self.b_redo, 'Redo', 'Ctrl+Y', self.save and self.save.next_redo())):
            b.setToolTip(f'{what}: {label} ({key})' if label else f'{what} ({key})')
        for b in (self.b_undo, self.b_redo, self.b_save, self.b_savemenu):
            b.setVisible(bool(c))       # nothing to undo or save before a save is open
        self.show_player()
        self.st_dot.setVisible(bool(c))
        if not c:
            self.st_state.setText('No save open')
            self.st_path.setText('')
            self.st_path.setToolTip('')
            self.side_name.setText('No save open')
            self.side_info.setText('Open a save folder')
        else:
            self.st_state.setText(f'{n} unsaved edit{"s" if n != 1 else ""}' if edited else 'No unsaved changes')
            self.st_path.setText(self.save.folder)
            self.st_path.setToolTip(f'{self.save.folder}\nClick to open it in Explorer')
            pt = c.play_seconds
            self.side_name.setText(i18n.Raw(c.player_name) if c.player_name else 'Player')
            self.side_info.setText(f'{ps.fmt_playtime(pt) if pt is not None else "?"} played\n{len(c.villagers())} residents')
        if self.save and self.save.world:
            self.st_emu.set(*(('●  Co-op server running', 'pillwarn') if self.emus else ('●  Co-op server stopped', 'pillok')))
            self.st_emu.setToolTip('Stop it in the Recompia launcher before you edit: it saves over your changes.' if self.emus
                                   else 'Safe to overwrite the save.')
        elif self.emus:
            self.st_emu.set('●  ' + ', '.join(self.emus) + ' running', 'pillwarn')
            self.st_emu.setToolTip('Close the emulator before overwriting the save.')
        else:
            self.st_emu.set('●  No emulator running', 'pillok')
            self.st_emu.setToolTip('Safe to overwrite the save.')

    def data_changed(self):
        for p in self.pages.values():
            p.dirty = True
        self.update_chrome()
        self.show_page(self.current)

    def toast(self, msg, kind='ok'):
        if kind == 'err':
            QApplication.beep()
        self.toasts.show(msg, kind)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, 'toasts'):
            self.toasts.layout()

    # ---------- background work ----------
    def launch_emulator(self, path=None):
        """Start the emulator from the editor (Linux): only then may the editor read its memory for Transform.
        (Linux support by frinimini, see CREDITS.md.)"""
        proc = getattr(self, 'emulator_process', None)
        if proc and proc.poll() is None:
            return self.toast('The emulator started from here is still running.', 'info')
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, 'Choose the emulator',
                                                  self.settings.get('emulator_executable', os.path.expanduser('~')))
        if not path:
            return
        path = os.path.abspath(path)
        env = W.clean_env()  # the AppImage's own libraries must not leak into the emulator
        try:
            self.emulator_process = subprocess.Popen([path], cwd=os.path.dirname(path), env=env)
        except OSError as e:
            return self.toast(f'Could not start the emulator: {e}', 'err')
        self.settings['emulator_executable'] = path
        self.write_settings()
        self.toast('Emulator started · load into your island, then use Transform', 'info')

    def run_bg(self, kind, key, fn):
        def work():
            try:
                result, err = fn(), None
            except Exception as ex:
                result, err = None, str(ex) or ex.__class__.__name__
            bg.emit(self.bridge.done, kind, key, result, err)
        bg.start(work)

    def on_result(self, kind, key, result, err):
        if kind == 'map':
            self.pages['Island Map'].loaded(key, result, err)
        elif kind == 'album' and self.save and key == self.save.folder:
            if err:
                self.album, self.album_state = None, f'Cannot read photos: {err}'
            else:
                self.album = self.save.album = result
                self.album_state = 'ready'
            for n in ('Overview', 'Photos'):
                self.pages[n].dirty = True
            self.show_page(self.current)
        elif kind == 'recipes':
            self.pages['Island Map'].recipes_loaded(key, result, err)
        elif kind == 'emu':
            if key == self.is_coop() and result is not None and result != self.emus:
                self.emus = result
                if result and key:
                    self.toast('The co-op server is running.\nStop it in the Recompia launcher before you edit: '
                               'it saves over your changes.', 'err')
                self.pages['Overview'].dirty = True
                self.update_chrome()
                if self.current == 'Overview':
                    self.show_page('Overview')

    def load_album(self):
        self.album = None
        path = self.save.photo_file()
        if not path or px.Image is None:
            self.album_state = 'none' if px.Image is not None else 'Pillow is not installed'
            return
        self.album_state = 'loading'
        from gui.pages.photos import thumb

        def work():
            a = px.PhotoAlbum(path)
            for p in a.items:
                p.thumb = thumb(p.jpg)
            return a
        self.run_bg('album', self.save.folder, work)

    def check_emulators(self):
        coop = self.is_coop()
        self.run_bg('emu', coop, px.running_coop_servers if coop else px.running_emulators)

    def is_coop(self):
        return bool(self.save and self.save.world)

    def on_app_state(self, state):
        if state != Qt.ApplicationActive:
            return
        self.check_emulators()
        if self.save and self.save.changed_on_disk():
            if self.save.edited:
                self.toast('The game saved again while you had unsaved edits. Reload (F5) before overwriting.', 'err')
            else:
                self.load(self.save.folder, quiet=True)
                self.toast('The save changed on disk and was reloaded.', 'info')

    # ---------- editing ----------
    def need(self):
        if not self.save:
            self.toast('Open a save folder first.', 'err')
            return False
        return True

    def do(self, label, fn):
        """Run one edit as an undo step. Errors roll the edit back and show as a toast."""
        if not self.need():
            return False
        c = self.save.common
        try:
            fn()
            c.check()
        except (ValueError, ps.FormatError) as ex:
            c.rollback()
            self.toast(str(ex), 'err')
            self.data_changed()
            return False
        if c.commit(label):
            self.save.note_commit('c')
            self.toast(label, 'info')
        self.data_changed()
        return True

    def undo(self):
        r = self.save and self.save.undo()
        if r:
            self.toast(f'Undone: {r[1]}', 'info')
            self.after_history(r[0])

    def redo(self):
        r = self.save and self.save.redo()
        if r:
            self.toast(f'Redone: {r[1]}', 'info')
            self.after_history(r[0])

    def after_history(self, key):
        if key not in ('c', 'p'):
            self.pages['Island Map'].island_changed(key)
            self.update_chrome()
        else:
            self.data_changed()

    # ---------- files ----------
    def open_dialog(self):
        if not self.discard_ok():
            return
        from gui.dialogs import SavePicker
        d = SavePicker(self).pick()
        if d:
            self.load(d)
        if d and self.save:
            self.hint_next_start(d)

    def remember_save(self, folder):
        """A save picked with Browse: list it with the found ones from now on (and show it again if it was removed)."""
        key = os.path.normcase(os.path.normpath(folder))
        keep = lambda fs: [f for f in fs if os.path.normcase(os.path.normpath(f)) != key]
        px.HIDDEN_SAVES[:] = keep(px.HIDDEN_SAVES)
        px.REMEMBERED_SAVES[:] = keep(px.REMEMBERED_SAVES) + [os.path.normpath(folder)]
        self.store_save_lists()

    def forget_save(self, folder, remembered):
        """Remove a save from the list: a remembered one is forgotten, a found one is hidden. No file is touched."""
        key = os.path.normcase(os.path.normpath(folder))
        px.REMEMBERED_SAVES[:] = [f for f in px.REMEMBERED_SAVES if os.path.normcase(os.path.normpath(f)) != key]
        if not remembered:
            px.HIDDEN_SAVES.append(os.path.normpath(folder))
        self.store_save_lists()

    def store_save_lists(self):
        self.settings['save_folders'] = list(px.REMEMBERED_SAVES)
        self.settings['hidden_saves'] = list(px.HIDDEN_SAVES)
        self.write_settings()
        ov = self.pages.get('Overview')
        if ov is not None and hasattr(ov, 'show_start'):
            ov.show_start()

    def hint_next_start(self, folder):
        """A save picked by hand that the start choice would not open: switch the start choice to Last opened, so the
        next start opens it, and say so."""
        pref = self.settings.get('start_with', 'emulator')
        if pref == 'last':
            return
        nxt = px.default_save(pref)
        if nxt and os.path.normcase(nxt) != os.path.normcase(folder):
            self.settings['start_with'] = 'last'
            self.write_settings()
            ov = self.pages.get('Overview')
            if ov is not None and hasattr(ov, 'show_start'):
                ov.show_start()
            self.toast('This save opens at the next start too.\n'
                       'Overview > Use the save from: Emulator or Recompia for the newest one', 'info')

    def reload(self):
        if self.save and self.discard_ok():
            self.load(self.save.folder)

    def discard_ok(self):
        if self.save and self.save.edited:
            r = QMessageBox.question(self, 'Unsaved edits', 'You have edits that are not saved. Discard them?',
                                     QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel)
            return r == QMessageBox.Discard
        return True

    def load(self, d, quiet=False):
        coop = self.is_coop()
        try:
            self.save = ps.SaveFolder(d, self.settings.get('coop_players', {}).get(os.path.normcase(os.path.abspath(d))))
        except Exception as ex:
            QMessageBox.critical(self, 'Cannot open', str(ex))
            return
        if coop != self.is_coop():      # another program matters now: the co-op server, or an emulator
            self.emus = []
            self.check_emulators()
        # islands are read again from disk for the newly opened save
        for k in [k for k in self.map_cache if os.path.normcase(k[0]) == os.path.normcase(self.save.folder)]:
            del self.map_cache[k]
        self.load_album()
        for p in self.pages.values():
            if hasattr(p, 'save_changed'):
                p.save_changed()
        if self.stack.currentWidget() is self.welcome:
            self.current = 'Overview'
        self.data_changed()
        self.write_settings()
        if not quiet:
            self.toast(f'Opened save folder: {self.save.folder}')

    def review(self, confirm=None):
        if not self.need():
            return False
        from gui.dialogs import ChangesDialog
        lines = self.save.pending_changes()
        return ChangesDialog(self, 'Changes to be written' if confirm else 'Pending changes', lines, confirm).run()

    def save_new(self):
        if not self.need():
            return
        if not self.save.edited and QMessageBox.question(
                self, 'No edits', 'Nothing has been changed. Write an identical copy anyway?') != QMessageBox.Yes:
            return
        d = QFileDialog.getExistingDirectory(self, 'Choose an EMPTY folder for the edited save')
        if not d:
            return
        try:
            t, _ = self.save.write(out_folder=d)
        except Exception as ex:
            return QMessageBox.critical(self, 'Not written', str(ex))
        self.toast(f'Written and verified: {t}' if self.is_coop() else
                   f'Written and verified: {t}\nCopy its contents over the live save when the emulator is closed.')

    def save_inplace(self):
        """Returns True when the edits were written."""
        if not self.need():
            return
        if not self.save.edited:
            return self.toast('Nothing to save.', 'info')
        if self.server_blocks('Not saved'):
            return
        if not self.is_coop():
            self.emus = px.running_emulators()
        if self.emus and QMessageBox.warning(
                self, 'Emulator running', f'{", ".join(self.emus)} is running.\n\nIf the game is open it will overwrite '
                'this file the next time it saves, and may not notice the change at all. Close it first.\n\nWrite anyway?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        if not self.review('Back up and overwrite'):
            return
        try:
            t, b = self.save.write(in_place=True)
        except Exception as ex:
            QMessageBox.critical(self, 'Not written', str(ex))
            return
        self.load(t, quiet=True)
        self.toast(f'Saved and verified.\nBackup of the previous save: {b}')
        return True

    def server_blocks(self, title):
        """A co-op world is never written while its server runs: the server keeps its own copy and saves over ours."""
        if not self.is_coop():
            return False
        self.emus = px.running_coop_servers()
        self.update_chrome()
        if self.emus:
            QMessageBox.warning(self, title, 'The co-op server is running and would save over your changes.\n\n'
                                'Press Stop server in the Recompia launcher, then try again. If the world changed '
                                'meanwhile, press F5 and make the edits again.')
        return bool(self.emus)

    def closeEvent(self, e):
        if self.discard_ok():
            self.write_settings()
            e.accept()
            self.shutdown()
        else:
            e.ignore()

    def shutdown(self):
        """Stop everything that could still call into the window, before Qt and Python tear it down."""
        if getattr(self, '_shut', False):
            return
        self._shut = True
        self.emu_timer.stop()
        reply = getattr(self.updates, '_reply', None)
        if reply is not None:
            reply.abort()
        for p in self.pages.values():
            if hasattr(p, 'shutdown'):
                p.shutdown()
        bg.shutdown()


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    shot = theme = launch = language = None
    if '--launch-emulator' in args:  # start the emulator as the editor's child (Linux: needed for Transform)
        i = args.index('--launch-emulator')
        launch = args[i + 1]
        del args[i:i + 2]
    if '--screenshot' in args:
        i = args.index('--screenshot')
        shot = args[i + 1]
        del args[i:i + 2]
    if '--theme' in args:
        i = args.index('--theme')
        theme = args[i + 1]
        del args[i:i + 2]
    if '--language' in args:  # for this run only, e.g. zh-Hans
        i = args.index('--language')
        language = args[i + 1]
        del args[i:i + 2]
    set_app_id()
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    qa = QApplication.instance() or QApplication(sys.argv[:1])
    qa.setApplicationName('Pokopia Editor')
    qa.setWindowIcon(app_icon())
    qa.setFont(T.font(10))
    win = App(args[0] if args else None, theme, persist=not shot, language=language)
    win.show()
    if launch:
        win.launch_emulator(launch)
    if shot:
        from gui.shots import run_screenshots
        run_screenshots(win, shot)
    code = qa.exec()
    # Tear down in order while the QApplication still exists: workers and timers first, then the window and its
    # children (the 3D view included). Left to Python's exit, the window could be freed after QApplication, which
    # crashed the Linux AppImage with SIGBUS in QtCore.
    win.shutdown()
    shiboken6.delete(win)
    del win
    gc.collect()
    return code
