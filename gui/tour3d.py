"""The Island Map's 3D help: a 'Try the 3D view' callout the first time the map opens, and a step-by-step tour of
the 3D editor (offered the first time the 3D view opens, and any time from the Tutorial button above the map).

The tour floats a card over the map page, rings the part of the screen each step is about and dims the rest until the
step is done. Steps that can be
tried say so, and tick themselves off when the user does it (turning the camera, selecting an object...). Nothing in
the tour edits the island. Settings keys: 'hint_3d_seen', 'tour3d_offered'.
"""
import math

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QVBoxLayout,
                               QWidget)

from gui import i18n, theme as T
from gui import widgets as W


def _shadow(w):
    sh = QGraphicsDropShadowEffect(w)
    sh.setBlurRadius(30)
    sh.setOffset(0, 6)
    sh.setColor(QColor(0, 0, 0, 150))
    w.setGraphicsEffect(sh)


def _close_button(slot):
    b = QToolButton()
    b.setText('✕')
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    b.setToolTip('Close')
    b.setStyleSheet(f'QToolButton {{ border: none; color: {T.P["muted"]}; padding: 2px 6px; border-radius: 6px; }}'
                    f'QToolButton:hover {{ color: {T.P["text"]}; background: {T.P["tilehi"]}; }}')
    b.clicked.connect(slot)
    return b


# ---------------------------------------------------------------- "Try the 3D view" callout
class Callout(QFrame):
    """A speech bubble under a button, its arrow pointing up at it. Clicking the bubble runs on_click."""
    ARROW = 9

    def __init__(self, page, text, sub, on_click, on_close):
        super().__init__(page)
        self.page, self.on_click, self.target = page, on_click, None
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.setCursor(Qt.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10 + self.ARROW, 6, 10)
        lay.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(1)
        t = QLabel(text)
        t.setStyleSheet(f'color: {T.P["onaccent"]}; font-weight: 700; background: transparent;')
        s = QLabel(sub)
        s.setStyleSheet(f'color: {T.P["onaccent"]}; background: transparent;')
        col.addWidget(t)
        col.addWidget(s)
        lay.addLayout(col)
        x = _close_button(on_close)
        x.setStyleSheet(f'QToolButton {{ border: none; color: {T.P["onaccent"]}; padding: 2px 6px; border-radius: 6px; }}'
                        f'QToolButton:hover {{ background: rgba(0,0,0,0.12); }}')
        lay.addWidget(x, 0, Qt.AlignTop)
        _shadow(self)
        self.phase = 0.0
        self.bob = QTimer(self, interval=40, timeout=self._bob)
        self.hide()

    def _bob(self):
        self.phase += 0.08
        self.place()

    def show_at(self, target):
        self.target = target
        self.adjustSize()
        self.show()
        self.raise_()
        self.bob.start()
        self.place()

    def place(self):
        t = self.target
        if t is None or not t.isVisible():
            return
        c = t.mapTo(self.page, QPoint(t.width() // 2, t.height()))
        self.arrow_x = min(self.width() - 22, max(22, self.width() - 34))
        x = c.x() - self.arrow_x
        x = max(8, min(x, self.page.width() - self.width() - 8))
        self.arrow_x = c.x() - x
        self.move(x, c.y() + 4 + int(3 * math.sin(self.phase)))
        self.update()

    def hideEvent(self, e):
        self.bob.stop()
        super().hideEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        a, w, h = self.ARROW, self.width(), self.height()
        ax = getattr(self, 'arrow_x', w - 34)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, a, w, h - a), 12, 12)
        tri = QPainterPath()
        tri.moveTo(ax - a, a + 1)
        tri.lineTo(ax, 0)
        tri.lineTo(ax + a, a + 1)
        tri.closeSubpath()
        p.fillPath(path.united(tri), QColor(T.P['accent']))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.on_click()


# ---------------------------------------------------------------- tour
class Spotlight(QWidget):
    """Points out the widgets a step is about: a ring that flashes, and the rest of the window dimmed until the step is
    done. Lies over the whole window and lets every click through."""
    DIM = 165

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.targets, self.phase, self._last = [], 0.0, None
        self.keep = None                    # the tour's card: never dimmed
        self.calling = False                # the step waits for the user: dim the rest and flash
        self.dim = 0.0
        self.hide()

    def cover(self):
        """Over the whole window (the side bar and the Save buttons too), above everything in it."""
        root = self.page.app.centralWidget()
        if root is not None and self.parentWidget() is not root:
            self.setParent(root)
        self.setGeometry(self.parentWidget().rect())

    def rect_in(self, w, m=0):
        host = self.parentWidget()
        return QRect(w.mapTo(host, QPoint(0, 0)), w.size()).adjusted(-m, -m, m, m)

    def rects(self):
        return [self.rect_in(w, 5) for w in self.targets if w is not None and w.isVisible()]

    def tick(self):
        self.phase += 0.19
        if self.parentWidget().rect() != self.geometry():
            self.setGeometry(self.parentWidget().rect())
        rs = self.rects()
        goal = 1.0 if self.calling and rs else 0.0
        dim = self.dim + max(-0.2, min(0.2, goal - self.dim))
        state = (rs, self.rect_in(self.keep) if self.keep else None, dim)
        if state != self._last:
            self.dim, self._last = dim, state
            return self.update()
        area = QRegion()                    # nothing moved: only the rings need drawing again
        for r in rs:
            area += QRegion(r.adjusted(-20, -20, 20, 20)) - QRegion(r.adjusted(8, 8, -8, -8))
        self.update(area)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rs = self.rects()
        if self.dim > 0:
            shade = QPainterPath()
            shade.addRect(QRectF(self.rect()))
            for r in rs:
                hole = QPainterPath()
                hole.addRoundedRect(QRectF(r), 12, 12)
                shade -= hole
            if self.keep is not None and self.keep.isVisible():
                hole = QPainterPath()
                hole.addRoundedRect(QRectF(self.rect_in(self.keep)), 16, 16)
                shade -= hole
            p.fillPath(shade, QColor(0, 0, 0, int(self.DIM * self.dim)))
        acc = QColor(T.P['accent'])
        beat = 0.5 + 0.5 * math.sin(self.phase)
        p.setBrush(Qt.NoBrush)
        for r in rs:
            if self.calling:
                # a ring running outwards, then the edge itself flashing
                t = (self.phase / (2 * math.pi)) % 1.0
                c = QColor(acc)
                c.setAlpha(int(230 * (1 - t)))
                p.setPen(QPen(c, 4))
                g = 15 * t
                p.drawRoundedRect(QRectF(r).adjusted(-g, -g, g, g), 12 + g, 12 + g)
                p.setPen(QPen(T.mix('accent', QColor('#ffffff'), 0.75 * beat), 3 + 1.5 * beat))
            else:
                p.setPen(QPen(acc, 2))
            p.drawRoundedRect(QRectF(r), 12, 12)


def mouse_pixmap(which, size=28):
    """A mouse seen from above with the buttons a step uses lit: 'L', 'R', 'LR', 'wheel'."""
    r = 2.0
    w, h = size * 0.72, size
    pm = QPixmap(int(w * r) + 2, int(h * r) + 2)
    pm.setDevicePixelRatio(r)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    line, lit = QColor(T.P['text']), QColor(T.P['accent'])
    body = QRectF(1, 1, w - 2, h - 2)
    split = body.top() + body.height() * 0.42
    path = QPainterPath()
    path.addRoundedRect(body, w * 0.45, w * 0.45)
    p.setClipPath(path)
    if 'L' in which:
        p.fillRect(QRectF(body.left(), body.top(), body.width() / 2, split - body.top()), lit)
    if 'R' in which:
        p.fillRect(QRectF(body.center().x(), body.top(), body.width() / 2, split - body.top()), lit)
    p.setClipping(False)
    p.setPen(QPen(line, 1.3))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    p.drawLine(QPointF(body.left(), split), QPointF(body.right(), split))
    p.drawLine(QPointF(body.center().x(), body.top()), QPointF(body.center().x(), split))
    wheel = QRectF(body.center().x() - w * 0.09, body.top() + h * 0.12, w * 0.18, h * 0.2)
    p.setBrush(lit if which == 'wheel' else QColor(T.P['card']))
    p.drawRoundedRect(wheel, w * 0.09, w * 0.09)
    p.end()
    return pm


def plus():
    lab = QLabel('+')
    lab.setStyleSheet(f'color: {T.P["muted"]}; font-weight: 700;')
    return lab


def keycap(text, ui=False):
    """A keyboard key, or (ui) an on-screen button the step points at."""
    k = QLabel(text)
    if ui:
        k.setStyleSheet(f'color: {T.P["accent"]}; background: {T.P["sel"]}; border: 1px solid {T.P["accent"]}; '
                        f'border-radius: 6px; padding: 1px 7px; font-weight: 600;')
    else:
        k.setStyleSheet(f'color: {T.P["text"]}; background: {T.P["tile"]}; border: 1px solid {T.P["line2"]}; '
                        f'border-bottom: 3px solid {T.P["line2"]}; border-radius: 6px; padding: 0 7px; '
                        f'font-weight: 700;')
    k.setAlignment(Qt.AlignCenter)
    k.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    k.setMinimumHeight(24)
    k.setMinimumWidth(24)
    return k


class TourRow(QWidget):
    """One line of a step: what to press (mouse and keys) on the left, what it does on the right."""
    INPUT_W = 132

    def __init__(self, row):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        left = QWidget()
        left.setFixedWidth(self.INPUT_W)
        ll = QHBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(4)
        combo = row.get('combo', False)          # Ctrl + Z: pressed together; W A S D: any of them
        for n, k in enumerate(row.get('keys', ())):
            if n and combo:
                ll.addWidget(plus())
            ll.addWidget(keycap(k))
        for k in row.get('ui', ()):
            ll.addWidget(keycap(k, ui=True))
        if row.get('mouse'):
            if row.get('keys'):
                ll.addWidget(plus())
            m = QLabel()
            m.setPixmap(mouse_pixmap(row['mouse']))
            ll.addWidget(m)
        if row.get('act'):
            a = QLabel(row['act'])
            a.setStyleSheet(f'color: {T.P["muted"]}; font-weight: 600;')
            ll.addWidget(a)
        ll.addStretch(1)
        lay.addWidget(left)
        t = QLabel(row['text'])
        t.setWordWrap(True)
        t.setStyleSheet(f'color: {T.P["text"]}; font-size: 10.5pt;')
        lay.addWidget(t, 1)


class TourCard(QFrame):
    """The floating card: step count and status, title, one line per control, Back / Next."""

    def __init__(self, page, on_close):
        super().__init__(page)
        self.setObjectName('TourCard')
        self.setStyleSheet(f'QFrame#TourCard {{ background: {T.P["card"]}; border: 1px solid {T.P["accent"]}; '
                           f'border-radius: 16px; }}')
        lay = QVBoxLayout(self)
        lay.setSizeConstraint(QVBoxLayout.SetMinAndMaxSize)       # always exactly as tall as its contents
        strut = QWidget()                     # keeps the width while the height follows the contents
        strut.setFixedSize(400 - 32, 0)
        lay.addWidget(strut)
        lay.setContentsMargins(20, 14, 12, 16)
        lay.setSpacing(10)
        top = QHBoxLayout()
        self.badge = W.label('', 'caps')
        top.addWidget(self.badge)
        top.addSpacing(8)
        self.status = QLabel()
        top.addWidget(self.status)
        top.addStretch(1)
        top.addWidget(_close_button(on_close))
        lay.addLayout(top)
        self.title = QLabel()
        self.title.setStyleSheet(f'color: {T.P["text"]}; font-size: 13.5pt; font-weight: 700;')
        lay.addWidget(self.title)
        self.intro = QLabel()
        self.intro.setWordWrap(True)
        self.intro.setStyleSheet(f'color: {T.P["muted"]}; font-size: 10pt;')
        lay.addWidget(self.intro)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(9)
        self.rows.setContentsMargins(0, 2, 8, 2)
        lay.addLayout(self.rows)
        self.bar = QFrame()
        self.bar.setFixedHeight(4)
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 8, 0)
        self.back = W.button(i18n.tr('Back', 'button'), flat=True)
        self.next = W.button('Next', accent=True)
        for b in (self.back, self.next):
            b.setFocusPolicy(Qt.NoFocus)
        row.addWidget(self.back)
        row.addStretch(1)
        row.addWidget(self.next)
        lay.addLayout(row)
        _shadow(self)
        self.hide()

    def set_rows(self, rows):
        while self.rows.count():
            it = self.rows.takeAt(0)
            w = it.widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        for r in rows:
            self.rows.addWidget(TourRow(r))
        self.adjustSize()

    def set_intro(self, text):
        self.intro.setVisible(bool(text))
        self.intro.setText(text or '')

    def set_progress(self, n, total):
        f = n / max(1, total)
        self.bar.setStyleSheet(f'background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {T.P["accent"]}, '
                               f'stop:{f:.3f} {T.P["accent"]}, stop:{min(1, f + 0.001):.3f} {T.P["line"]}, '
                               f'stop:1 {T.P["line"]}); border-radius: 2px;')

    def set_status(self, text, done=False):
        """A small pill beside the step count: 'Try it' until the step is done, then a green tick."""
        self.status.setVisible(bool(text))
        self.status.setText(text)
        if done:
            self.status.setStyleSheet(f'color: {T.P["onaccent"]}; background: {T.P["accent"]}; border-radius: 9px; '
                                      f'padding: 1px 9px; font-weight: 700; font-size: 8.5pt;')
        else:
            self.status.setStyleSheet(f'color: {T.P["muted"]}; border: 1px solid {T.P["line2"]}; border-radius: 9px; '
                                      f'padding: 0 8px; font-weight: 600; font-size: 8.5pt;')


class Tour3D(QObject):
    """The 3D editor tour. page = the MapPage."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.spot = Spotlight(page)
        self.card = TourCard(page, self.stop)
        self.spot.keep = self.card
        self.card.back.clicked.connect(lambda: self.go(self.i - 1))
        self.card.next.clicked.connect(self._next)
        self.timer = QTimer(self, interval=60, timeout=self._tick)
        self.i, self.mode, self.base, self.done = 0, None, None, False
        self.steps = self._steps()

    # ---------- the steps ----------
    def _steps(self):
        pg = self.page

        def cam():
            v = pg.view3d
            return v.cam.goal_values() if v else None

        def turned():
            c = cam()
            return c and abs(c[1] - self.base[1]) + abs(c[2] - self.base[2]) > 0.35

        def moved():
            c = cam()
            if not c:
                return False
            t0, d0 = self.base[0], self.base[3]
            return math.dist(c[0], t0) > 3 or abs(c[3] - d0) > d0 * 0.15

        def flew():
            v = pg.view3d
            if v and v._keys:
                self.flag = True
            return getattr(self, 'flag', False) and moved()

        return [
            dict(title='Welcome to the 3D editor', intro='Every map tool works here too. Try each step, or press Next.',
                 rows=[dict(keys=['Ctrl', 'Z'], combo=True, text='Undo any edit'),
                       dict(ui=['Save'], text='Nothing changes until you save')],
                 targets=lambda: [pg.views]),
            dict(title='3D settings', intro='Click View in the bar above the map.',
                 rows=[dict(ui=['Time of day'], text='Morning to evening light'),
                       dict(ui=['Game models'], text='Show real 3D models'),
                       dict(ui=['Game files…'], text='Find them if none show'),
                       dict(ui=['Screenshot…'], text='Save a picture of the view')],
                 check=lambda: pg.view_panel.isVisible(), targets=lambda: [pg.view_btn]),
            dict(title='Turn the camera',
                 rows=[dict(mouse='wheel', act='Middle drag', text='Turn the camera, in any tool'),
                       dict(mouse='LR', act='Both + drag', text='Also turns'),
                       dict(mouse='L', act='Left drag', text='Also turns, on empty ground')],
                 check=turned, targets=lambda: [pg.views]),
            dict(title='Move and zoom',
                 rows=[dict(mouse='R', act='Right drag', text='Move the camera'),
                       dict(mouse='wheel', act='Scroll', text='Zoom in and out')],
                 check=moved, targets=lambda: [pg.views]),
            dict(title='Fly with the keyboard',
                 rows=[dict(keys=['W', 'A', 'S', 'D'], text='Fly around'),
                       dict(keys=['Q', 'E'], text='Down and up'),
                       dict(keys=['Shift'], text='Hold to go faster'),
                       dict(keys=[i18n.Raw('Home')], text='See the whole area')],
                 check=flew, targets=lambda: [pg.views], setup=lambda: pg.view3d and pg.view3d.setFocus()),
            dict(title='Look at a spot',
                 rows=[dict(mouse='L', act='Double-click', text='Fly to whatever you double-click')],
                 check=moved, targets=lambda: [pg.views]),
            dict(title='Select and move objects',
                 rows=[dict(mouse='L', act='Left click', text='Select an object'),
                       dict(mouse='L', act='Left drag', text='Move it'),
                       dict(mouse='R', act='Right click', text='Grab or copy it'),
                       dict(keys=['←', '↑', '→', '↓'], text='Move it one block'),
                       dict(keys=['Shift'], mouse='L', act='drag', text='Select many in a box')],
                 check=lambda: bool(pg.selection), targets=lambda: [pg.tool_btns['select'], pg.views],
                 setup=lambda: pg.tool != 'select' and pg.set_tool('select')),
            dict(title='Build with blocks',
                 rows=[dict(keys=['B'], text='Open Blocks, or click it on the left'),
                       dict(act='Then', text='Pick a block from the list'),
                       dict(mouse='L', act='Left click', text='Put a block on the face you click'),
                       dict(mouse='R', act='Right click', text='Remove a block'),
                       dict(keys=['Ctrl', 'Z'], combo=True, text='Undo')],
                 check=lambda: pg.tool == 'paint', targets=lambda: [pg.tool_btns['paint']] if pg.tool != 'paint' else [pg.block_grid, pg.op3d_seg]),
            dict(title='Look inside',
                 rows=[dict(ui=['Look inside'], text='Hide everything above a height'),
                       dict(ui=['One layer'], text='Build at one exact height'),
                       dict(keys=['PgUp', 'PgDn'], text='Change that height')],
                 check=lambda: pg.view_mode != 'all' or pg.pick_cut, targets=lambda: [pg.height_bar]),
            dict(title="You're ready",
                 rows=[dict(ui=['Tutorial'], text='Replay this tour any time'),
                       dict(keys=['F1'], text='See every shortcut')],
                 targets=lambda: [pg.tour_btn]),
        ]

    # ---------- running ----------
    def running(self):
        return self.mode is not None

    def offer(self):
        """First time in 3D: ask whether to take the tour."""
        self.mode = 'offer'
        c = self.card
        c.badge.setText('NEW')
        c.title.setText('New to the 3D editor?')
        c.set_intro('A one-minute tour of the controls. Try each one as you go.')
        c.set_rows([])
        c.set_status('')
        c.bar.hide()
        c.back.setText('Not now')
        c.back.show()
        c.next.setText('Start tour')
        self.spot.targets, self.spot.calling = [], False
        self._show()

    def start(self):
        self.mode = 'tour'
        self.card.bar.show()
        self.go(0)

    def go(self, i):
        if self.mode == 'offer':        # "Not now"
            return self.stop()
        self.i = max(0, min(i, len(self.steps) - 1))
        st = self.steps[self.i]
        if st.get('setup'):
            st['setup']()
        v = self.page.view3d
        self.base = v.cam.goal_values() if v else None
        self.flag, self.done = False, False
        c = self.card
        c.badge.setText(f'STEP {self.i + 1} OF {len(self.steps)}')
        c.title.setText(st['title'])
        c.set_intro(st.get('intro'))
        c.set_rows(st['rows'])
        c.set_status('Try it' if st.get('check') else '')
        c.set_progress(self.i + 1, len(self.steps))
        c.back.setText(i18n.tr('Back', 'button'))
        c.back.setVisible(self.i > 0)
        last = self.i == len(self.steps) - 1
        c.next.setText('Finish' if last else 'Next')
        self.spot.targets = st['targets']() if st.get('targets') else []
        self.spot.calling = bool(st.get('check'))
        self._show()

    def _next(self):
        if self.mode == 'offer':
            return self.start()
        if self.i >= len(self.steps) - 1:
            return self.stop()
        self.go(self.i + 1)

    def _show(self):
        self.card.adjustSize()
        self.card.show()
        self.spot.cover()
        self.spot.show()
        self.page.hint.hide()          # the card says what to do; the hint line would sit under it
        self.place()
        self.timer.start()
        v = self.page.view3d
        if v:
            v.setFocus()

    def stop(self):
        self.mode = None
        self.timer.stop()
        self.spot.dim, self.spot.calling = 0.0, False
        self.card.hide()
        self.spot.hide()
        self.page.hint.show()

    def _tick(self):
        if not self.page.mode3d:
            return self.stop()
        if not self.page.isVisible():
            return self.spot.hide()         # another page of the editor: the tour waits
        self.spot.show()
        st = self.steps[self.i] if self.mode == 'tour' else {}
        chk = st.get('check')
        if chk and not self.done and self.base is not None:
            try:
                ok = chk()
            except Exception:
                ok = False
            if ok:
                self.done = True
                self.card.set_status('✓  Done', True)
                self.spot.calling = False
                self.spot.targets = st['targets']()      # what to use next (the block list once Blocks is open)
        self.place()
        self.spot.tick()

    def place(self):
        """The card in the map's bottom-left corner, above the edge of the view."""
        pg, c = self.page, self.card
        host = pg.views
        tl = host.mapTo(pg, QPoint(0, 0))
        c.adjustSize()
        c.move(tl.x() + 14, tl.y() + host.height() - c.height() - 14)
        self.spot.cover()
        c.raise_()
        self.spot.raise_()
