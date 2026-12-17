"""The records an island file keeps about its machines, boxes, crops and buildings, apart from the objects themselves.

Own findings (2026-12-14, from the game's code, its field directory and 37 island files): a placed object only works when
- bit 28 of its `extra` word is set (the game registered it), and
- every list its type needs holds a record with the object's position.
When an island loads, the game looks each object up by position (main+0x774F80 and main+0x775900 in 2.0.1, main+0x7FFAE0
and main+0x800540 in 3.0.0). Without a record the object is only scenery: no house to enter, no machine to use. A storage
box gets a new, empty record instead, so what was inside is lost to the player. Moving an object must therefore move its
records, placing one must add them and removing one must free them.

Free records hold a fixed pattern per list; the game takes the first free one and writes the position and the flag.

Buildings also have a row in the building list. The row number is the building's ID: residents' homes point at it
(home type 3), and a house's room lies far from the island at a place that follows from it. Rows 1-4 are the area's
landmarks, 5 the Pokemon Center, 6-45 houses, 46-109 other buildings. In a room every object is stored at double size
(2 x 2 x 2 cells per block).

Power: a pole keeps the positions of up to four poles it is wired to, the one its group is named after (a pole or a
generator), and how many generators, devices and poles hang on it. Generators and devices keep the pole they hang on and
that pole's group; on their own they name themselves. The game wires a pole when it is put down (main+0x784900 in
2.0.1): to the nearest poles within 15 blocks (x + y + z, at most 5 up or down), one generator and up to 20 devices
within 10. A device or generator hangs on the nearest pole within 10. It does not wire anything when an island loads.

Lights: lamps, street lights and the Pokemon Center keep a record with their position and the box they light up. The
game keeps a record where the object stood, so the island map still shows a moved Pokemon Center at its old place.
"""
import json
import os
import struct
import sys

HERE = getattr(sys, '_MEIPASS', None) or os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')

REGISTERED = 1 << 28
POS = struct.Struct('<3h')
NOWHERE = (0, 0, 0)

# name: (offset in 2.0.x, offset in 3.0.0, how many, record size); a pair where the versions differ. The flag byte
# "in use" (bit 0) follows the position.
LISTS = {
    'storage': (0x13ED99, 0x13F5CE, (1552, 1712), 8),
    'gate': (0x141E19, 0x142B4E, 96, 9),
    'station': (0x142179, 0x142EAE, 128, 31),
    'pole': (0x1430F9, 0x143E2E, 256, 45),
    'charger': (0x145DF9, 0x146B2E, 1, 47),
    'generator': (0x145E28, 0x146B5D, 128, 19),
    'power': (0x1467A8, 0x1474DD, 1024, 24),
    'house power': (0x14C7A8, 0x14D4DD, 110, 24),
    'lift': (0x14D1F8, 0x14DF2D, 32, 17),
    'elevator': (0x14D418, 0x14E14D, 32, 20),
    'camera': (0x14D698, 0x14E3CD, 8, 20),
    'tree': (0x14D738, 0x14E46D, 266, 57),
    'stump': (0x151272, 0x151FA7, 256, 8),
    'crop': (0x151A72, 0x1527A7, 512, 20),
    'flag': (0x154272, 0x154FA7, 1, 13),
    'site': (0x15427F, 0x154FB4, 16, 28),
    'player': (0x15444D, 0x155182, 32, 11),
    'vending': (0x1545B8, 0x1552ED, 512, 8),
    'screen': (0x1555B8, 0x1562ED, 128, (8, 9)),
    'switch': (0x1559B8, 0x15676D, 256, 8),
    'rod': (0x1561B8, 0x156F6D, 32, 7),
    'photo': (0x156298, 0x15704D, 32, 20),
    'safe': (0x156518, 0x1572CD, 32, 35),
    'display': (None, 0x15772D, 128, 9),
    'new': (None, 0x157BAD, 32, 9),
}
TWIN = ('pole', 'generator', 'power', 'house power')     # these hold their own position a second time at +7
WIRED = TWIN + ('charger',)
# more positions inside the records: (offset, how many, size of each)
INNER = {'pole': ((7, 1, 0), (13, 4, 6)), 'charger': ((7, 1, 0), (13, 5, 6)), 'generator': ((7, 1, 0), (13, 1, 0)),
         'power': ((7, 1, 0), (13, 1, 0)), 'house power': ((7, 1, 0), (13, 1, 0)), 'lift': ((7, 1, 0),),
         'elevator': ((7, 2, 6),)}
BUILDINGS = (0x4C6418, 0x4CEE9D)         # 110 x 18: position, partner row, building, state, repair, gate, colours
ROWS, ROW, HOUSE_ROWS = 110, 18, 46      # house data (46 rows) follows the building rows
HOUSE = ((69, 0x1E, 0x3F), (58, 0x12, 0x33))             # size, upper floor flag, room size
GROWTH = (0x156978, 0x157CCD)            # 1024 x 22, crops and hedges: x, z, y (one byte) at +8
GROWTH_N, GROWTH_SIZE = 1024, 22
RESIDENTS = 1050                         # where residents go on working: (offset, size) per version
WORK = (((0x41, 59), (0x4A, 59), (0x51, 59), (0x5AC48, 261)), ((0x41, 59), (0x4A, 59), (0x51, 59), (0x5B47C, 261)))
SLOTS = ((0x5600CE, 30633), (0x56A165, 31465))           # what boxes hold: u32 item, u8 count

# storage by kind: slots in each, first slot, how many records, first record (tables main+0x280BAF0 and main+0x29531B0)
_SLOTS = (0, 20, 60, 20, 0, 20, 20, 20, 60, 60, 60, 1, 1, 1, 5, 2, 20, 3, 30, 1, 10, 20, 600, 600, 5, 5, 10, 80, 80, 20,
          20, 60, 60, 1, 20, 1)
_FIRST = (0, 0, 9055, 5420, 0, 0, 5740, 5760, 20, 5780, 5840, 5900, 6027, 24415, 6092, 6252, 6508, 1295, 7148, 7178, 80,
          7210, 90, 7850, 1290, 9050, 1298, 1308, 29151, 29291, 24671, 1448, 30571, 30632, 30696, 31336)
_COUNT = (0, 271, 256, 16, 0, 1, 1, 1, 1, 1, 1, 127, 1, 256, 32, 128, 32, 1, 1, 32, 1, 32, 2, 2, 1, 1, 1, 64, 64, 64, 32,
          1, 1, 64, 32, 128)
_RECORD = (0, 0, 749, 271, 0, 287, 288, 289, 290, 291, 292, 293, 420, 1006, 485, 517, 645, 677, 677, 678, 710, 711, 743,
           745, 747, 748, 1005, 1294, 1358, 1422, 1262, 1486, 1487, 1488, 1552, 1584)

# which lists an object's class needs (the game's own check)
_STORES = {3, 4, 0x0F, 0x10, 0x14, 0x28, 0x31, 0x32, 0x4F, 0x5A, 0x5C, 0x66, 0x6E, 0x77, 0x7A}
_POWERED = {0x0A, 0x0C, 0x15, 0x18, 0x19, 0x1B, 0x1D, 0x21, 0x2A, 0x43, 0x46, 0x4B, 0x5F, 0x6F}
_SITES = {0x0F, 0x10, 0x77}
_OWN = {0x02: 'station', 0x13: 'station', 0x15: 'vending', 0x1B: 'screen', 0x23: 'lift', 0x24: 'elevator', 0x2B: 'new',
        0x42: 'camera', 0x45: 'photo', 0x56: 'player', 0x58: 'rod', 0x5E: 'flag', 0x66: 'generator', 0x6A: 'charger',
        0x6C: 'pole', 0x7D: 'house power'}
_LATER = {0x1E, 0x20, 0x3C, 0x4E, 0x67, 0x78}    # chairs, beds...: the game registers them when you come near
TREES, ALL_TREES = 226, 266              # the last 40 tree records belong to the Dream Island
BOXES = 256                              # storage boxes an island takes without the extra ones from the story
LANDMARKS = (2, 3, 4)                    # building kinds: Pokemon Center, its kit, the area's landmarks
HOUSE_KINDS = (1, 9)
MACHINES = 8                             # windmill, furnace...: a building kind without a row of its own
LINK_RANGE, DEVICE_RANGE = 16, 17        # longest wires in real saves: 15 blocks between poles, 9 to a device's edge
POLE_REACH, DEVICE_REACH, REACH_UP = 15, 10, 5     # the game's own wiring: x + y + z to the nearest cell, height
HUB_LINKS = {'pole': 4, 'charger': 5}
MAX_DEVICES, MAX_GENERATORS = 20, 1      # per pole
LIGHTS = (0x4C784E, 0x4D00D9)            # 100 x 24: box from, box to, position, variation, radius (float)
LIGHT_N, LIGHT_SIZE = 100, 24
NAMES = {'storage': 'boxes of this kind', 'pole': 'power poles and transmitters', 'power': 'things that use electricity',
         'house power': 'houses', 'generator': 'generators and machines', 'station': 'workbenches and stoves',
         'tree': 'fruit trees', 'site': 'kits', 'screen': 'screens', 'vending': 'vending machines', 'crop': 'crops',
         'player': 'music players', 'rod': 'fishing rods', 'camera': 'cameras', 'lift': 'lifts', 'elevator': 'elevators',
         'flag': 'Ditto flags', 'charger': 'charging stations', 'stump': 'trees of this kind', 'safe': 'safes'}

_TYPES = None
_BUILDINGS = None
_NEEDS = {}


def kind_of(var):
    """(machine type, class, storage kind, station, building, flags) of an object variation."""
    global _TYPES
    if _TYPES is None:
        try:
            with open(os.path.join(DATA, 'map_gimmicks.bin'), 'rb') as f:
                _TYPES = f.read()
        except OSError:
            _TYPES = b''
    return struct.unpack_from('<HBBBBB', _TYPES, var * 8) if 0 <= var * 8 < len(_TYPES) else (0, 0, 0, 0, 0, 0)


def building(number):
    """What the game knows about a building: dict with kind, var, size, upper and, for houses, room."""
    global _BUILDINGS
    if _BUILDINGS is None:
        try:
            with open(os.path.join(DATA, 'buildings.json'), encoding='utf-8') as f:
                _BUILDINGS = {int(k): v for k, v in json.load(f).items()}
        except OSError:
            _BUILDINGS = {}
    return _BUILDINGS.get(number)


def needs(var):
    """Names of the lists an object of this variation must have a record in."""
    out = _NEEDS.get(var)
    if out is None:
        out = []
        k, cls, store, _, _, flags = kind_of(var)
        if cls in _STORES and store and (cls != 0x66 or k == 0x1E5):
            out.append('storage')
        if cls in _SITES:
            out.append('site')
        if cls in (0x6E, 0x4F) or cls in _POWERED and flags & 1 or cls == 0x6B and k != 0x1C4:
            out.append('power')
        if k == 0x1B:
            out.append('safe')
        if cls in _OWN:
            out.append(_OWN[cls])
        if cls == 0x7E:
            out.append('stump' if k == 0x1CE else 'tree')
        if cls == 0x59 and not flags & 4:
            out.append('crop')
        out = _NEEDS[var] = tuple(out)
    return out


def row_building(var):
    """Building number of an object that has a row in the building list, else 0."""
    n = kind_of(var)[4]
    b = building(n) if n else None
    return n if b and b['kind'] != MACHINES else 0


def room_at(row):
    """(x, y, z) a house's room is measured from."""
    col, level = divmod(row - 1, 10)
    return (61 - col) * 32, level * 12, 1968


class Records:
    """The records of one Island; changes go through its journal, so they are undone with the edit they belong to."""

    def __init__(self, isl, error):
        self.isl, self.Error = isl, error
        self.v = int(isl.L.version >= 0x0300025D)

    # ---------------------------------------------------------------- reading
    def spec(self, name):
        """(offset, how many, size) of a list in this island's version, or None."""
        a, b, n, size = LISTS[name]
        ofs = (a, b)[self.v]
        if ofs is None:
            return None
        return ofs, n if isinstance(n, int) else n[self.v], size if isinstance(size, int) else size[self.v]

    def rows(self, name):
        """(record offset, position) of the records in use."""
        s = self.spec(name)
        if not s:
            return
        d, (ofs, n, size) = self.isl.d, s
        for o in range(ofs, ofs + n * size, size):
            if d[o + 6] & 1:
                yield o, POS.unpack_from(d, o)

    def building_rows(self):
        """(row, offset, position, partner row, building number) of the buildings."""
        d, base = self.isl.d, BUILDINGS[self.v]
        for r in range(1, ROWS):
            o = base + r * ROW
            if d[o + 7]:
                yield r, o, POS.unpack_from(d, o), d[o + 6], d[o + 7]

    def rows_of(self, o):
        """Rows of a placed building in the building list: a house and its upper floor."""
        if not row_building(o.var):
            return []
        p = (o.x, o.y, o.z)
        return [r for r, _, q, _, _ in self.building_rows() if q == p]

    def _growth(self):
        """(offset of the position, position) of the growing plants."""
        d = self.isl.d
        for o in range(GROWTH[self.v] + 8, GROWTH[self.v] + GROWTH_N * GROWTH_SIZE, GROWTH_SIZE):
            x, z = struct.unpack_from('<2h', d, o)
            if x:
                yield o, (x, d[o + 4], z)

    def _lights(self):
        """(offset, position) of the light records."""
        d = self.isl.d
        for o in range(LIGHTS[self.v], LIGHTS[self.v] + LIGHT_N * LIGHT_SIZE, LIGHT_SIZE):
            if any(d[o:o + LIGHT_SIZE]):
                yield o, POS.unpack_from(d, o + 12)

    def _shift_light(self, o, p):
        """Move a light record to position p, with the box it lights up."""
        old = POS.unpack_from(self.isl.d, o + 12)
        dx, dy, dz = (a - b for a, b in zip(p, old))
        self.isl._put(o, b''.join(POS.pack(x + dx, y + dy, z + dz)
                                  for x, y, z in (POS.unpack_from(self.isl.d, o + k) for k in (0, 6, 12))))

    def _fields(self):
        """Offset of every position kept about placed things."""
        for name in LISTS:
            for o, _ in self.rows(name):
                yield o
                for at, n, step in INNER.get(name, ()):
                    for k in range(n):
                        yield o + at + k * step
        for _, o, *_ in self.building_rows():
            yield o
        for base, size in WORK[self.v]:
            for i in range(RESIDENTS):
                yield base + i * size

    # ---------------------------------------------------------------- moving
    def move(self, moved):
        """Objects went from one anchor to another: {old (x, y, z): new (x, y, z)}."""
        moved = {a: b for a, b in moved.items() if a != b}
        if not moved:
            return
        d, put = self.isl.d, self.isl._put
        was = {b: a for a, b in moved.items()}
        boxes = {p: o for o, p in self.rows('storage')}
        for p in set(was) - set(moved):
            self._clear_spot(p, boxes.get(was[p]))
        changes = [(o, moved[p]) for o in self._fields() if (p := POS.unpack_from(d, o)) in moved]
        grow = [(o, moved[p]) for o, p in self._growth() if p in moved]
        for o, p in changes:
            put(o, POS.pack(*p))
        for o, (x, y, z) in grow:
            put(o, struct.pack('<2hB', x, z, y))
        for o, p in list(self._lights()):
            if p in moved:
                self._shift_light(o, moved[p])
        if any(p in was for name in WIRED + ('power', 'house power') for _, p in self.rows(name)):
            self.rewire()
            self.connect([o for o in self.isl.objects if (o.x, o.y, o.z) in was])

    def _clear_spot(self, p, box=None, kind=None):
        """Free records an earlier version left behind where an object is about to stand. A box coming back to where
        its full record was left gets that one again: `box` is the record of the box moving here, `kind` the storage
        kind of a new one."""
        d = self.isl.d
        for name in LISTS:
            for o, q in list(self.rows(name)):
                if q != p:
                    continue
                if name == 'storage' and self._held(o):
                    if box is not None and d[box + 7] == d[o + 7] and not self._held(box):
                        self._free(name, box)
                        continue
                    if box is None and kind == d[o + 7]:
                        continue
                self._free(name, o)
        for r, _, q, _, _ in list(self.building_rows()):
            if q == p and r > 5:
                self._free_row(r)
        for o, q in list(self._lights()):
            if q == p:
                self.isl._put(o, bytes(LIGHT_SIZE))

    # ---------------------------------------------------------------- adding
    def add(self, o):
        """A new object was placed."""
        self._clear_spot((o.x, o.y, o.z), kind=kind_of(o.var)[2] if 'storage' in needs(o.var) else None)
        self.register(o)

    def register(self, o):
        """Give a placed object the records its type needs and the registered bit, like the game does when you place it.
        Returns True if something was missing."""
        _, cls, store, station, _, flags = kind_of(o.var)
        if not cls:
            return False
        isl, p, new = self.isl, (o.x, o.y, o.z), False
        for name in needs(o.var):
            if self.spec(name) and not any(q == p for _, q in self.rows(name)):
                self._take(name, p, store, station, flags)
                new = True
        b = row_building(o.var)
        if b and not self.rows_of(o):
            self._add_building(b, p)
            new = True
        if cls not in _LATER:
            link, loc, st, ex = isl._rec(o.index)
            if not ex & REGISTERED:
                isl._set_rec(o.index, (link, loc, st, ex | REGISTERED))
                new = True
        if new and self._role(o.var):
            self.connect([o])
        return new

    def room_left(self, name, var):
        """True if a list has a free record for another object of this variation."""
        ofs, n, size = self.spec(name)
        store = kind_of(var)[2]
        a, b = (_RECORD[store], _RECORD[store] + _COUNT[store]) if name == 'storage' else (0, n)
        return any(not self.isl.d[ofs + i * size + 6] & 1 for i in range(a, min(b, n)))

    def _take(self, name, p, store, station, flags):
        """Put position p into the first free record of a list."""
        ofs, n, size = self.spec(name)
        first, last = 0, n
        if name == 'storage':
            first = _RECORD[store]
            last = first + (BOXES if store == 1 else _COUNT[store])
            if last > n:
                raise self.Error('This object needs a save from a newer version of the game.')
        elif name == 'tree':
            zone = self.isl.zone_at(p[0], p[2])
            first, last = (TREES, ALL_TREES) if zone is not None and zone.kind == 'dream' else (0, TREES)
        elif name == 'site':
            first, last = (n - 2, n) if flags & 2 else (0, n - 2)
        d, put = self.isl.d, self.isl._put
        for at in range(ofs + first * size, ofs + last * size, size):
            if d[at + 6] & 1:
                continue
            put(at, POS.pack(*p) + bytes((d[at + 6] | 1,)))
            if name in TWIN:
                put(at + 7, POS.pack(*p))
                if name == 'power':
                    put(at + 19, b'\x01')        # switched on, as the game puts a lamp or machine down
            elif name == 'storage':
                put(at + 7, bytes((store,)))
            elif name == 'station':
                put(at + 15, struct.pack('<H', station))
            return
        raise self.Error(f'This island is full: no more than {last - first} {NAMES.get(name, "objects of this kind")}.')

    def _add_building(self, number, p):
        b = building(number)
        if b['kind'] in LANDMARKS:
            raise self.Error('Every area has just one of these. Move the one that is there.')
        used = {r for r, *_ in self.building_rows()}
        if b['kind'] not in HOUSE_KINDS:
            row = next((r for r in range(HOUSE_ROWS, ROWS) if r not in used), None)
            if row is None:
                raise self.Error('This island is full: no more buildings of this kind.')
            return self._write_row(row, p, 0, number)
        floors = [number] + ([b['upper']] if b['upper'] else [])
        rows = [r for r in range(6, HOUSE_ROWS) if r not in used][:len(floors)]
        if len(rows) < len(floors):
            raise self.Error('This island is full: no more than 40 houses (one with two floors counts twice).')
        if any('room' not in building(f) for f in floors):
            raise self.Error('The editor does not know the inside of this house. Build it from its kit in the game.')
        for i, (row, f) in enumerate(zip(rows, floors)):
            self._write_row(row, p, rows[1 - i] if len(rows) > 1 else 0, f)
            self._write_house(row, f, i > 0)
            self._build_room(row, f)

    def _write_row(self, row, p, partner, number):
        self.isl._put(BUILDINGS[self.v] + row * ROW, POS.pack(*p) + bytes((partner, number, 3, 0, 0xFF)) + bytes(7))

    def _house(self, row):
        """Offset of a house's own data."""
        return BUILDINGS[self.v] + ROWS * ROW + row * HOUSE[self.v][0]

    def _write_house(self, row, number, upper):
        size, up, room = HOUSE[self.v]
        w, h, dp = building(number)['size']
        rec = bytearray(size)
        rec[up] = int(upper)
        struct.pack_into('<3h', rec, room, (w + 2) * 2, h * 2, (dp + 2) * 2)
        self.isl._put(self._house(row), bytes(rec))

    def _build_room(self, row, number):
        """Put a house's room together: its floor, walls, door and ceiling."""
        import pokopia_island as pi
        isl = self.isl
        x0, y0, z0 = room_at(row)
        if not all(isl.has_chunk(x0, z) for z in range(60 * 32, 63 * 32, 32)):
            raise self.Error('This island file has no space for the inside of another house.')
        self._empty_room(row)
        cell = pi.OBJECT | pi.PLAYER
        for var, x, y, z, d, kind, extra in building(number)['room']:
            wx, wy, wz = x0 + x, y0 + y, z0 + z
            isl._append(var, wx, wy, wz, d, kind, 2, extra)
            _, w, h, dp = pi.part_size(var)
            for u in range(2 * w):
                for v in range(2 * dp):
                    cx, cz = pi.local_to_world(wx, wz, d, u, v)
                    for t in range(2 * h):
                        isl.set_cell(cx, wy + t, cz, cell)
        isl._relink({(z >> 5) * 64 + (x0 >> 5) for z in range(60 * 32, 63 * 32, 32)})
        isl._read_objects()

    def _empty_room(self, row):
        """Take everything out of a room: furniture, walls and cells."""
        isl = self.isl
        x0, y0, _ = room_at(row)
        lo, hi = y0 + 4, min(127, y0 + 15)
        inside = [o for o in isl.objects if x0 <= o.x < x0 + 32 and lo <= o.y <= hi and 60 * 32 <= o.z < 63 * 32]
        for o in sorted(inside, key=lambda o: -o.handle):
            self.release(o)
            isl._hole(o)
        if inside:
            isl._relink({o.chunk for o in inside})
            isl._read_objects()
        for z in range(60 * 32, 63 * 32):
            for y in range(lo, hi + 1):
                a = isl.cell_ofs(x0, y, z)
                if a is not None and any(isl.d[a:a + 96]):
                    for x in range(x0, x0 + 32):
                        if isl.get_cell(x, y, z):
                            isl.set_cell(x, y, z, 0)

    # ---------------------------------------------------------------- removing
    def check_removable(self, o):
        n = row_building(o.var)
        if n and building(n)['kind'] in LANDMARKS and self.rows_of(o):
            raise self.Error('This building belongs to the area: you can move it, not remove it.')

    def release(self, o):
        """Free the records of an object that is being removed, with what a box holds and the room of a house."""
        if not kind_of(o.var)[1]:
            return
        p, wires = (o.x, o.y, o.z), False
        for name in LISTS:
            for at, q in list(self.rows(name)):
                if q == p:
                    wires |= name in WIRED
                    self._free(name, at)
        for at, q in list(self._growth()):
            if q == p:
                self.isl._put(at - 8, bytes(GROWTH_SIZE))
        for at, q in list(self._lights()):
            if q == p:
                self.isl._put(at, bytes(LIGHT_SIZE))
        for r in self.rows_of(o):
            if r > 5:
                self._free_row(r)
        if wires:
            self.rewire()

    def _blank(self, name):
        """What a free record of a list looks like: taken from one, or the known pattern when the list is full."""
        ofs, n, size = self.spec(name)
        d = self.isl.d
        for o in range(ofs + (n - 1) * size, ofs - 1, -size):
            if not d[o + 6] & 1 and POS.unpack_from(d, o) == NOWHERE:
                return bytes(d[o:o + size])
        blank = bytearray(size)
        if name == 'tree':
            blank[7:55] = b'\xff' * 48
        elif name == 'crop':
            blank[7:19] = b'\xff' * 12
        elif name == 'pole':
            blank[44] = 1
        elif name == 'vending':
            blank[7] = 1
        elif name == 'screen':
            blank[7:] = b'\xff' * (size - 7)
        elif name == 'site':
            blank = bytearray.fromhex('00000000000000ffff00000000000000000080bfff00000000000000')
        return bytes(blank)

    def _free(self, name, at):
        if name == 'storage':
            s = self._slots(at)
            if s:
                self.isl._put(s[0], bytes(5 * s[1]))
        self.isl._put(at, self._blank(name))

    def _free_row(self, row):
        if 6 <= row < HOUSE_ROWS:
            self._empty_room(row)
            self.isl._put(self._house(row), bytes(HOUSE[self.v][0]))
        self.isl._put(BUILDINGS[self.v] + row * ROW, bytes(ROW))

    def _slots(self, at):
        """(offset, how many) of the slots a storage record stands for."""
        ofs, _, size = self.spec('storage')
        i, kind = (at - ofs) // size, self.isl.d[at + 7]
        if not 0 < kind < len(_SLOTS) or not 0 <= i - _RECORD[kind] < _COUNT[kind]:
            return None
        base, n = SLOTS[self.v]
        first = _FIRST[kind] + (i - _RECORD[kind]) * _SLOTS[kind]
        return (base + first * 5, _SLOTS[kind]) if first + _SLOTS[kind] <= n else None

    def _held(self, at):
        s = self._slots(at)
        return sum(1 for k in range(s[1]) if self.isl.d[s[0] + 5 * k + 4]) if s else 0

    def held(self, o):
        """How many stacks a placed box holds."""
        if 'storage' not in needs(o.var):
            return 0
        p = (o.x, o.y, o.z)
        return sum(self._held(at) for at, q in self.rows('storage') if q == p)

    # ---------------------------------------------------------------- power
    @staticmethod
    def _role(var):
        """'hub' (pole, charging station), 'generator', 'device' or None."""
        n = needs(var)
        if 'pole' in n or 'charger' in n:
            return 'hub'
        if 'generator' in n:
            return 'generator'
        if 'power' in n or 'house power' in n:
            return 'device'
        return None

    @staticmethod
    def _reach(p, o):
        """How far the game sees object o from position p: x + y + z to its nearest cell, at most 5 up or down."""
        x0, z0, x1, z1 = o.box
        if max(x0 - p[0], p[0] - x1, 0) + max(z0 - p[2], p[2] - z1, 0) > POLE_REACH \
                or o.y - p[1] > REACH_UP or p[1] - (o.y + o.h - 1) > REACH_UP:
            return None
        best = None
        for wx, wy, wz, *_ in o.cells():
            if abs(wy - p[1]) <= REACH_UP:
                n = abs(wx - p[0]) + abs(wy - p[1]) + abs(wz - p[2])
                best = n if best is None or n < best else best
        return best

    def _network(self):
        """Hubs {position: (list, offset)} and things on power {position: (list, offset)}."""
        hubs = {p: (name, o) for name in ('pole', 'charger') for o, p in self.rows(name)}
        things = {p: (name, o) for name in ('generator', 'power', 'house power') for o, p in self.rows(name)}
        return hubs, things

    def connect(self, objs):
        """Wire placed or moved poles, generators and machines the way the game does when one is put down: a pole to
        the nearest poles in reach that have a free plug, loose generators and machines in reach to it, a generator or
        machine to the nearest pole in reach. Wires the game could not have made (out of reach) are cut first."""
        objs = [o for o in objs if self._role(o.var)]
        if not objs:
            return
        d, put = self.isl.d, self.isl._put
        at = {(o.x, o.y, o.z): o for o in self.isl.objects}
        hubs, things = self._network()

        def links(p):
            name, o = hubs[p]
            return [q for k in range(HUB_LINKS[name]) if (q := POS.unpack_from(d, o + 13 + 6 * k)) != NOWHERE]

        def set_links(p, qs):
            name, o = hubs[p]
            n = HUB_LINKS[name]
            put(o + 13, b''.join(POS.pack(*q) for q in (qs + [NOWHERE] * n)[:n]))

        def pole_of(p):
            return POS.unpack_from(d, things[p][1] + 13)

        def hang(p, q):
            name, o = things[p]
            put(o + 13, POS.pack(*q))

        def load(q):
            """[generators, devices] hanging on hub q"""
            out = [0, 0]
            for p, (name, _) in things.items():
                if pole_of(p) == q:
                    out[name != 'generator'] += 1
            return out

        def near(p, wanted, most):
            """Positions in `wanted` the game sees from p within `most`, nearest first."""
            found = []
            for q in wanted:
                o = at.get(q)
                n = self._reach(p, o) if o and q != p else None
                if n is not None and n <= most:
                    found.append((n, q))
            return [q for _, q in sorted(found)]

        loose = []
        for o in objs:
            p = (o.x, o.y, o.z)
            if p in hubs:
                keep = [q for q in links(p) if q in hubs and near(p, [q], POLE_REACH)]
                for q in set(links(p)) - set(keep):
                    if q in hubs:
                        set_links(q, [r for r in links(q) if r != p])
                for q in near(p, hubs, POLE_REACH):
                    if len(keep) >= HUB_LINKS[hubs[p][0]]:
                        break
                    if q not in keep and len(links(q)) < HUB_LINKS[hubs[q][0]]:
                        keep.append(q)
                        set_links(q, links(q) + [p])
                set_links(p, keep)
                for q, (name, _) in things.items():
                    if pole_of(q) == p and not near(p, [q], DEVICE_REACH):
                        hang(q, NOWHERE)
                        loose.append(q)
            if p in things:
                q = pole_of(p)
                if q != NOWHERE and not (q in hubs and near(p, [q], DEVICE_REACH)):
                    hang(p, NOWHERE)
                if pole_of(p) == NOWHERE:
                    loose.append(p)
        for o in objs:
            p = (o.x, o.y, o.z)
            if p in hubs:
                g, n = load(p)
                for q in near(p, [q for q in things if pole_of(q) == NOWHERE], DEVICE_REACH):
                    is_gen = things[q][0] == 'generator'
                    if is_gen and g < MAX_GENERATORS or not is_gen and n < MAX_DEVICES:
                        hang(q, p)
                        g, n = g + is_gen, n + (not is_gen)
        for p in loose:
            if pole_of(p) != NOWHERE:
                continue
            is_gen = things[p][0] == 'generator'
            for q in near(p, hubs, DEVICE_REACH):
                g, n = load(q)
                if is_gen and g < MAX_GENERATORS or not is_gen and n < MAX_DEVICES:
                    hang(p, q)
                    break
        self.rewire()

    def rewire(self):
        """Bring the power network back in step: cut wires to poles that are gone or now too far away, count again, and
        name each group after something that is still in it."""
        d, put = self.isl.d, self.isl._put

        def far(a, b, most):
            return max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2])) > most
        poles = {p: o for o, p in self.rows('pole')}
        hubs = dict(poles)
        hubs.update((p, o) for o, p in self.rows('charger'))
        links = {p: [q for k in range(4 if p in poles else 5) if (q := POS.unpack_from(d, o + 13 + 6 * k)) in hubs
                     and q != p and not far(p, q, LINK_RANGE)] for p, o in hubs.items()}
        links = {p: [q for q in some if p in links[q]] for p, some in links.items()}
        hang = {p: [[], []] for p in hubs}       # generators, devices
        loose = []
        for name, which in (('generator', 0), ('power', 1), ('house power', 1)):
            for o, p in self.rows(name):
                q = POS.unpack_from(d, o + 13)
                if q in hubs and not far(p, q, DEVICE_RANGE):
                    hang[q][which].append((o, p))
                else:
                    if q != NOWHERE:
                        put(o + 13, POS.pack(*NOWHERE))
                        put(o + 7, POS.pack(*p))
                    loose.append((o, p))
        done = set()
        for p in hubs:
            if p in done:
                continue
            some, todo = [], [p]
            done.add(p)
            while todo:
                a = todo.pop()
                some.append(a)
                for q in links[a]:
                    if q not in done:
                        done.add(q)
                        todo.append(q)
            members = set(some) | {q for a in some for side in hang[a] for _, q in side}
            root = next((r for a in some if (r := POS.unpack_from(d, hubs[a] + 7)) in members), p)
            # what the group's generators give is kept on every pole (+37) and only updated by the game when it
            # wires something: a pole the editor wired into a powered group takes the group's value
            watts = [struct.unpack_from('<i', d, poles[a] + 37)[0] for a in some if a in poles]
            powered = any(hang[a][0] for a in some) and max(watts, default=0) > 0
            for a in some:
                o, n = hubs[a], 4 if a in poles else 5
                if powered and a in poles and struct.unpack_from('<i', d, o + 37)[0] == 0:
                    put(o + 37, struct.pack('<i', max(watts)))
                put(o + 7, POS.pack(*root))
                put(o + 13, b''.join(POS.pack(*q) for q in (links[a] + [NOWHERE] * n)[:n]))
                if a in poles:
                    put(o + 41, bytes((len(hang[a][0]), len(hang[a][1]), len(links[a]))))
                for side in hang[a]:
                    for at, _ in side:
                        put(at + 7, POS.pack(*root))
        for o, p in loose:
            if POS.unpack_from(d, o + 7) in (NOWHERE,):
                put(o + 7, POS.pack(*p))

    # ---------------------------------------------------------------- repairing
    def broken(self):
        """Placed objects that do not work in the game: [(object, [missing lists])]. 'bit' stands for the registered
        bit, 'building' for a row in the building list, 'wire' for a pole put down without wires next to one it would
        have been wired to, 'light' for a light record left where the object stood."""
        where, out = {}, []
        rows = {p for _, _, p, _, _ in self.building_rows()}
        unwired = set(self._unwired())
        stale = {struct.unpack_from('<H', self.isl.d, at + 18)[0] for at, _ in self._stale_lights()}
        lit = {p for _, p in self._lights()}
        for o in self.isl.objects:
            _, cls, _, _, _, _ = kind_of(o.var)
            if not cls:
                continue
            p, miss = (o.x, o.y, o.z), []
            for name in needs(o.var):
                if name not in where:
                    where[name] = {q for _, q in self.rows(name)}
                if self.spec(name) and p not in where[name]:
                    miss.append(name)
            b = row_building(o.var)
            if b and p not in rows and building(b)['kind'] not in LANDMARKS:
                miss.append('building')
            if not o.extra & REGISTERED and cls not in _LATER:
                miss.append('bit')
            if p in unwired:
                miss.append('wire')
            if o.var in stale and p not in lit:
                miss.append('light')
            if miss:
                out.append((o, miss))
        return out

    def repair(self):
        """Make objects work that earlier versions of the editor moved or placed without their records: hand back the
        record left at the old place (the nearest one of the same kind), else add a new one. Returns how many objects
        work again."""
        bad = self.broken()
        if not bad:
            return 0
        isl, d = self.isl, self.isl.d
        taken = {(o.x, o.y, o.z) for o in isl.objects}
        # a house is told apart by its building number, a box by its kind, a workbench by its station
        want = {}
        for o, miss in bad:
            _, _, store, station, _, _ = kind_of(o.var)
            for name in miss:
                what = {'building': row_building(o.var), 'storage': store, 'station': station}.get(name, 0)
                if name not in ('bit', 'wire', 'light'):
                    want.setdefault((name, what), []).append((o.x, o.y, o.z))
        partner = {r: q for r, _, _, q, _ in self.building_rows()}
        for (name, what), spots in want.items():
            if name == 'building':
                left = [(r, p) for r, _, p, _, b in self.building_rows() if b == what and p not in taken]
            else:
                left = [(at, p) for at, p in self.rows(name) if p not in taken
                        and (name != 'storage' or d[at + 7] == what)
                        and (name != 'station' or struct.unpack_from('<H', d, at + 15)[0] == what)]
            for at, p in self._pairs(left, spots):
                if name == 'building':
                    for r in (at, partner.get(at, 0)):
                        if r:
                            isl._put(BUILDINGS[self.v] + r * ROW, POS.pack(*p))
                else:
                    isl._put(at, POS.pack(*p))
        n = 0
        for o, miss in bad:
            o = isl.by_handle.get(o.handle)
            mark = len(isl._op)
            try:
                if o:
                    self.register(o)
                    n += 1
            except self.Error:
                isl._take_back(mark)         # no room for its record: it stays as it is
        old = self._stale_lights()
        for var in {o.var for o, miss in bad if 'light' in miss}:
            left = [(at, p) for at, p in old if struct.unpack_from('<H', d, at + 18)[0] == var]
            spots = [(o.x, o.y, o.z) for o, miss in bad if 'light' in miss and o.var == var]
            for at, p in self._pairs(left, spots):
                self._shift_light(at, p)
        self.connect([o for o, miss in bad if 'wire' in miss and o.handle in isl.by_handle])
        self.rewire()
        return n

    def _stale_lights(self):
        """(offset, position) of light records with no object of their kind where they are."""
        here = {(o.x, o.y, o.z, o.var) for o in self.isl.objects}
        d = self.isl.d
        return [(at, p) for at, p in self._lights() if (*p, struct.unpack_from('<H', d, at + 18)[0]) not in here]

    def _unwired(self):
        """Poles with no wire and nothing on them that the game would have wired to a pole in reach, as earlier versions
        of the editor put them down."""
        hubs, things = self._network()
        if len(hubs) < 2:
            return []
        d = self.isl.d
        at = {(o.x, o.y, o.z): o for o in self.isl.objects}
        busy = {POS.unpack_from(d, o + 13) for _, o in things.values()}

        def links(p):
            name, o = hubs[p]
            return [k for k in range(HUB_LINKS[name]) if POS.unpack_from(d, o + 13 + 6 * k) != NOWHERE]
        out = []
        for p in hubs:
            if hubs[p][0] == 'pole' and p in at and p not in busy and not links(p):
                for q in hubs:       # poles only: a charging station seen from a pole is further than the other way
                    if q != p and q in at and hubs[q][0] == 'pole' and len(links(q)) < HUB_LINKS['pole']:
                        n = self._reach(p, at[q])
                        if n is not None and n <= POLE_REACH:
                            out.append(p)
                            break
        return out

    @staticmethod
    def _pairs(left, spots):
        """[(record, new position)]: every left over record with the nearest object missing one, nearest pair first."""
        near = sorted((sum((a - b) ** 2 for a, b in zip(p, q)), i, j)
                      for i, (_, p) in enumerate(left) for j, q in enumerate(spots))
        out, used, given = [], set(), set()
        for _, i, j in near:
            if i not in used and j not in given:
                used.add(i)
                given.add(j)
                out.append((left[i][0], spots[j]))
        return out
