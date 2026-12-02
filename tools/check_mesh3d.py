"""Check gui/mesh3d.py against a slow cell-by-cell mesher, and time it.

  .build-venv\\Scripts\\python tools\\check_mesh3d.py SAVE_FOLDER [AREA] [CHUNKS]

Reads G00/STGDATnn.BIN of SAVE_FOLDER (a copy, never the live save), meshes the main zone, then compares
CHUNKS chunks (default 8: a few random ones plus border chunks with water) face by face.
"""
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import pokopia_island as pi  # noqa: E402
from gui import mesh3d as m3  # noqa: E402


def slow_mesh(isl, ci):
    """{(x, y, z, dir): extra} for solid faces and liquid faces of chunk ci, cell by cell."""
    ct = isl.cls_table
    cx, cz = (ci & 63) * 32, (ci >> 6) * 32
    empty = {}

    def is_empty(x, z):
        """Columns holding no block and no liquid (past the edge of the island data) count as missing."""
        if (x, z) not in empty:
            empty[x, z] = not any(ct[(isl.get_cell(x, yy, z) or 0) & pi.ID_MASK] in (pi.C_SOLID, pi.C_LIQUID)
                                  for yy in range(128))
        return empty[x, z]

    def cls(x, y, z, missing):
        if y < 0:
            return pi.C_SOLID
        if y > 127:
            return pi.C_AIR
        c = isl.get_cell(x, y, z)
        if c is None or (y <= m3.SEA_TOP and is_empty(x, z)):
            return missing
        return ct[c & pi.ID_MASK]

    solid, water = {}, {}
    for y in range(128):
        for z in range(cz, cz + 32):
            for x in range(cx, cx + 32):
                c = isl.get_cell(x, y, z)
                k = ct[c & pi.ID_MASK]
                if k == pi.C_SOLID:
                    for d, (n, (t1, t2)) in enumerate(zip(m3.DIRS, m3.TANGENTS)):
                        # past the end of the file's chunks counts as solid (no walls there), but not for shading
                        if cls(x + n[0], y + n[1], z + n[2], pi.C_SOLID if y <= m3.SEA_TOP else pi.C_AIR) == pi.C_SOLID:
                            continue
                        ao = 0
                        for vi, (a, b) in enumerate(m3.CORNERS):
                            p1 = (x + n[0] + t1[0] * a, y + n[1] + t1[1] * a, z + n[2] + t1[2] * a)
                            p2 = (x + n[0] + t2[0] * b, y + n[1] + t2[1] * b, z + n[2] + t2[2] * b)
                            pc = (p1[0] + t2[0] * b, p1[1] + t2[1] * b, p1[2] + t2[2] * b)
                            s1 = cls(*p1, pi.C_AIR) == pi.C_SOLID
                            s2 = cls(*p2, pi.C_AIR) == pi.C_SOLID
                            sc = cls(*pc, pi.C_AIR) == pi.C_SOLID
                            occ = 3 if s1 and s2 else s1 + s2 + sc
                            ao |= occ << (2 * vi)
                        solid[(x, y, z, d)] = (ao, c)
                elif k == pi.C_LIQUID:
                    up = cls(x, y + 1, z, pi.C_LIQUID) == pi.C_LIQUID
                    for d, n in enumerate(m3.DIRS):
                        if cls(x + n[0], y + n[1], z + n[2], pi.C_LIQUID) in (pi.C_SOLID, pi.C_LIQUID):
                            continue
                        water[(x, y, z, d)] = (int(up), c)
    return solid, water


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    folder = sys.argv[1]
    area = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    n_check = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    path = os.path.join(folder, 'G00', f'STGDAT{area:02}.BIN')
    isl = pi.load(path, area)
    zone = isl.zones[0]
    mesher = m3.Mesher(isl)
    t = time.perf_counter()
    meshes = {ci: mesher.mesh(ci) for ci in m3.zone_chunks(zone)}
    dt = time.perf_counter() - t
    faces = sum(len(m.opaque) for m in meshes.values()) // m3.RECORD
    wfaces = sum(len(m.water) for m in meshes.values()) // m3.RECORD
    print(f'{isl.name}: {len(meshes)} chunks in {dt:.2f} s ({dt / len(meshes) * 1000:.1f} ms each), '
          f'{faces:,} block faces, {wfaces:,} liquid faces')
    rnd = random.Random(7)
    order = list(meshes)
    edge = [ci for ci in order if any(((ci & 63) + dx, (ci >> 6) + dz) not in zone.chunks
                                      for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
    wet = [ci for ci in order if meshes[ci].water]
    pick = list(dict.fromkeys(rnd.sample(order, min(3, len(order))) + edge[:2] + wet[:3]))[:n_check]
    bad = 0
    for ci in pick:
        want_s, want_w = slow_mesh(isl, ci)
        got_s = {(x, y, z, d): (e, c) for x, y, z, d, e, c in m3.decode(meshes[ci].opaque)}
        got_w = {(x, y, z, d): (e, c) for x, y, z, d, e, c in m3.decode(meshes[ci].water)}
        ok = got_s == want_s and got_w == want_w
        bad += not ok
        print(f'  chunk {ci & 63},{ci >> 6}: {len(got_s)} faces, {len(got_w)} liquid faces '
              f'{"OK" if ok else "DIFFERENT"}')
        if not ok:
            for name, g, w in (('solid', got_s, want_s), ('liquid', got_w, want_w)):
                miss = sorted(set(w) - set(g))[:5]
                extra = sorted(set(g) - set(w))[:5]
                diff = sorted(k for k in set(g) & set(w) if g[k] != w[k])[:5]
                print(f'    {name}: missing {miss} extra {extra} differ {[(k, g[k], w[k]) for k in diff]}')
    print('all OK' if not bad else f'{bad} chunk(s) differ')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
