"""3D meshes of an island for gui/view3d.py (no Qt here: safe in worker threads).

Every visible block face becomes one 8-byte record that the GPU turns into a quad (shaders in gui/shaders):
  u32  cell index inside its chunk (y * 1024 + z * 32 + x, 17 bits) | direction << 17 (3 bits) | chunk index << 20
  u8   solid faces: ambient occlusion, 2 bits per corner (0 = open ... 3 = closed in), corners in quad order
       liquid faces: 1 when the cell above holds liquid too (the side face then reaches the top of the cell)
  u8 * 3  the raw cell: block id in the low 11 bits, then the flags (liquid level 0-31, placed by the player)
Directions: 0 east (+x), 1 west, 2 up (+y), 3 down, 4 south (+z), 5 north. Corner k of a face lies at
(a, b) = (k in (1, 2), k >= 2) along the face's two tangents (TANGENTS).

A chunk is worked on as a whole with Python's big integers holding one byte per cell, so the per-cell work runs in C:
bytes.translate turns block ids into solid / liquid flags, shifts give each cell its neighbours' flags (the 8 chunks
around supply the border rows), and itertools.compress gathers the faces. About 20 ms per chunk.
"""
import array
import math
import random
from itertools import compress
from operator import itemgetter

import pokopia_island as pi

CELLS = 32 * 128 * 32
_BITS = 8 * CELLS
ONES = int.from_bytes(b'\x01' * CELLS, 'little')
FULL = (1 << _BITS) - 1
FLOOR = int.from_bytes(b'\x01' * 1024, 'little')     # below y 0 counts as solid: no faces under the bedrock
_LAYER = (1 << 8192) - 1                              # the bottom layer of a chunk int
_NOT01 = bytes(1 if v == 0 else 0 for v in range(256))
SEA_TOP = 31                                          # highest layer of the sea
_BELOW_SEA = int.from_bytes(b'' * (1024 * (SEA_TOP + 1)), 'little')   # layers 0 .. SEA_TOP


def _plane_mask(pred):
    plane = bytes(0xFF if pred(k & 31, k >> 5) else 0 for k in range(1024))
    return int.from_bytes(plane * 128, 'little')


_MX0, _MX31 = _plane_mask(lambda x, z: x == 0), _plane_mask(lambda x, z: x == 31)
_MZ0, _MZ31 = _plane_mask(lambda x, z: z == 0), _plane_mask(lambda x, z: z == 31)
_NMX0, _NMX31, _NMZ0, _NMZ31 = FULL ^ _MX0, FULL ^ _MX31, FULL ^ _MZ0, FULL ^ _MZ31

DIRS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
TANGENTS = (((0, 1, 0), (0, 0, 1)), ((0, 1, 0), (0, 0, 1)), ((1, 0, 0), (0, 0, 1)), ((1, 0, 0), (0, 0, 1)),
            ((1, 0, 0), (0, 1, 0)), ((1, 0, 0), (0, 1, 0)))
CORNERS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
RECORD = 8


def _sx(c, east, west, dx):
    """Each cell takes the value of the cell dx along x (the neighbour chunks fill the border column)."""
    if dx > 0:
        return ((c >> 8) & _NMX31) | ((east << 248) & _MX31)
    return ((c << 8) & _NMX0) | ((west >> 248) & _MX0)


def _sz(c, south, north, dz):
    if dz > 0:
        return ((c >> 256) & _NMZ31) | ((south << 7936) & _MZ31)
    return ((c << 256) & _NMZ0) | ((north >> 7936) & _MZ0)


def _sy(c, dy, floor):
    if dy > 0:
        return c >> 8192
    return ((c << 8192) & FULL) | floor


def _neighbourhood(g):
    """{(dx, dz): value of the cell at x + dx, z + dz} from the 3 x 3 chunk values g[(dx, dz)]."""
    xs = {}
    for dz in (-1, 0, 1):
        c, e, w = g[0, dz], g[1, dz], g[-1, dz]
        xs[0, dz] = c
        xs[1, dz] = _sx(c, e, w, 1)
        xs[-1, dz] = _sx(c, e, w, -1)
    out = {}
    for dx in (-1, 0, 1):
        c, s, n = xs[dx, 0], xs[dx, 1], xs[dx, -1]
        out[dx, 0] = c
        out[dx, 1] = _sz(c, s, n, 1)
        out[dx, -1] = _sz(c, s, n, -1)
    return out


_ALL = range(CELLS)
_B2 = {}


def _gather(sel_int, extra, k, ci, cols):
    """Records of the cells set in sel_int (one byte per cell), facing direction k. extra: bytes, one per cell."""
    sel = sel_int.to_bytes(CELLS, 'little')
    if sel.count(1) > 6000:
        idx = list(compress(_ALL, sel))
    else:                       # usually only a few hundred faces per direction: find them one by one
        idx, find = [], sel.find
        i = find(1)
        while i >= 0:
            idx.append(i)
            i = find(1, i + 1)
    n = len(idx)
    if not n:
        return b''
    g = itemgetter(*idx)
    take = (lambda b: bytes(g(b))) if n > 1 else (lambda b: bytes((g(b),)))
    pos = array.array('I', idx).tobytes()
    tab = _B2.get((k, ci & 15))
    if tab is None:
        tab = _B2[k, ci & 15] = bytes((v | k << 1 | (ci & 15) << 4) & 255 for v in range(256))
    out = bytearray(RECORD * n)
    out[0::RECORD] = pos[0::4]
    out[1::RECORD] = pos[1::4]
    out[2::RECORD] = pos[2::4].translate(tab)      # bit 16 of the index, direction, low bits of the chunk
    out[3::RECORD] = bytes((ci >> 4,)) * n
    out[4::RECORD] = take(extra) if extra else bytes(n)
    out[5::RECORD] = take(cols[0])
    out[6::RECORD] = take(cols[1])
    out[7::RECORD] = take(cols[2])
    return out


class ChunkMesh:
    __slots__ = ('ci', 'opaque', 'water', 'bids', 'version')

    def __init__(self, ci, opaque, water, bids, version):
        self.ci, self.opaque, self.water, self.bids, self.version = ci, opaque, water, bids, version

    @property
    def faces(self):
        return len(self.opaque) // RECORD


class Mesher:
    """Meshes the chunks of one island. Not shared between threads: give each worker its own."""

    def __init__(self, isl):
        self.isl = isl
        ct = isl.cls_table
        self._solid = [bytes(1 if ct[h << 8 | b] == pi.C_SOLID else 0 for b in range(256)) for h in range(8)]
        self._liquid = [bytes(1 if ct[h << 8 | b] == pi.C_LIQUID else 0 for b in range(256)) for h in range(8)]
        self._hi = [bytes(0xFF if v & 7 == h else 0 for v in range(256)) for h in range(8)]
        self._cache = {}

    def forget(self, chunks=None):
        """Drop cached chunk data (all, or the given chunk indexes and nothing else)."""
        if chunks is None:
            self._cache.clear()
        else:
            for ci in chunks:
                self._cache.pop(ci, None)

    def _chunk(self, cx, cz):
        """(raw bytes or None, solid, liquid, empty columns) for a chunk; a missing chunk is empty."""
        if not (0 <= cx < 64 and 0 <= cz < 64):
            return None, 0, 0, 0
        ci = cz * 64 + cx
        v = self._cache.get(ci)
        if v is not None:
            return v
        isl = self.isl
        slot = isl.cmap[ci]
        if slot == 0xFFFF:
            v = (None, 0, 0, 0)
        else:
            base = pi.GRID + slot * pi.CHUNK_BYTES
            raw = bytes(isl.d[base:base + pi.CHUNK_BYTES])
            b0, b1 = raw[0::3], raw[1::3]
            s = l = 0
            for h in range(8):
                m = b1.translate(self._hi[h])
                if m.find(255) < 0:
                    continue
                mi = int.from_bytes(m, 'little')
                s |= int.from_bytes(b0.translate(self._solid[h]), 'little') & mi
                l |= int.from_bytes(b0.translate(self._liquid[h]), 'little') & mi
            # a chunk holding nothing at all counts as missing: the sea around it gets no walls of water
            if not (s or l):
                v = (None, 0, 0, 0)
            else:
                # columns with nothing in them (past the edge of the island's data) work like missing chunks too:
                # fold the 128 layers onto the bottom one, then spread "empty" back up the column
                occ = s | l
                for sh in (64, 32, 16, 8, 4, 2, 1):
                    occ |= occ >> (8192 * sh)
                cols = (occ & _LAYER).to_bytes(1024, 'little')
                v = (raw, s, l, int.from_bytes(cols.translate(_NOT01) * 128, 'little') & _BELOW_SEA)
        self._cache[ci] = v
        return v

    def mesh(self, ci, version=0):
        """ChunkMesh of chunk ci (opaque faces, liquid faces, block ids used)."""
        cx, cz = ci & 63, ci >> 6
        grid = {(dx, dz): self._chunk(cx + dx, cz + dz) for dz in (-1, 0, 1) for dx in (-1, 0, 1)}
        raw, S, L, _ = grid[0, 0]
        if raw is None or not (S or L):
            return ChunkMesh(ci, b'', b'', set(), version)
        cols = (raw[0::3], raw[1::3], raw[2::3])
        opaque = bytearray()
        if S:
            SH = _neighbourhood({k: v[1] for k, v in grid.items()})
            seen = {}

            def at(o):
                v = seen.get(o)
                if v is None:
                    v = SH[o[0], o[2]]
                    if o[1]:
                        v = _sy(v, o[1], FLOOR)
                    seen[o] = v
                return v

            # where the island data ends (missing chunks, empty columns), block faces looking out are not drawn up to
            # sea level: no cut-away walls under the sea. Cliffs above the sea keep their faces, and ambient occlusion
            # treats those places as open
            edge = {k: v[1] | v[3] if v[0] is not None else _BELOW_SEA for k, v in grid.items() if 0 in k}
            c = edge[0, 0]
            outward = (_sx(c, edge[1, 0], edge[-1, 0], 1), _sx(c, edge[1, 0], edge[-1, 0], -1), at((0, 1, 0)),
                       at((0, -1, 0)), _sz(c, edge[0, 1], edge[0, -1], 1), _sz(c, edge[0, 1], edge[0, -1], -1))
            for k, (n, (t1, t2)) in enumerate(zip(DIRS, TANGENTS)):
                F = S & (outward[k] ^ ONES)
                if not F:
                    continue
                ao = 0
                for vi, (a, b) in enumerate(CORNERS):
                    o1 = (n[0] + t1[0] * a, n[1] + t1[1] * a, n[2] + t1[2] * a)
                    o2 = (n[0] + t2[0] * b, n[1] + t2[1] * b, n[2] + t2[2] * b)
                    oc = (o1[0] + t2[0] * b, o1[1] + t2[1] * b, o1[2] + t2[2] * b)
                    s1, s2 = at(o1), at(o2)
                    ao += ((s1 + s2 + at(oc)) | ((s1 & s2) * 3)) << (2 * vi)
                opaque += _gather(F, ao.to_bytes(CELLS, 'little') if ao else None, k, ci, cols)
        water = bytearray()
        if L:
            # a liquid face shows where the neighbour holds neither liquid nor a block; past the edge of the data
            # counts as liquid, so the sea has no walls where the island file ends
            ls = {k: (v[1] | v[2] | v[3]) if v[0] is not None else ONES for k, v in grid.items() if 0 in k}
            c = ls[0, 0]
            nbs = (_sx(c, ls[1, 0], ls[-1, 0], 1), _sx(c, ls[1, 0], ls[-1, 0], -1), _sy(c, 1, 0), _sy(c, -1, FLOOR),
                   _sz(c, ls[0, 1], ls[0, -1], 1), _sz(c, ls[0, 1], ls[0, -1], -1))
            above = _sy(L, 1, 0)
            above = above.to_bytes(CELLS, 'little') if above else None
            for k, nb in enumerate(nbs):
                F = L & (nb ^ ONES)
                if F:
                    water += _gather(F, above, k, ci, cols)
        bids = {b0 | (b1 & 7) << 8 for b0, b1 in zip(opaque[5::RECORD], opaque[6::RECORD])}
        bids.update(b0 | (b1 & 7) << 8 for b0, b1 in zip(water[5::RECORD], water[6::RECORD]))
        return ChunkMesh(ci, bytes(opaque), bytes(water), bids, version)


_LOW3 = bytes(v & 7 for v in range(256))


def cut_layer(isl, zone, y):
    """Look-inside lid at height y: two bytes per cell of the zone (rows of the zone's width), the block id of each
    solid cell at height y (low byte, then the high bits) with bit 7 of the second byte set where the block above is
    solid too (the cut goes through solid ground there). Other cells are 0."""
    ct = isl.cls_table
    solid = [bytes(1 if ct[h << 8 | b] == pi.C_SOLID else 0 for b in range(256)) for h in range(8)]
    hi_eq = [bytes(1 if v & 7 == h else 0 for v in range(256)) for h in range(8)]

    def flags(pl):
        b0, b1 = pl[0::3], pl[1::3]
        s = 0
        for h in range(8):
            m = b1.translate(hi_eq[h])
            if m.find(1) >= 0:
                s |= int.from_bytes(b0.translate(solid[h]), 'little') & int.from_bytes(m, 'little')
        return s

    x0, z0, x1, z1 = zone.box
    w, d = x1 - x0 + 1, z1 - z0 + 1
    out = bytearray(w * d * 2)
    for cx, cz in zone.chunks:
        slot = isl.cmap[cz * 64 + cx]
        if slot == 0xFFFF:
            continue
        base = pi.GRID + slot * pi.CHUNK_BYTES + y * pi.PLANE
        pl = bytes(isl.d[base:base + pi.PLANE])
        if pl == pi.ZERO_PLANE:
            continue
        s = flags(pl)
        if not s:
            continue
        up = flags(bytes(isl.d[base + pi.PLANE:base + 2 * pi.PLANE])) if y < 127 else 0
        keep = s * 255
        lo = (int.from_bytes(pl[0::3], 'little') & keep).to_bytes(1024, 'little')
        hi = ((int.from_bytes(pl[1::3].translate(_LOW3), 'little') | (s & up) << 7) & keep).to_bytes(1024, 'little')
        il = bytearray(2048)
        il[0::2], il[1::2] = lo, hi
        ox, oz = cx * 32 - x0, cz * 32 - z0
        for r in range(32):
            o = ((oz + r) * w + ox) * 2
            out[o:o + 64] = il[r * 64:r * 64 + 64]
    return bytes(out), w, d


def zone_chunks(zone, near=None):
    """Chunk indexes of a zone, nearest to the world point near (x, z) first."""
    cs = [cz * 64 + cx for cx, cz in zone.chunks]
    if near is not None:
        nx, nz = near[0] / 32 - 0.5, near[1] / 32 - 0.5
        cs.sort(key=lambda ci: ((ci & 63) - nx) ** 2 + ((ci >> 6) - nz) ** 2)
    return cs


def decode(rec):
    """[(world x, y, world z, direction, extra byte, cell)] of a record string (tests and picking)."""
    out = []
    for o in range(0, len(rec), RECORD):
        a = rec[o] | rec[o + 1] << 8 | rec[o + 2] << 16 | rec[o + 3] << 24
        p, k, ci = a & 0x1FFFF, (a >> 17) & 7, a >> 20
        out.append(((ci & 63) * 32 + (p & 31), p >> 10, (ci >> 6) * 32 + ((p >> 5) & 31), k, rec[o + 4],
                    rec[o + 5] | rec[o + 6] << 8 | rec[o + 7] << 16))
    return out


class Hit:
    """What the pointer is on, in world cells, for the map page's tools.

    The 2D map knows the column (x, z) and the point pt (world x and z as floats). The 3D view adds the height y of
    the cell the ray met, the normal n of the face it came in through, that cell's block id, the placed object it met
    first (obj), the point p where it met it (x, y, z floats), and the ray itself (origin, unit direction), so a drag
    can follow a flat plane. A hit made on such a plane (hits_plane) knows only its column, like a 2D one."""
    __slots__ = ('x', 'z', 'pt', 'y', 'n', 'bid', 'obj', 'p', 'ray')

    def __init__(self, x, z, pt=None, y=None, n=None, bid=None, obj=None, p=None, ray=None):
        self.x, self.z = x, z
        self.pt = pt if pt is not None else (x + 0.5, z + 0.5)
        self.y, self.n, self.bid, self.obj, self.p, self.ray = y, n, bid, obj, p, ray

    def on_plane(self, y):
        """(x, z) where the ray crosses the flat plane at height y, or None (no ray, or not in front of the camera)."""
        if not self.ray:
            return None
        (ox, oy, oz), (dx, dy, dz) = self.ray
        if abs(dy) < 1e-9:
            return None
        t = (y - oy) / dy
        return (ox + dx * t, oz + dz * t) if t > 0 else None

    def target(self):
        """The cell in front of the face hit, where a new block goes: (x, y, z)."""
        n = self.n or (0, 0, 0)
        return self.x + n[0], self.y + n[1], self.z + n[2]


def plane_hit(ray, y):
    """Hit on the column where a ray crosses the flat plane at height y (drags that keep to one height), or None."""
    h = Hit(0, 0, ray=ray)
    p = h.on_plane(y)
    if p is None or abs(p[0]) > 1e6 or abs(p[1]) > 1e6:
        return None
    h.x, h.z, h.pt = math.floor(p[0]), math.floor(p[1]), p
    return h


def _ray_box(o, d, lo, hi):
    """Distance along a ray (unit direction d) to where it enters the box lo..hi, or None if it misses."""
    tmin, tmax = 0.0, float('inf')
    for a in range(3):
        if abs(d[a]) < 1e-12:
            if o[a] < lo[a] or o[a] > hi[a]:
                return None
            continue
        t1, t2 = (lo[a] - o[a]) / d[a], (hi[a] - o[a]) / d[a]
        if t1 > t2:
            t1, t2 = t2, t1
        tmin, tmax = max(tmin, t1), min(tmax, t2)
        if tmin > tmax:
            return None
    return tmin


def _cells2d(ox, oz, dx, dz, t0, t1, size):
    """(distance where the ray enters, (cx, cz)) for the size x size squares a ray passes over between t0 and t1,
    nearest first."""
    inf = float('inf')
    x, z = ox + dx * t0, oz + dz * t0
    cx, cz = math.floor(x / size), math.floor(z / size)
    sx, sz = (1 if dx > 0 else -1), (1 if dz > 0 else -1)
    tdx = size / abs(dx) if dx else inf
    tdz = size / abs(dz) if dz else inf
    tmx = t0 + (((cx + 1) * size - x) / dx if dx > 0 else (x - cx * size) / -dx) if dx else inf
    tmz = t0 + (((cz + 1) * size - z) / dz if dz > 0 else (z - cz * size) / -dz) if dz else inf
    t = t0
    for _ in range(4096):
        if t > t1:
            return
        yield t, (cx, cz)
        if tmx < tmz:
            cx, t, tmx = cx + sx, tmx, tmx + tdx
        else:
            cz, t, tmz = cz + sz, tmz, tmz + tdz


def pick_object(isl, origin, direction, max_dist=3000.0, cut=127, zone=None):
    """Nearest placed object a ray meets before max_dist: (object, distance) or None. An object counts as the box over
    its footprint and height, up to the look-inside height; objects above that height (and outside the zone, if
    given) are left out. Only the 32 x 32 buckets of objects the ray passes over are looked at."""
    ox, oy, oz = origin
    dx, dy, dz = direction
    top = min(cut, 127) + 1
    t0, t1 = 0.0, max_dist
    if dy < 0:
        if oy > top:
            t0 = (oy - top) / -dy
        t1 = min(t1, max(0.0, oy) / -dy)
    elif dy > 0:
        if oy > top:
            return None
        t1 = min(t1, (top - oy) / dy)
        if oy < 0:
            t0 = -oy / dy
    elif not 0 <= oy <= top:
        return None
    if t0 > t1:
        return None
    buckets, bx0, bz0 = isl.buckets(), isl.x0 >> 5, isl.z0 >> 5
    seen, best = set(), None
    for tb, (bx, bz) in _cells2d(ox, oz, dx, dz, t0, t1, 32):
        if best and best[1] <= tb:
            break
        for o in buckets.get((bx - bx0, bz - bz0), ()):
            if o.handle in seen:
                continue
            seen.add(o.handle)
            if o.y > cut or (zone is not None and (o.x >> 5, o.z >> 5) not in zone.chunks):
                continue
            x0, z0, x1, z1 = o.box
            t = _ray_box(origin, direction, (x0, o.y, z0), (x1 + 1, min(o.y + o.h, top), z1 + 1))
            if t is not None and t <= max_dist and (best is None or t < best[1]):
                best = (o, t)
    return best


def raycast(isl, origin, direction, max_dist=3000.0, cut=127, liquids=False):
    """First block a ray meets: (x, y, z, normal, distance), in world cells, or None. The normal is the side the ray
    came in through ((0, 0, 0) when it starts inside a block). Blocks above the look-inside height are skipped."""
    ox, oy, oz = origin
    dx, dy, dz = direction
    ln = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
    dx, dy, dz = dx / ln, dy / ln, dz / ln
    top = min(cut, 127) + 1
    t = 0.0
    if oy >= top:                       # start above everything: jump down to the top of the grid
        if dy >= 0:
            return None
        t = (oy - top) / -dy + 1e-6
    elif oy < 0:
        if dy <= 0:
            return None
        t = -oy / dy + 1e-6
    px, py, pz = ox + dx * t, oy + dy * t, oz + dz * t
    x, y, z = math.floor(px), math.floor(py), math.floor(pz)
    inf = float('inf')
    sx, sy, sz = (1 if dx > 0 else -1), (1 if dy > 0 else -1), (1 if dz > 0 else -1)
    tdx, tdy, tdz = (abs(1 / dx) if dx else inf), (abs(1 / dy) if dy else inf), (abs(1 / dz) if dz else inf)
    tmx = t + (((x + 1 - px) if dx > 0 else (px - x)) * tdx if dx else inf)
    tmy = t + (((y + 1 - py) if dy > 0 else (py - y)) * tdy if dy else inf)
    tmz = t + (((z + 1 - pz) if dz > 0 else (pz - z)) * tdz if dz else inf)
    normal = (0, 0, 0)
    ct, get = isl.cls_table, isl.get_cell
    while t <= max_dist:
        if 0 <= y < top:
            c = get(x, y, z)
            if c is not None:
                k = ct[c & pi.ID_MASK]
                if k == pi.C_SOLID or (liquids and k == pi.C_LIQUID):
                    return x, y, z, normal, t
        elif (y >= top and sy > 0) or (y < 0 and sy < 0):
            return None
        if tmx < tmy and tmx < tmz:
            x, t, tmx, normal = x + sx, tmx, tmx + tdx, (-sx, 0, 0)
        elif tmy < tmz:
            y, t, tmy, normal = y + sy, tmy, tmy + tdy, (0, -sy, 0)
        else:
            z, t, tmz, normal = z + sz, tmz, tmz + tdz, (0, 0, -sz)
    return None


# ---------------------------------------------------------------------------------------------------- objects
BOX = 32        # box instance: f32 x 3 lower corner, f32 x 3 size, rgba8 colour, u32 flags
CARD = 48       # card instance: f32 x 3 bottom centre, f32 x 2 size, f32 x 4 atlas rect, rgba8 tint, u32 mode, pad
ICON = 72       # item icon size in the atlas
ATLAS = 2048    # atlas size: room for 676 different items
_PAD = 2


class ObjectMeshes:
    """Instances that draw a zone's placed objects, and the atlas of the item icons they use."""
    __slots__ = ('boxes', 'cards', 'atlas', 'atlas_size', 'version', 'models')

    def __init__(self, boxes, cards, atlas, atlas_size, version, models=()):
        self.boxes, self.cards, self.atlas, self.atlas_size, self.version = boxes, cards, atlas, atlas_size, version
        self.models = models      # [(model index, instance bytes)] (gui/models3d.py)


def object_meshes(isl, zone, version=0, lib=None):
    """Placed objects of a zone as boxes and icon cards (positions zone-local):
    plants are two crossed cards, other small things one card that faces the camera, fences thin posts, paths and
    rugs flat tiles, and roofs, building parts and big structures tinted boxes over the cells they fill.
    With a model library (gui/models3d.Library), objects whose item has a game model are model instances instead."""
    import struct
    from PIL import Image
    from gui import maprender as mr
    look = mr.look()
    ox, oz = zone.box[0], zone.box[1]
    boxes = bytearray()
    cards = []          # (x, y, z, w, h, item, mode)
    pack_box = struct.Struct('<6f4BI').pack
    # the plate a blueprint or an item stands on (gui/preview3d.py): (x, y, z, width, height, depth, r, g, b)
    for x, y, z, w, h, d, r, g, b in getattr(isl, 'plate', ()):
        boxes += pack_box(x - ox, y, z - oz, w, h, d, r, g, b, 255, 0)
    models = {}
    for o in isl.objects:
        if (o.x >> 5, o.z >> 5) not in zone.chunks:
            continue
        if lib is not None and o.item:
            hit = lib.instance(o, ox, oz)
            if hit is not None:
                models.setdefault(hit[0], bytearray()).extend(hit[1])
                continue
        st = mr.object_style(o)
        x0, z0, x1, z1 = o.box
        w, d = x1 - x0 + 1, z1 - z0 + 1
        r, g, b = mr.object_rgb(o) if o.item else (204, 192, 170)     # building parts without an item: stone
        icon = look._icon(o.item) if o.item and st in ('plant', 'item', 'big') else None
        if icon is not None:
            cx, cz = (x0 + x1 + 1) / 2 - ox, (z0 + z1 + 1) / 2 - oz
            if st == 'plant':
                s = 0.95 * max(1, o.h)
                cards.append((cx, o.y, cz, s, s, o.item, 1))
                cards.append((cx, o.y, cz, s, s, o.item, 2))
            else:
                s = max(o.h, w, d) * 1.05
                cards.append((cx, o.y, cz, s, s, o.item, 0))
        elif st == 'fence':
            for u in range(w):
                for v in range(d):
                    boxes += pack_box(x0 + u - ox + 0.36, o.y, z0 + v - oz + 0.36, 0.28, o.h * 0.9, 0.28,
                                      r, g, b, 255, 0)
        elif st == 'flat':
            boxes += pack_box(x0 - ox + 0.02, o.y, z0 - oz + 0.02, w - 0.04, 0.09, d - 0.04, r, g, b, 255, 0)
        else:
            tpl = isl.templates.get(o.var)
            if tpl:
                for (u, v, t) in tpl:
                    wx, wz = pi.local_to_world(o.x, o.z, o.dir, u, v)
                    boxes += pack_box(wx - ox, o.y + t, wz - oz, 1.0, 1.0, 1.0, r, g, b, 255, 0)
            else:
                boxes += pack_box(x0 - ox, o.y, z0 - oz, w, o.h, d, r, g, b, 255, 0)
    # icon atlas: only the items used here
    items = sorted({c[5] for c in cards})
    cell = ICON + 2 * _PAD
    size = ATLAS
    per = size // cell
    items = items[:per * per]
    atlas = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    rect = {}
    for n, item in enumerate(items):
        im = look._icon(item)
        if im is None:
            continue
        if im.size != (ICON, ICON):
            im = im.resize((ICON, ICON), Image.LANCZOS)
        px, py = (n % per) * cell + _PAD, (n // per) * cell + _PAD
        # a slightly larger copy underneath fills the padding with the icon's own colours (no dark rims far away)
        atlas.paste(im.resize((ICON + 2 * _PAD, ICON + 2 * _PAD), Image.NEAREST), (px - _PAD, py - _PAD))
        atlas.paste(im, (px, py))
        rect[item] = (px / size, py / size, (px + ICON) / size, (py + ICON) / size)
    pack_card = struct.Struct('<9f4BI4x').pack
    out = bytearray()
    for x, y, z, cw, ch, item, mode in cards:
        if item in rect:
            out += pack_card(x, y, z, cw, ch, *rect[item], 255, 255, 255, 255, mode)
    return ObjectMeshes(bytes(boxes), bytes(out), atlas.tobytes(), size, version,
                        [(m, bytes(b)) for m, b in sorted(models.items())])


# ---------------------------------------------------------------------------------------------------- textures
TEX = 32                     # texels per block face in the 3D view
# front face of the block cube in a 72 x 72 item icon: upper-left, lower-left, lower-right, upper-right
SIDE_QUAD = ((19.5, 31.5), (23.5, 64.5), (61.5, 58.0), (62.0, 22.5))


def _warp(icon, quad, inset, bg):
    from PIL import Image
    cx = sum(p[0] for p in quad) / 4
    cy = sum(p[1] for p in quad) / 4
    q = []
    for x, y in quad:
        q += [x + (cx - x) * inset, y + (cy - y) * inset]
    t = icon.transform((TEX * 2, TEX * 2), Image.QUAD, q, Image.BICUBIC)
    out = Image.new('RGB', t.size, bg)
    out.paste(t, mask=t.getchannel('A'))
    return out.resize((TEX, TEX), Image.LANCZOS)


def _noise_tex(c, seed):
    from PIL import Image
    img = Image.new('RGB', (TEX, TEX), c)
    rnd = random.Random(seed)
    px = img.load()
    for y in range(TEX):
        for x in range(TEX):
            f = 0.9 + rnd.random() * 0.2
            px[x, y] = tuple(min(255, int(v * f)) for v in c)
    return img


def paint_stats(side_rgba):
    """(mean linear brightness, contrast = standard deviation / mean) of a block's side texture (RGBA bytes, TEX x
    TEX), for pokopia_island.paint_blend."""
    from PIL import Image
    px = Image.frombytes('RGBA', (TEX, TEX), side_rgba).convert('RGB').resize((16, 16), Image.BOX).tobytes()
    L = [0.2126 * (px[i] / 255) ** 2.2 + 0.7152 * (px[i + 1] / 255) ** 2.2 + 0.0722 * (px[i + 2] / 255) ** 2.2
         for i in range(0, len(px), 3)]
    m = sum(L) / len(L)
    sd = (sum((v - m) ** 2 for v in L) / len(L)) ** 0.5
    return m, (sd / m if m > 1e-6 else 0.0)


def block_faces(bid):
    """(top, side, bottom) RGB textures of a block for the 3D view, from its item icon like the 2D map."""
    from PIL import Image, ImageEnhance
    from gui import maprender as mr
    look = mr.look()
    bid &= pi.ID_MASK
    item = pi.block_item(bid)
    icon = look._icon(item) if item and pi.block_kind(bid) else None
    if icon is not None and icon.size == (72, 72):
        avg = look.color(bid, from_tex=False)
        top = _warp(icon, mr._QUAD, 0.14, avg)
        side = _warp(icon, SIDE_QUAD, 0.08, avg)
        # the icons are lit from the front: bring the side down to the top's brightness so the 3D light decides
        side = ImageEnhance.Brightness(side).enhance(0.92)
        bottom = side.transpose(Image.ROTATE_180).resize((TEX // 2, TEX // 2), Image.BOX).resize((TEX, TEX), Image.BILINEAR)
        return top, side, bottom
    c = mr.FALLBACK.get(bid) or look.color(bid)
    t = _noise_tex(c, bid)
    return t, t, t
