"""Build the 3D view's object models from your own Pokopia RomFS dump.

Usage:  py tools\\extract_object_models.py ROMFS_DIR

ROMFS_DIR is the dumped romfs folder (the one holding motor_asset_re). The game files are only read. The models
named in data/object_models.json are written to data/models (models.bin, models.json, textures.bin); the Island
Map's 3D view draws placed objects with them when they are there. Needs Pillow.

How the game stores them (own findings, 2026-12-02; Koei Tecmo "motor" engine, Switch 2):
  fdata      PDRK archives of IDRK entries (u64 entry size, packed size, size; u32 id at 0x24, type at 0x28), zlib.
  names      ids and property names are hashes: h = sum(c_i * 31^(i+1)) mod 2^32.
  KOD        object database (type 0x20a6a0bb): IDOK records = u32 size, id, type, property count, then per property
             (u32 value type, count, name hash), then the packed values (1 byte: types 0-2, 2: type 3, 4: types 4/5/8,
             16: type 10).
  chain      Displayset (0x7eda1fc0) .DisplaysetObjectNameHash -> model objects (0xd40b3c8f, detailed then light):
             .KTGLModelDataResourceHash = G1M file, .TexturesRenderStateObjectHash -> (0x3059b9c3)
             .TextureBindTableCSVFileResourceHash = KTID file: (slot, texture object) pairs; texture object (0xff7dbfd4)
             .KTGLTexContextResourceHash = G1T file.
  G1M        chunks G1MF/G1MS/G1MM/G1MG; G1MG sub-chunks 0x10002 materials (texture slot, layer, kind 1 = colour),
             0x10004 vertex buffers, 0x10005 vertex layouts, 0x10007 index buffers, 0x10008 meshes
             (layout r1, material r6, index buffer r7, primitive r9 3 = list / 4 = strip, first vertex r10, count r11,
             first index r12, count r13). 100 units = one block, y up.
  G1T        BC1 (0x60), BC3 (0x62), BC7 (0x66) or RGBA8 (0x0a), Switch 2 block-linear layout.

Output: models.bin = vertices (28 bytes: position 3f in blocks, normal 3 x u8 (n * 127.5 + 127.5) + pad, uv 2f,
texture layer u32) then
u32 indices; models.json = per model its size and the (first index, index count, first vertex) of each detail level;
textures.bin = zlib of TEX x TEX RGBA layers (layer 0 plain light grey).
"""
import glob
import json
import os
import re
import struct
import sys
import zlib

try:
    from PIL import Image
except ImportError:
    sys.exit('Pillow is needed: py -m pip install pillow')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'models')
TEX = 128
T_G1M, T_G1T, T_KTID, T_KOD = 0x563bdef1, 0xafbec60c, 0x8e39aa37, 0x20a6a0bb
T_DISPLAYSET, T_MODEL, T_TEXSTATE, T_TEXOBJ = 0x7eda1fc0, 0xd40b3c8f, 0x3059b9c3, 0xff7dbfd4
WANT_TYPES = {T_DISPLAYSET, T_MODEL, T_TEXSTATE, T_TEXOBJ}


def kth(name):
    h, f = 0, 31
    for c in name.encode():
        h = (h + c * f) & 0xFFFFFFFF
        f = (f * 31) & 0xFFFFFFFF
    return h


P_DISPLAYSET = kth('DisplaysetObjectNameHash')
P_G1M = kth('KTGLModelDataResourceHash')
P_TEXSTATE = kth('TexturesRenderStateObjectHash')
P_KTID = kth('TextureBindTableCSVFileResourceHash')
P_G1T = kth('KTGLTexContextResourceHash')


# ---------------------------------------------------------------------------------------------------- archives
def _inflate(buf, size):
    out, pos = bytearray(), 0
    while len(out) < size:
        i = buf.find(b'\x78', pos)
        if i < 0:
            break
        d = zlib.decompressobj()
        try:
            out += d.decompress(buf[i:])
        except zlib.error:
            pos = i + 1
            continue
        pos = len(buf) - len(d.unused_data)
    if len(out) != size:
        raise ValueError(f'unpacked {len(out)} bytes, expected {size}')
    return bytes(out)


class Archives:
    def __init__(self, romfs):
        self.where = {}
        for path in glob.glob(os.path.join(romfs, 'motor_asset_re', '*', '**', '*.fdata'), recursive=True):
            with open(path, 'rb') as f:
                if f.read(8) != b'PDRK0000':
                    continue
                off = struct.unpack('<Q', f.read(8))[0]
                while True:
                    f.seek(off)
                    h = f.read(0x2c)
                    if len(h) < 0x2c or h[:8] != b'IDRK0000':
                        break
                    esize, packed, size = struct.unpack_from('<QQQ', h, 8)
                    eid, etype = struct.unpack_from('<II', h, 0x24)
                    self.where.setdefault((etype, eid), (path, off + esize - packed, packed, size))
                    off = (off + esize + 15) & ~15

    def has(self, etype, eid):
        return (etype, eid) in self.where

    def load(self, etype, eid):
        path, off, packed, size = self.where[(etype, eid)]
        with open(path, 'rb') as f:
            f.seek(off)
            raw = f.read(packed)
        return raw if packed == size else _inflate(raw, size)


# ---------------------------------------------------------------------------------------------------- objects
_SIZE = {0: 1, 1: 1, 2: 1, 3: 2, 4: 4, 5: 4, 8: 4, 10: 16}


def read_objects(arc):
    """{object id: {property hash: [u32 values]}} for the object types the models need."""
    objs = {}
    for (etype, eid) in list(arc.where):
        if etype != T_KOD:
            continue
        d = arc.load(etype, eid)
        for m in re.finditer(b'IDOK0000', d):
            o = m.start()
            size, oid, otype, n = struct.unpack_from('<IIII', d, o + 8)
            if otype not in WANT_TYPES or n > 4000 or oid in objs:
                continue
            props = [struct.unpack_from('<III', d, o + 0x18 + 12 * j) for j in range(n)]
            pos = o + 0x18 + 12 * n
            vals = {}
            for t, cnt, name in props:
                s = _SIZE.get(t)
                if s is None:
                    break
                if t == 5 and cnt:
                    vals[name] = list(struct.unpack_from(f'<{cnt}I', d, pos))
                pos += s * cnt
            objs[oid] = vals
    return objs


# ---------------------------------------------------------------------------------------------------- G1T
def _deswizzle(src, w, h, bpp):
    """Switch 2 block-linear to linear; w, h in elements of bpp bytes (4, 8 or 16)."""
    rowbytes = w * bpp
    bh = 1
    while bh < 16 and bh * 8 < h:
        bh *= 2
    gobs_w = (rowbytes + 63) // 64
    out = bytearray(w * h * bpp)
    for y in range(h):
        yi = y % 8
        base = (y // (8 * bh)) * 512 * bh * gobs_w + ((y % (8 * bh)) // 8) * 512
        ybits = (yi & 1) | ((yi >> 1 & 1) << 1) | ((yi >> 2 & 1) << 3)
        for xb in range(0, rowbytes, 16):
            xi = (xb // 16) % 4
            a = base + (xb // 64) * 512 * bh + (ybits | ((xi & 1) << 2) | ((xi >> 1 & 1) << 4)) * 16
            n = min(16, rowbytes - xb)
            out[y * rowbytes + xb:y * rowbytes + xb + n] = src[a:a + n]
    return bytes(out)


def g1t_image(d):
    if d[:4] != b'GT1G':
        raise ValueError('not a G1T texture')
    table, count = struct.unpack_from('<II', d, 0x0c)
    offs = [table + struct.unpack_from('<I', d, table + 4 * i)[0] for i in range(count)] + [len(d)]
    o = offs[0]
    fmt, dims = d[o + 1], d[o + 2]
    w, h = 1 << (dims & 15), 1 << (dims >> 4)
    raw = d[o + 8 + struct.unpack_from('<I', d, o + 8)[0]:offs[1]]
    if fmt == 0x60:
        return Image.frombytes('RGBA', (w, h), _deswizzle(raw, w // 4, h // 4, 8), 'bcn', (1,))
    if fmt in (0x62, 0x66):
        return Image.frombytes('RGBA', (w, h), _deswizzle(raw, w // 4, h // 4, 16), 'bcn', (3 if fmt == 0x62 else 7,))
    if fmt == 0x0a:
        return Image.frombytes('RGBA', (w, h), _deswizzle(raw, w, h, 4))
    raise ValueError(f'texture format {fmt:#x}')


# ---------------------------------------------------------------------------------------------------- G1M
def _attr(d, vbs, attr, i):
    buf, off, dt = attr
    base, stride, _ = vbs[buf]
    a = base + stride * i + off
    if dt == 0:
        return struct.unpack_from('<f', d, a)
    if dt == 1:
        return struct.unpack_from('<2f', d, a)
    if dt == 2:
        return struct.unpack_from('<3f', d, a)
    if dt == 3:
        return struct.unpack_from('<4f', d, a)
    if dt == 0x0a:
        return struct.unpack_from('<2e', d, a)
    if dt == 0x0b:
        return struct.unpack_from('<4e', d, a)
    return None


def g1m_meshes(d):
    """[(positions, normals or None, uvs or None, triangles, colour texture slot or None)] of a G1M model."""
    _, _, hsize, _, nch = struct.unpack_from('<8sIIII', d, 0)
    o, g, gver = hsize, None, 0
    for _ in range(nch):
        m, ver, sz = struct.unpack_from('<4s4sI', d, o)
        if m[::-1] == b'G1MG':
            g, gver = o, int(ver[::-1])
        o += sz
    if g is None:
        return []
    subs = {}
    o = g + 0x30
    for _ in range(struct.unpack_from('<I', d, g + 0x2c)[0]):
        t, sz, cnt = struct.unpack_from('<III', d, o)
        subs[t] = (o + 12, cnt)
        o += sz
    extra = 4 if gver >= 40 else 0
    vbs = []
    p, cnt = subs[0x10004]
    for _ in range(cnt):
        _, stride, n = struct.unpack_from('<III', d, p)
        p += 12 + extra
        vbs.append((p, stride, n))
        p += stride * n
    layouts = []
    p, cnt = subs[0x10005]
    for _ in range(cnt):
        lc = struct.unpack_from('<I', d, p)[0]
        bufs = struct.unpack_from(f'<{lc}I', d, p + 4)
        p += 4 + 4 * lc
        ac = struct.unpack_from('<I', d, p)[0]
        p += 4
        attrs = {}
        for _ in range(ac):
            bi, off, dt, _, sem, layer = struct.unpack_from('<HHBBBB', d, p)
            p += 8
            if layer == 0 and sem not in attrs:
                attrs[sem] = (bufs[bi], off, dt)
        layouts.append(attrs)
    ibs = []
    p, cnt = subs[0x10007]
    for _ in range(cnt):
        n, typ = struct.unpack_from('<II', d, p)
        p += 8 + extra
        w = {8: 1, 0x10: 2, 0x20: 4}[typ]
        ibs.append((p, w, n))
        p += (w * n + 3) & ~3
    mats = []
    if 0x10002 in subs:
        p, cnt = subs[0x10002]
        for _ in range(cnt):
            n = struct.unpack_from('<4I', d, p)[1]
            p += 16
            texs = [struct.unpack_from('<6H', d, p + 12 * j) for j in range(n)]
            p += 12 * n
            colour = [t[0] for t in texs if t[2] == 1]
            mats.append(colour[0] if colour else (texs[0][0] if texs else None))
    out = []
    p, cnt = subs[0x10008]
    for i in range(cnt):
        r = struct.unpack_from('<14I', d, p + 56 * i)
        lay = layouts[r[1]]
        if 0 not in lay:
            continue
        vb = lay[0][0]
        nv = vbs[vb][2]
        pos = [_attr(d, vbs, lay[0], k)[:3] for k in range(nv)]
        nrm = [_attr(d, vbs, lay[3], k)[:3] for k in range(nv)] if 3 in lay and lay[3][2] in (2, 3, 0x0b) else None
        uv = [_attr(d, vbs, lay[5], k)[:2] for k in range(nv)] if 5 in lay and lay[5][2] in (1, 0x0a) else None
        base, w, _ = ibs[r[7]]
        idx = struct.unpack_from(f'<{r[13]}{ {1: "B", 2: "H", 4: "I"}[w] }', d, base + w * r[12])
        if r[9] == 3:
            tris = [idx[k:k + 3] for k in range(0, len(idx) - 2, 3)]
        else:
            tris = [(idx[k], idx[k + 1], idx[k + 2]) if k % 2 == 0 else (idx[k + 1], idx[k], idx[k + 2])
                    for k in range(len(idx) - 2) if len({idx[k], idx[k + 1], idx[k + 2]}) == 3]
        out.append((pos, nrm, uv, tris, mats[r[6]] if r[6] < len(mats) else None))
    return out


# ---------------------------------------------------------------------------------------------------- build
def _unorm(v):
    return max(0, min(255, round(v * 127.5 + 127.5)))


def main():
    if len(sys.argv) != 2:
        sys.exit('Usage: py tools\\extract_object_models.py ROMFS_DIR')
    romfs = sys.argv[1]
    if not os.path.isdir(os.path.join(romfs, 'motor_asset_re')):
        sys.exit(f'No motor_asset_re folder in {romfs}; point this at the dumped romfs folder.')
    with open(os.path.join(ROOT, 'data', 'object_models.json'), encoding='utf-8') as f:
        wanted = sorted({int(v[0], 16) for v in json.load(f)['items'].values()})
    print('Indexing the archives...')
    arc = Archives(romfs)
    print('Reading the object databases...')
    objs = read_objects(arc)
    print(f'Building {len(wanted)} models...')
    verts, inds = bytearray(), bytearray()
    layers = [Image.new('RGBA', (TEX, TEX), (215, 210, 200, 255))]
    layer_of = {}
    models = {}
    pack_v = struct.Struct('<3f4B2fI').pack
    nverts = 0
    for n, ds in enumerate(wanted):
        dobj = objs.get(ds)
        if not dobj:
            continue
        lods = []
        for mid in dobj.get(P_DISPLAYSET, [])[:2]:
            mo = objs.get(mid, {})
            g1m = (mo.get(P_G1M) or [0])[0]
            if not arc.has(T_G1M, g1m):
                continue
            slots = {}
            ts = objs.get((mo.get(P_TEXSTATE) or [0])[0], {})
            kt = (ts.get(P_KTID) or [0])[0]
            if arc.has(T_KTID, kt):
                w = struct.unpack_from(f'<{len(arc.load(T_KTID, kt)) // 4}I', arc.load(T_KTID, kt))
                slots = dict(zip(w[0::2], w[1::2]))
            try:
                meshes = g1m_meshes(arc.load(T_G1M, g1m))
            except (struct.error, KeyError, IndexError, ValueError) as e:
                print(f'  model {g1m:08x}: {e}')
                continue
            lods.append((meshes, slots))
        if not lods:
            continue
        pts = [q for m in lods[0][0] for q in m[0]]
        lo = [min(q[i] for q in pts) for i in range(3)]
        hi = [max(q[i] for q in pts) for i in range(3)]
        cx, cz = (lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2
        rec = {'size': [round((hi[i] - lo[i]) / 100, 4) for i in range(3)], 'lods': []}
        for meshes, slots in lods:
            first_index, first_vertex = len(inds) // 4, nverts
            for pos, nrm, uv, tris, slot in meshes:
                layer = 0
                tex = slots.get(slot) if slot is not None else None
                if tex is not None:
                    t = objs.get(tex, {}).get(P_G1T, [tex])[0]
                    if t not in layer_of and arc.has(T_G1T, t):
                        try:
                            layers.append(g1t_image(arc.load(T_G1T, t)).resize((TEX, TEX), Image.LANCZOS))
                            layer_of[t] = len(layers) - 1
                        except ValueError:
                            layer_of[t] = 0
                    layer = layer_of.get(t, 0)
                base = nverts - first_vertex
                for k, q in enumerate(pos):
                    nx, ny, nz = nrm[k] if nrm else (0.0, 1.0, 0.0)
                    u, v = uv[k] if uv else (0.0, 0.0)
                    verts += pack_v((q[0] - cx) / 100, (q[1] - lo[1]) / 100, (q[2] - cz) / 100,
                                    _unorm(nx), _unorm(ny), _unorm(nz), 0, u, v, layer)
                nverts += len(pos)
                for t3 in tris:
                    inds += struct.pack('<3I', *(base + i for i in t3))
            rec['lods'].append([first_index, len(inds) // 4 - first_index, first_vertex])
        models[f'{ds:08x}'] = rec
        if n % 100 == 0:
            print(f'  {n} / {len(wanted)}')
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, 'models.bin'), 'wb') as f:
        f.write(struct.pack('<4sII', b'PKM1', nverts, len(inds) // 4))
        f.write(verts)
        f.write(inds)
    with open(os.path.join(OUT, 'textures.bin'), 'wb') as f:
        f.write(struct.pack('<4sII', b'PKT1', TEX, len(layers)))
        f.write(zlib.compress(b''.join(im.convert('RGBA').tobytes() for im in layers), 6))
    with open(os.path.join(OUT, 'models.json'), 'w', encoding='utf-8') as f:
        json.dump({'models': models}, f)
    print(f'{len(models)} models, {nverts} vertices, {len(inds) // 12} triangles, {len(layers)} textures -> {OUT}')


if __name__ == '__main__':
    main()
