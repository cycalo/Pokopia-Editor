"""Game models for the 3D view's placed objects.

data/object_models.json (shipped) says which game model each item uses: matched by comparing renders of every model
with the item icons (the most placed items checked by eye). The models themselves are built from the user's own game
files by pokopia_models.build() into models_dir() (never shipped): models.bin (vertices then indices), textures.bin
(texture layers), models.json (each model's size and detail levels, and the stamp of what they were built from).
Without them the 3D view draws placed objects as icon cards and boxes.
"""
import array
import bisect
import json
import math
import os
import struct
import sys
import threading
import zlib

HERE = getattr(sys, '_MEIPASS', None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, 'data')
VERTEX = 28                  # position 3f, normal 3 x u8 + paint parts, uv 2f, texture layer u16 + paint mask u16
# base point (footprint centre, bottom), cos / sin of the turn, tint rgba, then the colour of paint areas 1-3 (sRGB; alpha 0 =
# the item's own colour)
INSTANCE = struct.Struct('<3f2f4B4B4B4B')
NO_PAINT = (0, 0, 0, 0)
WHOLE = 128                  # alpha of area 1's colour on a model without a paint mask: paint all of it
# an object's direction (0 south, 1 east, 2 north, 3 west) turns its model by this many degrees
FACING = (0.0, 270.0, 180.0, 90.0)
FILES = ('models.bin', 'textures.bin', 'models.json')
_LIN = [(v / 255) ** 2.2 for v in range(256)]


def models_dir():
    """Where the built models live: %APPDATA%\\Pokopia Editor\\models for the exe (its own folder is temporary),
    models_cache next to the source otherwise. POKOPIA_MODELS overrides it (tests)."""
    if os.environ.get('POKOPIA_MODELS'):
        return os.environ['POKOPIA_MODELS']
    if sys.platform.startswith('linux') and getattr(sys, 'frozen', False):  # the AppImage: ~/.local/share
        return os.path.join(os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share'), 'pokopia-editor', 'models')
    if sys.platform == 'darwin' and getattr(sys, 'frozen', False):  # the Mac app
        return os.path.expanduser('~/Library/Application Support/Pokopia Editor/models')
    if getattr(sys, 'frozen', False):
        return os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'Pokopia Editor', 'models')
    return os.path.join(HERE, 'models_cache')


class Library:
    __slots__ = ('items', 'models', 'keys', 'vertices', 'indices', 'tex_size', 'layers', 'textures', 'stamp',
                 'romfs', '_areas', '_starts')

    def __init__(self, folder):
        with open(os.path.join(DATA, 'object_models.json'), encoding='utf-8') as f:
            match = json.load(f)['items']
        with open(os.path.join(folder, 'models.json'), encoding='utf-8') as f:
            doc = json.load(f)
        models = doc['models']
        self.stamp, self.romfs = doc.get('stamp', ''), doc.get('romfs')
        self._areas, self._starts = {}, None
        self.keys = sorted(models)
        index = {k: i for i, k in enumerate(self.keys)}
        # model index -> (size, [(first index, index count, first vertex) per detail level])
        self.models = [(models[k]['size'], [tuple(l) for l in models[k]['lods']]) for k in self.keys]
        # item -> (model index, extra turn in degrees)
        self.items = {int(it): (index[v[0]], float(v[1])) for it, v in match.items() if v[0] in index}
        with open(os.path.join(folder, 'models.bin'), 'rb') as f:
            magic, nv, ni = struct.unpack('<4sII', f.read(12))
            if magic != b'PKM1':
                raise ValueError('models.bin is not a model file')
            self.vertices = f.read(nv * VERTEX)
            self.indices = f.read(ni * 4)
        if len(self.vertices) != nv * VERTEX or len(self.indices) != ni * 4:
            raise ValueError('models.bin is cut short')
        with open(os.path.join(folder, 'textures.bin'), 'rb') as f:
            magic, self.tex_size, self.layers = struct.unpack('<4sII', f.read(12))
            if magic != b'PKT1':
                raise ValueError('textures.bin is not a texture file')
            self.textures = zlib.decompress(f.read())

    def _vertex_range(self, base):
        """(first, end) vertex of the detail level starting at vertex base."""
        if self._starts is None:
            self._starts = sorted({l[2] for _, lods in self.models for l in lods}) + [len(self.vertices) // VERTEX]
        return base, self._starts[bisect.bisect_right(self._starts, base)]

    def areas(self, m):
        """What paint covers on model m: (True if it has a paint mask, [mean linear brightness of the model's own
        colours in mask areas 1, 2, 3]), read off the textures at its vertices. Without a mask the paint covers all of
        it, as area 1."""
        v = self._areas.get(m)
        if v is None:
            a, b = self._vertex_range(self.models[m][1][0][2])
            words, floats = (memoryview(self.vertices).cast(c) for c in 'If')
            size, tex = self.tex_size, self.textures
            got, masked = ([], [], []), False
            for i in range(a, b, max(1, (b - a) // 900)):
                w = words[i * 7 + 6]
                x, y = (int(floats[i * 7 + 4 + k] % 1.0 * size) % size if abs(floats[i * 7 + 4 + k]) < 1e6 else 0
                        for k in (0, 1))
                at = (y * size + x) * 4
                area = 0
                if w >> 16:
                    masked = True
                    q = (w >> 16) * size * size * 4 + at
                    area = 0 if tex[q + 1] > 127 else 1 if tex[q + 3] > 127 else 2
                p = (w & 0xFFFF) * size * size * 4 + at
                got[area].append(0.2126 * _LIN[tex[p]] + 0.7152 * _LIN[tex[p + 1]] + 0.0722 * _LIN[tex[p + 2]])
            v = self._areas[m] = (masked, [sum(g) / len(g) if g else 0.3 for g in got])
        return v

    def paint(self, m, item, extra):
        """12 bytes: the colour of each paint area of a placed object, alpha 0 where it keeps the item's own colour.
        Patterns are not drawn: they keep the own colour too. Dark things take a darker shade of a paint, like blocks
        (pokopia_island.paint_blend); light ones the middle shade, as most items show in game (2026-12-21), not the
        pastel of a light wall."""
        import pokopia_island as pi

        def shade(n, lum):
            return pi.block_paint_rgb(n, min(lum, pi.PAINT_L_MID))
        if not extra & pi.PAINT_MASK:
            return NO_PAINT * 3
        masked, lums = self.areas(m)
        out = []
        for n, lum in zip(pi.paint_areas(item, pi.unpack_paint(extra)), lums):
            c = shade(n, lum)
            out += (*c, 255) if c else NO_PAINT
        if not masked:
            c = shade(pi.unpack_paint(extra)[0], lums[0])
            return (*c, WHOLE) + NO_PAINT * 2 if c else NO_PAINT * 3
        return tuple(out)

    def subset(self, items):
        """A small Library with only the models of some items, for the item preview and the blueprint window: they
        would otherwise put all models on the GPU a second time."""
        lib = Library.__new__(Library)
        lib.stamp, lib.romfs, lib.tex_size = self.stamp, self.romfs, self.tex_size
        lib._areas, lib._starts = {}, None
        use = sorted({self.items[i][0] for i in items if i in self.items})
        index = {m: n for n, m in enumerate(use)}
        lib.keys = [self.keys[m] for m in use]
        lib.items = {i: (index[self.items[i][0]], self.items[i][1]) for i in set(items) if i in self.items}
        lib.models, layer = [], {0: 0}
        verts, inds, src = array.array('I'), bytearray(), memoryview(self.vertices).cast('I')
        for m in use:
            size, lods = self.models[m]
            new = []
            for first, n, base in lods:
                a, b = self._vertex_range(base)
                words = array.array('I', src[a * 7:b * 7].tobytes())
                for k in range(6, len(words), 7):
                    w = words[k]
                    words[k] = layer.setdefault(w & 0xFFFF, len(layer)) | layer.setdefault(w >> 16, len(layer)) << 16
                new.append((len(inds) // 4, n, len(verts) // 7))
                verts += words
                inds += self.indices[first * 4:(first + n) * 4]
            lib.models.append((size, new))
        t = self.tex_size * self.tex_size * 4
        data = memoryview(self.textures)
        lib.textures = b''.join(data[k * t:(k + 1) * t] for k in layer)
        lib.vertices, lib.indices, lib.layers = verts.tobytes(), bytes(inds), len(layer)
        return lib

    def instance(self, o, ox, oz):
        """(model index, instance bytes) for a placed object, or None if its item has no model."""
        hit = self.items.get(o.item)
        if hit is None:
            return None
        m, extra = hit
        x0, z0, x1, z1 = o.box
        a = math.radians(FACING[o.dir & 3] + extra)
        return m, INSTANCE.pack((x0 + x1 + 1) / 2 - ox, o.y, (z0 + z1 + 1) / 2 - oz, math.cos(a), math.sin(a),
                                255, 255, 255, 255, *self.paint(m, o.item, o.extra))


_LIB = None
_ERR = None
_LOCK = threading.Lock()


def built():
    """True when models have been built (they may be out of date: see stale())."""
    return all(os.path.isfile(os.path.join(models_dir(), n)) for n in FILES)


def built_stamp():
    try:
        with open(os.path.join(models_dir(), 'models.json'), encoding='utf-8') as f:
            return json.load(f).get('stamp', '')
    except (OSError, ValueError):
        return ''


def stale(romfs):
    """True when models built from romfs now would differ from the ones there (new game update, new item list)."""
    import pokopia_models as pm
    return built_stamp() != pm.stamp(romfs)


def library():
    """The Library (loading it the first time: about half a second), or None if not built or unreadable."""
    global _LIB, _ERR
    with _LOCK:
        if _LIB is None and _ERR is None and built():
            try:
                _LIB = Library(models_dir())
            except (OSError, ValueError, KeyError, zlib.error, struct.error) as ex:
                _ERR = str(ex) or ex.__class__.__name__
        return _LIB


def loaded():
    """The Library if it is already in memory (never loads)."""
    return _LIB


def reset():
    """Forget the loaded Library (after a build): the next library() reads the new files."""
    global _LIB, _ERR
    with _LOCK:
        _LIB, _ERR = None, None


def error():
    return _ERR
