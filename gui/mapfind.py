"""Finding things on the Island Map, and the overlays that explain it: the Find box and its list of matches, the dimmed
map that leaves only the matches bright, water sources, and where the player can walk.

MarksItem and WalkItem are scene items of the 2D map. In 3D the matches and water sources show as boxes the island does
not hide (View3D.set_marks). Nothing here changes the island.
"""
import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QGraphicsItem, QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout

import pokopia_extras as px
import pokopia_island as pi
import pokopia_save as ps
from gui import i18n, theme as T
from gui import widgets as W

VEIL, VEIL_BURIED = 208, 120        # how dark the map gets around matches, and over matches under the surface
MAX_PATCHED = 120000                # columns up to which matches are grouped into patches (to jump between them)
MAX_MARKS3D = 20000                 # boxes shown in 3D (nearest to the camera first)
RING_ZOOM = 5.0                     # rings point matches out below this zoom
WATER = QColor(0, 235, 255)


def patches(cols):
    """Groups of touching columns (diagonals too): [(x0, z0, x1, z1, y)], y the height at one of them."""
    todo, out = dict(cols), []
    while todo:
        (x, z), y = todo.popitem()
        stack, x0, x1, z0, z1 = [(x, z)], x, x, z, z
        while stack:
            x, z = stack.pop()
            x0, x1, z0, z1 = min(x0, x), max(x1, x), min(z0, z), max(z1, z)
            for nx in (x - 1, x, x + 1):
                for nz in (z - 1, z, z + 1):
                    if todo.pop((nx, nz), None) is not None:
                        stack.append((nx, nz))
        out.append((x0, z0, x1, z1, y))
    return out


class Match:
    """One name the search found: placed objects ('item'), blocks or liquids ('block'), a habitat or a resident."""
    __slots__ = ('kind', 'name', 'n', 'item', 'handles', 'bids', 'spots')

    def __init__(self, kind, name, item=0):
        self.kind, self.name, self.item = kind, name, item
        self.n, self.handles, self.bids, self.spots = 0, [], [], []     # spots: [(x, z, y)] of habitats and homes


def search(page, text):
    """[Match] for a name or part of one, on the island shown (in 3D: the area shown)."""
    isl, q = page.isl(), text.strip().casefold()
    if not isl or not i18n.long_enough(q):
        return []
    chunks = page.shown_chunks()
    here = (lambda x, z: True) if chunks is None else (lambda x, z: (x >> 5, z >> 5) in chunks)
    found = {}
    names = {}
    for o in isl.objects:
        name = names.get(o.item)
        if name is None:
            name = names[o.item] = ps.item_name(o.item) if o.item else ''
        if name and q in i18n.hay(name) and here(o.x, o.z):
            m = found.setdefault(('item', name), Match('item', name, o.item))
            m.n += 1
            m.handles.append(o.handle)
    for bid, n in isl.block_counts(chunks).items():
        if pi.block_kind(bid) == pi.K_NONE or isl.cls_table[bid] not in (pi.C_SOLID, pi.C_LIQUID):
            continue
        name = pi.block_name(bid)
        if q in i18n.hay(name):
            m = found.setdefault(('block', name), Match('block', name, pi.block_item(bid)))
            m.n += n
            m.bids.append(bid)
    for h in isl.habitats:
        if q in i18n.hay(h.name) and here(h.min[0], h.min[2]):
            m = found.setdefault(('habitat', h.name), Match('habitat', h.name))
            m.n += 1
            m.spots.append(((h.min[0] + h.max[0]) // 2, (h.min[2] + h.max[2]) // 2, h.min[1]))
    if page.c:
        for i, name, x, y, z in px.homes_on(page.c, page.area):
            if q in i18n.hay(name) and here(x, z):
                m = found.setdefault(('resident', name), Match('resident', name, i))
                m.n += 1
                m.spots.append((x, z, y))
    order = {'resident': 0, 'item': 1, 'block': 2, 'habitat': 3}
    return sorted(found.values(), key=lambda m: (not any(n.startswith(q) for n in i18n.hay(m.name).split('\n')), order[m.kind], i18n.sort_key(m.name)))


class FindPanel(QFrame):
    """The list under the Find box: what matches, how many, and ways to jump to them."""
    ROW = 34

    def __init__(self, page):
        super().__init__(page)
        self.page, self.matches, self.only = page, [], None      # only: the one Match picked in the list
        self.stops, self.at = [], -1
        self.setObjectName('FindPanel')
        self.setStyleSheet(f'QFrame#FindPanel {{ background: {T.P["card"]}; border: 1px solid {T.P["line2"]}; '
                           f'border-radius: 12px; }}')
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(2)
        self.title = W.label('', 'h3')
        top.addWidget(self.title, 1)
        self.b_prev = W.button('', T.G['back'], lambda: self.step(-1), flat=True, tip='Previous one')
        self.pos = W.label('', 'small')
        self.b_next = W.button('', T.G['next'], lambda: self.step(1), flat=True, tip='Next one (Enter)')
        self.b_close = W.button('', T.G['close'], self.close_find, flat=True, tip='Show the whole map again (Esc)')
        for w in (self.b_prev, self.pos, self.b_next, self.b_close):
            top.addWidget(w)
        lay.addLayout(top)
        self.list = QListWidget()
        self.list.setIconSize(QSize(26, 26))
        self.list.setStyleSheet('QListWidget::item { padding: 3px 6px; border-radius: 8px; }'
                                f'QListWidget::item:hover {{ background: {T.P["tilehi"]}; }}'
                                f'QListWidget::item:selected {{ background: {T.P["sel"]}; color: {T.P["text"]}; }}')
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideMiddle)
        self.list.itemClicked.connect(self.picked)
        lay.addWidget(self.list, 1)
        self.b_select = W.button('Select all', T.G['check'], self.select_all, small=True,
                                 tip='Select these objects, to move, paint or remove them together')
        self.b_replace = W.button('Replace…', T.G['swap'], self.replace, small=True,
                                  tip='Turn this block into another one')
        self.acts = W.wrap(W.hbox(self.b_select, self.b_replace, None))
        lay.addWidget(self.acts)
        self.timer = QTimer(self, singleShot=True, interval=220, timeout=self.run)
        self.hide()

    # ---------- searching ----------
    def typed(self, text):
        if not i18n.long_enough(text.strip()):
            self.timer.stop()
            return self.clear()
        self.timer.start()

    def active(self):
        return bool(self.matches)

    def clear(self):
        was = self.active()
        self.matches, self.only, self.stops, self.at = [], None, [], -1
        self.hide()
        if was:
            self.page.refresh_marks(now=True)

    def close_find(self):
        self.page.find_box.clear()
        self.clear()
        self.page.focus_map()

    def run(self, keep=False):
        """Search again. keep: the island changed, so the picked row and the place in the list stay."""
        only = (self.only.kind, self.only.name) if keep and self.only else None
        self.matches = search(self.page, self.page.find_box.text())
        self.only = next((m for m in self.matches if (m.kind, m.name) == only), None)
        self.fill()
        if not keep:
            self.at = -1
        self.page.refresh_marks(now=True)
        self.show_at()

    def find_exact(self, name):
        """Search for one name and pick it in the list."""
        self.timer.stop()
        self.run()
        if len(self.matches) > 1:
            self.only = next((m for m in self.matches if m.name == name), None)
            self.fill()
            self.page.refresh_marks(now=True)

    def fill(self):
        self.list.clear()
        assets = self.page.app.assets
        if not self.matches:
            it = QListWidgetItem('Nothing with that name here')
            it.setFlags(Qt.NoItemFlags)
            self.list.addItem(it)
        if len(self.matches) > 1:
            it = QListWidgetItem(T.glyph_icon(T.G['grid'], 'muted', 20), 'All of these')
            self.list.addItem(it)
        for m in self.matches:
            if m.kind == 'resident':
                ic, what = QIcon(assets.villager(m.item, 26, circle=True)), 'home'
            elif m.kind == 'habitat':
                ic, what = T.glyph_icon(T.G['home'], 'gold', 20), f'{m.n} habitat{"s" if m.n != 1 else ""}'
            else:
                ic = QIcon(assets.item(m.item, 26))
                what = f'{m.n:,} placed' if m.kind == 'item' else f'{m.n:,} block{"s" if m.n != 1 else ""}'
            it = QListWidgetItem(ic, f'{m.name}   ·   {what}')
            it.setData(Qt.UserRole, m)
            it.setToolTip(f'{m.name}: {what}')
            self.list.addItem(it)
            if m is self.only:
                self.list.setCurrentItem(it)
        for n in range(self.list.count()):
            self.list.item(n).setSizeHint(QSize(60, self.ROW))
        self.update_buttons()

    def chosen(self):
        return [self.only] if self.only else self.matches

    def update_buttons(self):
        ch = self.chosen()
        items = sum(len(m.handles) for m in ch)
        blocks = [m for m in ch if m.kind == 'block' and any(pi.block_kind(b) in (pi.K_TERRAIN, pi.K_BUILD) for b in m.bids)]
        self.b_select.setVisible(items > 0)
        self.b_select.setText(f'Select {items:,}' if items else '')
        self.b_replace.setVisible(len(blocks) == 1)
        self.acts.setVisible(items > 0 or len(blocks) == 1)
        n = len(self.matches)
        self.title.setText(f'{n} match{"es" if n != 1 else ""}' if n else 'No match')

    def picked(self, it):
        m = it.data(Qt.UserRole)
        self.only, self.at = m, -1
        self.update_buttons()
        self.page.refresh_marks(now=True)
        if m:
            self.step(1)
        self.page.focus_map()

    # ---------- going through them ----------
    def set_stops(self, stops):
        """Where Next goes: [(x0, z0, x1, z1, y)], from MarksItem.rebuild."""
        self.stops = stops
        if self.at >= len(stops):
            self.at = -1
        self.show_pos()

    def show_pos(self):
        n = len(self.stops)
        self.pos.setText(f'{self.at + 1:,} / {n:,}' if self.at >= 0 else f'{n:,}' if n else '')
        for b in (self.b_prev, self.b_next):
            b.setVisible(n > 0)

    def step(self, d):
        if self.timer.isActive():
            self.timer.stop()
            self.run()
        if not self.stops:
            return
        if self.at < 0:
            # start with the one nearest to what the map shows
            cx, cz = self.page.looking_at()
            self.stops.sort(key=lambda s: math.hypot((s[0] + s[2]) / 2 - cx, (s[1] + s[3]) / 2 - cz))
            self.at = 0 if d > 0 else len(self.stops) - 1
        else:
            self.at = (self.at + d) % len(self.stops)
        self.show_pos()
        self.page.marks_item.update()
        self.page.fly_to_spot(*self.stops[self.at])

    # ---------- doing something with them ----------
    def select_all(self):
        self.page.select_handles([h for m in self.chosen() for h in m.handles])

    def replace(self):
        bids = [b for m in self.chosen() for b in m.bids]
        if bids:
            self.page.open_replace(max(bids, key=lambda b: self.page.isl().block_counts()[b]))

    # ---------- place ----------
    def show_at(self):
        """Under the Find box, as tall as its list needs, but never over the middle of the map: Next brings each match
        there."""
        box, views = self.page.find_box, self.page.views
        p = box.mapTo(self.page, box.rect().bottomLeft())
        middle = views.mapTo(self.page, views.rect().center()).y()
        most = max(3, (middle - p.y() - 140) // self.ROW)
        self.list.setFixedHeight(min(most, max(1, self.list.count())) * self.ROW + 6)
        self.setFixedWidth(310)
        self.adjustSize()
        self.move(max(4, min(p.x(), self.page.width() - self.width() - 4)), p.y() + 8)
        self.show()
        self.raise_()


class MarksItem(QGraphicsItem):
    """Find matches left bright on a dimmed map, and water sources, with rings around them when zoomed out."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setZValue(5)
        self.setFlag(QGraphicsItem.ItemUsesExtendedStyleOption)
        self.veil, self.rings, self.water, self.water_rings = None, [], {}, []

    def boundingRect(self):
        v = self.page.view_data
        return QRectF(-32, -32, v.isl.width + 64, v.isl.height + 64) if v else QRectF()

    def rebuild(self):
        """Work out the matches and the water sources again (the search, the height shown or the island changed)."""
        page = self.page
        isl, find = page.isl(), page.find_panel
        chunks = page.shown_chunks()
        self.veil, self.rings = None, []
        boxes = []                      # 3D: (x, y, z, w, h, d, rgb)
        if find.active():
            cols, objs, spots = {}, [], []
            bids = [b for m in find.chosen() for b in m.bids]
            layer = page.view_y if page.view_mode == 'layer' else None
            if bids:
                y0 = layer if layer is not None else 0
                for ci, mask in isl.find_blocks(bids, y0, layer, chunks).items():
                    cols.update(isl.mask_columns(ci, mask, y0))
            for m in find.chosen():
                for h in m.handles:
                    o = isl.by_handle.get(h)
                    if o and o.y <= isl.cut and (layer is None or o.covers_y(layer)):
                        objs.append(o)
                spots += m.spots
            self._veil(isl, cols, objs, set(bids), spots)
            marks = dict(cols) if len(cols) <= MAX_PATCHED else {}
            for o in objs:
                x0, z0, x1, z1 = o.box
                marks.update(((x, z), o.y) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1))
            stops = patches(marks) + [(x, z, x, z, y) for x, z, y in spots]
            self.rings = stops if len(stops) <= 3000 else []
            find.set_stops(list(stops))
            rgb = QColor(T.P['gold']).getRgb()[:3]
            boxes += [(x, y, z, 1, 1, 1, rgb) for (x, z), y in cols.items()]
            boxes += [(o.box[0], o.y, o.box[1], o.box[2] - o.box[0] + 1, o.h, o.box[3] - o.box[1] + 1, rgb) for o in objs]
        self.water, self.water_rings = {}, []
        if page.opts['water']:
            for ci, mask in isl.water_sources(chunks).items():
                self.water.update(isl.mask_columns(ci, mask))
            self.water_rings = patches(self.water)
            boxes += [(x, y, z, 1, 1, 1, WATER.getRgb()[:3]) for (x, z), y in self.water.items()]
        if page.view3d:
            page.view3d.set_marks(self._nearest(boxes) if page.mode3d else [])
        self.update()

    def _nearest(self, boxes):
        if len(boxes) <= MAX_MARKS3D:
            return boxes
        cx, cz = self.page.looking_at()
        return sorted(boxes, key=lambda b: (b[0] - cx) ** 2 + (b[2] - cz) ** 2)[:MAX_MARKS3D]

    def _veil(self, isl, cols, objs, bids, spots):
        w, h, x0, z0 = isl.width, isl.height, isl.x0, isl.z0
        a = bytearray(bytes(isl.top_h).translate(bytes([VEIL] * 255 + [0])))
        top, floor = isl.top_id, isl.floor_id
        for x, z in cols:
            p = (z - z0) * w + x - x0
            a[p] = 0 if top[p] in bids or floor[p] in bids else VEIL_BURIED
        for o in objs:
            ax0, az0, ax1, az1 = o.box
            for z in range(max(az0 - z0, 0), min(az1 - z0, h - 1) + 1):
                l, r = max(ax0 - x0, 0), min(ax1 - x0, w - 1)
                a[z * w + l:z * w + r + 1] = bytes(max(0, r - l + 1))
        for x, z, _ in spots:
            for zz in range(max(z - z0 - 3, 0), min(z - z0 + 4, h)):
                l, r = max(x - x0 - 3, 0), min(x - x0 + 3, w - 1)
                a[zz * w + l:zz * w + r + 1] = bytes(max(0, r - l + 1))
        self.veil = QPixmap.fromImage(QImage(bytes(a), w, h, w, QImage.Format_Alpha8))

    def paint(self, p, opt, widget=None):
        v = self.page.view_data
        if not v or (self.veil is None and not self.water):
            return
        s = p.worldTransform().m11()
        X0, Z0 = v.isl.x0, v.isl.z0
        r = opt.exposedRect
        p.setRenderHint(QPainter.SmoothPixmapTransform, False)
        if self.veil is not None:
            rr = r.intersected(QRectF(0, 0, v.isl.width, v.isl.height))
            p.drawPixmap(rr, self.veil, rr)
        p.setRenderHint(QPainter.Antialiasing)
        if self.water:
            self._water(p, s, r, v.isl)
        if s < RING_ZOOM:
            self._rings(p, s, r, X0, Z0, self.water_rings, WATER)
        if s < RING_ZOOM * 2:
            self._rings(p, s, r, X0, Z0, self.rings, QColor(T.P['gold']))
        find = self.page.find_panel
        if find.active() and 0 <= find.at < len(find.stops):
            # the one Next went to
            x0, z0, x1, z1, _ = find.stops[find.at]
            m = 5 / s
            for dark in (True, False):
                pen = QPen(QColor(6, 12, 20, 200) if dark else QColor('#ffffff'), 5.5 if dark else 2.6)
                pen.setCosmetic(True)
                p.setPen(pen)
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(QRectF(x0 - X0 - m, z0 - Z0 - m, x1 - x0 + 1 + 2 * m, z1 - z0 + 1 + 2 * m), 2 * m, 2 * m)

    def _water(self, p, s, r, isl):
        X0, Z0, top = isl.x0, isl.z0, isl.top_h
        here = [(x - X0, z - Z0, y) for (x, z), y in self.water.items()
                if r.left() - 1 <= x - X0 <= r.right() and r.top() - 1 <= z - Z0 <= r.bottom()]
        pen = QPen(QColor(3, 30, 60, 230), 1.4)
        pen.setCosmetic(True)
        p.setPen(pen if s >= 4 else Qt.NoPen)
        for seen, alpha in ((True, 235), (False, 120)):         # under a roof or in a cave: fainter
            p.setBrush(QColor(WATER.red(), WATER.green(), WATER.blue(), alpha))
            p.drawRects([QRectF(x, z, 1, 1) for x, z, y in here if (top[z * isl.width + x] == y) == seen])
        if s >= 9:
            drop = QPainterPath()
            drop.moveTo(0.5, 0.16)
            drop.cubicTo(0.6, 0.36, 0.78, 0.5, 0.78, 0.62)
            drop.cubicTo(0.78, 0.9, 0.22, 0.9, 0.22, 0.62)
            drop.cubicTo(0.22, 0.5, 0.4, 0.36, 0.5, 0.16)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(3, 60, 120))
            for x, z, _ in here:
                p.drawPath(drop.translated(x, z))

    @staticmethod
    def _rings(p, s, r, X0, Z0, rings, color):
        for dark in (True, False):
            pen = QPen(QColor(6, 12, 20, 200) if dark else color, 4.2 if dark else 2.0)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            for x0, z0, x1, z1, _ in rings:
                half = math.hypot(x1 - x0 + 1, z1 - z0 + 1) / 2
                if half * s > 60:
                    continue                # big enough to see without one
                c = QPointF((x0 + x1 + 1) / 2 - X0, (z0 + z1 + 1) / 2 - Z0)
                if r.adjusted(-20 / s, -20 / s, 20 / s, 20 / s).contains(c):
                    d = max(6.5, half * s + 4) / s
                    p.drawEllipse(c, d, d)


class WalkItem(QGraphicsItem):
    """Where the player can walk (green), swim (blue) and not go (red), with a line along every step too high to
    jump. Worked out a chunk at a time, when it shows (gui/maprender.walk_tile)."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setZValue(2.5)
        self.setFlag(QGraphicsItem.ItemUsesExtendedStyleOption)
        self.tiles, self.pm, self.objects_version, self.cut = {}, None, None, None     # tiles: chunk -> its step lines

    def boundingRect(self):
        v = self.page.view_data
        return QRectF(0, 0, v.isl.width, v.isl.height) if v else QRectF()

    def drop(self, keys=None):
        if keys is None:
            self.tiles.clear()
        for k in keys or ():
            self.tiles.pop(k, None)

    def work_out(self, isl, keys):
        """Draw the chunks not worked out yet into the island's picture, and keep their lines."""
        from gui.maprender import walk_tile
        if self.pm is None:
            self.pm = QPixmap(isl.width, isl.height)
            self.pm.fill(Qt.transparent)
        q = QPainter(self.pm)
        q.setCompositionMode(QPainter.CompositionMode_Source)
        for key in keys:
            im, lines = walk_tile(isl, *key)
            path = self.tiles[key] = QPainterPath()
            for x0, z0, x1, z1 in lines:
                path.moveTo(x0, z0)
                path.lineTo(x1, z1)
            q.drawImage(key[0] * 32, key[1] * 32,
                        QImage(im.tobytes('raw', 'RGBA'), im.width, im.height, im.width * 4, QImage.Format_RGBA8888))
        q.end()

    def paint(self, p, opt, widget=None):
        page = self.page
        v = page.view_data
        if not v or not page.opts['walk']:
            return
        isl, s, r = v.isl, p.worldTransform().m11(), opt.exposedRect
        if (self.objects_version, self.cut) != (isl.objects_version, isl.cut):
            self.objects_version, self.cut = isl.objects_version, isl.cut
            self.tiles.clear()
        p.setRenderHint(QPainter.SmoothPixmapTransform, False)
        p.setRenderHint(QPainter.Antialiasing, False)
        keys = [(tx, tz) for tz in range(max(0, int(r.top()) // 32), min(isl.height // 32 - 1, int(r.bottom()) // 32) + 1)
                for tx in range(max(0, int(r.left()) // 32), min(isl.width // 32 - 1, int(r.right()) // 32) + 1)
                if (tx, tz) in v.tiles_with_data]
        new = [k for k in keys if k not in self.tiles]
        if new or self.pm is None:
            self.work_out(isl, new)
        rr = r.intersected(self.boundingRect())
        p.drawPixmap(rr, self.pm, rr)
        for col, w in ((QColor(40, 0, 10, 200), 4.6), (QColor(255, 84, 84), 2.2)) if s >= 3 else \
                ((QColor(255, 70, 70, 230), 1.0),):
            pen = QPen(col, w, Qt.SolidLine, Qt.SquareCap)
            pen.setCosmetic(True)
            p.setPen(pen)
            for k in keys:
                p.drawPath(self.tiles[k])


def legend_html(page):
    """One line naming the colours of the overlays that are on (empty when none are)."""
    out = []
    sq = lambda c, t: f'<span style="color:{c}; font-size:12pt;">■</span>&nbsp;{t}'
    if page.opts['walk'] and not page.mode3d:
        out += [sq('#46e178', 'Walk'), sq('#3282ff', 'Swim'), sq('#ff3c3c', 'Blocked'),
                '<span style="color:#ff5454; font-weight:700;">━</span>&nbsp;Too high to jump']
    if page.opts['water']:
        out.append(sq(WATER.name(), 'Water source'))
    return ' &nbsp; '.join(out)
