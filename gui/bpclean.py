"""Clean up a blueprint: drop the parts a copy took by mistake (a neighbour's fence, stray grass, buried blocks).

The blueprint is drawn from the top, the front or the side, with the items' own pictures on the objects. A click takes
away the nearest thing under the pointer, a drag takes away everything in the box, and Shift + drag keeps only what is
in it. Parts taken away stay faintly in view, and a right click puts one back. The lists on the right turn whole kinds
and whole heights on and off (hovering a row shows where those parts are). The wheel zooms, a middle or right drag
pans. The result is cut down to what is left: the dashed outline shows the size it will have.
"""
from collections import Counter

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QHBoxLayout, QInputDialog, QListWidget, QListWidgetItem,
                               QVBoxLayout, QWidget)

import pokopia_blueprint as pbp
import pokopia_island as pi
import pokopia_save as ps
from gui import theme as T
from gui import widgets as W
from gui.dialogs import Dialog

VIEWS = (('top', 'Top'), ('front', 'Front'), ('side', 'Side'))


def obj_key(o):
    return ('obj', o['item'] or -o['var'])


def block_key(c):
    return ('block', c & pi.ID_MASK)


class _State:
    """The blueprint's parts and which are kept: taken away one by one (gone), by kind (off_kinds) or by height
    (off_heights; an object counts at the height it stands on)."""

    def __init__(self, bp):
        self.bp = bp
        self.parts = []             # (kind 'obj' / 'block', index, (x0, y0, z0, x1, y1, z1), group key, y)
        for i, o in enumerate(bp.objects):
            _, w, h, dp = pi.part_size(o['var'])
            x0, z0, x1, z1 = pi.box_of(o['x'], o['z'], o['dir'], w, dp)
            self.parts.append(('obj', i, (x0, o['y'], z0, x1, o['y'] + max(1, h) - 1, z1), obj_key(o), o['y']))
        for i, (x, y, z, c) in enumerate(bp.blocks):
            self.parts.append(('block', i, (x, y, z, x, y, z), block_key(c), y))
        self.gone, self.off_kinds, self.off_heights = set(), set(), set()
        self.undo = []
        self.version = 0

    def snapshot(self):
        self.undo.append((set(self.gone), set(self.off_kinds), set(self.off_heights)))
        del self.undo[:-200]

    def changed(self):
        self.version += 1

    def back(self):
        if not self.undo:
            return False
        self.gone, self.off_kinds, self.off_heights = self.undo.pop()
        self.changed()
        return True

    def kept(self, p):
        return (p[0], p[1]) not in self.gone and p[3] not in self.off_kinds and p[4] not in self.off_heights

    def kept_parts(self):
        return [p for p in self.parts if self.kept(p)]

    def bounds(self, parts=None):
        """(x0, y0, z0, x1, y1, z1) around the parts (default: all of them), or None."""
        parts = self.parts if parts is None else parts
        if not parts:
            return None
        bs = [p[2] for p in parts]
        return (min(b[0] for b in bs), min(b[1] for b in bs), min(b[2] for b in bs),
                max(b[3] for b in bs), max(b[4] for b in bs), max(b[5] for b in bs))

    def result(self, name):
        """A new Blueprint of what is kept, cut down to it (None if nothing is left)."""
        kept = self.kept_parts()
        if not kept:
            return None
        x0, _, z0, x1, _, z1 = self.bounds(kept)
        objs = [dict(self.bp.objects[i], x=self.bp.objects[i]['x'] - x0, z=self.bp.objects[i]['z'] - z0)
                for k, i, *_ in kept if k == 'obj']
        blocks = [(x - x0, y, z - z0, c) for k, i, *_ in kept if k == 'block' for x, y, z, c in (self.bp.blocks[i],)]
        return pbp.Blueprint(name, x1 - x0 + 1, z1 - z0 + 1, objs, blocks, self.bp.source, self.bp.created)

    def name(self, p):
        if p[0] == 'obj':
            o = self.bp.objects[p[1]]
            return ps.item_name(o['item']) if o['item'] else 'Object'
        return pi.block_name(self.bp.blocks[p[1]][3] & pi.ID_MASK)


class Canvas(QWidget):
    """The view of the blueprint. Emits changed after an edit, hovered with text for the line under it."""
    changed = Signal()
    hovered = Signal(str)

    def __init__(self, st, assets):
        super().__init__()
        self.st, self.assets = st, assets
        self.view, self.zoom, self.pan = 'top', 1.0, QPointF(0, 0)
        self.hover, self.drag, self.pan_from, self.highlight = None, None, None, None
        self.show_gone = True
        self._cache, self._cache_key = None, None
        self.all = st.bounds() or (0, 0, 0, 0, 0, 0)
        # front and side views: one row per height in use, a run of empty heights folded into one gap row
        used = set()
        for q in st.parts:
            used.update(range(q[2][1], q[2][4] + 1))
        self.row_of, self.gaps, r = {}, [], 0
        prev = None
        for y in sorted(used, reverse=True):
            if prev is not None and prev - y > 2:
                self.gaps.append(r)
                r += 1
            elif prev is not None and prev - y == 2:
                r += 1
            self.row_of[y] = r
            r += 1
            prev = y
        self.rows = max(1, r)
        self.setMouseTracking(True)
        self.setMinimumSize(440, 420)
        self.setFocusPolicy(Qt.StrongFocus)

    # ---------- geometry ----------
    def extent(self):
        """(columns, rows) of the current view."""
        x0, y0, z0, x1, y1, z1 = self.all
        return {'top': (x1 - x0 + 1, z1 - z0 + 1), 'front': (x1 - x0 + 1, self.rows),
                'side': (z1 - z0 + 1, self.rows)}[self.view]

    def rect_of(self, b):
        """(u0, v0, u1, v1, depth) of a box in the current view, in cells; a larger depth is nearer the eye."""
        x0, y0, z0, x1, y1, z1 = b
        ax0, ay0, az0, ax1, ay1, az1 = self.all
        if self.view == 'top':
            return x0 - ax0, z0 - az0, x1 - ax0 + 1, z1 - az0 + 1, y1
        v0, v1 = self.row_of.get(y1, 0), self.row_of.get(y0, 0) + 1
        if self.view == 'front':
            return x0 - ax0, v0, x1 - ax0 + 1, v1, z1
        return az1 - z1, v0, az1 - z0 + 1, v1, x1

    def geom(self):
        cols, rows = self.extent()
        fit = max(0.5, min((self.width() - 24) / cols, (self.height() - 24) / rows))
        cell = fit * self.zoom
        return cell, (self.width() - cols * cell) / 2 + self.pan.x(), (self.height() - rows * cell) / 2 + self.pan.y()

    def to_cells(self, pos):
        cell, ox, oy = self.geom()
        return (pos.x() - ox) / cell, (pos.y() - oy) / cell

    def screen_rect(self, r, cell, ox, oy):
        return QRectF(ox + r[0] * cell, oy + r[1] * cell, (r[2] - r[0]) * cell, (r[3] - r[1]) * cell)

    def part_at(self, pos, gone=False):
        """The nearest kept part under the pointer (gone: the nearest one taken away one by one)."""
        u, v = self.to_cells(pos)
        best, depth = None, None
        for p in self.st.parts:
            if gone != ((p[0], p[1]) in self.st.gone) or (not gone and not self.st.kept(p)):
                continue
            r = self.rect_of(p[2])
            if r[0] <= u < r[2] and r[1] <= v < r[3] and (depth is None or r[4] > depth):
                best, depth = p, r[4]
        return best

    # ---------- drawing ----------
    def color(self, p):
        from gui.maprender import look, paint_rgb
        L = look()
        if p[0] == 'block':
            return QColor(*L.color(self.st.bp.blocks[p[1]][3] & pi.ID_MASK))
        o = self.st.bp.objects[p[1]]
        c = (paint_rgb(o['extra'] & 0xFF) if pi.dyeable(o['item']) else None) or \
            (L.item_color(o['item']) if o['item'] else (176, 166, 150))
        return QColor(*c)

    def base(self):
        """The parts drawn once into a picture (redrawn when the parts, the view or its size change)."""
        cell, ox, oy = self.geom()
        key = (self.st.version, self.view, self.width(), self.height(), round(cell, 3), round(ox, 1), round(oy, 1),
               self.show_gone, T.NAME)
        if self._cache_key == key:
            return self._cache
        dpr = self.devicePixelRatioF()
        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        cols, rows = self.extent()
        paper = QRectF(ox, oy, cols * cell, rows * cell)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#1d4f86'))
        p.drawRoundedRect(paper.adjusted(-8, -8, 8, 8), 10, 10)
        if cell >= 5:
            p.setPen(QPen(QColor(255, 255, 255, 28), 0))
            for i in range(cols + 1):
                p.drawLine(QPointF(ox + i * cell, oy), QPointF(ox + i * cell, oy + rows * cell))
            for j in range(rows + 1):
                p.drawLine(QPointF(ox, oy + j * cell), QPointF(ox + cols * cell, oy + j * cell))
        if self.view != 'top':
            # heights skipped (nothing there), and the ground line the build stood on
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(10, 25, 45, 150))
            for g in self.gaps:
                p.drawRect(QRectF(ox, oy + g * cell, cols * cell, cell))
            if 0 in self.row_of:
                gy = oy + (self.row_of[0] + 1) * cell
                p.setPen(QPen(QColor(255, 255, 255, 120), 1.2, Qt.DashLine))
                p.drawLine(QPointF(ox - 6, gy), QPointF(ox + cols * cell + 6, gy))
        st = self.st
        clip = QRectF(0, 0, self.width(), self.height())
        drawn = []
        for q in st.parts:
            kept = st.kept(q)
            if not kept and not (self.show_gone and (q[0], q[1]) in st.gone):
                continue
            r = self.rect_of(q[2])
            sr = self.screen_rect(r, cell, ox, oy)
            if sr.intersects(clip):
                drawn.append((r[4], q[0] == 'obj', kept, q, sr))
        drawn.sort(key=lambda t: (t[0], t[1]))
        edge = QPen(QColor(255, 255, 255, 200), 1.0)
        shade = 1.0 if self.view == 'top' else 0.86
        for _, is_obj, kept, q, sr in drawn:
            if not kept:
                p.setPen(QPen(QColor(255, 255, 255, 55), 1, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(sr.adjusted(1, 1, -1, -1))
                continue
            c = self.color(q)
            if not is_obj and shade != 1.0:
                c = c.darker(int(100 / shade))
            p.setPen(edge if is_obj and cell >= 4 else Qt.NoPen)
            p.setBrush(c)
            p.drawRect(sr.adjusted(0.5, 0.5, -0.5, -0.5) if is_obj else sr)
            if is_obj and min(sr.width(), sr.height()) >= 14:
                item = st.bp.objects[q[1]]['item']
                side = int(min(sr.width(), sr.height()) * 0.86)
                pic = self.assets.item(item, min(96, side)) if item else None
                if pic is not None:
                    sz = pic.deviceIndependentSize()
                    k = min(side / max(1, sz.width()), side / max(1, sz.height()))
                    w, h = sz.width() * k, sz.height() * k
                    p.setRenderHint(QPainter.SmoothPixmapTransform)
                    p.drawPixmap(QRectF(sr.center().x() - w / 2, sr.center().y() - h / 2, w, h), pic, QRectF(pic.rect()))
        p.end()
        self._cache, self._cache_key = pm, key
        return pm

    def paintEvent(self, e):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.base())
        cell, ox, oy = self.geom()
        p.setRenderHint(QPainter.Antialiasing)
        st = self.st
        # the size the result will have
        kept = st.kept_parts()
        if kept and len(kept) < len(st.parts):
            r = self.rect_of(st.bounds(kept))
            p.setPen(QPen(QColor(T.P['accent']), 1.6, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(self.screen_rect(r, cell, ox, oy).adjusted(-2, -2, 2, 2))
        # the parts of a hovered row of the lists
        if self.highlight:
            p.setPen(QPen(QColor(T.P['gold']), 2))
            p.setBrush(QColor(255, 210, 80, 70))
            for q in st.parts:
                if self.highlight(q) and st.kept(q):
                    p.drawRect(self.screen_rect(self.rect_of(q[2]), cell, ox, oy))
        if self.hover and not self.drag:
            q, gone = self.hover
            col = QColor(T.P['accent'] if gone else T.P['danger'])
            p.setPen(QPen(col, 2))
            col.setAlpha(60)
            p.setBrush(col)
            p.drawRect(self.screen_rect(self.rect_of(q[2]), cell, ox, oy))
        if self.drag and self.drag[1] is not None:
            (au, av), (bu, bv), keep = self.drag
            col = QColor(T.P['accent'] if keep else T.P['danger'])
            p.setPen(QPen(col, 2, Qt.DashLine))
            col.setAlpha(45)
            p.setBrush(col)
            p.drawRect(QRectF(QPointF(ox + min(au, bu) * cell, oy + min(av, bv) * cell),
                              QPointF(ox + max(au, bu) * cell, oy + max(av, bv) * cell)))
        p.end()

    # ---------- hover ----------
    def describe(self, q, gone):
        x0, y0, z0, x1, y1, z1 = q[2]
        where = f'Y {y0}' if y0 == y1 else f'Y {y0} to {y1}'
        return f'{self.st.name(q)}  ·  {where}  ·  ' + ('right-click: put it back' if gone else 'click: take it away')

    def set_hover(self, pos):
        q = self.part_at(pos) if pos is not None else None
        h = (q, False) if q else None
        if not h and pos is not None and self.show_gone:
            g = self.part_at(pos, gone=True)
            h = (g, True) if g else None
        if h != self.hover:
            self.hover = h
            self.hovered.emit(self.describe(*h) if h else '')
            self.update()

    # ---------- mouse ----------
    def wheelEvent(self, e):
        steps = e.angleDelta().y() / 120
        if not steps:
            return
        pos = e.position()
        before = self.to_cells(pos)
        self.zoom = max(1.0, min(40.0, self.zoom * 1.2 ** steps))
        if self.zoom == 1.0:
            self.pan = QPointF(0, 0)
        else:
            cell, ox, oy = self.geom()
            # keep the cell under the pointer where it was
            self.pan += QPointF(pos.x() - (ox + before[0] * cell), pos.y() - (oy + before[1] * cell))
        self.set_hover(pos)
        self.update()

    def fit(self):
        self.zoom, self.pan = 1.0, QPointF(0, 0)
        self.update()

    def mousePressEvent(self, e):
        pos = e.position()
        if e.button() in (Qt.MiddleButton, Qt.RightButton):
            self.pan_from = (pos, self.pan, e.button(), False)
            return
        if e.button() == Qt.LeftButton:
            self.drag = (self.to_cells(pos), None, bool(e.modifiers() & Qt.ShiftModifier))

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self.pan_from:
            p0, pan0, btn, moved = self.pan_from
            if moved or (pos - p0).manhattanLength() > 4:
                self.pan_from = (p0, pan0, btn, True)
                self.pan = pan0 + (pos - p0)
                self.update()
            return
        if self.drag:
            a = self.drag[0]
            b = self.to_cells(pos)
            cell = self.geom()[0]
            if self.drag[1] is not None or abs(b[0] - a[0]) * cell + abs(b[1] - a[1]) * cell > 5:
                self.drag = (a, b, self.drag[2])
                self.update()
            return
        self.set_hover(pos)

    def leaveEvent(self, e):
        self.set_hover(None)

    def mouseReleaseEvent(self, e):
        pos = e.position()
        st = self.st
        if self.pan_from:
            _, _, btn, moved = self.pan_from
            self.pan_from = None
            if btn == Qt.RightButton and not moved:
                g = self.part_at(pos, gone=True) if self.show_gone else None
                if g:
                    st.snapshot()
                    st.gone.discard((g[0], g[1]))
                    self.edited(pos)
            return
        d, self.drag = self.drag, None
        if not d:
            return
        if d[1] is None:
            q = self.part_at(pos)
            if q:
                st.snapshot()
                st.gone.add((q[0], q[1]))
                self.edited(pos)
            return
        (au, av), (bu, bv), keep = d
        u0, u1, v0, v1 = min(au, bu), max(au, bu), min(av, bv), max(av, bv)
        st.snapshot()
        for q in st.kept_parts():
            r = self.rect_of(q[2])
            inside = u0 <= r[0] and r[2] <= u1 and v0 <= r[1] and r[3] <= v1
            touches = r[0] < u1 and u0 < r[2] and r[1] < v1 and v0 < r[3]
            if (keep and not inside) or (not keep and touches):
                st.gone.add((q[0], q[1]))
        self.edited(pos)

    def edited(self, pos):
        self.st.changed()
        self.hover = None
        self.set_hover(pos)
        self.update()
        self.changed.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Home, Qt.Key_0):
            return self.fit()
        super().keyPressEvent(e)


class BlueprintCleaner(Dialog):
    """The cleanup window. After exec(), self.saved is the Blueprint written (or kept as the copy), else None."""

    def __init__(self, page, bp, is_clip):
        super().__init__(page.app, 'Clean up blueprint', 1080, 760)
        self.page, self.bp, self.is_clip, self.saved = page, bp, is_clip, None
        self.st = _State(bp)
        self.lay.addWidget(W.label(f'Clean up: {bp.name}', 'h2'))
        body = QHBoxLayout()
        body.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(8)
        # view switch and fit
        self.view_btns = {}
        grp = QButtonGroup(self)
        grp.setExclusive(True)
        row = []
        for k, text in VIEWS:
            b = W.chip(text)
            b.setToolTip({'top': 'Look down on it', 'front': 'Look at it from the front: heights show',
                          'side': 'Look at it from the side'}[k])
            b.clicked.connect(lambda _=False, k=k: self.set_view(k))
            grp.addButton(b)
            self.view_btns[k] = b
            row.append(b)
        self.view_btns['top'].setChecked(True)
        self.gone_check = QCheckBox('Show what is taken away')
        self.gone_check.setChecked(True)
        self.gone_check.setToolTip('Parts taken away one by one show as dashed outlines; right-click one to put it back')
        self.gone_check.toggled.connect(self.set_show_gone)
        left.addLayout(W.hbox(*row, None, self.gone_check,
                              W.button('Fit', slot=lambda: self.canvas.fit(), small=True, tip='Whole blueprint (Home)')))
        self.canvas = Canvas(self.st, self.app.assets)
        self.canvas.changed.connect(self.refresh)
        self.canvas.hovered.connect(self.show_hover)
        left.addWidget(self.canvas, 1)
        self.hover_lbl = W.label('', 'small')
        self.hover_lbl.setMinimumHeight(18)
        left.addWidget(self.hover_lbl)
        left.addWidget(W.label('Click: take away  ·  Drag: take away a box  ·  Shift-drag: keep only the box  ·  '
                               'Right-click: put back  ·  Wheel: zoom  ·  Right or middle drag: move  ·  Ctrl+Z: undo',
                               'muted', wrap=True))
        body.addLayout(left, 3)
        side = QVBoxLayout()
        side.setSpacing(6)
        side.addWidget(W.label('PARTS', 'caps'))
        self.kinds = self._list()
        self.kinds.itemChanged.connect(self.kind_toggled)
        side.addWidget(self.kinds, 3)
        side.addWidget(W.label('HEIGHTS', 'caps'))
        self.heights = self._list()
        self.heights.itemChanged.connect(self.height_toggled)
        side.addWidget(self.heights, 2)
        side.addWidget(W.label('Untick a row to leave all of it out. Hover a row to see where it is.', 'small',
                               wrap=True))
        body.addLayout(side, 2)
        self.lay.addLayout(body, 1)
        self.info = W.label('', 'muted')
        self.b_undo = W.button('Undo', T.G['undo'], self.undo, small=True)
        self.b_reset = W.button('Start over', slot=self.reset, small=True)
        self.b_new = W.button('Save as new…', T.G['save'], self.save_new, accent=is_clip or not bp.path)
        btns = [self.info, None, self.b_undo, self.b_reset, W.button('Cancel', slot=self.reject), self.b_new]
        if not is_clip and bp.path:
            self.b_save = W.button('Save', T.G['save'], self.save_over, accent=True,
                                   tip='Write the cleaned blueprint over the file')
            btns.append(self.b_save)
        if is_clip:
            self.b_use = W.button('Use as copy', slot=self.use_copy, tip='Keep the cleaned build as the copy to paste')
            btns.append(self.b_use)
        self.lay.addLayout(W.hbox(*btns))
        self.fill_lists()
        self.refresh()

    def _list(self):
        lw = QListWidget()
        lw.setIconSize(QSize(26, 26))
        lw.setMouseTracking(True)
        lw.itemEntered.connect(lambda it, lw=lw: self.show_rows(lw, it))
        lw.viewport().installEventFilter(self)
        return lw

    def eventFilter(self, w, e):
        if e.type() == e.Type.Leave and w in (self.kinds.viewport(), self.heights.viewport()):
            self.canvas.highlight = None
            self.canvas.update()
        return False

    def show_rows(self, lw, it):
        k = it.data(Qt.UserRole)
        if lw is self.kinds:
            self.canvas.highlight = lambda q, k=k: q[3] == k
        else:
            self.canvas.highlight = lambda q, k=k: q[4] == k
        self.canvas.update()

    def show_hover(self, text):
        self.hover_lbl.setText(text)

    def set_view(self, k):
        self.canvas.view = k
        self.view_btns[k].setChecked(True)
        self.canvas.fit()
        self.canvas.hover = None

    def set_show_gone(self, on):
        self.canvas.show_gone = on
        self.canvas.hover = None
        self.canvas.update()

    # ---------- lists ----------
    def fill_lists(self):
        st = self.st
        total = Counter(q[3] for q in st.parts)
        kept = Counter(q[3] for q in st.parts if st.kept(q))
        rep = {}
        for q in st.parts:
            rep.setdefault(q[3], q)
        self.kinds.blockSignals(True)
        self.kinds.clear()
        for k, n in sorted(total.items(), key=lambda t: (t[0][0] != 'obj', -t[1], st.name(rep[t[0]]).lower())):
            q = rep[k]
            if k[0] == 'obj':
                item = st.bp.objects[q[1]]['item']
                name = st.name(q)
            else:
                item = pi.block_item(k[1])
                name = st.name(q) + ' (block)'
            m = kept[k]
            it = QListWidgetItem(f'{n:,} × {name}' if m in (0, n) or k in st.off_kinds else f'{m:,} of {n:,} × {name}')
            pic = self.app.assets.item(item, 26) if item else None
            if pic is not None:
                it.setIcon(QIcon(pic))
            it.setData(Qt.UserRole, k)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked if k in st.off_kinds else Qt.Checked)
            self.kinds.addItem(it)
        self.kinds.blockSignals(False)
        by_y = {}
        for q in st.parts:
            by_y.setdefault(q[4], Counter())[q[0]] += 1
        self.heights.blockSignals(True)
        self.heights.clear()
        for y in sorted(by_y, reverse=True):
            c = by_y[y]
            what = ', '.join(f'{c[k]:,} {word}{"s" if c[k] != 1 else ""}'
                             for k, word in (('obj', 'object'), ('block', 'block')) if c[k])
            note = '  (the ground)' if y == 0 else '  (under the ground)' if y < 0 else ''
            it = QListWidgetItem(f'Y {y}{note}  ·  {what}')
            it.setData(Qt.UserRole, y)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked if y in st.off_heights else Qt.Checked)
            self.heights.addItem(it)
        self.heights.blockSignals(False)

    def _toggle(self, it, group):
        k = it.data(Qt.UserRole)
        on = it.checkState() == Qt.Checked
        if on == (k not in group):
            return
        self.st.snapshot()
        (group.discard if on else group.add)(k)
        self.st.changed()
        self.refresh()

    def kind_toggled(self, it):
        self._toggle(it, self.st.off_kinds)

    def height_toggled(self, it):
        self._toggle(it, self.st.off_heights)

    # ---------- state ----------
    def refresh(self):
        st = self.st
        kept = st.kept_parts()
        n_obj = sum(q[0] == 'obj' for q in kept)
        res = st.result(self.bp.name)
        size = f'{res.w} × {res.d}' if res else 'nothing left'
        self.info.setText(f'Keeps {n_obj:,} of {len(self.bp.objects):,} objects, '
                          f'{len(kept) - n_obj:,} of {len(self.bp.blocks):,} blocks  ·  {size}')
        self.b_undo.setEnabled(bool(st.undo))
        for b in (self.b_new, getattr(self, 'b_save', None), getattr(self, 'b_use', None)):
            if b is not None:
                b.setEnabled(res is not None)
        # the counts in the parts list follow what is taken away
        sb = self.kinds.verticalScrollBar().value(), self.heights.verticalScrollBar().value()
        self.fill_lists()
        self.kinds.verticalScrollBar().setValue(sb[0])
        self.heights.verticalScrollBar().setValue(sb[1])
        self.canvas.update()

    def undo(self):
        if self.st.back():
            self.refresh()

    def reset(self):
        self.st.snapshot()
        self.st.gone.clear()
        self.st.off_kinds.clear()
        self.st.off_heights.clear()
        self.st.changed()
        self.refresh()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Z and e.modifiers() & Qt.ControlModifier:
            return self.undo()
        super().keyPressEvent(e)

    # ---------- saving ----------
    def save_new(self):
        res = self.st.result(self.bp.name)
        if not res:
            return
        name, ok = QInputDialog.getText(self, 'Save blueprint', f'Name for the cleaned blueprint ({res.describe()}):',
                                        text=self.bp.name if self.is_clip else f'{self.bp.name} (cleaned)')
        if not ok or not name.strip():
            return
        res.name = name.strip()
        try:
            pbp.save_new(res)
        except OSError as ex:
            return self.app.toast(f'Cannot save the blueprint: {ex}', 'err')
        self.saved = res
        self.accept()

    def save_over(self):
        res = self.st.result(self.bp.name)
        if not res:
            return
        try:
            res.save(self.bp.path)
        except OSError as ex:
            return self.app.toast(f'Cannot save the blueprint: {ex}', 'err')
        self.saved = res
        self.accept()

    def use_copy(self):
        res = self.st.result(self.bp.name)
        if res:
            self.saved = res
            self.accept()
