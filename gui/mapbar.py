"""Parts of the Island Map's frame: the tool strip's buttons, the drop-down panels of the bar above the map (View,
Island), the catalogue tabs of Place objects, and the Replace blocks window."""
import html
import time

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QLabel, QListWidgetItem, QScrollArea, QToolButton, QToolTip,
                               QVBoxLayout, QWidget)

import pokopia_island as pi
import pokopia_items as pit
import pokopia_save as ps
from gui import i18n, theme as T
from gui import widgets as W
from gui.dialogs import Dialog


class StripButton(QToolButton):
    """A tool: its picture with its name under it, and its key in the corner."""

    def __init__(self, icon, name, key, tip):
        super().__init__()
        self.key = key
        self.setText(name)
        self.setIcon(icon)
        self.setIconSize(QSize(24, 24))
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tip)
        self.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.setFixedSize(66, 54)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setFont(T.font(7.5, QFont.Bold))
        c = QColor(T.P['onaccent'] if self.isChecked() else T.P['muted'])
        p.setPen(c)
        p.drawText(QRect(0, 3, self.width() - 7, 14), Qt.AlignRight | Qt.AlignTop, self.key)


def strip_style():
    return (f'QToolButton {{ border: none; border-radius: 10px; padding: 4px 0 3px 0; background: transparent; '
            f'color: {T.P["text"]}; font-size: 8.5pt; font-weight: 600; }}'
            f'QToolButton:hover {{ background: {T.P["tilehi"]}; }}'
            f'QToolButton:checked {{ background: {T.P["accent"]}; color: {T.P["onaccent"]}; }}')


class Popover(QFrame):
    """A panel that drops down from a button and closes on a click elsewhere."""

    def __init__(self, button, width=320):
        super().__init__(button.window(), Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.button, self._closed = button, 0.0
        self.setAttribute(Qt.WA_TranslucentBackground)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.card = QFrame()
        self.card.setObjectName('Popover')
        self.card.setStyleSheet(f'QFrame#Popover {{ background: {T.P["card"]}; border: 1px solid {T.P["line2"]}; '
                                f'border-radius: 12px; }}')
        outer.addWidget(self.card)
        cl = QVBoxLayout(self.card)
        cl.setContentsMargins(4, 8, 2, 8)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        cl.addWidget(self.area)
        inner = QWidget()
        inner.setObjectName('PageInner')
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(12, 4, 12, 4)
        self.body.setSpacing(7)
        self.area.setWidget(inner)
        self.inner = inner
        self.setFixedWidth(width)
        button.clicked.connect(self.toggle)

    def toggle(self):
        # the click on the button that closed the panel must not open it again
        if not self.isVisible() and time.monotonic() - self._closed > 0.25:
            self.open()

    def fit(self):
        """As tall as its contents, up to the bottom of the screen."""
        self.inner.adjustSize()
        at = self.button.mapToGlobal(QPoint(self.button.width(), self.button.height() + 6))
        scr = self.button.screen().availableGeometry()
        h = min(self.body.sizeHint().height() + 20, scr.bottom() - at.y() - 8)
        self.setFixedHeight(max(120, h))
        self.move(max(scr.left() + 4, at.x() - self.width()), at.y())

    def open(self):
        self.fit()
        self.show()

    def hideEvent(self, e):
        self._closed = time.monotonic()
        super().hideEvent(e)


class CatalogueTabs(QWidget):
    """The game's catalogue categories as small item pictures; a click shows one category. 0 = all of them."""
    changed = Signal(int)
    COLS, CELL = 7, 36
    # an item most people know per category (the first one with a picture if the save's game does not have it)
    FACE = {4: 'wooden stool', 11: 'Pikachu doll', 19: 'beach parasol', 13: 'lantern', 5: 'sash window', 8: 'stone brick wall',
            14: 'leaf house kit', 12: 'windmill', 10: 'pointy tree', 15: 'fresh carrot', 16: 'lumber', 17: 'diploma',
            6: 'letter'}

    def __init__(self, assets):
        super().__init__()
        self.assets, self.value, self.hover, self.cats = assets, 0, None, [(0, 'All', None, 0)]
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

    def set_items(self, items):
        """items: item ids that can be placed. Categories with none of them are left out."""
        by = {}
        for i in items:
            by.setdefault(pit.catalogue_category(i), []).append(i)
        self.cats = [(0, 'All', None, len(items))]
        for k, name in pit.CATALOGUE:
            if k in by:
                face = next((i for i in by[k] if ps.item_name(i) == self.FACE.get(k)), None) or \
                    next((i for i in by[k] if pit.has_icon(i)), by[k][0])
                self.cats.append((k, name, face, len(by[k])))
        rows = -(-len(self.cats) // self.COLS)
        self.setFixedHeight(rows * self.CELL)
        self.update()

    def set_value(self, k):
        self.value = k
        self.update()

    def name(self):
        return next(((n, c) for k, n, _, c in self.cats if k == self.value), ('All', 0))

    def rect_of(self, n):
        w = self.width() / self.COLS
        return QRectF(n % self.COLS * w + 1, n // self.COLS * self.CELL + 1, w - 2, self.CELL - 2)

    def at(self, pos):
        return next((n for n in range(len(self.cats)) if self.rect_of(n).contains(pos)), None)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for n, (k, name, face, _) in enumerate(self.cats):
            r = self.rect_of(n)
            on = k == self.value
            p.setPen(QPen(QColor(T.P['accent']), 1.4) if on else Qt.NoPen)
            p.setBrush(QColor(T.P['sel'] if on else T.P['tilehi'] if n == self.hover else T.P['tile']))
            p.drawRoundedRect(r, 8, 8)
            pm = self.assets.item(face, 26) if face else T.glyph_pixmap(T.G['grid'], 18, T.P['accent' if on else 'muted'])
            sz = pm.deviceIndependentSize()
            p.drawPixmap(QRectF(r.center().x() - sz.width() / 2, r.center().y() - sz.height() / 2, sz.width(), sz.height()),
                         pm, QRectF(pm.rect()))

    def mouseMoveEvent(self, e):
        n = self.at(e.position())
        if n != self.hover:
            self.hover = n
            self.update()
            if n is None:
                QToolTip.hideText()
            else:
                QToolTip.showText(e.globalPosition().toPoint(), f'{self.cats[n][1]}  ·  {self.cats[n][3]:,}', self)

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mousePressEvent(self, e):
        n = self.at(e.position())
        if n is not None:
            self.set_value(self.cats[n][0])
            self.changed.emit(self.value)


def tip_html(name, where, colour=None):
    """The box by the pointer: name, height and place, and the colour as (name, '#rrggbb' or None)."""
    x, y, z = where
    out = [f'<b>{html.escape(name)}</b>',
           f'<span style="color:#a9b8c8;">Height</span> <b>{y}</b>'
           f'<span style="color:#a9b8c8;"> &nbsp;X {x} &nbsp;Z {z}</span>']
    if colour:
        dot = f'<span style="color:{colour[1]};">⬤</span>' if colour[1] else '<span style="color:#a9b8c8;">◯</span>'
        out.append(f'{dot} {html.escape(colour[0])}')
    return '<br>'.join(out)


class ReplaceDialog(Dialog):
    """Turn every block of one kind into another: pick both, and where."""

    def __init__(self, page, src=None, dst=None):
        from gui.pages.map import IconGrid
        super().__init__(page.app, 'Replace blocks', 760, 620)
        self.page, self.isl = page, page.isl()
        zone = page.replace_zone()
        self.zones = self.isl.zones
        self.chunks = zone.chunks
        self.src, self.dst, self.n = src, dst, 0
        self.counts = self.isl.block_counts(self.chunks)
        self.lay.addWidget(W.label('Replace blocks', 'h2'))
        head = QGridLayout()
        head.setHorizontalSpacing(16)
        self.side = {}
        for c, (key, cap) in enumerate((('src', 'REPLACE'), ('dst', 'WITH'))):
            head.addWidget(W.label(cap, 'caps'), 0, c)
            ic = QLabel()
            ic.setFixedSize(40, 40)
            name = W.label('Pick a block', 'h3')
            head.addLayout(W.hbox(ic, name, None), 1, c)
            q = W.SearchField('Search blocks')
            grid = IconGrid(36)
            q.textChanged.connect(lambda _='', k=key: self.fill(k))
            grid.currentItemChanged.connect(lambda it, _=None, k=key: self.pick(k, it))
            head.addWidget(q, 2, c)
            head.addWidget(grid, 3, c)
            head.setColumnStretch(c, 1)
            self.side[key] = (ic, name, q, grid)
        self.lay.addLayout(head, 1)
        # which sub area: the one in view (the default), one of the others, or all of them, each with its count
        self.scope = QComboBox()
        for z in self.zones:
            self.scope.addItem(z.title, z.chunks)
        if len(self.zones) > 1:
            self.scope.addItem('All sub areas', None)
        self.scope.setCurrentIndex(self.zones.index(zone) if zone in self.zones else 0)
        self.scope.setEnabled(len(self.zones) > 1)
        self.scope.setToolTip('The sub area to change. The count after each name is how many blocks would change there.')
        self.scope.currentIndexChanged.connect(lambda _: self.scope_changed())
        self.where = QComboBox()
        self.where.addItem('Everywhere in it', {})
        self.where.addItem('Only on the surface', dict(surface=True))
        if page.sel_box:
            x0, z0, x1, z1 = page.sel_box
            ys = page.sel_ys
            self.where.addItem(f'Only in the selected area ({x1 - x0 + 1} × {z1 - z0 + 1}'
                               + (f', Y {ys[0]} to {ys[1]})' if ys else ')'),
                               dict(box=page.sel_box, **(dict(y0=ys[0], y1=ys[1]) if ys else {})))
        if page.view_mode == 'layer':
            self.where.addItem(f'Only at Y {page.view_y}', dict(y0=page.view_y, y1=page.view_y))
            self.where.setCurrentIndex(self.where.count() - 1)
        self.where.currentIndexChanged.connect(lambda _: self.recount())
        self.info = W.label('', 'muted')
        self.lay.addLayout(W.hbox(W.label('Sub Area'), self.scope, W.label('Where'), self.where, None, self.info))
        self.b_go = W.button('Replace', T.G['swap'], self.go, accent=True)
        self.lay.addLayout(W.hbox(W.bullets(['Painted blocks keep their colour', 'One Undo takes it all back']), None,
                                  W.button('Cancel', slot=self.reject), self.b_go))
        self.fill('src')
        self.fill('dst')
        self.recount()

    def rows(self, key):
        """[(block id, item, note)]: what is on the island (most first), or everything the paint tool offers."""
        kinds = {b: it for b, it, _ in pi.paintable_blocks()}
        if key == 'src':
            return [(b, kinds[b], f'{n:,} here') for b, n in self.counts.most_common()
                    if b in kinds and self.isl.cls_table[b] == pi.C_SOLID]
        return [(b, it, '') for b, it, _ in sorted(pi.paintable_blocks(), key=lambda t: (t[2], i18n.sort_key(ps.item_name(t[1]))))
                if self.page.knows('item', it) and self.isl.cls_table[b] == pi.C_SOLID]

    def fill(self, key):
        _, _, q, grid = self.side[key]
        text, want = q.text().strip().lower(), getattr(self, key)
        grid.blockSignals(True)
        grid.clear()
        sel = None
        for b, item, note in self.rows(key):
            name = ps.item_name(item)
            if text and text not in i18n.hay(name):
                continue
            it = QListWidgetItem(QIcon(self.app.assets.item(item, 36)), '')
            it.setData(Qt.UserRole, b)
            it.setToolTip(f'{name}\n{note}' if note else name)
            grid.addItem(it)
            if b == want:
                sel = it
        if sel:
            grid.setCurrentItem(sel)
            grid.scrollToItem(sel)
        grid.blockSignals(False)
        self.show_pick(key)

    def pick(self, key, it):
        if it:
            setattr(self, key, it.data(Qt.UserRole))
            self.show_pick(key)
            self.recount()

    def show_pick(self, key):
        ic, name, _, _ = self.side[key]
        b = getattr(self, key)
        if b is not None:
            ic.setPixmap(self.app.assets.item(pi.block_item(b), 40))
            name.setText(pi.block_name(b))

    def args(self):
        return dict(self.where.currentData() or {}, chunks=self.chunks)

    def scope_changed(self):
        self.chunks = self.scope.currentData()
        self.counts = self.isl.block_counts(self.chunks)
        self.fill('src')
        self.recount()

    def recount(self):
        where = self.where.currentData() or {}
        per = [self.isl.count_replace(self.src, **where, chunks=z.chunks) if self.src is not None else 0
               for z in self.zones]
        for i, (z, k) in enumerate(zip(self.zones, per)):
            self.scope.setItemText(i, f'{z.title}  ({k:,})' if self.src is not None else z.title)
        if len(self.zones) > 1:
            self.scope.setItemText(len(self.zones), f'All sub areas  ({sum(per):,})' if self.src is not None
                                   else 'All sub areas')
        self.n = self.isl.count_replace(self.src, **self.args()) if self.src is not None else 0
        ok = self.n > 0 and self.dst is not None and self.dst != self.src
        self.b_go.setEnabled(ok)
        self.info.setText('Pick the block to replace' if self.src is None else 'Pick the new block' if self.dst is None
                          else 'Pick two different blocks' if self.dst == self.src
                          else f'{self.n:,} block{"s" if self.n != 1 else ""} will change' if self.n else 'None there')

    def go(self):
        self.accept()
        self.page.replace_all(self.src, self.dst, self.args())
