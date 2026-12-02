"""Game models for the 3D view's placed objects.

data/object_models.json (shipped) says which game model each item uses: matched by comparing renders of every model
with the item icons, so about one in five may be the wrong model. The models themselves are built from the user's own
RomFS dump by tools/extract_object_models.py into data/models (not shipped): models.bin (vertices then indices),
models.json (size and detail levels of each model), textures.bin (texture layers). Without them the 3D view draws
placed objects as icon cards and boxes, as before.
"""
import json
import os
import struct
import sys
import threading
import zlib

HERE = getattr(sys, '_MEIPASS', None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, 'data')
MODELS = os.path.join(DATA, 'models')
VERTEX = 28                  # position 3f, normal 4 x u8, uv 2f, texture layer u32
INSTANCE = struct.Struct('<3f2f4B')     # base point (footprint centre, bottom), cos / sin of the turn, tint rgba
# the game models face -z; an object's direction (0 south, 1 east, 2 north, 3 west) turns it by this many degrees
FACING = (0.0, 270.0, 180.0, 90.0)


class Library:
    __slots__ = ('items', 'models', 'keys', 'vertices', 'indices', 'tex_size', 'layers', 'textures')

    def __init__(self):
        with open(os.path.join(DATA, 'object_models.json'), encoding='utf-8') as f:
            match = json.load(f)['items']
        with open(os.path.join(MODELS, 'models.json'), encoding='utf-8') as f:
            models = json.load(f)['models']
        self.keys = sorted(models)
        index = {k: i for i, k in enumerate(self.keys)}
        # model index -> (size, [(first index, index count, first vertex) per detail level])
        self.models = [(models[k]['size'], [tuple(l) for l in models[k]['lods']]) for k in self.keys]
        # item -> (model index, extra turn in degrees)
        self.items = {int(it): (index[v[0]], float(v[1])) for it, v in match.items() if v[0] in index}
        with open(os.path.join(MODELS, 'models.bin'), 'rb') as f:
            magic, nv, ni = struct.unpack('<4sII', f.read(12))
            if magic != b'PKM1':
                raise ValueError('data/models/models.bin is not a model file')
            self.vertices = f.read(nv * VERTEX)
            self.indices = f.read(ni * 4)
        with open(os.path.join(MODELS, 'textures.bin'), 'rb') as f:
            magic, self.tex_size, self.layers = struct.unpack('<4sII', f.read(12))
            if magic != b'PKT1':
                raise ValueError('data/models/textures.bin is not a texture file')
            self.textures = zlib.decompress(f.read())

    def instance(self, o, ox, oz):
        """(model index, instance bytes) for a placed object, or None if its item has no model."""
        hit = self.items.get(o.item)
        if hit is None:
            return None
        m, extra = hit
        import math
        x0, z0, x1, z1 = o.box
        a = math.radians(FACING[o.dir & 3] + extra)
        return m, INSTANCE.pack((x0 + x1 + 1) / 2 - ox, o.y, (z0 + z1 + 1) / 2 - oz, math.cos(a), math.sin(a),
                                255, 255, 255, 255)


_LIB = None
_ERR = None
_LOCK = threading.Lock()


def available():
    """True when the models have been built (data/models exists)."""
    return all(os.path.isfile(os.path.join(MODELS, n)) for n in ('models.bin', 'models.json', 'textures.bin'))


def library():
    """The loaded Library, or None (models not built, or unreadable: see error())."""
    global _LIB, _ERR
    with _LOCK:
        if _LIB is None and _ERR is None and available():
            try:
                _LIB = Library()
            except (OSError, ValueError, KeyError, zlib.error) as ex:
                _ERR = str(ex)
        return _LIB


def error():
    return _ERR
