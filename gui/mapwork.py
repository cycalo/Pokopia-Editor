"""What the Island Map's tools do, without a window: selecting, moving, placing, painting, building, copying and pasting on one
island, and the boxes that show beforehand what a click would do.

Two pages build on it: the editor's own map (gui/pages/map.py, Qt) and the one in the Recompia launcher
(launcher/backend/tools.py). Both hand it gui.mesh3d.Hit objects for what the pointer is on, and have the parts that belong to
a window: `app` (toast, do, save), `overlay`, `terrain` and `habitats_item` (told to redraw), `fill_timer`, set_tool, set_view,
set_busy, set_cursor, update_hint, update_inspector, after_edit, cols_changed, object_menu, ground_menu and so on.
"""
import json
import math
import os

import pokopia_blueprint as pbp
import pokopia_extras as px
import pokopia_island as pi
import pokopia_items as pit
import pokopia_save as ps
from gui import boxgrips as grips
from gui import i18n

TOOLS = [('select', 'Select and move', 'V'), ('place', 'Items', 'P'), ('paint', 'Blocks', 'B'),
         ('habitat', 'Make a habitat', 'T'), ('height', 'Ground height', 'H'), ('stamp', 'Blueprints', 'S'),
         ('pick', 'Pick', 'I')]
TOOL_TIPS = dict(place='Items: place them, or change their colours', paint='Blocks: build, remove and paint walls, floors, paths '
                                                                          'and ground')
SHORT_NAMES = dict(select='Select', place='Items', paint='Blocks', habitat='Habitat', height='Height', stamp='Blueprints',
                   pick='Pick')
HEIGHT_MODES = [('raise', 'Raise', 'Each click or stroke adds one layer of ground'),
                ('lower', 'Lower', 'Each click or stroke takes one layer away'),
                ('flatten', 'Flatten', 'Raise or lower everything you brush to one height')]
SHAPES = [('square', 'Brush', 'Paint where you click or drag'), ('box', 'Box', 'Drag a rectangle'),
          ('fill', 'Fill', 'Fill the whole connected patch')]
VIEW_MODES = [('all', 'All heights', 'Show everything (L: one layer)'),
              ('below', 'Look inside', 'Hide everything above the height on the right'),
              ('layer', 'One layer', 'One height at a time; blocks and objects go there (L)')]
PIECES = 5                  # catalogue category of roofs, walls, windows, doors...
PLACE_AS = {649: 1158, 1379: 798, 1651: 2971, 2645: 1352}     # item -> the variation the game itself places, when it is not the first


def rgb(colour):
    """(r, g, b) of '#rrggbb'."""
    return tuple(int(colour[k:k + 2], 16) for k in (1, 3, 5))


_FACES = {}


def faces(o):
    """Arrows only on things whose facing matters (furniture, lights, doors, buildings), not on grass, stones
    and other scatter, which the game turns at random. Selected and hovered objects always show one."""
    v = _FACES.get(o.item)
    if v is None:
        v = _FACES[o.item] = bool(o.item) and pit.category(o.item) in ('furniture', 'lighting', 'kits', 'building')
    return v


MAX_PATCHED = 120000                # columns up to which matches are grouped into patches (to jump between them)


def height_label(page, col):
    y = col[2]
    m = page.height_mode
    if m == 'flatten':
        return f'Y {y} → {page.flatten_y}' if y != page.flatten_y else f'Y {y} ✓'
    return f'Y {y} → {y + 1 if m == "raise" else y - 1}'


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


def found(page, chosen, chunks):
    """Where the matches are, in the heights shown: ({(x, z): y} of the blocks, objects, spots, block ids, stops), stops being
    [(x0, z0, x1, z1, y)] to jump to."""
    isl = page.isl()
    cols, objs, spots = {}, [], []
    bids = [b for m in chosen for b in m.bids]
    layer = page.view_y if page.view_mode == 'layer' else None
    if bids:
        y0 = layer if layer is not None else 0
        for ci, mask in isl.find_blocks(bids, y0, layer, chunks).items():
            cols.update(isl.mask_columns(ci, mask, y0))
    for m in chosen:
        for h in m.handles:
            o = isl.by_handle.get(h)
            if o and o.y <= isl.cut and (layer is None or o.covers_y(layer)):
                objs.append(o)
        spots += m.spots
    marks = dict(cols) if len(cols) <= MAX_PATCHED else {}
    for o in objs:
        x0, z0, x1, z1 = o.box
        marks.update(((x, z), o.y) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1))
    return cols, objs, spots, set(bids), patches(marks) + [(x, z, x, z, y) for x, z, y in spots]


def found_boxes(cols, objs, colour):
    """The matches as boxes for the 3D view: [(x, y, z, w, h, d, colour)]."""
    return [(x, y, z, 1, 1, 1, colour) for (x, z), y in cols.items()] + \
        [(o.box[0], o.y, o.box[1], o.box[2] - o.box[0] + 1, o.h, o.box[3] - o.box[1] + 1, colour) for o in objs]


class MapWork:
    look = dict(accent='#3ecf8e', danger='#f0616d', gold='#f2c14e', sky='#5aa9f0')      # colours of the boxes and tags
    view_data = None

    def start_work(self):
        """The tools as they are when the map opens."""
        self.tool = 'select'
        self.selection = []
        self.sel_ys = None                  # heights of the selected area (lowest, highest), None: all
        self.sel_box = None                 # world rectangle of the last box selection (copies take its blocks too)
        self.view_mode, self.view_y = 'all', None
        self.brush_shapes = {'paint': 'square', 'height': 'square'}
        self.fill_same_height, self.fill_preview = False, None
        self.last_brush = None              # (area, last cell brushed, its height in 3D), for Shift+click lines
        self.clip = None                    # blueprint copied with Ctrl+C
        self.paste_bp, self.paste_rot, self.paste_lift, self.paste_level = None, 0, 0, True
        self.paste_plan, self._paste_img = None, None
        self.home_drag = None
        self.paint_part = None              # the paint part the Select panel's colours go to (None: all of them)
        # Items: the colours an item is placed or repainted in (one per paint part, 0 = its own), the part the picker
        # sets (None: all), Repaint only, and the other variations of an item that has true copies (trophies)
        self.item_paint, self.item_part, self.dye_only, self.place_copies = [0, 0, 0], None, False, ()
        self.hover_handle = None            # the grip of the selected area under the pointer (gui/boxsel.py)
        self.sel_habitat = None
        self.hover_habitat = None
        self.hover_obj = None
        self.ghost = None
        self.brush_at = None
        self.brush = 1
        self.height_brush = 1
        self.height_mode, self.flatten_y, self.show_heights = 'raise', 40, True
        self.recipes, self.recipe_sources, self.recipe = {}, set(), None
        self.stamp_rot, self.stamp_ghost, self.pick_cut, self.stamp_liquids = 0, None, False, []
        self.drag = None
        self.place_var, self.place_dir = None, 0
        self.paint_block = 3
        # paint colour of the blocks the paint tool puts (0 = their own colour), and Repaint only: keep the blocks,
        # change their colour
        self.block_color, self.repaint = 0, False
        # 3D: what the paint tool does there ('put' blocks on the face clicked, 'erase' the block clicked, 'paint'
        # the ground like the 2D map), the layer the brush works on, the block under the pointer, the last hit
        self.op3d, self.brush_y, self.hover_cell, self.last_hit, self._p3d = 'put', None, None, None, False
        self.face_at = None         # 3D: the wall hit a Paint blocks / Repaint brush lies flat on (face_mode)

    # ---------------------------------------------------------------- the 3D view's questions
    def plane3d(self):
        """Height of the flat plane the current drag keeps to in 3D (None: whatever the pointer is on)."""
        return self.drag.get('plane') if self.drag else None

    def pick_mode(self):
        """(objects, liquids): what the pointer stops at in 3D. The building tools look through objects and water
        to the blocks behind (the seabed can be built on); Select and Pick stop at both."""
        if self.tool in ('select', 'pick') or self.pick_cut or self.dyeing():
            return self.opts['objects'], True
        return False, False

    # ---------------------------------------------------------------- what a click would do, as boxes
    def previews3d(self):
        """What the 2D overlay shows, as boxes for the 3D view: ([(x, y, z, w, h, d, fill, edge)], tag or None).
        Selected objects, the one under the pointer, the box selection, what a click would place, build, remove,
        paint, raise, fill or paste, each where it would go."""
        v = self.view_data
        if not v:
            return [], None
        isl = v.isl
        out, tag = [], None
        acc, bad, gold, sky = rgb(self.look['accent']), rgb(self.look['danger']), rgb(self.look['gold']), rgb(self.look['sky'])
        white = (255, 255, 255)

        def add(x0, y0, z0, x1, y1, z1, c, fill, edge, grow=0.0):
            e = tuple(min(255, int(a + (255 - a) * 0.55)) for a in c)      # edges lighter than the fill
            out.append((x0 - grow, y0 - grow, z0 - grow, x1 - x0 + 2 * grow, y1 - y0 + 2 * grow, z1 - z0 + 2 * grow,
                        c + (fill,), e + (edge,)))

        def front(x0, z0, x1, z1, y, d, c):
            """A small plate on the ground on the side an object faces."""
            fx, fz = pi.FRONT[d & 3]
            if fx:
                xa, m = (x1 + 1.08 if fx > 0 else x0 - 0.43), (z1 - z0 + 1) * 0.3
                add(xa, y, z0 + m, xa + 0.35, y + 0.1, z1 + 1 - m, c, 220, 255)
            else:
                za, m = (z1 + 1.08 if fz > 0 else z0 - 0.43), (x1 - x0 + 1) * 0.3
                add(x0 + m, y, za, x1 + 1 - m, y + 0.1, za + 0.35, c, 220, 255)

        d, tool, b = self.drag, self.tool, self.brush_at
        kind = d.get('kind') if d else None
        # the selection, where a move would take it
        moves = {}
        if kind == 'move' and d.get('moved'):
            moves = {h: (x, y, z, r) for h, x, y, z, r in self.moves_for(d['dx'], d['dz'], follow=True)}
        sc = bad if kind == 'move' and d.get('bad') else acc
        for h in self.selection[:3000]:
            o = isl.by_handle.get(h)
            if o is None:
                continue
            if h in moves:
                x, y, z, r = moves[h]
                x0, z0, x1, z1 = pi.box_of(x, z, r, o.w, o.dp)
            else:
                (x0, z0, x1, z1), y, r = o.box, o.y, o.dir
            add(x0, y, z0, x1 + 1, y + o.h, z1 + 1, sc, 75, 250, 0.04)
            if len(self.selection) <= 60 and faces(o):
                front(x0, z0, x1, z1, y, r, sc)
        if kind == 'move' and d.get('bad'):
            tag = (f'Not here: {d["bad"]}', self.look['danger'])
        # under the pointer (Select, Pick)
        if tool in ('select', 'pick') and not d:
            o = isl.by_handle.get(self.hover_obj) if self.hover_obj is not None else None
            if o is not None and o.handle not in self.selection:
                x0, z0, x1, z1 = o.box
                add(x0, o.y, z0, x1 + 1, o.y + o.h, z1 + 1, white, 40, 235, 0.04)
                tag = None if self.opts['tip'] else (o.name, '#ffffff')
            elif self.hover_cell is not None:
                x, y, z = self.hover_cell
                add(x, y, z, x + 1, y + 1, z + 1, white, 0, 190, 0.02)
        if self.pick_cut and self.last_hit is not None and self.last_hit.y is not None:
            hh = self.last_hit
            top = hh.obj.y if hh.obj else hh.y
            tag = (f'Hide everything from Y {top} up', '#ffffff')
        # the box selection and its area
        if self.area_shown() and kind != 'box':
            x0, y0, z0, x1, y1, z1 = full = self.area_full()
            add(x0, y0, z0, x1 + 1, y1 + 1, z1 + 1, acc, 24, 220, 0.02)
            if self.mode3d and (not d or kind == 'edge'):
                grips.handle_previews(full, grips.handle_size(self.view_distance()), self.hover_handle, add)
            if kind == 'edge':
                tag = (f'{x1 - x0 + 1} × {z1 - z0 + 1}, {y1 - y0 + 1} high  ·  Y {y0} to {y1}', '#ffffff')
        if kind == 'box':
            (ax, az), (bx, bz) = d['a'], d['b']
            y = d.get('plane')
            y = 40 if y is None else y
            x0, x1 = math.floor(min(ax, bx)), math.floor(max(ax, bx)) + 1
            z0, z1 = math.floor(min(az, bz)), math.floor(max(az, bz)) + 1
            add(x0, y - 0.5, z0, x1, y + 2.5, z1, acc, 45, 240)
            tag = (f'{x1 - x0} × {z1 - z0}', '#ffffff')
        # an item to repaint
        if self.dyeing():
            o = isl.by_handle.get(self.hover_obj) if self.hover_obj is not None else None
            if o is not None:
                x0, z0, x1, z1 = o.box
                c = self.dye_color(o)
                add(x0, o.y, z0, x1 + 1, o.y + o.h, z1 + 1, c, 70, 245, 0.04)
                tag = None if d else (self.dye_text(o), '#ffffff' if pi.dyeable(o.item) else self.look['danger'])
        # an object to place
        if tool == 'place' and self.ghost:
            var, x, y, z, r, ok = self.ghost
            item, w, h, dp = pi.part_size(var)
            x0, z0, x1, z1 = pi.box_of(x, z, r, w, dp)
            c = acc if ok else bad
            add(x0, y, z0, x1 + 1, y + h, z1 + 1, c, 95, 250)
            front(x0, z0, x1, z1, y, r, c)
            if ok:
                tag = (f'{ps.item_name(item) if item else "Object"}  ·  Y {y}', '#ffffff')
            else:
                tag = (isl.no_place(var, x, y, z, r) or 'Cannot place here', self.look['danger'])
        # brushes: blocks to put or remove, ground to paint or raise; on a wall, the blocks of its side
        fa = self.face_at
        if tool == 'paint' and fa is not None and (kind == 'face' or kind is None and self.face_mode(fa)):
            tag = self._face_previews(isl, add, fa, d, acc)
        elif tool in ('paint', 'height') and b:
            tag = self._brush_previews(isl, add, b, d, kind, acc, bad, gold, sky)
        # a habitat
        if tool == 'habitat' and self.stamp_ghost:
            ok, parts = self.stamp_ghost
            c = acc if ok else bad
            for x, z, bid in self.stamp_liquids:
                col = isl.column(x, z)
                if col:
                    add(x, col[2], z, x + 1, col[2] + 1, z + 1, (60, 150, 230) if bid != 386 else (255, 120, 30),
                        140, 220, 0.02)
            for var, x, y, z, r in parts:
                item, w, h, dp = pi.part_size(var)
                x0, z0, x1, z1 = pi.box_of(x, z, r, w, dp)
                add(x0, y, z0, x1 + 1, y + h, z1 + 1, c, 85, 245)
            if self.recipe:
                tag = (self.recipe['name'], '#ffffff') if ok else \
                    ('Not enough free, dry ground here', self.look['danger'])
        # a blueprint or a copy to paste
        pl = self.paste_plan
        if tool == 'stamp' and pl is not None and b:
            tag = self._paste_previews(isl, pl, add, acc, bad)
        return out, tag

    def _face_previews(self, isl, add, hit, d, acc):
        """A wall brush in 3D: a thin plate on the side of each block it covers. Returns the tag."""
        n = d['n'] if d else hit.n
        c = acc
        if self.repaint:
            from gui.maprender import paint_rgb
            c = paint_rgb(d.get('color') if d else self.block_color) or acc
        for x, y, z in self.face_cells(hit.x, hit.y, hit.z, n):
            # the plate sits just in front of the face the brush is on
            x0, z0 = x + (1 if n[0] > 0 else -0.06 if n[0] < 0 else 0), z + (1 if n[2] > 0 else -0.06 if n[2] < 0 else 0)
            x1, z1 = (x0 + 0.06, z0 + 1) if n[0] else (x0 + 1, z0 + 0.06)
            add(x0, y, z0, x1, y + 1, z1, c, 120, 245)
        if d:
            return None
        cell = isl.get_cell(hit.x, hit.y, hit.z)
        name = pi.block_name(cell & pi.ID_MASK) if cell is not None else ''
        if self.repaint:
            k = self.block_color
            return (f'Repaint {name}: {pi.PAINT_COLORS[k][0] if k in pi.PAINT_COLORS else "own colour"}', '#ffffff')
        return (f'{name} → {self.block_label()}', '#ffffff')

    def _brush_previews(self, isl, add, b, d, kind, acc, bad, gold, sky):
        """Brush, box or bucket fill of the paint and height tools in 3D. Returns the tag."""
        tag = None
        tool = self.tool
        repaint = self.repainting()
        layer = tool == 'paint' and (self.op3d != 'paint' or repaint)
        erase = self.erasing()
        y = d['y'] if d and d.get('y') is not None else self.brush_y
        c = (bad if erase else acc) if tool == 'paint' else gold if self.height_mode == 'flatten' else sky
        if repaint:
            from gui.maprender import paint_rgb
            col = d.get('color') if d else self.block_color
            c = paint_rgb(col) or acc
        sh = self.shape()
        cells = None
        if kind == 'rect':
            (ax, az), (cx, cz) = d['a'], d['b']
            rx0, rx1 = sorted((ax, cx))
            rz0, rz1 = sorted((az, cz))
            n = (rx1 - rx0 + 1) * (rz1 - rz0 + 1)
            tag = (f'{rx1 - rx0 + 1} × {rz1 - rz0 + 1}', '#ffffff' if n <= pi.FILL_LIMIT else self.look['danger'])
            if layer and y is not None:
                add(rx0, y, rz0, rx1 + 1, y + 1, rz1 + 1, c, 85, 245, 0.03 if erase else 0.0)
            elif n <= 4000:
                cells = [(x, z) for z in range(rz0, rz1 + 1) for x in range(rx0, rx1 + 1)]
            else:
                col = isl.column(ax, az)
                gy = col[2] + 1 if col else 40
                add(rx0, gy - 0.04, rz0, rx1 + 1, gy + 0.08, rz1 + 1, c, 120, 245)
        elif sh == 'fill' and tool == 'paint':
            fp = self.fill_preview
            if fp and fp.get('key') == self.fill_key() and b in fp['set']:
                # the fill's boxes are made once per preview, not on every move of the mouse
                if fp.get('boxes3d') is None:
                    keep = []
                    big = not fp['complete']
                    self._cell_boxes(isl, fp['cells'][:4000 if big else 30000], layer, y, erase, bad if big else c,
                                     lambda *a: keep.append(a), many=len(fp['cells']) > 400, only=repaint)
                    fp['boxes3d'] = keep
                for a in fp['boxes3d']:
                    add(*a)
                n = len(fp['cells'])
                tag = (f'Too big: over {n - 1:,} blocks', self.look['danger']) if not fp['complete'] else \
                    (f'{"Remove" if erase else "Fill"} {n:,} block{"s" if n != 1 else ""}', '#ffffff')
            else:
                cells = [b]
        else:
            cells = self.brush_cells(*b)
        if cells:
            self._cell_boxes(isl, cells, layer, y, erase, c, add, only=repaint)
        if kind is None and tag is None:
            if repaint and layer and y is not None:
                st = isl.layer_state(b[0], y, b[1])
                n = self.block_color
                tag = (f'Repaint {pi.block_name(st[1])}: {pi.PAINT_COLORS[n][0] if n in pi.PAINT_COLORS else "own colour"}'
                       if st and st[0] == 'block' and pi.takes_paint(st[1]) else 'Nothing to repaint here', '#ffffff')
            elif tool == 'height':
                col = isl.column(*b)
                if col:
                    tag = (height_label(self, col), self.look['gold'] if self.height_mode == 'flatten' else '#ffffff')
            elif layer and y is not None:
                st = isl.layer_state(b[0], y, b[1])
                if erase:
                    tag = (f'Remove: {pi.block_name(st[1])} at Y {y}' if st and st[0] in ('block', 'liquid')
                           else f'Y {y}: nothing to remove', '#ffffff')
                elif y > isl.cut or not 1 <= y <= 127:
                    tag = ('Too high', self.look['danger'])
                else:
                    tag = (f'{self.block_label()} at Y {y}', '#ffffff')
        return tag

    @staticmethod
    def _cell_boxes(isl, cells, layer, y, erase, c, add, many=False, only=False):
        """Boxes for brush cells: cubes at the layer (put, remove: only where something is; only: only where a block
        is), else a plate on the ground of each column. With many, faint edges (a big fill would be a grid of
        lines)."""
        edge = 70 if many else 245
        if layer and y is not None:
            get, cls = isl.get_cell, isl.cls_table
            for x, z in cells:
                if only:
                    cell = get(x, y, z)
                    if cell is None or cls[cell & pi.ID_MASK] != pi.C_SOLID:
                        continue
                elif erase:
                    cell = get(x, y, z)
                    if cell is None or cls[cell & pi.ID_MASK] not in (pi.C_SOLID, pi.C_LIQUID):
                        continue
                add(x, y, z, x + 1, y + 1, z + 1, c, 90 if erase else 100, edge, 0.03 if erase else 0.0)
        else:
            for x, z in cells:
                col = isl.column(x, z)
                if col:
                    gy = col[2] + 1
                    add(x, gy - 0.04, z, x + 1, gy + 0.08, z + 1, c, 150, edge)

    def _paste_previews(self, isl, pl, add, acc, bad):
        """A blueprint or copy where it would land: its blocks in their colours, its objects, what it clears."""
        from gui.maprender import look
        L = look()
        ok = pl.problem is None
        c = acc if ok else bad
        top = pl.y0 + 1
        for wx, y, wz, cell in pl.blocks[:40000]:
            add(wx, y, wz, wx + 1, y + 1, wz + 1, tuple(L.color(cell & pi.ID_MASK)) if ok else bad,
                170 if ok else 90, 70)
            top = max(top, y + 1)
        for var, x, y, z, r, _, _ in pl.objects:
            item, w, h, dp = pi.part_size(var)
            x0, z0, x1, z1 = pi.box_of(x, z, r, w, dp)
            add(x0, y, z0, x1 + 1, y + h, z1 + 1, c, 80, 235)
            top = max(top, y + h)
        if ok and pl.clear:
            for h in pl.clear:
                o = isl.by_handle.get(h)
                if o:
                    x0, z0, x1, z1 = o.box
                    add(x0, o.y, z0, x1 + 1, o.y + o.h, z1 + 1, bad, 70, 240, 0.05)
        add(pl.x0, pl.y0, pl.z0, pl.x0 + pl.w, top, pl.z0 + pl.d, c, 0, 170, 0.03)
        lift = f' (+{self.paste_lift})' if self.paste_lift > 0 else f' ({self.paste_lift})' if self.paste_lift else ''
        n = len(pl.clear)
        text = f'Y {pl.y0}{lift}' + (f'  ·  {pl.problem}' if pl.problem else
                                     f'  ·  clears {n} plant{"s" if n != 1 else ""} or stone{"s" if n != 1 else ""}'
                                     if pl.clear else '')
        return text, '#ffffff' if ok else self.look['danger']

    def area_heights(self, x0, z0, x1, z1):
        """(top of the lowest ground, top of the highest block or object) over a world rectangle, from the surface
        map (every few columns when it is big)."""
        isl = self.isl()
        step = max(1, int(math.sqrt((x1 - x0 + 1) * (z1 - z0 + 1) / 4000)))
        lo, hi = 999, -1
        for z in range(z0, z1 + 1, step):
            for x in range(x0, x1 + 1, step):
                c = isl.column(x, z)
                if c:
                    lo, hi = min(lo, c[2] + 1), max(hi, c[0] + 1)
        for n, o in enumerate(isl.objects_in(x0, z0, x1, z1)):
            if n > 3000:
                break
            if o.y <= isl.cut:
                hi = max(hi, o.y + o.h)
        if hi < 0:
            return 40, 41
        return lo, max(hi, lo + 1)

    # ---------------------------------------------------------------- habitats from recipes
    def load_recipes(self):
        """What each habitat needs, from data/habitat_recipes.json (tools/extract_habitat_tables.py)."""
        if self.recipes:
            return
        try:
            with open(os.path.join(pi.DATA, 'habitat_recipes.json'), encoding='utf-8') as f:
                rows = json.load(f)
        except (OSError, ValueError):
            rows = []
        self.recipes = {f'{r["dex"]}': r for r in rows}

    def recipe_needs(self, r):
        """Readable list of what a recipe places."""
        out = []
        for p in r['parts']:
            if p['kind'] == 'item':
                exact = ps.item_name(p['item']).lower() == p['label'].lower()
                out.append(f'{p["count"]} × {ps.item_name(p["item"])}' + ('' if exact else f' (for "{p["label"]}")'))
            elif p['kind'] == 'liquid':
                out.append(f'{p["count"]} × {p["label"].lower()} (dug into the ground)')
        return out

    def recipe_notes(self, r):
        return [p['note'] for p in r['parts'] if p['kind'] == 'note']

    def recipe_layout(self, r):
        """Pieces of a recipe packed into a tight block: ([(variation, dx, dz, dir, on top)], liquids [(dx, dz, block)],
        width, depth). What the game wants on top of another piece (a meal on the table) goes there."""
        ground, tops = [], []
        for p in r['parts']:
            if p['kind'] == 'item':
                (tops if p.get('top_of') else ground).extend([(p['var'], p.get('top_of'))] * p['count'])
        joined = r.get('joined', ())            # these in their own arrangement, the rest behind them
        for var, *_ in joined:
            ground.remove((var, None))
        sizes = [(var, pi.part_size(var)[1], pi.part_size(var)[3]) for var, _ in ground]
        sizes.sort(key=lambda t: -(t[1] * t[2]))
        start = [(*j[:4], bool(j[4])) for j in joined]
        area = sum(w * d for _, w, d in sizes)
        row_w = max(max((w for _, w, _ in sizes), default=1), int(math.ceil(math.sqrt(area))))
        while True:         # as square as it gets with every piece touching another: the game follows them from one to the next
            out, x, z, rowd = list(start), 0, max((j[2] + 1 for j in joined), default=0), 0
            for var, w, d in sizes:
                if x and x + w > row_w:
                    x, z, rowd = 0, z + rowd, 0
                # direction 0: anchor at the box's south-west cell (box spans x..x+w-1, z-d+1..z)
                out.append((var, x, z + d - 1, 0, False))
                x += w
                rowd = max(rowd, d)
            if row_w >= sum(w for _, w, _ in sizes) or self.touching(out):
                break
            row_w += 1
        width = max((dx + pi.part_size(v)[1] for v, dx, _, _, _ in out), default=1)
        depth = z + rowd
        free = [(v, {(i, j) for i in range(dx, dx + pi.part_size(v)[1]) for j in range(dz - pi.part_size(v)[3] + 1, dz + 1)})
                for v, dx, dz, _, _ in out]
        for var, below in tops:
            _, w, _, d = pi.part_size(var)
            for v, cells in free:
                spot = v == below and next(((i, j) for i, j in sorted(cells) if all(
                    (i + a, j - b) in cells for a in range(w) for b in range(d))), None)
                if spot:
                    cells -= {(spot[0] + a, spot[1] - b) for a in range(w) for b in range(d)}
                    out.append((var, *spot, 0, True))
                    break
        liquids = []
        k = 0
        for p in r['parts']:
            if p['kind'] == 'liquid':
                for _ in range(p['count']):
                    pool = r.get('pool', ())
                    liquids.append((*(pool[k] if k < len(pool) else (k % max(1, width), depth + k // max(1, width))), p['block']))
                    k += 1
        if liquids and not r.get('pool'):
            depth += (k - 1) // max(1, width) + 1
        return out, liquids, width, depth

    @staticmethod
    def touching(pieces):
        """True if the pieces of a layout form one group, side against side."""
        left = []
        for v, dx, dz, d, _ in pieces:
            x0, z0, x1, z1 = pi.box_of(dx, dz, d, pi.part_size(v)[1], pi.part_size(v)[3])
            left.append({(x, z) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)})
        todo = [left.pop()] if left else []
        while todo:
            around = {(x + a, z + b) for x, z in todo.pop() for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))}
            near = [c for c in left if c & around]
            left = [c for c in left if not c & around]
            todo += near
        return not left

    def stamp_parts(self, ax, az):
        """Pieces of the chosen recipe with the block's corner at (ax, az): (ok, [(var, x, y, z, dir)])."""
        r, isl = self.recipe, self.isl()
        self.stamp_liquids = []
        if not r or not isl:
            return False, []
        pieces, liquids, W_, D_ = self.recipe_layout(r)
        rot = self.stamp_rot % 4

        def turn(cx, cz):
            ww, dd = W_, D_
            for _ in range(rot):
                cx, cz = cz, (ww - 1) - cx
                ww, dd = dd, ww
            return cx, cz
        placed, ok = [], True
        tops = {}
        for var, dx, dz, d, on_table in pieces:
            _, w, h, dp = pi.part_size(var)
            bx0, bz0, bx1, bz1 = pi.box_of(dx, dz, d, w, dp)
            cx, cz = turn((bx0 + bx1) / 2, (bz0 + bz1) / 2)
            nd = (d + rot) % 4
            nx0, nz0, nx1, nz1 = pi.box_of(0, 0, nd, w, dp)
            x, z = ax + round(cx - (nx0 + nx1) / 2), az + round(cz - (nz0 + nz1) / 2)
            if on_table:
                y = tops.get((x, z))
                if y is None:           # a wing of a fossil, a block up in the air
                    y = isl.ground_y(var, x, z, nd)
                    ok, y = ok and y is not None, (y or 0) + 1
            else:
                y = isl.ground_y(var, x, z, nd)
                if y is None:
                    ok = False
                    y = 0
                else:
                    for c in isl._cells_of(var, x, y, z, nd):
                        tops[(c[0], c[2])] = max(tops.get((c[0], c[2]), 0), y + h)
            if isl.blocked(var, x, y, z, nd):
                ok = False
            placed.append((var, x, y, z, nd))
        cells = set()
        for var, x, y, z, d in placed:
            for c in isl._cells_of(var, x, y, z, d):
                if c[:3] in cells:
                    ok = False
                cells.add(c[:3])
        for dx, dz, bid in liquids:
            cx, cz = turn(dx, dz)
            x, z = ax + int(cx), az + int(cz)
            col = isl.column(x, z)
            if not col or col[0] != col[2] or any(True for _ in isl.objects_in(x, z, x, z)):
                ok = False
            self.stamp_liquids.append((x, z, bid))
        return ok, placed

    def stamp_here(self, wx, wz):
        ok, parts = self.stamp_parts(wx, wz)
        if not parts and not self.stamp_liquids:
            return
        if not ok:
            return self.app.toast('Not enough free, dry ground here for this habitat.', 'err')
        isl, on = self.isl(), {p['var'] for p in self.recipe['parts'] if p.get('on')}       # a campfire has to burn
        try:
            for x, z, bid in self.stamp_liquids:
                isl.set_liquid([(x, z)], bid)
            isl.refresh()
            for var, x, y, z, d in sorted(parts, key=lambda t: t[2]):
                isl.add_object(var, x, y, z, d, on=var in on)
        except pi.EditError as ex:
            return self.fail(ex)
        self.commit(f'Built a habitat: {self.recipe["name"]}')

    # ---------------------------------------------------------------- items: which, and their colours
    def copy_vars(self, item):
        """Variations of the true copies of an item (the 99 other jump rope trophies)."""
        ids = pit.copies(item)
        if not ids:
            return ()
        by = {t[0]: t[1] for t in self.placeable()}
        return tuple(by[i] for i in ids if i in by)

    def knows(self, kind, i):
        """False for something game 3.0.0 added when the open save is older."""
        return not self.app.save or self.app.save.common.knows(kind, i)

    def placeable(self):
        if not hasattr(self, '_placeable'):
            seen, out = set(), []
            px.map_part(0)
            newer = ps.NEW_IN_300.get('variation', ())
            # an item's first variation, but one the older game knows before the ones 3.0.0 added
            for var, (base, item, w, h, d, *_) in sorted(px._MAP_PARTS.items(), key=lambda v: (v[0] in newer, v[0])):
                if PLACE_AS.get(item, var) != var:
                    continue
                if item and item not in seen and ps.item_name(item) and not ps.item_name(item).startswith('Item '):
                    seen.add(item)
                    out.append((item, var, (max(1, w), max(1, h), max(1, d))))
            # by the catalogue's categories, then by name
            order = {k: n for n, (k, _) in enumerate(pit.CATALOGUE)}
            out.sort(key=lambda t: (order[pit.catalogue_category(t[0])], i18n.sort_key(ps.item_name(t[0]))))
            self._placeable = out
        return self._placeable

    def paint_for(self, var):
        """The colours (part 1, 2, 3) an item of this variation is placed in, None if it takes no paint."""
        n = pi.paint_parts(pi.part_size(var)[0]) if var else 0
        return tuple(c if k < n else 0 for k, c in enumerate(self.item_paint)) if n else None

    def paint_words(self, paint, n=3):
        """'rose', or 'rose, own colour, blue' for parts in different colours."""
        ps_ = paint[:max(1, n)]
        return ', '.join(pi.paint_label(c) for c in (ps_[:1] if len(set(ps_)) == 1 else ps_))

    def dyeing(self):
        """True while Items repaints what is there instead of placing."""
        return self.tool == 'place' and self.dye_only

    def dye_paint(self, o, own=False):
        """The colours Repaint gives an object: the ones picked, for the part picked (or all)."""
        n = pi.paint_parts(o.item) or 1
        return [(0 if own else self.item_paint[k]) if k < n and self.item_part in (None, k) else c
                for k, c in enumerate(o.paint)]

    def preview_of(self, now=(None, 0)):
        """(variation, packed paint) for the 3D preview, which shows `now`: the item picked in its colours, or with
        Repaint the one under the pointer as it would become."""
        o = self.isl().by_handle.get(self.hover_obj) if self.dyeing() and self.view_data and self.hover_obj is not None \
            else None
        if o is not None and pi.dyeable(o.item):
            return o.var, pi.pack_paint(*self.dye_paint(o))
        if self.dyeing() and now[0]:
            return now
        paint = self.paint_for(self.place_var)
        return self.place_var, pi.pack_paint(*paint) if paint else 0

    def dye_color(self, o):
        c = self.dye_paint(o)[self.item_part or 0] if pi.dyeable(o.item) else None
        return rgb(self.look['danger'] if c is None else pi.PAINT_COLORS[c][1] if c in pi.PAINT_COLORS else '#ffffff')

    def dye_text(self, o):
        if not pi.dyeable(o.item):
            return f'{o.name}: takes no paint'
        n = pi.paint_parts(o.item) or 1
        if self.item_part is not None and self.item_part >= n:
            return f'{o.name}: has no part {self.item_part + 1}'
        return f'Repaint {o.name}: {self.paint_words(self.dye_paint(o), n)}'

    def dye_here(self, o):
        """Give one object the colours of the stroke (self.drag)."""
        d, isl = self.drag, self.isl()
        if o.handle in d['done']:
            return
        d['done'].add(o.handle)
        want = self.dye_paint(o, d['own'])
        if not pi.dyeable(o.item) or tuple(want) == o.paint:
            if len(d['done']) == 1 and not pi.dyeable(o.item):
                self.app.toast(f'{o.name[:1].upper()}{o.name[1:]} takes no paint.', 'info')
            return
        name, n = o.name, pi.paint_parts(o.item) or 1
        try:
            isl.set_paint([o.handle], None, want)
        except pi.EditError as ex:
            self.drag = None
            return self.fail(ex)
        d['count'] += 1
        d['what'] = (name, self.paint_words(want, n)) if d['what'] in (None, (name, self.paint_words(want, n))) else ()
        self.after_edit_light()

    # ---------------------------------------------------------------- blocks and brushes
    def block_label(self, color=None):
        """The block the paint tool puts, with its colour: 'plaster wall, rose'."""
        n = self.block_color if color is None else color
        name = pi.block_name(self.paint_block)
        return f'{name}, {pi.PAINT_COLORS[n][0]}' if n in pi.PAINT_COLORS and pi.takes_paint(self.paint_block) else name

    def repainting(self):
        return self.tool == 'paint' and self.repaint

    def shape(self):
        return self.brush_shapes.get(self.tool, 'square')

    def erasing(self):
        """True while painting removes blocks (one-layer view: the Remove chip, or a right-button stroke; 3D: Remove
        blocks, or a right click)."""
        if self.tool != 'paint' or self.repaint or \
                (self.view_mode != 'layer' if not self.mode3d else self.op3d == 'paint'):
            return False
        d = self.drag
        if d and d.get('kind') in ('brush', 'rect'):
            return d.get('mode') == 'erase' or bool(d.get('erase'))
        return self.op3d == 'erase' if self.mode3d else self.layer_erase_mode()

    def carry_hint(self):
        d = self.drag
        if d and d.get('carry'):
            return ('Click: place the copy' if d['carry'] == 'copy' else 'Click: put it down') + \
                '  ·  Right-click or Esc: cancel'
        return None

    def hint_text(self):
        """What a click does now, in one line."""
        sh = self.shape()
        size = '' if sh in ('box', 'fill') else '  ·  [ ]: brush size'
        if self.mode3d:
            return self.hint_text3d(sh, size)
        if self.tool == 'paint' and self.repaint:
            paint = {'fill': 'Click: repaint the patch', 'box': 'Drag: repaint a box'}.get(
                sh, 'Click or drag: repaint  ·  Shift-click: line') + '  ·  Right-click: own colour' + size
        elif self.tool == 'paint' and self.view_mode == 'layer':
            y = self.view_y
            paint = {'fill': f'Click: fill at Y {y}  ·  Right-click: empty',
                     'box': f'Drag: a box at Y {y}  ·  Right-drag: empty'}.get(
                sh, f'Put blocks at Y {y}  ·  Right-click: remove  ·  Shift-click: line') + size
        else:
            paint = {'fill': 'Click: fill the patch', 'box': 'Drag: paint a box'}.get(
                sh, 'Click or drag: paint  ·  Shift-click: line') + size
        text = self.carry_hint() or {
            'select': 'Click: select  ·  Shift-drag: box  ·  Right-click: more  ·  Drag a home pin: move in',
            'place': 'Click an item: repaint it  ·  Right-click: own colour' if self.dye_only else
                     ('Click: place' if self.view_mode != 'layer' else f'Click: place at Y {self.view_y}')
                     + '  ·  R: turn  ·  Right-click: stop',
            'paint': paint,
            'height': self.height_line() + (size if sh != 'box' else '  ·  Drag: a box'),
            'habitat': 'Click: build here  ·  R: turn',
            'stamp': 'Click: build  ·  R: turn  ·  PgUp / PgDn: height  ·  Right-click: stop'
                     if self.paste_bp else 'Pick a blueprint, or copy with Ctrl+C',
            'pick': 'Click an object or the ground to use it'}[self.tool]
        if self.view_mode != 'all' and self.tool not in ('stamp',):
            text += '  ·  PgUp / PgDn: layer'
        return text

    def hint_text3d(self, sh, size):
        turn = '  ·  Middle drag: turn'
        if self.tool == 'paint' and self.repaint:
            paint = {'fill': 'Click: repaint the patch', 'box': 'Drag: repaint a box'}.get(
                sh, 'Click a block: repaint it  ·  Shift-click: line') + '  ·  Right-click: own colour' + size
        elif self.tool == 'paint':
            op = self.op3d
            if op == 'paint':
                paint = {'fill': 'Click: fill the patch', 'box': 'Drag: paint a box'}.get(
                    sh, 'Click or drag: paint, walls too  ·  Shift-click: line') + size
            else:
                other = 'Right-click: remove' if op == 'put' else 'Right-click: put one'
                paint = {'fill': 'Click: fill at that height', 'box': 'Drag: a box at that height'}.get(
                    sh, ('Click a face: put a block' if op == 'put' else 'Click: remove a block')
                    + '  ·  Shift-click: line') + f'  ·  {other}' + size
        else:
            paint = ''
        text = self.carry_hint() or {
            'select': 'Click: select  ·  Drag: move  ·  Right-click: more  ·  Shift-drag: box' + turn,
            'place': ('Click an item: repaint it  ·  Right-click: own colour' if self.dye_only else
                      'Click: place  ·  R: turn  ·  Right-click: stop') + turn,
            'paint': paint + turn,
            'height': self.height_line() + (size if sh != 'box' else '  ·  Drag: a box') + turn,
            'habitat': 'Click: build here  ·  R: turn' + turn,
            'stamp': ('Click: build  ·  R: turn  ·  PgUp / PgDn: height  ·  Right-click: stop'
                      if self.paste_bp else 'Pick a blueprint, or copy with Ctrl+C') + turn,
            'pick': 'Click an object or block to use it'}[self.tool]
        if self.view_mode != 'all' and self.tool not in ('stamp',):
            text += '  ·  PgUp / PgDn: layer'
        return text

    def height_line(self):
        return {'raise': 'Click: raise  ·  Right-click: lower',
                'lower': 'Click: lower  ·  Right-click: raise',
                'flatten': f'Drag: flatten to Y {self.flatten_y}  ·  Right-click: copy a height'}[self.height_mode]

    def brush_cells(self, wx, wz):
        size = self.height_brush if self.tool == 'height' else self.brush
        sh = self.shape()
        if sh in ('box', 'fill'):
            return [(wx, wz)]
        lo, hi = -((size - 1) // 2), size // 2
        return [(wx + dx, wz + dz) for dz in range(lo, hi + 1) for dx in range(lo, hi + 1)]

    def face_mode(self, hit):
        """3D: True when the paint brush lies flat on the wall hit (Paint blocks or Repaint, square brush, a side
        face)."""
        return bool(self.mode3d and self.tool == 'paint' and hit is not None and hit.y is not None and hit.n
                    and not hit.n[1] and self.shape() == 'square' and (self.op3d == 'paint' or self.repaint))

    def face_cells(self, x, y, z, n):
        """The blocks a wall brush covers: a brush square on the wall facing n around block (x, y, z). Each spot
        takes the first block met looking back from in front of the wall, so a rough cliff side is painted where
        it shows."""
        isl = self.isl()
        get, cls = isl.get_cell, isl.cls_table
        lo, hi = -((self.brush - 1) // 2), self.brush // 2
        out = []
        for a in range(lo, hi + 1):
            for dy in range(lo, hi + 1):
                cx, cy, cz = (x, y + dy, z + a) if n[0] else (x + a, y + dy, z)
                if not 1 <= cy <= 127:
                    continue
                for t in range(3, -4, -1):
                    c = get(cx + n[0] * t, cy, cz + n[2] * t)
                    if c is None:
                        break
                    if cls[c & pi.ID_MASK] == pi.C_SOLID:
                        if t < 3:           # 3 in front is already solid: no wall shows there
                            out.append((cx + n[0] * t, cy, cz + n[2] * t))
                        break
        return out

    def face_apply(self, x, y, z):
        """One dab of a wall stroke (self.drag kind 'face') at block (x, y, z)."""
        d = self.drag
        isl = self.isl()
        cells = [c for c in self.face_cells(x, y, z, d['n']) if c not in d['done']]
        if not cells:
            return
        d['done'].update(cells)
        try:
            n = isl.paint_cells(cells, self.paint_block, d['color']) if d['mode'] == 'paint' \
                else isl.recolor_cells(cells, d['color'])
        except pi.EditError as ex:
            self.drag = None
            return self.fail(ex)
        d['count'] += n
        if n:
            cols = isl.take_dirty()
            if cols:
                self.cols_changed(cols)
                self.terrain.update()

    @staticmethod
    def line_cells(a, b):
        """Cells on a straight line from a to b (Bresenham)."""
        (x0, z0), (x1, z1) = a, b
        dx, dz = abs(x1 - x0), -abs(z1 - z0)
        sx, sz = (1 if x0 < x1 else -1), (1 if z0 < z1 else -1)
        err, out = dx + dz, []
        while True:
            out.append((x0, z0))
            if (x0, z0) == (x1, z1) or len(out) > 4096:
                return out
            e2 = 2 * err
            if e2 >= dz:
                err += dz
                x0 += sx
            if e2 <= dx:
                err += dx
                z0 += sz

    # ---------------------------------------------------------------- the selected area
    def area_text(self):
        """What a copy of the box selection would take."""
        isl = self.isl()
        if not isl or not self.sel_box:
            return ''
        key = (self.area, self.sel_box, self.sel_ys, isl.objects_version, len(isl.history))
        if getattr(self, '_sel_cells', None) is None or self._sel_cells[0] != key:
            cells = isl.built_cells(*self.sel_box, *(self.sel_ys or ()))
            low = self.area_heights(*self.sel_box)[0] - 4          # a few below the lowest ground: ponds, paths
            deep = sum(c[1] < low for c in cells) + sum(isl.by_handle[h].y < low for h in self.selection
                                                        if h in isl.by_handle) if self.sel_ys is None else 0
            self._sel_cells = (key, len(cells), deep)
        _, n, deep = self._sel_cells
        text = (f'{n:,} built block{"s" if n != 1 else ""} in the area, copied with it'
                if n else 'Only objects in the area')
        return text + (f'\n{deep:,} of all this is deep underground: set Y to leave it out' if deep else '')

    @property
    def sel_box(self):
        return self._sel_box

    @sel_box.setter
    def sel_box(self, box):
        self._sel_box = box
        if box is None:
            self.sel_ys = None

    def area_shown(self):
        return self.sel_box is not None and self.tool == 'select' and self.view_data is not None

    def area_full(self):
        """The area as (x0, y0, z0, x1, y1, z1); with all heights taken, y runs over what stands there."""
        x0, z0, x1, z1 = self.sel_box
        if self.sel_ys is None:
            key = (self.area, self.sel_box, self.isl().objects_version, len(self.isl().history), self.isl().cut)
            if getattr(self, '_area_ys', None) is None or self._area_ys[0] != key:
                lo, hi = self.area_heights(x0, z0, x1, z1)
                self._area_ys = (key, (max(1, min(lo, 127)), max(1, min(hi - 1, 127))))
            y0, y1 = self._area_ys[1]
        else:
            y0, y1 = self.sel_ys
        return x0, y0, z0, x1, y1, z1

    def area_limits(self):
        isl = self.isl()
        return isl.x0, 1, isl.z0, isl.x0 + isl.width - 1, 127, isl.z0 + isl.height - 1

    def area_objects(self):
        """Handles of the objects in the area. An object belongs to the height it stands at: a bookcase on the ground
        floor is not part of the floor above that it reaches into."""
        isl, (x0, z0, x1, z1) = self.isl(), self.sel_box
        y0, y1 = self.sel_ys or (0, 127)
        whole = self.whole()
        out = []
        for o in isl.objects_in(x0, z0, x1, z1):
            if o.y > isl.cut or not y0 <= o.y <= y1:
                continue
            bx0, bz0, bx1, bz1 = o.box
            if whole and not (x0 <= bx0 and z0 <= bz0 and bx1 <= x1 and bz1 <= z1 and
                              (self.sel_ys is None or o.y + o.h - 1 <= y1)):
                continue
            out.append(o.handle)
        return out

    def set_area(self, box, ys, live=False):
        """Select an exact area: its objects, and its blocks for a copy. live: a grip is moving, leave the slow parts
        of the panel for when it stops."""
        self.sel_box = tuple(box)
        self.sel_ys = tuple(ys) if ys else None
        self._sel_cells = None
        self.selection = self.area_objects()
        if live:
            self.show_area()
        else:
            self.update_inspector()
        self.overlay.update()

    def drag_area(self, box, height=False):
        x0, y0, z0, x1, y1, z1 = box
        ys = (y0, y1) if height or self.sel_ys else None
        if (x0, z0, x1, z1) != self.sel_box or ys != self.sel_ys:
            self.set_area((x0, z0, x1, z1), ys, live=True)

    def set_area_heights(self, ys):
        if self.sel_box is not None and self.view_data:
            self.set_area(self.sel_box, ys)

    def paint_selection(self, value):
        isl = self.isl()
        if not isl:
            return
        dye = [h for h in self.selection if h in isl.by_handle and pi.dyeable(isl.by_handle[h].item)
               and (self.paint_part or 0) < (pi.paint_parts(isl.by_handle[h].item) or 1)]    # only items with that part
        if not dye:
            return
        try:
            n = isl.set_paint(dye, self.paint_part, value)
        except pi.EditError as ex:
            return self.fail(ex)
        if not n:
            return
        what = isl.by_handle[dye[0]].name if len(dye) == 1 else f'{n} objects'
        part = '' if self.paint_part is None else f' (part {self.paint_part + 1})'
        self.commit(f'Painted {what} {pi.paint_label(value)}{part}' if value else f'Removed the paint{part} from {what}')

    # ---------------------------------------------------------------- residents' homes
    def habitats_by_area(self):
        out = {}
        for a, isl in (self.app.save.islands.items() if self.app.save else ()):
            out[a] = {h.uid: h for h in isl.habitats}
        return out

    def habitat_at(self, wx, wz):
        isl = self.isl()
        if not isl:
            return None
        return next((h for h in isl.habitats if h.min[0] <= wx <= h.max[0] and h.min[2] <= wz <= h.max[2]), None)

    def move_resident(self, index, h):
        name = ps.name_of(ps.VILLAGER_NAMES, index, 'Resident')
        swapped = []

        def run():
            swapped.append(px.move_resident(self.c, index, self.area, h, self.habitats_by_area(), index in self.app.save.missing()))
        if self.app.do(f'Moved {name} into the {h.name}', run) and swapped and swapped[0] is not None:
            self.app.toast(f'{name} and {ps.name_of(ps.VILLAGER_NAMES, swapped[0], "the other resident")} swapped '
                           'homes (experimental: check them in game)', 'info')
        self.update_markers()
        self.update_side()
        self.update_inspector()

    # ---------------------------------------------------------------- the pointer
    def obj_at(self, hit):
        """The object a hit is on: the one the 3D ray met, or on the 2D map the top one in its column."""
        if hit.y is not None:
            return hit.obj
        return self.view_data.isl.object_at(hit.x, hit.z)

    @staticmethod
    def cell_on(hit, y):
        """Column under the pointer at height y: in 3D where its ray crosses that height, on the 2D map the hit's."""
        p = hit.on_plane(y)
        return (math.floor(p[0]), math.floor(p[1])) if p else (hit.x, hit.z)

    @staticmethod
    def place_spot(hit):
        """(x, z, top) where the place tool puts an object: the column, and in 3D the empty cell in front of the face
        the pointer is on (the object is set down from there); top is None on the 2D map (on the ground)."""
        if hit.y is None:
            return hit.x, hit.z, None
        x, y, z = hit.target()
        return x, z, y

    @staticmethod
    def is_piece(var):
        """A piece of a building: roof, wall, window, door, beam..."""
        return pit.catalogue_category(pi.part_size(var)[0]) == PIECES

    def place_y(self, var, hit, x, z, top):
        """Height the place tool puts an object at. A piece of a building clicked against an object or a built block
        in 3D stays at the height pointed at; everything else stands on what is below (stand_y)."""
        if top is not None and self.is_piece(var) and (
                hit.obj is not None or hit.bid is not None and pi.block_kind(hit.bid) == pi.K_BUILD):
            return top
        return self.stand_y(var, x, z, self.place_dir, top)

    def stand_y(self, var, x, z, d, top=None):
        """Height an object anchored at (x, z) would stand at: on the 2D map one above the highest ground under its
        footprint, or with one layer showing at that very height (on top of the blocks if the layer has some there);
        in 3D on the highest block under its footprint at or below `top`, so it can go into caves, under roofs and onto
        platforms. None if there is no ground."""
        isl = self.isl()
        _, w, h, dp = pi.part_size(var)
        if top is None:
            if self.view_mode == 'layer':
                y = self.view_y
                for u in range(w):
                    for v in range(dp):
                        cx, cz = pi.local_to_world(x, z, d, u, v)
                        c = isl.get_cell(cx, y, cz)
                        if c is None or isl.cls_table[c & pi.ID_MASK] == pi.C_SOLID:
                            return isl.ground_y(var, x, z, d)
                return y
            return isl.ground_y(var, x, z, d)
        best = None
        get, cls = isl.get_cell, isl.cls_table
        for u in range(w):
            for v in range(dp):
                cx, cz = pi.local_to_world(x, z, d, u, v)
                for y in range(min(top, 127), 0, -1):
                    c = get(cx, y - 1, cz)
                    if c is None:
                        break
                    if cls[c & pi.ID_MASK] == pi.C_SOLID:
                        best = y if best is None else max(best, y)
                        break
        return best

    def press(self, hit, btn, shift=False, ctrl=False):
        """A button went down ('left', 'right' or 'middle') on what a Hit describes. False: the view may use the press."""
        v = self.view_data
        if not v or hit is None:
            return False
        isl = v.isl
        wx, wz = hit.x, hit.z
        in3d = hit.y is not None
        if self.pick_cut and btn == 'left':
            self.pick_cut = False
            top = (hit.obj.y if hit.obj else hit.y) if in3d else isl.top_at(wx, wz)
            self.update_hint()
            self.set_cursor()
            if top is None or top < 3:
                self.app.toast('Nothing to look under there.', 'info')
                return True
            self.set_view('below' if self.view_mode == 'all' else self.view_mode, top - 1)
            self.app.toast(f'Showing everything below Y {top}', 'info')
            return True
        if self.tool == 'select':
            d = self.drag
            if d and d.get('carry'):
                # carrying (Grab, Copy): left click puts it down, right click puts it back
                if btn == 'left':
                    self.drop_carry()
                elif btn == 'right':
                    self.cancel_carry()
                return True
            if btn == 'right':
                o = self.obj_at(hit) if self.opts['objects'] else None
                if o:
                    self.object_menu(o, hit)
                    return True
                if in3d:
                    self.ground_menu(hit)       # a click: the 3D view keeps right drags to itself
                    return True
                return False                    # 2D: a pan, or a click (MapView then asks for ground_menu)
            if btn != 'left':
                return False
            grip = self.grip_at(hit) if not in3d and self.area_shown() else None
            if grip:
                self.drag = dict(kind='edge', key=grip, box=self.sel_box)
                return True
            if shift:
                # corners in world coordinates; in 3D the box follows the height it was started at
                self.drag = dict(kind='box', a=hit.pt, b=hit.pt, add=ctrl,
                                 plane=hit.p[1] if hit.p else None)
                return True
            o = self.obj_at(hit) if self.opts['objects'] else None
            if o:
                if ctrl:
                    if o.handle in self.selection:
                        self.selection.remove(o.handle)
                    else:
                        self.selection.append(o.handle)
                elif o.handle not in self.selection:
                    self.selection = [o.handle]
                    self.sel_box = None
                self.sel_habitat = None
                if o.handle in self.selection:
                    # in 3D the drag slides along the height the object stands at
                    self.drag = dict(kind='move', start=self.cell_on(hit, o.y), dx=0, dz=0, grab=o.handle, bad=None,
                                     moved=False, plane=o.y if in3d else None)
                self.update_inspector()
                self.overlay.update()
                self.habitats_item.update()
                return True
            # empty ground: habitat, or clear the selection and pan
            hab = None
            if self.opts['habitats']:
                hab = next((h for h in isl.habitats if h.min[0] <= wx <= h.max[0] and h.min[2] <= wz <= h.max[2]), None)
            changed = bool(self.selection) or hab is not self.sel_habitat or self.sel_box is not None
            if not ctrl:
                self.selection = []
                self.sel_box = None
            self.sel_habitat = hab
            if changed:
                self.update_inspector()
                self.overlay.update()
                self.habitats_item.update()
            return False
        if self.tool == 'pick':
            if btn != 'left':
                return False
            o = self.obj_at(hit)
            if o:
                self.place_var, self.place_dir, self.place_copies = o.var, o.dir, ()
                if pi.dyeable(o.item):
                    self.item_paint, self.item_part = list(o.paint), None       # its colours come along
                self._place_filled = False
                if self.dye_only:
                    self.set_dye_only(False)        # a picked item is one to place
                self.set_tool('place')
                return True
            col = isl.column(wx, wz)
            # in 3D the block clicked (a wall too), on the 2D map the ground of the column; its paint comes along
            bid = hit.bid if in3d else col[3] if col else None
            if bid is not None and pi.block_kind(bid) in (pi.K_TERRAIN, pi.K_BUILD):
                cy = hit.y if in3d else col[2]
                cell = isl.get_cell(hit.x if in3d else wx, cy, hit.z if in3d else wz) if cy is not None else None
                self.use_block(bid, pi.cell_paint(cell))
            return True
        if self.tool == 'habitat':
            if btn == 'right':
                self.set_tool('select')
                return True
            if btn == 'left':
                if not self.recipe:
                    self.app.toast('Pick a habitat from the list first.', 'info')
                else:
                    self.stamp_here(wx, wz)
                    self.stamp_ghost = self.stamp_parts(wx, wz)
                    self.overlay.update()
                return True
            return False
        if self.dyeing():
            o = self.obj_at(hit)
            if o is None or btn == 'right' and not pi.dyeable(o.item):
                if btn == 'right':
                    self.set_tool('select')
                    return True
                return False                    # the ground: the camera (3D) or the map (2D) moves
            if btn not in ('left', 'right'):
                return False
            self.drag = dict(kind='dye', own=btn == 'right', done=set(), count=0, what=None)
            self.dye_here(o)
            return True
        if self.tool == 'place':
            if btn == 'right':
                self.set_tool('select')
                return True
            if btn != 'left' or self.place_var is None:
                return btn == 'left'
            self.drag = dict(kind='place', done=set(), count=0)
            x, z, top = self.place_spot(hit)
            self.place_here(x, z, self.place_y(self.place_var, hit, x, z, top))
            return True
        if self.tool == 'stamp':
            if btn == 'right':
                self.set_tool('select')
                return True
            if btn == 'left':
                if not self.paste_bp:
                    self.app.toast('Pick a blueprint first, or copy something with Ctrl+C.', 'info')
                else:
                    self.paste_here(wx, wz)
                return True
            return False
        if self.tool in ('paint', 'height'):
            if btn not in ('left', 'right'):
                return False
            # blocks at one height (2D: the one-layer view; 3D: Put / Remove blocks), or the ground of each column
            repaint = self.repainting()
            layer = self.tool == 'paint' and (in3d or self.view_mode == 'layer' if repaint else
                                              self.op3d != 'paint' if in3d else self.view_mode == 'layer')
            if self.tool == 'paint' and btn != 'left' and not layer and not repaint:
                return False
            color = self.block_color if btn == 'left' else 0
            if self.face_mode(hit):
                # 3D, a wall: the brush lies flat on it, and the stroke keeps to that side
                self.drag = dict(kind='face', mode='recolor' if repaint else 'paint', n=hit.n, done=set(), count=0,
                                 color=color, last=(hit.x, hit.y, hit.z))
                self.face_at = hit
                self.face_apply(hit.x, hit.y, hit.z)
                return True
            if repaint:
                # Repaint only: the colour picked (left) or the block's own colour back (right), nothing else changes
                mode = 'recolor'
            elif self.tool == 'paint':
                chip = self.op3d == 'erase' if in3d else self.layer_erase_mode()
                mode = ('erase' if (btn == 'right') != chip else 'put') if layer else 'paint'
            else:
                mode = self.height_mode
                if btn == 'right':
                    if mode == 'flatten':
                        col = isl.column(wx, wz)
                        if col:
                            self.flat_spin.setValue(col[2])
                            self.app.toast(f'Flatten height set to Y {col[2]}', 'info')
                        return True
                    mode = 'lower' if mode == 'raise' else 'raise'
            # 3D: a new block goes in front of the face clicked, a removal takes the block clicked; the rest of the
            # stroke keeps to that height (y), along a flat plane at its bottom (put) or its top (remove)
            y = plane = None
            if in3d and layer and mode == 'recolor':
                if hit.y is None:
                    return True
                y, plane = hit.y, hit.y + 1          # the block clicked, a wall too
            elif in3d and layer:
                if mode == 'put':
                    wx, y, wz = hit.target()
                    if not 1 <= y <= 127:
                        self.app.toast('Blocks go between Y 1 and Y 127.', 'err')
                        return True
                    if y > isl.cut:
                        self.app.toast(f'Y {y} is above the look-inside height: raise it first.', 'err')
                        return True
                    plane = y
                else:
                    y, plane = hit.y, hit.y + 1
            sh = self.shape()
            if sh == 'fill' and self.tool == 'paint':
                self.fill_here(wx, wz, mode, y, color)
                return True
            if sh == 'box':
                self.drag = dict(kind='rect', mode=mode, a=(wx, wz), b=(wx, wz), erase=mode == 'erase', y=y,
                                 plane=plane, color=color)
                self.overlay.update()
                return True
            line = shift and self.last_brush and self.last_brush[0] == self.area
            if line and y is not None and self.last_brush[2] is not None:
                # 3D: a Shift-click line stays at the height of the point it starts from, so a row stays level
                y = self.last_brush[2]
                plane = y if mode == 'put' else y + 1
            self.drag = dict(kind='brush', mode=mode, done=set(), count=0, y=y, plane=plane, color=color)
            if line:
                for cx, cz in self.line_cells(self.last_brush[1], (wx, wz)):
                    self.brush_apply(cx, cz)
            else:
                self.brush_apply(wx, wz)
            self.last_brush = (self.area, (wx, wz), y)
            return True
        return False

    def move(self, hit, e=None):
        v = self.view_data
        if not v:
            return
        self.last_hit = hit
        if hit is None:
            return self.hover_none()
        isl = v.isl
        wx, wz = hit.x, hit.z
        self.hover_info(wx, wz, hit)
        self.show_tip(hit)
        if self.pick_cut:
            self.overlay_changed()          # 3D: the height a click would hide from
        d = self.drag
        if d and d['kind'] == 'edge':
            # a side of the selected area, on the 2D map
            (axis, end), box = d['key'], list(d['box'])
            i = (0 if axis == 0 else 1) + 2 * end
            v_ = round(hit.pt[0] if axis == 0 else hit.pt[1])
            box[i] = min(v_, box[i + 2]) if end == 0 else max(v_ - 1, box[i - 2])
            x0, _, z0, x1, _, z1 = self.area_limits()
            box = (max(x0, box[0]), max(z0, box[1]), min(x1, box[2]), min(z1, box[3]))
            if box != self.sel_box:
                self.set_area(box, self.sel_ys, live=True)
            return
        if not self.mode3d:
            self.hover_grip(self.grip_at(hit) if self.area_shown() and not d else None)
        if self.dyeing():
            o = self.obj_at(hit)
            if (o.handle if o else None) != self.hover_obj:
                self.hover_obj = o.handle if o else None
                self.show_preview()
                self.overlay.update()
            if d and d['kind'] == 'dye' and o:
                self.dye_here(o)
            return
        if self.tool == 'habitat':
            self.brush_at = (wx, wz)
            if self.recipe:
                self.stamp_ghost = self.stamp_parts(wx, wz)
                self.overlay.update()
            return
        if self.tool == 'stamp':
            if (wx, wz) != self.brush_at:
                self.brush_at = (wx, wz)
                self.replan()
            return
        if self.tool == 'paint' and d and d['kind'] == 'face':
            if hit.y is not None:
                # fill in the blocks between two mouse events, so a quick stroke leaves no gaps
                (x0, y0, z0), (x1, y1, z1) = d['last'], (hit.x, hit.y, hit.z)
                k = max(abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), 1)
                for i in range(1, min(k, 64) + 1):
                    f = i / k
                    self.face_apply(round(x0 + (x1 - x0) * f), round(y0 + (y1 - y0) * f), round(z0 + (z1 - z0) * f))
                d['last'] = (x1, y1, z1)
                self.face_at = hit
            self.overlay.update()
            return
        self.face_at = hit if self.face_mode(hit) else None
        if self.tool in ('paint', 'height'):
            # the height the brush works at: a stroke's own, or in 3D the cell a click would put or remove
            by = d.get('y') if d else None
            if hit.y is not None and not d and self.repainting():
                by = hit.y
            elif hit.y is not None and not d and self.tool == 'paint' and self.op3d != 'paint':
                if self.op3d == 'put':
                    wx, by, wz = hit.target()
                else:
                    by = hit.y
            moved = (wx, wz) != self.brush_at or by != self.brush_y
            self.brush_at, self.brush_y = (wx, wz), by
            if d and d['kind'] == 'brush':
                # fill in the cells between two mouse events, so a quick stroke leaves no gaps
                prev = self.last_brush[1] if self.last_brush and self.last_brush[0] == self.area else (wx, wz)
                for cx, cz in self.line_cells(prev, (wx, wz))[1:] or [(wx, wz)]:
                    self.brush_apply(cx, cz)
                self.last_brush = (self.area, (wx, wz), d.get('y'))
            elif d and d['kind'] == 'rect':
                d['b'] = (wx, wz)
            elif moved and self.tool == 'paint' and self.shape() == 'fill':
                fp = self.fill_preview
                if not (fp and (wx, wz) in fp['set'] and fp['key'] == self.fill_key()):
                    self.fill_timer.start()
            self.overlay.update()
            return
        if self.tool == 'place':
            if self.place_var is not None:
                x, z, top = self.place_spot(hit)
                y = self.place_y(self.place_var, hit, x, z, top)
                ok = y is not None and isl.no_place(self.place_var, x, y, z, self.place_dir) is None
                self.ghost = (self.place_var, x, y or 0, z, self.place_dir, ok)
                if d and d['kind'] == 'place':
                    self.place_here(x, z, y)
                self.overlay.update()
            return
        if d and d['kind'] == 'box':
            d['b'] = hit.pt
            self.overlay.update()
            return
        if d and d['kind'] == 'move':
            dx, dz = wx - d['start'][0], wz - d['start'][1]
            if (dx, dz) != (d['dx'], d['dz']):
                d['dx'], d['dz'], d['moved'] = dx, dz, True
                d['bad'] = self.check_move(dx, dz, follow=True, copy=d.get('carry') == 'copy')
                self.overlay.update()
            return
        if self.tool in ('select', 'pick'):
            o = self.obj_at(hit) if self.opts['objects'] else None
            h = o.handle if o else None
            cell = (hit.x, hit.y, hit.z) if hit.y is not None and o is None else None    # 3D: the block under it
            if h != self.hover_obj or cell != self.hover_cell:
                self.hover_obj, self.hover_cell = h, cell
                self.overlay.update()

    def release(self, hit, e=None):
        d = self.drag
        if d and d.get('carry'):
            return          # carrying (Grab, Copy): only a click puts it down
        self.drag = None
        v = self.view_data
        if not d or not v:
            return
        isl = v.isl
        if d['kind'] == 'edge':
            self.update_inspector()
            self.overlay.update()
        elif d['kind'] == 'dye':
            if d['count']:
                if d['what']:
                    name, words = d['what']
                    if d['count'] > 1:
                        name = f'{d["count"]} × {name}'
                    self.commit(f'Removed the paint from {name}' if d['own'] else f'Painted {name} {words}')
                else:
                    self.commit(f'{"Removed the paint from" if d["own"] else "Painted"} {d["count"]} items')
        elif d['kind'] == 'box':
            (ax, az), (bx, bz) = d['a'], d['b']
            x0, x1 = sorted((ax, bx))
            z0, z1 = sorted((az, bz))
            box = (math.floor(x0), math.floor(z0), math.floor(x1), math.floor(z1))
            before = self.selection if d['add'] else []
            if box[2] - box[0] >= 1 or box[3] - box[1] >= 1:
                # what the map shows is what is taken: one layer, or nothing above the look-inside height
                ys = {'layer': (self.view_y, self.view_y), 'below': (1, isl.cut)}.get(self.view_mode)
                if d['add'] and self.sel_box:
                    o = self.sel_box
                    box = (min(o[0], box[0]), min(o[1], box[1]), max(o[2], box[2]), max(o[3], box[3]))
                    ys = ys and self.sel_ys and (min(ys[0], self.sel_ys[0]), max(ys[1], self.sel_ys[1]))
                self.sel_box, self.sel_ys = box, ys
                self._sel_cells = None
                hits = self.area_objects()
            else:
                hits = [o.handle for o in isl.objects_in(x0, z0, x1, z1) if o.y <= isl.cut]
                if not d['add']:
                    self.sel_box = None
            self.selection = list(dict.fromkeys(before + hits))
            self.sel_habitat = None
            self.update_inspector()
            self.overlay.update()
        elif d['kind'] == 'rect':
            (ax, az), (bx, bz) = d['a'], d['b']
            x0, x1 = sorted((ax, bx))
            z0, z1 = sorted((az, bz))
            cells = [(x, z) for z in range(z0, z1 + 1) for x in range(x0, x1 + 1)]
            if len(cells) > pi.FILL_LIMIT:
                self.overlay.update()
                return self.app.toast(f'That box is too big (over {pi.FILL_LIMIT:,} blocks).', 'err')
            self.drag = dict(kind='brush', mode=d['mode'], done=set(), count=0, y=d.get('y'), color=d.get('color', 0))
            self.set_busy(True)
            try:
                self.apply_cells(cells)
            finally:
                self.set_busy(False)
            dd, self.drag = self.drag, None
            if dd and dd['count']:
                self.commit(self.stroke_label(dd['mode'], dd['count'], dd.get('y'), dd.get('color')))
            self.overlay.update()
        elif d['kind'] == 'move':
            if d['moved'] and (d['dx'] or d['dz']):
                if d['bad']:
                    self.app.toast(f'Not moved: {d["bad"]}', 'err')
                else:
                    # the drag is over (self.drag is None): say which object it held, so the move follows the
                    # ground under it as the preview did
                    self.do_move(d['dx'], d['dz'], follow=True, label='Moved', grab=d['grab'])
            self.overlay.update()
        elif d['kind'] == 'place':
            if d['count']:
                item = pi.part_size(self.place_var)[0]
                paint = self.paint_for(self.place_var)
                name = ps.item_name(item) + (f' ({self.paint_words(paint, pi.paint_parts(item))})'
                                             if paint and any(paint) else '')
                self.commit(f'Placed {d["count"]} × {name}' if d['count'] > 1 else f'Placed {name}')
        elif d['kind'] == 'brush':
            if d['count']:
                self.commit(self.stroke_label(d['mode'], d['count'], d.get('y'), d.get('color')))
        elif d['kind'] == 'face':
            if d['count']:
                self.commit(self.stroke_label(d['mode'], d['count'], None, d.get('color')))

    # ---------------------------------------------------------------- edits
    def commit(self, label):
        isl = self.isl()
        if isl and isl.commit(label):
            self.app.save.islands[self.area] = isl
            self.app.save.note_commit(self.area)
            self.app.toast(label, 'info')
            self.after_edit()
            self.app.update_chrome()

    def repair_objects(self):
        isl = self.isl()
        if not isl:
            return
        n = isl.repair()
        self.commit(f'Repaired {n} object{"s" if n != 1 else ""}')

    def fail(self, ex):
        isl = self.isl()
        if isl:
            isl.rollback()
        self.app.toast(str(ex), 'err')
        self.after_edit()

    def brush_apply(self, wx, wz):
        d = self.drag
        if not d:
            return
        cells = [c for c in self.brush_cells(wx, wz) if c not in d['done']]
        if cells:
            self.apply_cells(cells)

    def apply_cells(self, cells):
        """Run the current stroke's operation on some columns (paint, put or remove at the layer, raise, lower,
        flatten) and redraw them."""
        d = self.drag
        isl = self.isl()
        d['done'].update(cells)
        m = d['mode']
        color = d.get('color', 0)
        y = d.get('y')              # the stroke's height (3D), else the one-layer view's
        top = y is None and (self.mode3d or self.view_mode != 'layer')
        if y is None:
            y = self.view_y
        try:
            if m == 'paint':
                n = isl.paint(cells, self.paint_block, color)
            elif m == 'recolor':
                n = isl.recolor(cells, color, None if top else y)
            elif m == 'put':
                n = isl.put_blocks(cells, y, self.paint_block, color)
            elif m == 'erase':
                n = isl.remove_blocks(cells, y)
            elif m == 'raise':
                n = isl.raise_ground(cells, None)
            elif m == 'lower':
                n = isl.lower_ground(cells)
            else:
                n = isl.level_ground(cells, self.flatten_y, None)
        except pi.EditError as ex:
            self.drag = None
            return self.fail(ex)
        d['count'] += n
        if n:
            cols = isl.take_dirty()
            if cols:
                self.cols_changed(cols)
                self.terrain.update()

    def stroke_label(self, mode, n, y=None, color=None):
        bn = self.block_label(color or 0)
        s = 's' if n != 1 else ''
        y = self.view_y if y is None else y
        if mode == 'recolor':
            return f'Repainted {n:,} block{s} ' + (pi.PAINT_COLORS[color][0] if color in pi.PAINT_COLORS
                                                   else 'back to their own colour')
        return {'paint': f'Painted {n:,} block{s} of {bn}',
                'put': f'Put {n:,} block{s} of {bn} at Y {y}',
                'erase': f'Removed {n:,} block{s} at Y {y}',
                'raise': f'Raised the ground ({n:,} block{s})', 'lower': f'Lowered the ground ({n:,} block{s})',
                'flatten': f'Flattened the ground to Y {self.flatten_y} ({n:,} block{s})'}[mode]

    def fill_key(self):
        ly = self.fill_layer_y()
        return (self.area, ly is not None, ly, self.fill_same_height, self.view_data.isl.cut if self.view_data else None)

    def fill_layer_y(self):
        """Height a bucket fill works at: the one-layer view's (2D), the cell a click would put or remove (3D), or
        None for the ground of each column."""
        if self.mode3d:
            return self.brush_y if self.tool == 'paint' and (self.op3d != 'paint' or self.repaint) else None
        return self.view_y if self.view_mode == 'layer' else None

    def fill_area(self, wx, wz, ly=False):
        """(columns, complete) a bucket fill from (wx, wz) would change, at height ly (None: the ground; left out:
        fill_layer_y)."""
        isl = self.isl()
        if ly is False:
            ly = self.fill_layer_y()
        if ly is not None:
            return isl.fill_layer(wx, ly, wz)
        return isl.fill_surface(wx, wz, self.fill_same_height)

    def look_fill(self):
        """Works out what a bucket fill under the pointer would change (fill_preview). False: the tool in use is no fill."""
        if self.tool != 'paint' or self.shape() != 'fill' or not self.brush_at or not self.view_data:
            return False
        cells, complete = self.fill_area(*self.brush_at)
        self.fill_preview = dict(key=self.fill_key(), cells=cells, set=set(cells), complete=complete) if cells else None
        return True

    def fill_here(self, wx, wz, mode, y=None, color=0):
        """Bucket fill from (wx, wz): at height y (3D), else as fill_layer_y says; color: paint of the blocks put
        (or the colour Repaint gives)."""
        ly = y if y is not None else self.fill_layer_y()
        cells, complete = self.fill_area(wx, wz, ly)
        if not cells:
            return
        if not complete:
            lim = pi.LAYER_FILL_LIMIT if ly is not None else pi.FILL_LIMIT
            return self.app.toast(f'Too big to fill (over {lim:,} blocks). Close it in, or use the box.', 'err')
        self.drag = dict(kind='brush', mode=mode, done=set(), count=0, y=ly, color=color)
        self.set_busy(True)
        try:
            self.apply_cells(cells)
        finally:
            self.set_busy(False)
        d, self.drag = self.drag, None
        if d and d['count']:
            self.commit(self.stroke_label(d['mode'], d['count'], ly, color).replace('Painted', 'Filled', 1))
        else:
            self.app.toast('Nothing to change there.', 'info')
        self.fill_preview = None
        self.fill_timer.start()

    # ---------------------------------------------------------------- copies and blueprints
    def capture_selection(self, name=''):
        isl = self.isl()
        box = self.sel_box if self.sel_box and self.with_blocks() else None
        handles = list(self.selection)
        if self.sel_box and not self.with_blocks() and not handles:
            raise pi.EditError('No objects in the area. Tick "Also copy walls, floors and paths" for blocks.')
        return pbp.capture(isl, handles, box=box, blocks=box is not None, name=name, ys=self.sel_ys)

    def copy_selection(self, cut=False):
        if not self.view_data or not (self.selection or self.sel_box):
            return self.app.toast('Select objects, or Shift-drag a box around a build, first.', 'info')
        try:
            bp = self.capture_selection()
        except pi.EditError as ex:
            return self.app.toast(str(ex), 'err')
        self.clip = bp
        self._paste_img = None
        if cut and self.selection:
            self.sel_action('delete', label=f'Cut {bp.describe()}')
        self.app.toast(f'Cut: {bp.describe()}. Ctrl+V to paste, on any island.' if cut else
                       f'Copied: {bp.describe()}. Ctrl+V to paste, on any island.', 'info')

    def paste_clip(self):
        if not self.clip:
            return self.app.toast('Nothing copied yet: select something and press Ctrl+C.', 'info')
        self.paste_bp, self.paste_rot, self.paste_lift, self._paste_img = self.clip, 0, 0, None
        self.set_tool('stamp')
        self.replan()

    def replan(self):
        """Work out where the blueprint lands under the cursor (for the ghost and the next click)."""
        if self.tool != 'stamp' or not self.paste_bp or not self.brush_at or not self.view_data:
            self.paste_plan = None
        else:
            self.paste_plan = pbp.plan(self.isl(), self.paste_bp, *self.brush_at, self.paste_rot, self.paste_lift,
                                       self.paste_level, self.clear_first())
        self.overlay and self.overlay.update()

    def paste_here(self, wx, wz):
        self.brush_at = (wx, wz)
        self.replan()
        pl = self.paste_plan
        if not pl:
            return
        if pl.problem:
            return self.app.toast(f'Cannot build here: {pl.problem}', 'err')
        isl = self.isl()
        self.set_busy(True)
        try:
            handles, nb = isl.paste(pl)
        except Exception as ex:         # whatever it is: nothing half built may stay
            return self.fail(ex)
        finally:
            self.set_busy(False)
        cleared = f', cleared {len(pl.clear)} plants and stones' if pl.clear else ''
        self.commit(f'Built {self.paste_bp.name} ({len(handles)} objects, {nb} blocks{cleared})')
        self.replan()

    def place_here(self, wx, wz, y):
        """Place the chosen object at (wx, wz) and height y (place_y)."""
        d = self.drag
        isl = self.isl()
        if (wx, wz) in d['done']:
            return
        d['done'].add((wx, wz))
        var, dr = self.place_var, self.place_dir
        if y is None or isl.no_place(var, wx, y, wz, dr):
            if d['count'] == 0 and len(d['done']) == 1:
                self.app.toast(f'Cannot place here: {isl.no_place(var, wx, y or 0, wz, dr) or "outside the island"}', 'err')
            return
        if self.place_copies:
            # numbered copies (trophies): one this island does not have yet
            used = {o.var for o in isl.objects}
            var = next((c for c in (var,) + self.place_copies if c not in used), var)
        try:
            isl.add_object(var, wx, y, wz, dr, paint=self.paint_for(self.place_var))
        except pi.EditError as ex:
            return self.app.toast(str(ex), 'err')
        d['count'] += 1
        self.after_edit_light()

    # ---------------------------------------------------------------- moving objects
    def moves_for(self, dx, dz, follow=False, dy=0, rotate=False, grab=None):
        """[(handle, x, y, z, dir)] for the selection moved by (dx, dz). With follow, everything goes up or down
        with the ground under the object held (grab, else the one the current drag holds), unless one layer shows or
        that is a piece of a building that does not stand on the island's own ground: a roof stays at its height."""
        isl = self.isl()
        objs = [isl.by_handle[h] for h in self.selection if h in isl.by_handle]
        lift = 0
        if grab is None and self.drag:
            grab = self.drag.get('grab')
        if follow and (dx or dz) and grab in isl.by_handle and self.view_mode != 'layer' \
                and not self.keeps_height(isl.by_handle[grab]):
            g = isl.by_handle[grab]
            a, b = isl.column(g.x, g.z), isl.column(g.x + dx, g.z + dz)
            if a and b:
                lift = b[2] - a[2]
        out = []
        for o in objs:
            x, z, d = o.x + dx, o.z + dz, o.dir
            if rotate:
                d = (o.dir + 1) % 4
                ox0, oz0, ox1, oz1 = o.box
                nx0, nz0, nx1, nz1 = pi.box_of(o.x, o.z, d, o.w, o.dp)
                x += round(((ox0 + ox1) - (nx0 + nx1)) / 2 - 0.01)
                z += round(((oz0 + oz1) - (nz0 + nz1)) / 2 - 0.01)
            out.append((o.handle, x, o.y + dy + lift, z, d))
        return out

    def keeps_height(self, o):
        """True for a piece of a building that does not stand on the island's own ground."""
        c = self.isl().get_cell(o.x, o.y - 1, o.z)
        return self.is_piece(o.var) and not (c and not c & pi.PLAYER and pi.block_kind(c & pi.ID_MASK) == pi.K_TERRAIN)

    def check_move(self, dx, dz, follow=False, dy=0, rotate=False, copy=False):
        isl = self.isl()
        moves = self.moves_for(dx, dz, follow, dy, rotate)
        for hnd, x, y, z, d in moves:
            o = isl.by_handle[hnd]
            why = isl.blocked(o.var, x, y, z, d, ignore=() if copy else self.selection)
            if why:
                return why
        return None

    def start_carry(self, kind, o, hit):
        """Pick up the selection (or a copy of it): it follows the pointer until a left click puts it down."""
        in3d = hit.y is not None
        self.drag = dict(kind='move', carry=kind, start=self.cell_on(hit, o.y), dx=0, dz=0, grab=o.handle,
                         bad=None, moved=False, plane=o.y if in3d else None)
        self.update_hint()
        self.start_carry_cursor(kind)
        self.overlay_changed()

    def drop_carry(self):
        d = self.drag
        if d['bad'] and d['moved']:
            return self.app.toast(f'Not here: {d["bad"]}', 'err')       # still carrying: try another spot
        self.drag = None
        self.set_cursor()
        self.update_hint()
        if d['dx'] or d['dz']:
            if d['carry'] == 'grab':
                self.do_move(d['dx'], d['dz'], follow=True, label='Moved', grab=d['grab'])
            else:
                isl = self.isl()
                g = isl.by_handle.get(d['grab'])
                moves = self.moves_for(d['dx'], d['dz'], follow=True, grab=d['grab'])
                lift = next((y for h, _, y, _, _ in moves if h == d['grab']), g.y) - g.y if g else 0
                n = len(self.selection)
                what = g.name if n == 1 and g else f'{n} objects'
                try:
                    new = isl.duplicate_objects(list(self.selection), d['dx'], d['dz'], lift)
                except pi.EditError as ex:
                    return self.fail(ex)
                self.selection = new
                self.commit(f'Copied {what}')
        elif d['carry'] == 'copy':
            self.app.toast('Move the copy off the original first.', 'info')
            self.drag = d
            return self.start_carry_cursor('copy')
        self.overlay.update()
        self.overlay_changed()

    def cancel_carry(self):
        self.drag = None
        self.set_cursor()
        self.update_hint()
        self.overlay.update()
        self.overlay_changed()

    def do_move(self, dx, dz, follow=False, dy=0, rotate=False, label='Moved', grab=None):
        isl = self.isl()
        moves = self.moves_for(dx, dz, follow, dy, rotate, grab)
        if not moves:
            return
        try:
            isl.move_objects(moves)
        except pi.EditError as ex:
            return self.fail(ex)
        what = isl.by_handle[moves[0][0]].name if len(moves) == 1 else f'{len(moves)} objects'
        self.commit(f'{label} {what}')
        if dx or dz or dy:
            import pokopia_records as pr
            if any((b := pr.row_building(isl.by_handle[h].var)) and pr.building(b)['kind'] == 2
                   for h, *_ in moves if h in isl.by_handle):
                self.app.toast('The Pokémon Center works at its new place. The game\'s map keeps its icon where '
                               'it first stood.', 'info')

    def sel_action(self, key, label=None):
        if key == 'copy':
            return self.copy_selection()
        if key == 'blueprint':
            return self.save_blueprint()
        isl = self.isl()
        if not isl or not self.selection:
            return
        objs = [isl.by_handle[h] for h in self.selection if h in isl.by_handle]
        what = objs[0].name if len(objs) == 1 else f'{len(objs)} objects'
        if key == 'delete':
            for o in objs:
                who = px.housemates(self.c, self.area, isl.records.rows_of(o)) if self.c else []
                if who:
                    return self.app.toast(f'{" and ".join(who)} live{"s" if len(who) == 1 else ""} in the {o.name}. '
                                          'Move out first, in the game.', 'err')
            held = sum(isl.records.held(o) for o in objs)
            try:
                for o in sorted(objs, key=lambda o: -o.index):
                    isl.remove_object(o.handle)
            except pi.EditError as ex:
                return self.fail(ex)
            self.selection = []
            self.commit(label or f'Removed {what}')
            if held:
                self.app.toast(f'{held} item stack{"s" if held > 1 else ""} inside went with it. Undo brings them back.',
                               'info')
        elif key == 'rotate':
            why = self.check_move(0, 0, rotate=True)
            if why:
                return self.app.toast(f'Cannot turn: {why}', 'err')
            self.do_move(0, 0, rotate=True, label='Turned')
        elif key in ('up', 'down'):
            dy = 1 if key == 'up' else -1
            why = self.check_move(0, 0, dy=dy)
            if why:
                return self.app.toast(f'Cannot move {key}: {why}', 'err')
            self.do_move(0, 0, dy=dy, label='Raised' if dy > 0 else 'Lowered')
        elif key == 'ground':
            moves = []
            for o in objs:
                y = isl.ground_y(o.var, o.x, o.z, o.dir)
                if y is not None and y != o.y:
                    moves.append((o.handle, o.x, y, o.z, o.dir))
            if not moves:
                return self.app.toast('Already on the ground.', 'info')
            for hnd, x, y, z, d in moves:
                why = isl.blocked(isl.by_handle[hnd].var, x, y, z, d, ignore=self.selection)
                if why:
                    return self.app.toast(f'Cannot set down: {why}', 'err')
            try:
                isl.move_objects(moves)
            except pi.EditError as ex:
                return self.fail(ex)
            self.commit(f'Set down {what}')
        elif key == 'dup':
            x0 = min(o.box[0] for o in objs)
            x1 = max(o.box[2] for o in objs)
            z0 = min(o.box[1] for o in objs)
            z1 = max(o.box[3] for o in objs)
            for dx, dz in ((x1 - x0 + 1, 0), (0, z1 - z0 + 1), (-(x1 - x0 + 1), 0), (0, -(z1 - z0 + 1)), (1, 1)):
                if all(isl.blocked(o.var, o.x + dx, o.y, o.z + dz, o.dir) is None for o in objs):
                    try:
                        new = isl.duplicate_objects([o.handle for o in objs], dx, dz)
                    except pi.EditError as ex:
                        return self.fail(ex)
                    self.selection = new
                    self.commit(f'Duplicated {what}')
                    return
            self.app.toast('No free space next to the selection for a copy.', 'err')

    # ---------------------------------------------------------------- looking things up
    def block_under(self, hit):
        """(x, y, z, block id) of the block or liquid a hit shows: in 3D the one pointed at, on the 2D map the top one
        of its column, or the one at the layer shown. None for air."""
        isl = self.isl()
        x, z = hit.x, hit.z
        if hit.y is not None:
            return (x, hit.y, z, hit.bid) if hit.bid else None
        if self.view_mode == 'layer':
            st = isl.layer_state(x, self.view_y, z)
            return (x, self.view_y, z, st[1]) if st and st[0] in ('block', 'liquid') else None
        col = isl.column(x, z)
        return (x, col[0], z, col[1]) if col else None

    def use_block(self, bid, color=0):
        """Paint with a block (and its paint colour) taken from the map."""
        self.paint_block = bid & pi.ID_MASK
        self._blocks_filled = False
        if self.repaint:
            self.set_repaint(False)          # a picked block is one to build with
        self.set_block_color(color)
        self.set_tool('paint')

    @staticmethod
    def block_at_name(isl, wx, y, wz, bid):
        """A block's name, with its paint colour when it is painted."""
        n = pi.cell_paint(isl.get_cell(wx, y, wz)) if y is not None and y != pi.NO_DATA else 0
        return f'{pi.block_name(bid)}, painted {pi.PAINT_COLORS[n][0]}' if n else pi.block_name(bid)

    def replace_all(self, src, dst, where):
        isl = self.isl()
        self.set_busy(True)
        try:
            n = isl.replace_blocks(src, dst, **where)
            if n:
                self.commit(f'Replaced {n:,} {pi.block_name(src)} with {pi.block_name(dst)}')
            else:
                self.app.toast('Nothing to replace there.', 'info')
        except pi.EditError as ex:
            self.fail(ex)
        finally:
            self.set_busy(False)
