"""Bag page: the bag grid with drag and drop, the full item list (once its own Item Catalog page) and what to do
with the chosen item."""
import json, os, sys
from PySide6.QtCore import QByteArray, QMimeData, QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal, QEvent
from PySide6.QtGui import QColor, QDrag, QFont, QFontMetrics, QIcon, QPainter, QPen, QPixmap, QKeySequence
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QSizePolicy,
                               QSpinBox, QToolTip, QVBoxLayout, QWidget, QInputDialog)

import pokopia_items as pi
import pokopia_save as ps
from gui import i18n, theme as T
from gui import widgets as W
from gui.items import ITEM_MIME, SLOT_MIME, ItemBrowser, drag_pixmap, item_tooltip
from gui.pages.base import Page

HERE = (os.path.join(os.path.expanduser('~'), 'Documents') if getattr(sys, 'frozen', False)  # presets default folder
        else os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
COLS = 10
ROWS = ps.INV_MAIN // COLS
BAR = ps.INV_COUNT - ps.INV_MAIN


class BagGrid(QWidget):
    """The 120 main slots plus the 10-slot second bar, painted. Selection, keyboard, drag and drop."""
    selection_changed = Signal()

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.app = page.app
        self.sel, self.anchor = set(), None
        self.hover = self.drop = None
        self.press = None          # (slot or None, QPoint, modifiers)
        self.band = None           # rubber band QRect
        self.clip = []             # copied (item, count, paint)
        self.tile, self.gap, self.x0, self.y0 = 54, 6, 0, 0
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(COLS * 44 + 20, (ROWS + 1) * 44 + 90)

    @property
    def c(self):
        return self.app.save.common if self.app.save else None

    # ---------- geometry ----------
    HEAD, BARHEAD = 26, 40

    def resizeEvent(self, e):
        w, h = self.width(), self.height()
        gap = 6
        t_w = (w - 8 - gap * (COLS - 1)) / COLS
        t_h = (h - self.HEAD - self.BARHEAD - 6 - gap * ROWS) / (ROWS + 1)
        t = int(max(38, min(t_w, t_h, 86)))
        self.tile, self.gap = t, gap
        total_w = COLS * t + (COLS - 1) * gap
        self.x0 = (w - total_w) / 2
        self.y0 = self.HEAD
        super().resizeEvent(e)

    def rect_of(self, i):
        step = self.tile + self.gap
        if i < ps.INV_MAIN:
            return QRectF(self.x0 + (i % COLS) * step, self.y0 + (i // COLS) * step, self.tile, self.tile)
        k = i - ps.INV_MAIN
        y = self.y0 + ROWS * step - self.gap + self.BARHEAD
        return QRectF(self.x0 + k * step, y, self.tile, self.tile)

    def slot_at(self, pos):
        for i in range(ps.INV_COUNT):
            if self.rect_of(i).contains(QPointF(pos)):
                return i
        return None

    # ---------- painting ----------
    def paintEvent(self, e):
        c = self.c
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if not c:
            return
        filled_main = sum(1 for i in range(ps.INV_MAIN) if c.get_slot(i)[0])
        filled_bar = sum(1 for i in range(ps.INV_MAIN, ps.INV_COUNT) if c.get_slot(i)[0])
        cap = T.font(8, QFont.Bold)
        p.setFont(cap)
        p.setPen(T.c('muted'))
        p.drawText(QRectF(self.x0, 0, 400, self.HEAD - 6), Qt.AlignLeft | Qt.AlignVCenter,
                   f'MAIN BAG   ·   {filled_main} / {ps.INV_MAIN}')
        bar_y = self.rect_of(ps.INV_MAIN).y()
        p.drawText(QRectF(self.x0, bar_y - self.BARHEAD + 8, 400, self.BARHEAD - 12), Qt.AlignLeft | Qt.AlignVCenter,
                   f'SECOND BAR   ·   {filled_bar} / {BAR}')
        # divider
        p.setPen(QPen(T.c('line'), 1))
        mid = bar_y - self.BARHEAD + 4
        p.drawLine(QPointF(self.x0 + 150, mid + (self.BARHEAD - 12) / 2 + 4),
                   QPointF(self.x0 + COLS * (self.tile + self.gap) - self.gap, mid + (self.BARHEAD - 12) / 2 + 4))
        rad = self.tile * 0.2
        icon = round(self.tile * 0.72)
        badge_f = T.font(8 if self.tile < 56 else 8.5, QFont.Bold)
        fm = QFontMetrics(badge_f)
        for i in range(ps.INV_COUNT):
            r = self.rect_of(i)
            iid, cnt, raw = c.get_slot(i)
            on, hov, drop = i in self.sel, i == self.hover, i == self.drop
            bar = i >= ps.INV_MAIN
            if drop:
                bg = T.mix('sel', 'accent', 0.25)
            elif on:
                bg = T.c('sel')
            elif hov:
                bg = T.c('tilehi')
            elif iid:
                bg = T.c('tilefill')
            else:
                bg = T.mix('tile', 'sky', 0.07) if bar else T.c('tile')
            p.setBrush(bg)
            if drop:
                p.setPen(QPen(T.c('accent'), 2, Qt.DashLine))
            elif on:
                p.setPen(QPen(T.c('selline'), 2))
            else:
                p.setPen(QPen(T.c('line2') if iid else T.c('line'), 1))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
            if not iid:
                continue
            pm = self.app.assets.item(iid, icon)
            p.drawPixmap(QPointF(r.center().x() - icon / 2, r.center().y() - icon / 2 - self.tile * 0.04), pm)
            t = str(cnt)
            bw = fm.horizontalAdvance(t) + 9
            br = QRectF(r.right() - bw - 3, r.bottom() - 17, bw, 15)
            p.setBrush(T.c('badge', 225))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(br, 7.5, 7.5)
            p.setFont(badge_f)
            p.setPen(T.c('warn') if cnt >= 255 else T.c('text'))
            p.drawText(br, Qt.AlignCenter, t)
            if raw & ps.PAINT_BITS:
                d = max(5.0, self.tile * 0.11)
                paint_dot(p, r.left() + d + 4, r.top() + d + 4, d, ps.unpack_paint(raw))
        if self.band:
            p.setBrush(T.c('accent', 35))
            p.setPen(QPen(T.c('accent'), 1))
            p.drawRect(QRectF(self.band))

    # ---------- tooltips ----------
    def event(self, e):
        if e.type() == QEvent.ToolTip and self.c:
            i = self.slot_at(e.position().toPoint() if hasattr(e, 'position') else e.pos())
            if i is None:
                QToolTip.hideText()
                return True
            iid, cnt, raw = self.c.get_slot(i)
            where = f'Slot {i}' if i < ps.INV_MAIN else f'Second bar {i - ps.INV_MAIN + 1} (slot {i})'
            if iid:
                paint = ps.describe_paint(ps.unpack_paint(raw))
                extra = f'<b>×{cnt}</b>  ·  {where}' + (f'<br>Painted: <b>{paint}</b>' if paint else '')
                QToolTip.showText(e.globalPos(), item_tooltip(iid, None, extra), self)
            else:
                QToolTip.showText(e.globalPos(), f'{where}: empty', self)
            return True
        return super().event(e)

    # ---------- mouse ----------
    def mousePressEvent(self, e):
        self.setFocus()
        if e.button() == Qt.RightButton:
            return
        if e.button() != Qt.LeftButton:
            return
        i = self.slot_at(e.position().toPoint())
        mods = e.modifiers()
        self.press = (i, e.position().toPoint(), mods)
        if i is None:
            if not mods & (Qt.ControlModifier | Qt.ShiftModifier):
                self.sel = set()
            self.band = QRect(e.position().toPoint(), QSize(0, 0))
        elif mods & Qt.ControlModifier:
            self.sel ^= {i}
            self.anchor = i
        elif mods & Qt.ShiftModifier and self.anchor is not None:
            a, b = sorted((self.anchor, i))
            self.sel = set(range(a, b + 1))
        elif i not in self.sel:
            self.sel, self.anchor = {i}, i
        self.changed()

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if self.band is not None and self.press:
            self.band = QRect(self.press[1], pos).normalized()
            base = set(self.sel) if self.press[2] & (Qt.ControlModifier | Qt.ShiftModifier) else set()
            hit = {i for i in range(ps.INV_COUNT) if QRectF(self.band).intersects(self.rect_of(i))}
            self.sel = base | hit
            self.changed()
            return
        if self.press and self.press[0] is not None and e.buttons() & Qt.LeftButton and \
                (pos - self.press[1]).manhattanLength() >= QApplication.startDragDistance():
            src = self.press[0]
            self.press = None
            if self.c and self.c.get_slot(src)[0]:
                self.start_drag(src)
            return
        h = self.slot_at(pos)
        if h != self.hover:
            self.hover = h
            self.update()

    def mouseReleaseEvent(self, e):
        if self.band is not None:
            self.band = None
            self.update()
        elif self.press and self.press[0] is not None and not self.press[2] & (Qt.ControlModifier | Qt.ShiftModifier):
            i = self.press[0]
            if len(self.sel) > 1 and i in self.sel:
                self.sel, self.anchor = {i}, i
                self.changed()
        self.press = None

    def mouseDoubleClickEvent(self, e):
        i = self.slot_at(e.position().toPoint())
        if i is not None:
            self.page.put([i])

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def contextMenuEvent(self, e):
        i = self.slot_at(e.pos())
        if i is None or not self.c:
            return
        if i not in self.sel:
            self.sel, self.anchor = {i}, i
            self.changed()
        self.page.slot_menu(e.globalPos())

    def changed(self):
        self.update()
        self.selection_changed.emit()

    # ---------- drag source ----------
    def start_drag(self, src):
        iid, cnt, _ = self.c.get_slot(src)
        sel = sorted(self.sel) if src in self.sel else [src]
        md = QMimeData()
        md.setData(SLOT_MIME, QByteArray(f'{src};{",".join(map(str, sel))}'.encode()))
        drag = QDrag(self)
        drag.setMimeData(md)
        drag.setPixmap(drag_pixmap(self.app.assets, iid, cnt, 52))
        drag.setHotSpot(QPoint(26, 26))
        drag.exec(Qt.MoveAction | Qt.CopyAction, Qt.MoveAction)
        self.drop = None
        self.update()

    # ---------- drop target ----------
    def dragEnterEvent(self, e):
        md = e.mimeData()
        if md.hasFormat(ITEM_MIME) or md.hasFormat(SLOT_MIME):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        md = e.mimeData()
        i = self.slot_at(e.position().toPoint())
        if i != self.drop:
            self.drop = i
            self.update()
        if i is None:
            e.ignore()
            return
        if md.hasFormat(SLOT_MIME):
            e.setDropAction(Qt.CopyAction if e.modifiers() & Qt.ControlModifier else Qt.MoveAction)
            e.accept()
        else:
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self.drop = None
        self.update()

    def dropEvent(self, e):
        md = e.mimeData()
        i = self.slot_at(e.position().toPoint())
        self.drop = None
        self.update()
        if i is None:
            return e.ignore()
        if md.hasFormat(ITEM_MIME):
            item = int(bytes(md.data(ITEM_MIME)).decode())
            e.acceptProposedAction()
            self.page.drop_item(item, i)
        elif md.hasFormat(SLOT_MIME):
            src = int(bytes(md.data(SLOT_MIME)).decode().split(';')[0])
            copy = bool(e.modifiers() & Qt.ControlModifier)
            e.setDropAction(Qt.CopyAction if copy else Qt.MoveAction)
            e.accept()
            self.page.drop_slot(src, i, copy)
        self.setFocus()

    # ---------- keyboard ----------
    def keyPressEvent(self, e):
        k, mods = e.key(), e.modifiers()
        moves = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -COLS, Qt.Key_Down: COLS}
        if k in moves:
            cur = self.anchor if self.anchor is not None else 0
            if self.sel and self.anchor is None:
                cur = min(self.sel)
            nxt = cur + moves[k]
            if cur >= ps.INV_MAIN and k == Qt.Key_Up:
                nxt = ps.INV_MAIN - COLS + (cur - ps.INV_MAIN)
            elif cur >= ps.INV_MAIN - COLS and cur < ps.INV_MAIN and k == Qt.Key_Down:
                nxt = ps.INV_MAIN + (cur % COLS)
            nxt = max(0, min(ps.INV_COUNT - 1, nxt))
            if mods & Qt.ShiftModifier and self.sel:
                self.sel.add(nxt)
            else:
                self.sel = {nxt}
            self.anchor = nxt
            self.changed()
        elif k in (Qt.Key_Delete, Qt.Key_Backspace):
            self.page.clear()
        elif k in (Qt.Key_Return, Qt.Key_Enter):
            self.page.put()
        elif k in (Qt.Key_Plus, Qt.Key_Equal):
            self.page.nudge(+1)
        elif k == Qt.Key_Minus:
            self.page.nudge(-1)
        elif e.matches(QKeySequence.SelectAll):
            self.page.select_filled()
        elif e.matches(QKeySequence.Copy):
            self.copy()
        elif e.matches(QKeySequence.Paste):
            self.page.paste(self.clip)
        elif k == Qt.Key_Escape:
            self.sel = set()
            self.changed()
        else:
            super().keyPressEvent(e)

    def copy(self):
        if not self.c:
            return
        self.clip = [self.c.get_slot(s)[:2] + (self.c.get_paint(s),) for s in sorted(self.sel) if self.c.get_slot(s)[0]]
        if self.clip:
            self.app.toast(f'Copied {len(self.clip)} slot{"s" if len(self.clip) != 1 else ""}. Select a slot and press Ctrl+V.', 'info')


class AmountBox(QWidget):
    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(5)
        self.spin = QSpinBox()
        self.spin.setRange(1, 255)
        self.spin.setValue(1)
        self.spin.setMinimumWidth(70)
        lay.addWidget(self.spin)
        for n in (1, 10, 50, 99, 255):
            b = W.chip(str(n), checkable=False, slot=lambda n=n: self.spin.setValue(n))
            lay.addWidget(b)
        lay.addStretch(1)

    def value(self):
        return self.spin.value()


def paintable(item_id):
    """Items the game lets you dye (the dye symbol in the bag), from the game's own tables."""
    return bool(item_id) and pi.dyeable(item_id)


def paint_dot(p, x, y, r, paint):
    """Draw the slot's colours as a small round badge (one colour, or a pie of up to three)."""
    cols = [v for v in paint if v]
    if not cols:
        return
    p.setPen(QPen(T.c('badge', 230), 1.5))
    rect = QRectF(x - r, y - r, 2 * r, 2 * r)
    if len(cols) == 1:
        a = cols[0]
        p.setBrush(QColor(ps.PAINT_COLORS[a][1]) if a in ps.PAINT_COLORS else T.c('accent'))
        p.drawEllipse(rect)
        return
    span = 360 * 16 // len(cols)
    for k, v in enumerate(cols):
        p.setBrush(QColor(ps.PAINT_COLORS[v][1]) if v in ps.PAINT_COLORS else T.c('accent'))
        p.drawPie(rect, 90 * 16 - k * span, -span)


def swatch_icon(v, size=14):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(T.c('line2'), 1))
    if v:
        p.setBrush(QColor(ps.PAINT_COLORS[v][1]) if v in ps.PAINT_COLORS else T.c('accent'))
    else:
        p.setBrush(Qt.NoBrush)
    p.drawEllipse(QRectF(1, 1, size - 2, size - 2))
    if not v:
        p.drawLine(QPointF(size - 4, 4), QPointF(4, size - 4))
    p.end()
    return QIcon(pm)


class PaintPicker(QWidget):
    """'Own colour' plus the 18 paint colours, as clickable swatches."""
    changed = Signal(int)
    SIZE, GAP = 18, 4

    def __init__(self):
        super().__init__()
        self.value, self.hover = 0, None
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.per_row = 19
        self.setFixedHeight(self.SIZE + 6)
        self.setMinimumWidth(self.per_row * (self.SIZE + self.GAP) + 4)

    def options(self):
        return [0] + list(ps.PAINT_COLORS)

    def rect_of(self, k):
        step = self.SIZE + self.GAP
        return QRectF(2 + (k % self.per_row) * step, 2 + (k // self.per_row) * step, self.SIZE, self.SIZE)

    def at(self, pos):
        for k, v in enumerate(self.options()):
            if self.rect_of(k).adjusted(-2, -2, 2, 2).contains(QPointF(pos)):
                return v
        return None

    def set_value(self, v):
        if v != self.value:
            self.value = v
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.3)
        for k, v in enumerate(self.options()):
            r = self.rect_of(k)
            on = v == self.value
            if v:
                p.setBrush(QColor(ps.PAINT_COLORS[v][1]))
                p.setPen(QPen(T.c('line2'), 1))
                p.drawEllipse(r.adjusted(1, 1, -1, -1))
            else:  # own colour: an empty ring with a slash
                p.setBrush(T.c('tile'))
                p.setPen(QPen(T.c('muted'), 1.2))
                p.drawEllipse(r.adjusted(1, 1, -1, -1))
                p.drawLine(r.topRight() + QPointF(-4, 4), r.bottomLeft() + QPointF(4, -4))
            if on or v == self.hover:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(T.c('selline') if on else T.c('line2'), 2))
                p.drawEllipse(r.adjusted(-1.5, -1.5, 1.5, 1.5))

    def mouseMoveEvent(self, e):
        v = self.at(e.position().toPoint())
        if v != self.hover:
            self.hover = v
            self.update()
            if v is not None:
                QToolTip.showText(e.globalPosition().toPoint(),
                                  'Own colour (no paint)' if not v else ps.PAINT_COLORS[v][0].capitalize(), self)

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mousePressEvent(self, e):
        v = self.at(e.position().toPoint())
        if v is not None and e.button() == Qt.LeftButton and self.isEnabled():
            self.set_value(v)
            self.changed.emit(v)


def parts_text(n):
    """'1 paint part', '3 paint parts', or the note for an item whose parts are not known."""
    if n is None:
        return 'Paint parts not known'
    return f'{n} paint part{"s" if n != 1 else ""}'


def mask_paint(paint, n):
    """Keep only the colours an item with n paint parts has (None = not known: keep all three)."""
    n = 3 if n is None else n
    return tuple(v if k < n else 0 for k, v in enumerate(paint))


class PaintBox(QWidget):
    """The colours to paint with, one per paint part. The part chips show only the parts the item has; 'All parts'
    puts one colour on every part (how most items are painted)."""
    changed = Signal()
    ALL = -1

    def __init__(self):
        super().__init__()
        self.vals = [0, 0, 0]
        self.focus = self.ALL
        self.n = None                  # paint parts of the item in view; None = not known / several items
        self.dyeable = True
        self.many = True               # no single item in view: show all three parts
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.chips = []
        row = QHBoxLayout()
        row.setSpacing(5)
        for k, text in ((self.ALL, 'All parts'), (0, 'Part 1'), (1, 'Part 2'), (2, 'Part 3')):
            c = W.chip(text)
            c.setIconSize(QSize(12, 12))
            c.clicked.connect(lambda _=False, k=k: self.set_focus(k))
            row.addWidget(c)
            self.chips.append((k, c))
        self.chip_row = QWidget()
        self.chip_row.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        self.info = W.label('', 'small')
        lay.addLayout(W.hbox(self.chip_row, self.info, None, spacing=10))
        self.picker = PaintPicker()
        self.picker.changed.connect(self.pick_colour)
        lay.addWidget(self.picker)
        self.show_state()

    # what the item can take
    def set_item(self, item, many=False):
        """Fit the box to an item (its number of paint parts); many = several different items."""
        self.dyeable = bool(many or not item or paintable(item))
        self.many = many or not item
        self.n = None if self.many else (pi.paint_parts(item) or None)
        if self.n is not None and self.focus >= self.n:
            self.focus = self.ALL
        self.show_state()

    def parts(self):
        return 3 if self.n is None else self.n

    # values
    def value(self):
        return mask_paint(self.vals, self.n)

    def for_item(self, item):
        """The colours to give an item: the box's colours, cut to the item's own parts."""
        return mask_paint(self.vals, pi.paint_parts(item) if paintable(item) else 0)

    def set_value(self, paint):
        self.vals = list(paint)
        self.show_state()

    def set_all(self, v):
        self.vals = [v if k < self.parts() else 0 for k in range(3)]
        self.show_state()

    def set_focus(self, k):
        self.focus = k
        self.show_state()

    def pick_colour(self, v):
        if self.focus == self.ALL or self.parts() == 1:
            self.vals = [v if k < self.parts() else 0 for k in range(3)]
        else:
            self.vals[self.focus] = v
        self.show_state()
        self.changed.emit()

    # view
    def show_state(self):
        n = self.parts()
        multi = n > 1
        self.chip_row.setVisible(self.dyeable and multi)
        self.picker.setEnabled(self.dyeable)
        for k, c in self.chips:
            c.setVisible(k < n)
            c.setChecked(k == self.focus)
            if k >= 0:
                c.setIcon(swatch_icon(self.vals[k], 12))
                c.setToolTip(f'Part {k + 1}: {colour_name(self.vals[k])}')
            else:
                c.setToolTip('One colour on every part')
        vals = self.vals[:n]
        if self.focus == self.ALL or not multi:
            cur = vals[0] if len(set(vals)) == 1 else None
        else:
            cur = self.vals[self.focus]
        self.picker.set_value(cur if self.dyeable else None)
        if not self.dyeable:
            text = 'Can’t be dyed'
        elif self.many:
            text = 'Per item: only its own parts'
        elif self.n is None:
            text = 'Parts not known for this item'
        else:
            text = parts_text(self.n)
        if self.dyeable and any(vals):
            text += '  ·  ' + ('all ' + colour_name(vals[0]) if multi and len(set(vals)) == 1
                               else ' / '.join(colour_name(v) for v in vals))
        self.info.setText(text)


def colour_name(v):
    return 'own colour' if not v else ps.paint_name(v)


class BagPage(Page):
    title, nav, glyph = 'Bag', 'Bag', T.G['bag']
    subtitle = 'Drag items into your bag  ·  Drag slots to swap them'

    def build(self):
        self._shown_slot = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        # left: the bag
        bagc = W.Card('Your bag', None, T.G['bag'], padding=14)
        self.count_pill = W.Pill('')
        bagc.actions.addWidget(self.count_pill)
        more = W.button('Bag tools', T.G['more'], small=True)
        m = QMenu(more)
        m.addAction(T.glyph_icon(T.G['sort']), 'Sort by item ID', lambda: self.app.do('Sort bag by ID', lambda: self.c.sort_main()))
        m.addAction(T.glyph_icon(T.G['sort']), 'Sort A–Z', lambda: self.app.do('Sort bag by name', lambda: self.c.sort_main(i18n.sort_key)))
        m.addSeparator()
        m.addAction(T.glyph_icon(T.G['check']), 'Select all filled slots', self.select_filled)
        m.addAction(T.glyph_icon(T.G['add']), 'All stacks to the chosen amount', self.fill_all)
        m.addSeparator()
        m.addAction(T.glyph_icon(T.G['save']), 'Save bag preset…', self.save_preset)
        m.addAction(T.glyph_icon(T.G['open']), 'Load bag preset…', self.load_preset)
        more.setMenu(m)
        bagc.actions.addWidget(more)
        self.grid = BagGrid(self)
        self.grid.selection_changed.connect(self.show_selection)
        bagc.body.addWidget(self.grid, 1)
        tip = W.label('Click, Ctrl- or Shift-click to select · drag to swap · right-click for more · F1: shortcuts',
                      'small', wrap=True)
        tip.setToolTip(W.bullet_text(['Click, Ctrl-, Shift-click or drag on empty space: select',
                                      'Drag onto a slot: swap  ·  hold Ctrl: copy', 'Drag onto the item list: remove',
                                      'Del: clear  ·  + / -: amount  ·  Ctrl+C / Ctrl+V: copy slots']))
        bagc.body.addWidget(tip)
        self.bagc = bagc
        lay.addWidget(bagc)
        # right: every item (what used to be the Item Catalog page), then what to do with the chosen one
        right = QVBoxLayout()
        right.setSpacing(12)
        right.setContentsMargins(0, 0, 0, 0)
        brc = W.Card('Items', None, T.G['grid'], padding=14)
        self.browser = ItemBrowser(self.app, compact=True, icon_size=50, one_row=True)
        self.browser.picked.connect(self.picked)
        self.browser.activated.connect(lambda i: self.put())
        self.browser.view.slots_dropped.connect(self.clear_slots)
        brc.body.addWidget(self.browser, 1)
        right.addWidget(brc, 1)
        act = W.Card(padding=14, spacing=8)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.sel_icon = QLabel()
        self.sel_icon.setFixedSize(56, 56)
        self.sel_icon.setAlignment(Qt.AlignCenter)
        self.sel_icon.setStyleSheet(f'background: {T.P["tile"]}; border: 1px solid {T.P["line"]}; border-radius: 12px;')
        row.addWidget(self.sel_icon, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.sel_title = W.label('', 'h3')
        self.sel_sub = W.label('', 'small', wrap=True)
        col.addWidget(self.sel_title)
        col.addWidget(self.sel_sub)
        row.addLayout(col, 1)
        act.body.addLayout(row)
        act.body.addWidget(W.hline())
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        grid.addWidget(W.label('AMOUNT', 'caps'), 0, 0, Qt.AlignVCenter)
        self.amount = AmountBox()
        grid.addWidget(self.amount, 0, 1)
        grid.addWidget(W.label('COLOR', 'caps'), 1, 0, Qt.AlignTop)
        self.paint = PaintBox()
        self.paint.changed.connect(self.paint_changed)
        grid.addWidget(self.paint, 1, 1)
        grid.setColumnStretch(1, 1)
        act.body.addLayout(grid)
        self.b_put = W.button('Put in selected', T.G['add'], self.put, accent=True,
                              tip='Put the item into the selected slots (or the first empty one)  ·  '
                                  'Double-click an item: same')
        self.b_paint = W.button('Paint', T.G['edit'], self.paint_selected,
                                tip='Colour the selected slots; item and amount stay')
        act.body.addLayout(W.hbox(self.b_put,
                                  W.button('Add to bag', T.G['bag'], self.add, tip='Into the first empty slot'),
                                  None,
                                  W.button('Set amount', T.G['edit'], self.set_count,
                                           tip='Give the selected slots the chosen amount, keeping their items'),
                                  self.b_paint,
                                  W.button('Clear', T.G['delete'], self.clear, danger=True, tip='Empty the selected slots')))
        right.addWidget(act)
        lay.addLayout(right, 1)

    def resizeEvent(self, e):
        """The bag card is as wide as its grid needs at this height, so the item list gets the rest."""
        super().resizeEvent(e)
        g, h = self.grid, self.height()
        avail = h - 28 - 44 - 30 - 12                      # card padding, title row, the tip line, spacing
        t = (avail - g.HEAD - g.BARHEAD - 6 - 6 * ROWS) / (ROWS + 1)
        t = int(max(38, min(t, 64)))
        w = COLS * t + (COLS - 1) * 6 + 8 + 30
        w = min(w, max(420, self.width() - 520))            # leave the item list at least ~500 px
        self.bagc.setFixedWidth(w)

    def save_changed(self):
        self.grid.sel = set()
        self.browser.save_changed()

    def focus_search(self):
        self.browser.focus_search()

    def refresh(self):
        c = self.c
        if not c:
            return
        n = len(c.filled_slots())
        self.count_pill.set(f'{n} / {ps.INV_COUNT} filled')
        self.grid.update()
        self.show_selection()

    @property
    def pick(self):
        return self.browser.current_id()

    def picked(self, i):
        self.update_put_label()
        if not self.grid.sel:
            self.show_selection()

    def chosen_paint(self, item):
        """The colour picked in the COLOR box, or no paint for items that cannot take it."""
        return self.paint.for_item(item)

    def update_put_label(self):
        i = self.pick
        if not i:
            return self.b_put.setText('Put in selected')
        p = ps.describe_paint(self.chosen_paint(i))
        text = f'Put {p + " " if p and "/" not in p else ""}{ps.item_name(i)}'
        self.b_put.setText(text if len(text) < 28 else 'Put in selected')

    def paint_changed(self):
        self.update_put_label()
        i = self.pick
        if i and any(self.paint.value()) and not paintable(i) and not self.grid.sel:
            self.app.toast(f'{ps.item_name(i)} can’t be dyed in the game.', 'info')

    def show_selection(self):
        c, sel = self.c, sorted(self.grid.sel)
        if not c:
            return
        if len(sel) != 1:
            self._shown_slot = None        # a slot chosen again later loads its colours again
        if not sel:
            i = self.pick
            if i:
                self.sel_icon.setPixmap(self.app.assets.item(i, 48))
                self.sel_title.setText(ps.item_name(i))
                size = pi.placeable(i)
                have = [s_ for s_ in c.filled_slots() if c.get_slot(s_)[0] == i]
                facts = [f'ID {i}', pi.CAT_LABEL[pi.category(i)],
                         f'{size[0]} × {size[2]} blocks, {size[1]} high' if size else 'not placeable',
                         'in your catalog' if c.catalog_state(i) else 'not in your catalog yet']
                if have:
                    facts.append(f'{sum(c.get_slot(s_)[1] for s_ in have)} in your bag')
                self.sel_sub.setText(' · '.join(facts) + '\n'
                                     + (f'Dyeable · {parts_text(pi.paint_parts(i) or None).lower()}' if paintable(i)
                                        else 'Can’t be dyed'))
                self.paint.set_item(i)
            else:
                self.sel_icon.setPixmap(T.glyph_pixmap(T.G['bag'], 26, T.P['faint']))
                self.sel_title.setText('Nothing selected')
                self.sel_sub.setText('Click a slot in the bag, or pick an item above and drag it into the bag.')
                self.paint.set_item(None)
            return
        if len(sel) == 1:
            s = sel[0]
            iid, cnt, raw = c.get_slot(s)
            where = f'Slot {s}' if s < ps.INV_MAIN else f'Second bar {s - ps.INV_MAIN + 1}'
            if iid:
                paint = ps.unpack_paint(raw)
                p = ps.describe_paint(paint)
                self.sel_icon.setPixmap(self.app.assets.item(iid, 48))
                self.sel_title.setText(f'{ps.item_name(iid)}  ×{cnt}')
                n = pi.paint_parts(iid) or None
                self.sel_sub.setText(f'{where} · Item ID {iid} · {pi.CAT_LABEL[pi.category(iid)]}'
                                     + (f'\nDyed {p} · {parts_text(n).lower()}' if p and paintable(iid)
                                        else f'\nDyeable · own colour · {parts_text(n).lower()}' if paintable(iid)
                                        else '\nCan’t be dyed'))
                self.paint.set_item(iid)
                if paintable(iid) and self._shown_slot != (s, raw):
                    self.paint.set_value(paint)            # the slot's own colours, ready to change
                self._shown_slot = (s, raw)
            else:
                self.sel_icon.setPixmap(T.glyph_pixmap(T.G['add'], 24, T.P['faint']))
                self._shown_slot = None
                self.sel_title.setText(f'{where}: empty')
                self.sel_sub.setText('Drag an item here, or choose one above and press Put.')
                self.paint.set_item(self.pick)
        else:
            filled = [s for s in sel if c.get_slot(s)[0]]
            self.sel_icon.setPixmap(T.glyph_pixmap(T.G['check'], 26, T.P['accent']))
            self.sel_title.setText(f'{len(sel)} slots selected')
            self.sel_sub.setText(f'{len(filled)} filled, {len(sel) - len(filled)} empty  ·  Put fills them all')
            kinds = {c.get_slot(s)[0] for s in filled}
            if len(kinds) == 1:
                self.paint.set_item(next(iter(kinds)))
            else:
                self.paint.set_item(self.pick if not kinds else None, many=len(kinds) > 1)

    # ---------- actions ----------
    def _n(self, n):
        return f'{n} slot{"s" if n != 1 else ""}'

    def put(self, slots=None):
        if not self.app.need():
            return
        item = self.pick
        if not item:
            return self.app.toast('Choose an item in the list first.', 'err')
        sel = sorted(slots if slots is not None else self.grid.sel)
        if not sel:
            return self.add()
        n = self.amount.value()
        paint = self.chosen_paint(item)
        self.app.do(f'{self._label(item, paint)} ×{n} into {self._n(len(sel))}',
                    lambda: [self.c.set_slot(s, item, n, paint) for s in sel])

    def _label(self, item, paint):
        p = ps.describe_paint(paint)
        return f'{ps.item_name(item)} ({p})' if p else ps.item_name(item)

    def add(self):
        if not self.app.need():
            return
        item = self.pick
        if not item:
            return self.app.toast('Choose an item in the list first.', 'err')
        box = []
        n = self.amount.value()
        paint = self.chosen_paint(item)
        if self.app.do(f'Add {self._label(item, paint)} ×{n}', lambda: box.append(self.c.add_item(item, n, paint))) and box:
            self.grid.sel, self.grid.anchor = {box[0]}, box[0]
            self.grid.changed()

    def paint_selected(self):
        c = self.c
        sel = [s for s in sorted(self.grid.sel) if c and c.get_slot(s)[0]]
        if not sel:
            return self.app.toast('Select at least one filled slot.', 'err')
        ok = [s for s in sel if paintable(c.get_slot(s)[0])]
        if not ok:
            return self.app.toast('None of the selected items can be dyed.', 'err')
        new = {s: self.paint.for_item(c.get_slot(s)[0]) for s in ok}
        p = ps.describe_paint(new[ok[0]]) or 'own colour'
        self.app.do(f'Paint {self._n(len(ok))} {p}', lambda: [c.set_paint(s, *new[s]) for s in ok])
        if len(ok) < len(sel):
            self.app.toast(f'Skipped {self._n(len(sel) - len(ok))} with items that can’t be dyed.', 'info')

    def drop_item(self, item, slot):
        c = self.c
        n = self.amount.value()
        paint = self.chosen_paint(item)
        name = self._label(item, paint)
        if slot in self.grid.sel and len(self.grid.sel) > 1:
            sel = sorted(self.grid.sel)
            self.app.do(f'{name} ×{n} into {self._n(len(sel))}', lambda: [c.set_slot(s, item, n, paint) for s in sel])
            return
        iid, cnt, _ = c.get_slot(slot)
        if iid == item and c.get_paint(slot) == paint:
            total = min(255, cnt + n)
            if total == cnt:
                return self.app.toast(f'{name} is already a full stack (255).', 'info')
            self.app.do(f'{name} stack {cnt} → {total}', lambda: c.set_count(slot, total))
        else:
            self.app.do(f'{name} ×{n} into slot {slot}', lambda: c.set_slot(slot, item, n, paint))
        self.grid.sel, self.grid.anchor = {slot}, slot
        self.grid.changed()

    def drop_slot(self, src, dst, copy):
        if src == dst:
            return
        c = self.c
        if copy:
            iid, cnt, _ = c.get_slot(src)
            paint = c.get_paint(src)
            self.app.do(f'Copy slot {src} to {dst}', lambda: c.set_slot(dst, iid, cnt, paint))
        else:
            self.app.do(f'Swap slots {src} and {dst}', lambda: c.swap_slots(src, dst))
        self.grid.sel, self.grid.anchor = {dst}, dst
        self.grid.changed()

    def clear_slots(self, slots):
        c = self.c
        slots = [s for s in slots if c and c.get_slot(s)[0]]
        if slots:
            self.app.do(f'Remove {self._n(len(slots))} from the bag', lambda: [c.set_slot(s, 0, 0) for s in slots])
            self.grid.sel = set()
            self.grid.changed()

    def clear(self):
        self.clear_slots(sorted(self.grid.sel))

    def set_count(self, n=None):
        sel = [s for s in sorted(self.grid.sel) if self.c and self.c.get_slot(s)[0]]
        if not sel:
            return self.app.toast('Select at least one filled slot.', 'err')
        n = self.amount.value() if n is None else n
        self.app.do(f'Amount {n} for {self._n(len(sel))}', lambda: [self.c.set_count(s, n) for s in sel])

    def nudge(self, d):
        c = self.c
        sel = [s for s in sorted(self.grid.sel) if c and c.get_slot(s)[0]]
        if not sel:
            return
        new = {s: max(1, min(255, c.get_slot(s)[1] + d)) for s in sel}
        if all(new[s] == c.get_slot(s)[1] for s in sel):
            return
        self.app.do(f'Amount {"+" if d > 0 else "−"}1 for {self._n(len(sel))}', lambda: [c.set_count(s, new[s]) for s in sel])

    def fill_all(self):
        if not self.app.need():
            return
        n = self.amount.value()
        self.app.do(f'All stacks to {n}', lambda: [self.c.set_count(s, n) for s in self.c.filled_slots()])

    def select_filled(self):
        if self.c:
            self.grid.sel = set(self.c.filled_slots())
            self.grid.changed()

    def duplicate(self):
        sel = [s for s in sorted(self.grid.sel) if self.c.get_slot(s)[0]]
        if sel:
            self.app.do(f'Copy {self._n(len(sel))} into empty slots',
                        lambda: [self.c.add_item(*self.c.get_slot(s)[:2], self.c.get_paint(s)) for s in sel])

    def paste(self, clip):
        if not clip or not self.app.need():
            return
        start = min(self.grid.sel) if self.grid.sel else self.c.first_empty()
        if start is None:
            return self.app.toast('Select where to paste first.', 'err')
        dst = list(range(start, min(ps.INV_COUNT, start + len(clip))))

        def go():
            for s, (iid, cnt, paint) in zip(dst, clip):
                self.c.set_slot(s, iid, cnt, paint)
        self.app.do(f'Paste {self._n(len(dst))} at slot {start}', go)
        self.grid.sel = set(dst)
        self.grid.changed()

    def slot_menu(self, pos):
        m = QMenu(self)
        item = self.pick
        sel = sorted(self.grid.sel)
        filled = [s for s in sel if self.c.get_slot(s)[0]]
        a = m.addAction(T.glyph_icon(T.G['add']), f'Put {ps.item_name(item)} here' if item else 'Put chosen item here', self.put)
        a.setEnabled(bool(item))
        m.addAction(T.glyph_icon(T.G['edit']), f'Set amount to {self.amount.value()}', self.set_count).setEnabled(bool(filled))
        m.addAction('Full stack (255)', lambda: self.set_count(255)).setEnabled(bool(filled))
        pm = m.addMenu(T.glyph_icon(T.G['edit']), 'Paint')
        pm.setEnabled(any(paintable(self.c.get_slot(s)[0]) for s in filled))
        for v in [0] + list(ps.PAINT_COLORS):
            pm.addAction(swatch_icon(v), ps.PAINT_COLORS[v][0].capitalize() if v else 'Own colour (remove paint)',
                         lambda v=v: (self.paint.set_all(v), self.paint_selected()))
        m.addAction(T.glyph_icon(T.G['copy']), 'Copy into empty slots', self.duplicate).setEnabled(bool(filled))
        m.addAction('Copy (Ctrl+C)', self.grid.copy).setEnabled(bool(filled))
        m.addAction('Paste (Ctrl+V)', lambda: self.paste(self.grid.clip)).setEnabled(bool(self.grid.clip))
        if len(filled) == 1:
            iid = self.c.get_slot(filled[0])[0]
            m.addAction(T.glyph_icon(T.G['search']), 'Show in item list', lambda: self.browser.select(iid))
        m.addSeparator()
        m.addAction(T.glyph_icon(T.G['check']), 'Select all filled slots', self.select_filled)
        m.addAction(T.glyph_icon(T.G['delete'], 'danger'), 'Clear', self.clear).setEnabled(bool(filled))
        m.exec(pos)

    def save_preset(self):
        if not self.app.need():
            return
        f, _ = QFileDialog.getSaveFileName(self, 'Save bag preset', os.path.join(HERE, 'bag_preset.json'), 'Bag preset (*.json)')
        if f:
            with open(f, 'w', encoding='utf-8') as fh:
                json.dump(self.c.export_bag(), fh, indent=1, ensure_ascii=False)
            self.app.toast(f'Preset saved: {f}')

    def load_preset(self):
        if not self.app.need():
            return
        f, _ = QFileDialog.getOpenFileName(self, 'Load bag preset', HERE, 'Bag preset (*.json)')
        if not f:
            return
        try:
            with open(f, encoding='utf-8') as fh:
                entries = json.load(fh)
        except Exception as ex:
            return self.app.toast(f'Cannot read preset: {ex}', 'err')
        self.app.do(f'Load bag preset ({len(entries)} items)', lambda: self.c.import_bag(entries))
