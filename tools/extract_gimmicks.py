"""Build data/map_gimmicks.bin and data/buildings.json from a RomFS dump: what the game keeps about a placed machine, box
or building besides the object itself.

Usage: py tools\\extract_gimmicks.py ROMFS_DIR

Needs the 3.0.0 RomFS. Nothing is downloaded.

map_gimmicks.bin: 4096 records of 8 bytes by variation: u16 machine type ("gimmick"), u8 its class, u8 storage kind,
u8 station number, u8 building number, u8 flags (bit 0 uses electricity, bit 1 takes one of the two last building
site records, bit 2 a crop without a record), u8 0.

Own findings (2026-12-14, game code 2.0.1 and 3.0.0 main):
- part row u16 +0x16 = machine type; machine table (LINKDATA 956 / 1069, 512 x 20) +0x11 = class, +4 = station number,
  uses electricity when +0xE is 3 and +8 is 2.
- storage kind by machine type: main+0x773C80 (2.0.1), main+0x7FE6A0 (3.0.0), a switch in the code: STORAGE below.
- building table (LINKDATA 51 / 55, 128 x 92): +0x32 u16 the finished building's variation, +0x40 kind, +0x45 room size
  (three bytes), +0x54 the building number of the upper floor, +0x12 to +0x2B the parts of its room.
- A room's layout depends on its size only: every building type had one single layout in 37 island files (dens, huts,
  cottages, houses and their upper floors, the Poke Ball house, the submarine). LAYOUT is that layout; the positions are
  inside the room's 32 x 12 x 32 cells, where every part fills 2 x 2 x 2 cells per block.
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rom_tables as rt  # noqa: E402
from extract_catalog_tables import table, u16  # noqa: E402
from extract_item_tags import read_entry  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
GIMMICKS, BUILDINGS = 1069, 55

# machine type -> storage kind (28 and 209 are 22 and 27 outside Cloud Islands)
STORAGE = {4: 3, 5: 3, 6: 15, 7: 15, 8: 15, 9: 16, 10: 3, 25: 2, 26: 1, 27: 30, 28: 22, 29: 13, 47: 12, 48: 11, 49: 11,
           120: 29, 164: 1, 165: 21, 175: 19, 176: 11, 177: 11, 178: 19, 180: 35, 181: 34, 182: 33, 209: 27, 214: 1,
           436: 13, 438: 3, 447: 3, 473: 17, 485: 14, 503: 3}

# room size (building row +0x45, upper floor or not) -> {column of the parts list: (x, y, z, direction, kind, extra)}
DOOR = 0x10000000
LAYOUT = {
    (4, 3, 3): {2: (10, 4, 6, 0, 6, 0), 3: (19, 6, -5, 2, 6, 0), 8: (14, 6, 4, 0, 4, 0), 9: (12, 6, 4, 0, 6, 0),
                10: (14, 6, 6, 0, 6, DOOR), 11: (18, 6, 4, 0, 6, 0), 12: (11, 6, 4, 1, 6, 0), 13: (20, 6, -5, 3, 6, 0)},
    (6, 4, 5): {2: (8, 4, 8, 0, 6, 0), 3: (21, 6, -7, 2, 6, 0), 8: (14, 6, 6, 0, 4, 0), 9: (10, 6, 6, 0, 6, 0),
                10: (14, 6, 8, 0, 6, DOOR), 11: (18, 6, 6, 0, 6, 0), 12: (9, 6, 6, 1, 6, 0), 13: (22, 6, -7, 3, 6, 0)},
    (5, 4, 5): {2: (9, 4, 8, 0, 6, 0), 3: (20, 6, -7, 2, 6, 0), 8: (13, 6, 6, 0, 4, 0), 9: (11, 6, 6, 0, 6, 0),
                10: (13, 6, 8, 0, 6, DOOR), 11: (19, 6, 6, 0, 6, 0), 12: (10, 6, 6, 1, 6, 0), 13: (21, 6, -7, 3, 6, 0)},
    (6, 4, 6): {2: (8, 4, 9, 0, 6, 0), 3: (21, 6, -8, 2, 6, 0), 8: (14, 6, 7, 0, 4, 0), 9: (10, 6, 7, 0, 6, 0),
                10: (14, 6, 9, 0, 6, DOOR), 11: (18, 6, 7, 0, 6, 0), 12: (9, 6, 7, 1, 6, 0), 13: (22, 6, -8, 3, 6, 0)},
    (10, 4, 8): {1: (4, 14, 9, 0, 6, 9), 2: (4, 4, 11, 0, 6, 0x809), 3: (25, 6, -10, 2, 6, 9), 8: (14, 6, 9, 0, 4, 9),
                 9: (6, 6, 9, 0, 6, 9), 10: (14, 6, 11, 0, 6, DOOR | 9), 11: (18, 6, 9, 0, 6, 9),
                 12: (5, 6, 9, 1, 6, 9), 13: (26, 6, -10, 3, 6, 9)},
    (14, 4, 10): {1: (0, 14, 11, 0, 6, 9), 2: (0, 4, 13, 0, 6, 0x809), 4: (25, 6, -12, 2, 4, 9),
                  5: (21, 6, -12, 2, 6, 0x809), 6: (25, 6, -14, 2, 6, DOOR | 9), 7: (29, 6, -12, 2, 6, 0x809),
                  8: (10, 6, 11, 0, 4, 9), 9: (2, 6, 11, 0, 6, 9), 10: (10, 6, 13, 0, 6, DOOR | 9),
                  11: (14, 6, 11, 0, 6, 9), 12: (1, 6, 11, 1, 6, 9), 13: (30, 6, -12, 3, 6, 9)},
}
UPPER = {1: (0, 14, 11, 0, 6, 9), 2: (0, 4, 13, 0, 6, 0x809), 4: (9, 6, -12, 2, 4, 9), 5: (5, 6, -12, 2, 6, 0x809),
         6: (9, 6, -14, 2, 6, DOOR | 9), 7: (29, 6, -12, 2, 6, 0x809), 8: (2, 6, 11, 0, 6, 9), 12: (1, 6, 11, 1, 6, 9),
         13: (30, 6, -12, 3, 6, 9)}
WHEAT = 2640                 # the one crop without a record (550 plants of the other five all have one)
CAP = 2509                   # the ceiling of a small room, when its row names none


def cap_place(var, w, dp, height):
    """The ceiling sits centred on top of the room."""
    return 16 - w, 6 + 2 * height, dp - (2 if var == CAP else 1), 0, 6, 0


def main():
    if len(sys.argv) != 2 or not os.path.isfile(os.path.join(sys.argv[1], 'LI_C0_R.IDX')):
        sys.exit(__doc__)
    romfs = sys.argv[1]
    if rt.version(romfs) != '3.0.0':
        sys.exit('Use the 3.0.0 RomFS')
    var = table(romfs, 'variations', 4096, 16)
    part = table(romfs, 'parts', 4096, rt.PART_SIZE['3.0.0'])
    shape = table(romfs, 'shapes', 4096, 100)
    size = table(romfs, 'sizes', 255, 4)
    g, b = read_entry(romfs, GIMMICKS), read_entry(romfs, BUILDINGS)
    grow = [g[0x40 + i * 20:0x54 + i * 20] for i in range(512)]
    brow = [b[0x40 + i * 92:0x9C + i * 92] for i in range(128)]

    def dims(v):
        sh = shape[u16(var[v], 0)] if u16(var[v], 0) < 4096 else bytes(100)
        return tuple(size[sh[91]][:3])

    by_var = {}
    for i, r in enumerate(brow):
        if r[0x40] and u16(r, 0x32):
            by_var.setdefault(u16(r, 0x32), i)
    out = bytearray()
    for v in range(4096):
        p = u16(var[v], 4)
        k = u16(part[p], 0x16) if p < 4096 else 0
        if not 0 < k < 512:
            k = 0
        r = grow[k]
        cls = r[0x11] if k else 0
        cls = cls if cls < 0x80 else 0
        electric = k and r[0x0E] == 3 and r[8] == 2
        out += struct.pack('<HBBBBBB', k, cls, STORAGE.get(k, 0), r[4] if cls in (2, 0x13) else 0, by_var.get(v, 0),
                           int(bool(electric)) | (k and u16(r, 6) != 0) << 1 | (v == WHEAT) << 2, 0)
    with open(os.path.join(DATA, 'map_gimmicks.bin'), 'wb') as f:
        f.write(out)

    uppers = {r[0x54] for r in brow if r[0x40] and 0 < r[0x54] < 128}
    builds = {}
    for i, r in enumerate(brow):
        kind = r[0x40]
        if not kind:
            continue
        j = dict(kind=kind, var=u16(r, 0x32), size=list(r[0x45:0x48]), upper=r[0x54] if r[0x54] < 128 else 0)
        if kind in (1, 9):
            cols = [u16(r, 0x10 + 2 * c) for c in range(14)]
            lay = UPPER if i in uppers else LAYOUT.get(tuple(j['size']))
            if lay:
                cap = cols[1] or CAP
                parts = [[cap, *lay[1]] if 1 in lay else [cap, *cap_place(cap, dims(cap)[0], dims(cap)[2], j['size'][1])]]
                parts += [[cols[c], *lay[c]] for c in lay if c > 1 and cols[c]]
                j['room'] = parts
        builds[i] = j
    with open(os.path.join(DATA, 'buildings.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('{\n' + ',\n'.join(f' "{i}": {json.dumps(j, separators=(",", ":"))}' for i, j in builds.items()) + '\n}\n')
    used = sum(1 for i in range(0, len(out), 8) if out[i + 2])
    print(f'{used} variations with a machine type, {len(builds)} buildings, '
          f'{sum("room" in j for j in builds.values())} with a room')


if __name__ == '__main__':
    main()
