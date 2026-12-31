"""Blueprints: a build copied from an island (its placed objects plus the blocks the player placed there), to paste
anywhere on any island, or to save as a file and reuse in other saves.

A blueprint file is JSON:
    {"kind": "pokopia-blueprint", "format": 1, "name": ..., "source": island name, "created": ISO time,
     "w": width, "d": depth,
     "objects": [{"var", "item", "x", "y", "z", "dir", "kind", "flags", "extra", "cells": [[u, v, t, cell], ...]}],
     "blocks": [[x, y, z, cell], ...]}
x and z count from the build's north-west corner. y counts from the ground the build stood on: 0 is the ground layer
itself (a painted path), 1 stands on it. Objects keep their own collision cells (fences, roofs and partitions write
dedicated block ids there), their state and their paint, so a copy works on islands that never had that object.
"""
import datetime
import json
import os
import re
import sys
from collections import Counter

import pokopia_island as pi
import pokopia_save as ps

KIND, FORMAT = 'pokopia-blueprint', 1
HERE = os.path.dirname(os.path.abspath(__file__))


def folder():
    """Where saved blueprints live: Documents\\Pokopia Blueprints for the exe, ./blueprints when run from source.
    POKOPIA_BLUEPRINTS overrides it (tests)."""
    if os.environ.get('POKOPIA_BLUEPRINTS'):
        return os.environ['POKOPIA_BLUEPRINTS']
    if getattr(sys, 'frozen', False):
        return os.path.join(os.path.expanduser('~'), 'Documents', 'Pokopia Blueprints')
    return os.path.join(HERE, 'blueprints')


def plain(text):
    """A name from a blueprint file as one short line without < and >: Qt shows text with tags as a web page, and a
    picture in it could make Windows sign in to someone's server."""
    return ' '.join(re.sub(r'[<>\x00-\x1f\x7f]+', ' ', str(text or '')).split())[:200]


class Blueprint:
    def __init__(self, name, w, d, objects, blocks, source='', created='', path=None):
        self.name, self.w, self.d = name, w, d
        self.objects, self.blocks = objects, blocks   # dicts as in the file (cells as {(u, v, t): cell}); (x, y, z, cell)
        self.source, self.created, self.path = source, created, path
        self._rot = {}

    # ---------- description ----------
    def describe(self):
        n, m = len(self.objects), len(self.blocks)
        parts = []
        if n:
            parts.append(f'{n} object{"s" if n != 1 else ""}')
        if m:
            parts.append(f'{m} block{"s" if m != 1 else ""}')
        parts.append(f'{self.w} × {self.d}')
        return ' · '.join(parts)

    def top_items(self, k=3):
        return Counter(o['item'] for o in self.objects if o['item']).most_common(k)

    def height(self):
        ys = [b[1] for b in self.blocks] + [o['y'] + pi.part_size(o['var'])[2] - 1 for o in self.objects]
        lo = min([b[1] for b in self.blocks] + [o['y'] for o in self.objects], default=0)
        return lo, max(ys, default=0)

    # ---------- files ----------
    def to_dict(self):
        return dict(kind=KIND, format=FORMAT, name=self.name, source=self.source, created=self.created,
                    w=self.w, d=self.d,
                    objects=[dict({k: o[k] for k in ('var', 'item', 'x', 'y', 'z', 'dir', 'kind', 'flags', 'extra')},
                                  cells=[[u, v, t, c] for (u, v, t), c in sorted(o['cells'].items())])
                             for o in self.objects],
                    blocks=[list(b) for b in self.blocks])

    @classmethod
    def from_dict(cls, j, path=None):
        """The blueprint in `j`, which can come from anyone. ValueError for whatever is not a sound blueprint."""
        try:
            return cls._from_dict(j, path)
        except (KeyError, TypeError, AttributeError, OverflowError):
            raise ValueError('Not a Pokopia blueprint') from None

    @classmethod
    def _from_dict(cls, j, path):
        if not isinstance(j, dict) or j.get('kind') != KIND:
            raise ValueError('Not a Pokopia blueprint')
        if int(j.get('format', 0)) > FORMAT:
            raise ValueError('This blueprint was made by a newer version of the editor')
        w, d = int(j['w']), int(j['d'])
        if not (1 <= w <= 2048 and 1 <= d <= 2048):
            raise ValueError('Bad blueprint size')
        objs = []
        for o in j.get('objects', []):
            e = {k: int(o[k]) for k in ('var', 'item', 'x', 'y', 'z', 'dir', 'kind', 'flags', 'extra')}
            if not (0 < e['var'] < 4096 and 0 <= e['dir'] < 4 and -128 < e['y'] < 128
                    and -64 <= e['x'] < w + 64 and -64 <= e['z'] < d + 64 and 0 <= e['item'] <= 0xFFFF
                    and 0 <= e['kind'] < 16 and 0 <= e['flags'] < 256 and 0 <= e['extra'] <= 0xFFFFFFFF):
                raise ValueError('Bad object in blueprint')
            e['cells'] = {(int(u), int(v), int(t)): int(c) & 0xFFFFFF for u, v, t, c in o.get('cells', [])}
            objs.append(e)
        blocks = []
        for b in j.get('blocks', []):
            x, y, z, c = (int(v) for v in b)
            if not (0 <= x < w and 0 <= z < d and -128 < y < 128):
                raise ValueError('Bad block in blueprint')
            blocks.append((x, y, z, c & 0xFFFFFF))
        return cls(plain(j.get('name')) or 'Blueprint', w, d, objs, blocks, plain(j.get('source')),
                   plain(j.get('created')), path)

    def save(self, path):
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, path)
        self.path = path

    @classmethod
    def load(cls, path):
        with open(path, encoding='utf-8') as f:
            try:
                j = json.load(f)
            except RecursionError:
                raise ValueError('Not a Pokopia blueprint') from None
        return cls.from_dict(j, path)

    # ---------- turning ----------
    def rotated(self, rot):
        """(width, depth, [(object, x, z, dir)], [(x, y, z, cell)]) turned `rot` quarter turns, the same way an
        object's direction turns (direction + rot)."""
        rot %= 4
        if rot in self._rot:
            return self._rot[rot]
        W, D = self.w, self.d

        def turn(cx, cz):
            ww, dd = W, D
            for _ in range(rot):
                cx, cz = cz, (ww - 1) - cx
                ww, dd = dd, ww
            return cx, cz
        objs = []
        for o in self.objects:
            _, w, h, dp = pi.part_size(o['var'])
            bx0, bz0, bx1, bz1 = pi.box_of(o['x'], o['z'], o['dir'], w, dp)
            cx, cz = turn((bx0 + bx1) / 2, (bz0 + bz1) / 2)
            nd = (o['dir'] + rot) % 4
            nx0, nz0, nx1, nz1 = pi.box_of(0, 0, nd, w, dp)
            objs.append((o, round(cx - (nx0 + nx1) / 2), round(cz - (nz0 + nz1) / 2), nd))
        blocks = []
        for x, y, z, c in self.blocks:
            tx, tz = turn(x, z)
            blocks.append((tx, y, tz, c))
        out = ((D, W) if rot % 2 else (W, D)) + (objs, blocks)
        self._rot[rot] = out
        return out


def capture(isl, handles, box=None, blocks=True, name='', ys=None):
    """Blueprint of objects (handles) and, with `blocks`, everything built in the area (pokopia_island.built_cells):
    in `box` (x0, z0, x1, z1), at heights `ys` (lowest, highest; None: all). Without a box the area is the objects'
    footprints. An object reaching out of the box makes the blueprint bigger, but brings no blocks from there."""
    objs = [isl.by_handle[h] for h in handles if h in isl.by_handle]
    if box is None and not objs:
        raise pi.EditError('Select objects or drag a box first.')
    def around(rects):
        return (min(r[0] for r in rects), min(r[1] for r in rects), max(r[2] for r in rects), max(r[3] for r in rects))
    own = [o.box for o in objs]
    x0, z0, x1, z1 = around(own + [box] if box is not None else own)
    cells = isl.built_cells(*(box or (x0, z0, x1, z1)), *(ys or ())) if blocks else []
    if not objs and not cells:
        raise pi.EditError('Nothing to copy there: no objects and nothing built.')
    # the ground the build stands on: the most common height of the island's own ground in the area (blocks the
    # player placed do not count, so walls and floors do not lift it), else what the objects stand on. That too when
    # objects are copied without the blocks: the paving they stood on does not come along
    base = None
    nat = isl.natural_ground(x0, z0, x1, z1) if blocks or not objs else None
    if nat:
        base = Counter(nat.values()).most_common(1)[0][0]
    if base is None and objs:
        stand = Counter()
        for o in objs:
            below = isl.get_cell(o.x, o.y - 1, o.z)
            if below is not None and isl.cls(below) == pi.C_SOLID:
                stand[o.y - 1] += 1
        base = stand.most_common(1)[0][0] if stand else min(o.y for o in objs) - 1
    if base is None:
        base = min(c[1] for c in cells) - 1
    out_objs = [dict(var=o.var, item=o.item, x=o.x - x0, y=o.y - base, z=o.z - z0, dir=o.dir, kind=o.kind,
                     flags=o.flags, extra=o.extra, cells=isl.own_cells(o)) for o in objs]
    out_blocks = [(wx - x0, y - base, wz - z0, c) for wx, y, wz, c in cells]
    if not name:
        top = Counter(o.name for o in objs if o.item).most_common(1)
        name = (f'{top[0][0][:1].upper()}{top[0][0][1:]} build' if top else 'Block build')
    return Blueprint(name, x1 - x0 + 1, z1 - z0 + 1, out_objs, out_blocks, isl.name,
                     datetime.datetime.now().isoformat(timespec='seconds'))


class Plan:
    """Where a blueprint's pieces land: objects [(var, x, y, z, dir, (kind, flags, extra), cells)], blocks
    [(x, y, z, cell)], the footprint columns, the ground height it is levelled to, the small plants and stones it
    clears away (handles), and the first problem (or None)."""
    __slots__ = ('objects', 'blocks', 'cols', 'ground', 'y0', 'level', 'x0', 'z0', 'w', 'd', 'problem', 'clear',
                 'clear_ok')


SCATTER_CATS = ('nature', 'seeds', 'crops', 'materials')


def is_scatter(o):
    """Small things lying about that a paste may clear: one-block grass, flowers, stones, sticks. Trees, fences,
    furniture and buildings are never cleared."""
    if not o.item or o.w * o.dp != 1 or o.h > 2:
        return False
    import pokopia_items as pit
    return pit.category(o.item) in SCATTER_CATS


def plan(isl, bp, cx, cz, rot=0, lift=0, level=True, clear=True):
    """Place blueprint `bp` centred on (cx, cz), turned `rot` times, `lift` blocks above the ground under it.
    With `clear`, small plants and stones in the way are removed instead of stopping the paste."""
    w, d, objs, blocks = bp.rotated(rot)
    p = Plan()
    p.w, p.d, p.level, p.clear_ok, p.clear = w, d, level, clear, []
    p.x0, p.z0 = cx - w // 2, cz - d // 2
    p.cols = [(p.x0 + i, p.z0 + j) for j in range(d) for i in range(w)]
    hs = Counter()
    outside, wet = False, 0
    for c in p.cols:
        col = isl.column(*c)
        if col:
            dry = col[0] == col[2]
            hs[col[2]] += 2 if dry else 1      # dry ground counts double
            wet += not dry
        else:
            outside = True
    p.ground = hs.most_common(1)[0][0] if hs else 0
    p.y0 = p.ground + lift
    p.objects = [(o['var'], p.x0 + x, p.y0 + o['y'], p.z0 + z, nd, (o['kind'], o['flags'], o['extra']), o['cells'])
                 for o, x, z, nd in objs]
    p.blocks = [(p.x0 + x, p.y0 + y, p.z0 + z, c) for x, y, z, c in blocks]
    if outside or not hs:
        p.problem = 'Part of it would be outside the island.'
    elif wet * 2 > len(p.cols) and lift <= 0:
        p.problem = 'Mostly over water: pick dry ground, or raise it with Page Up.'
    else:
        p.problem = check(isl, p)
    return p


def _in_the_way(isl, cells):
    """Objects whose cells meet any of `cells` (a set of (x, y, z))."""
    if not cells:
        return []
    xs = [c[0] for c in cells]
    zs = [c[2] for c in cells]
    out = []
    for o in isl.objects_in(min(xs), min(zs), max(xs), max(zs)):
        if any((wx, wy, wz) in cells for wx, wy, wz, *_ in o.cells()):
            out.append(o)
    return out


def check(isl, p):
    """First reason the plan cannot be built, or None. Fills p.clear with the small things it would remove."""
    taken = set()
    for x, y, z, c in p.blocks:
        if not 1 <= y <= 127:
            return 'Too high or too low.'
        cell = isl.get_cell(x, y, z)
        if cell is None:
            return 'Part of it would be outside the island.'
        if isl.cls(cell) == pi.C_OBJECT:
            taken.add((x, y, z))
    for var, x, y, z, d, _, _ in p.objects:
        if y < 0 or y + pi.part_size(var)[2] > 128:
            return 'Too high or too low.'
        taken.update((wx, wy, wz) for wx, wy, wz, *_ in isl._cells_of(var, x, y, z, d))
    clear = []
    for o in _in_the_way(isl, taken):
        if p.clear_ok and is_scatter(o):
            clear.append(o.handle)
        else:
            return f'It would overlap the {o.name}.'
    p.clear = clear
    for var, x, y, z, d, _, _ in p.objects:
        why = isl.blocked(var, x, y, z, d, ignore=clear, solid_ok=p.level)
        if why:
            return why
        if not p.level and any(isl.cls(isl.get_cell(wx, wy, wz) or 0) == pi.C_LIQUID
                               for wx, wy, wz, *_ in isl._cells_of(var, x, y, z, d)):
            return 'Part of it would be under water.'
    return None


# ---------------------------------------------------------------- saved blueprints
def list_saved():
    """[Blueprint] in the blueprints folder, by name. Files that cannot be read are skipped."""
    out = []
    f = folder()
    try:
        names = os.listdir(f)
    except OSError:
        return out
    for fn in names:
        if fn.lower().endswith('.json'):
            try:
                out.append(Blueprint.load(os.path.join(f, fn)))
            except (OSError, ValueError, KeyError, TypeError):
                continue
    out.sort(key=lambda b: b.name.lower())
    return out


def file_name(name):
    base = re.sub(r'[^\w\- ]+', '', name).strip()[:60] or 'blueprint'
    f = folder()
    path = os.path.join(f, base + '.json')
    n = 2
    while os.path.exists(path):
        path = os.path.join(f, f'{base} {n}.json')
        n += 1
    return path


def save_new(bp):
    os.makedirs(folder(), exist_ok=True)
    path = file_name(bp.name)
    bp.save(path)
    return path


def import_file(src):
    """Copy a blueprint file someone shared into the blueprints folder. Returns the Blueprint."""
    bp = Blueprint.load(src)
    os.makedirs(folder(), exist_ok=True)
    bp.save(file_name(bp.name))
    return bp
