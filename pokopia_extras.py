"""Read-only extras for the Pokopia save editor: island maps, photos, backups, icons, emulator check.

Nothing in this module ever writes to a save file. The photo album is in pokopia_photos.py.

The meaning of block id 349 (sea water) is an own finding from a real save.
"""
import array, datetime, glob, io, os, re, shutil, struct, subprocess, sys, unicodedata
import pokopia_save as ps
import pokopia_world as pw
from pokopia_photos import PhotoAlbum  # noqa: F401  (part of this module for the pages)

try:
    from PIL import Image
except ImportError:  # the editor still works without Pillow, just without maps/photos/icons
    Image = None

HERE = getattr(sys, '_MEIPASS', None) or os.path.dirname(os.path.abspath(__file__))  # bundle dir in the exe
DATA = os.path.join(HERE, 'data')


# ---------------------------------------------------------------- island maps
class StageMap:
    """Top-down view of one island (G00/STGDAT##.BIN)."""
    CHUNK_MAPS = {0x0300018B: 0x58571B, 0x0300025D: 0x5907F2}   # by file version (2.0.x, 3.0.0): see pokopia_island
    HEADER = 0x124
    DATA_SIZE = 0x83FFDB8
    PART_CAPACITY = 0xC8000
    GRID = 0x23FFEDC
    CHUNK_CELLS = 0x20000     # 32 x 32 columns x 128 high, 3 bytes per cell
    ID_MASK = 0x7FF
    OBJECT = 0x7FF            # cell occupied by a placed object
    WATER = 349
    SEA_LEVEL = 31
    NO_DATA = 255

    def __init__(self, path, area, progress=None):
        self.path, self.area = path, area
        self.name = ps.name_of(ps.AREA_NAMES, area, 'Area')
        with open(path, 'rb') as f:
            o = f.read()
        if len(o) < self.HEADER:
            raise ps.FormatError('Island file too small')
        magic, ver = struct.unpack_from('<II', o, 0)
        if magic != ps.MAGIC:
            raise ps.FormatError(f'Bad magic {magic:#x}')
        if ver not in self.CHUNK_MAPS:
            raise ps.FormatError(f'This island is from another game version (island version {ver:#010x})')
        self.CHUNK_MAP = self.CHUNK_MAPS[ver]           # 64 x 64 u16, 0xFFFF = not allocated
        self.PART_COUNT = self.CHUNK_MAP + 0x2004
        self.PART_POOL = self.PART_COUNT + 4            # 16-byte placed-object records
        self.POINTS = self.PART_POOL + self.PART_CAPACITY * 16   # u32 per handle: (part index << 12) | chunk
        length = struct.unpack_from('<I', o, 0x10)[0]
        if not (self.HEADER < length <= len(o)):
            raise ps.FormatError('Compressed length field is invalid')
        d = ps.unpack(o[self.HEADER:length], self.DATA_SIZE)
        del o
        if len(d) != self.DATA_SIZE:
            raise ps.FormatError(f'Island size {len(d)} != expected {self.DATA_SIZE}')
        self.parts = struct.unpack_from('<i', d, self.PART_COUNT)[0]
        self._scan(d, progress)
        self.placed = self._read_parts(d)

    def _read_parts(self, d):
        """Placed objects: [(variation, item_id, min_x, min_z, max_x, max_z, y, height, direction)] in world
        block coordinates. Read only."""
        n = self.parts
        if not 0 < n <= self.PART_CAPACITY:
            return []
        out = []
        pool, points = self.PART_POOL, self.POINTS
        for i in range(n):
            loc, state = struct.unpack_from('<II', d, pool + i * 16 + 4)
            h = (state >> 4) & 0xFFFFF
            if h >= self.PART_CAPACITY:
                continue
            pt = struct.unpack_from('<I', d, points + h * 4)[0]
            if pt >> 12 != i:
                continue
            ch = pt & 0xFFF
            var = loc & 0xFFF
            if not var:
                continue
            x = (ch & 63) * 32 + ((loc >> 13) & 31)
            y = (loc >> 18) & 127
            z = (ch >> 6) * 32 + ((loc >> 25) & 31)
            dr = loc >> 30
            info = map_part(var)
            item, w, hh, dp = (info[1], info[2], info[3], info[4]) if info else (0, 1, 1, 1)
            w, hh, dp = max(1, w), max(1, hh), max(1, dp)
            if dr == 0:
                box = (x, z + 1 - dp, x + w - 1, z)
            elif dr == 1:
                box = (x + 1 - dp, z + 1 - w, x, z)
            elif dr == 2:
                box = (x + 1 - w, z, x, z + dp - 1)
            else:
                box = (x, z, x + dp - 1, z + w - 1)
            out.append((var, item) + box + (y, hh, dr))
        return out

    def parts_at(self, wx, wz):
        """Placed objects whose footprint covers world column (wx, wz), topmost first."""
        hits = [p for p in self.placed if p[2] <= wx <= p[4] and p[3] <= wz <= p[5]]
        return sorted(hits, key=lambda p: -(p[6] + p[7]))

    def _scan(self, d, progress):
        cmap = struct.unpack_from('<4096H', d, self.CHUNK_MAP)
        alloc = [(i, s) for i, s in enumerate(cmap) if s != 0xFFFF]
        if not alloc:
            raise ps.FormatError('Island has no terrain')
        plane = 32 * 32 * 3
        for _, s in alloc:
            if self.GRID + (s + 1) * self.CHUNK_CELLS * 3 > len(d):
                raise ps.FormatError('Island chunk table points outside the file')
        cx0, cx1 = min(i & 63 for i, _ in alloc), max(i & 63 for i, _ in alloc)
        cz0, cz1 = min(i >> 6 for i, _ in alloc), max(i >> 6 for i, _ in alloc)
        self.x0, self.z0 = cx0 * 32, cz0 * 32
        W = self.width = (cx1 - cx0 + 1) * 32
        H = self.height = (cz1 - cz0 + 1) * 32
        self.chunks = len(alloc)
        self._cells = {((i & 63) - cx0, (i >> 6) - cz0) for i, _ in alloc}
        hts = self.heights = bytearray(b'\xff') * (W * H)
        ids = self.ids = array.array('H', bytes(2 * W * H))
        depth = self.depth = bytearray(W * H)
        objs = self.objects = bytearray(W * H)
        zero = bytes(plane)
        ID_MASK, OBJECT, WATER = self.ID_MASK, self.OBJECT, self.WATER
        for n, (ci, s) in enumerate(alloc):
            base = self.GRID + s * self.CHUNK_CELLS * 3
            ox, oz = ((ci & 63) - cx0) * 32, ((ci >> 6) - cz0) * 32
            rem = list(range(1024))
            wtop = [-1] * 1024
            for y in range(127, -1, -1):
                pl = d[base + y * plane:base + (y + 1) * plane]
                if pl == zero:
                    continue
                nxt = []
                for k in rem:
                    j = k * 3
                    bid = (pl[j] | pl[j + 1] << 8) & ID_MASK
                    if bid == 0:
                        nxt.append(k)
                        continue
                    p = (oz + (k >> 5)) * W + ox + (k & 31)
                    if bid == OBJECT:
                        objs[p] = 1
                        nxt.append(k)
                        continue
                    if bid == WATER:
                        if wtop[k] < 0:
                            wtop[k] = y
                        nxt.append(k)
                        continue
                    if wtop[k] >= 0:
                        hts[p], ids[p], depth[p] = wtop[k], WATER, min(255, wtop[k] - y)
                    else:
                        hts[p], ids[p] = y, bid
                rem = nxt
                if not rem:
                    break
            for k in rem:  # water all the way down
                if wtop[k] >= 0:
                    p = (oz + (k >> 5)) * W + ox + (k & 31)
                    hts[p], ids[p], depth[p] = wtop[k], WATER, 255
            if progress:
                progress((n + 1) / len(alloc))

    def main_bbox(self):
        """Pixel box (x0, z0, x1, z1) of the largest connected group of chunks.

        Islands keep a few stray chunks far out in the corners; this is the part worth looking at."""
        todo, best = set(self._cells), None
        while todo:
            stack, group = [todo.pop()], []
            while stack:
                cx, cz = stack.pop()
                group.append((cx, cz))
                for n in ((cx + 1, cz), (cx - 1, cz), (cx, cz + 1), (cx, cz - 1)):
                    if n in todo:
                        todo.remove(n)
                        stack.append(n)
            if best is None or len(group) > len(best):
                best = group
        xs, zs = [c[0] for c in best], [c[1] for c in best]
        return min(xs) * 32, min(zs) * 32, (max(xs) + 1) * 32, (max(zs) + 1) * 32

    # world block coordinates <-> image pixels
    def to_pixel(self, x, z):
        return x - self.x0, z - self.z0

    def info_at(self, px, pz):
        """(world x, height, world z, block id) under an image pixel, or None."""
        if not (0 <= px < self.width and 0 <= pz < self.height):
            return None
        p = pz * self.width + px
        if self.heights[p] == self.NO_DATA:
            return None
        return px + self.x0, self.heights[p], pz + self.z0, self.ids[p]

    def render(self, objects=True):
        """PIL RGB image, 1 pixel per block column."""
        if Image is None:
            raise RuntimeError('Pillow is needed to draw maps')
        W, H = self.width, self.height
        hts, ids, depth, objs = self.heights, self.ids, self.depth, self.objects
        bg = BACKGROUND
        buf = bytearray(bytes(bg) * (W * H))
        cache = {}
        NO, WATER = self.NO_DATA, self.WATER
        for p in range(W * H):
            h = hts[p]
            if h == NO:
                continue
            bid = ids[p]
            if bid == WATER:
                dp = depth[p]
                t = min(dp, 24) / 24
                r, g, b = int(86 - 50 * t), int(170 - 78 * t), int(226 - 62 * t)
            else:
                base = cache.get(bid)
                if base is None:
                    base = cache[bid] = block_color(bid)
                # relief: light from the north-west, plus a little brightening with altitude
                q = p - W - 1
                slope = 0
                if p % W and q >= 0 and hts[q] != NO:
                    slope = h - hts[q]
                    slope = 3 if slope > 3 else -3 if slope < -3 else slope
                f = 0.82 + (h - 31) * 0.006 + slope * 0.07
                f = 0.45 if f < 0.45 else 1.3 if f > 1.3 else f
                r, g, b = base
                r, g, b = min(255, int(r * f)), min(255, int(g * f)), min(255, int(b * f))
            if objects and objs[p]:
                r, g, b = (r * 3 + 60) >> 2, (g * 3 + 40) >> 2, (b * 3 + 50) >> 2
            i = p * 3
            buf[i], buf[i + 1], buf[i + 2] = r, g, b
        return Image.frombytes('RGB', (W, H), bytes(buf))

    def top_blocks(self, n=12):
        from collections import Counter
        c = Counter(self.ids[p] for p in range(self.width * self.height) if self.heights[p] != self.NO_DATA)
        return c.most_common(n)


BACKGROUND = (24, 28, 36)
# Hand-picked colours for the most common surface blocks. The ids have no public names;
# these are guesses from where they appear. Anything else gets a stable muted colour.
BLOCK_COLORS = {}


def block_color(bid):
    c = BLOCK_COLORS.get(bid)
    if c:
        return c
    h = (bid * 2654435761) & 0xFFFFFFFF
    # muted earth/green range so unknown blocks still read as terrain
    return 110 + (h & 63), 120 + (h >> 8 & 63), 80 + (h >> 16 & 47)


_MAP_PARTS = None


def map_part(variation):
    """(base part, item id, width, height, depth, can_edit, solid) for a placed-object variation, from
    data/map_parts.bin (4096 x 8 bytes). None if unknown."""
    global _MAP_PARTS
    if _MAP_PARTS is None:
        _MAP_PARTS = {}
        try:
            with open(os.path.join(DATA, 'map_parts.bin'), 'rb') as f:
                b = f.read()
            if len(b) == 4096 * 8:
                for i, rec in enumerate(struct.iter_unpack('<HHBBBB', b)):
                    if rec[1] or rec[0]:
                        _MAP_PARTS[i] = (rec[0], rec[1], rec[2], rec[3], rec[4], bool(rec[5] & 1), bool(rec[5] & 2))
        except OSError:
            pass
    return _MAP_PARTS.get(variation)


def placeable_items():
    """{item id: (width, height, depth)} for every item that can be placed on an island."""
    map_part(0)
    out = {}
    newer = ps.NEW_IN_300.get('variation', ())
    for _, (base, item, w, h, d, *_) in sorted(_MAP_PARTS.items(), key=lambda v: (v[0] in newer, v[0])):
        if item and item not in out:
            out[item] = (w, h, d)
    return out


def homes_on(common, area):
    """[(resident index, name, x, y, z)] for residents whose home is on this island."""
    out = []
    for i in common.villagers():
        v = common.get_villager(i)
        if v['home_type'] and v['home_area'] == area and v['home_xyz']:
            x, y, z = v['home_xyz']
            out.append((i, v['name'], x, y, z))
    return out


# ---------------------------------------------------------------- moving residents between habitats
# Home record (CMNDAT 0x79824 + 21 * resident, own findings 2026-11-30 from real saves, where the game itself moves
# residents to new habitats): u8 type (0 none, 1 a habitat, 3 something else), u16 habitat uid (101 + habitat row on
# that island, 0 = waiting for one), u8 island, u8 u8 state, i16 x y z (a spot inside the habitat), u8 island again,
# u8, f32 timer (-1 when idle, 0, or counting), u16, u8 1 = has a home. The island has its own list of who is there, and
# the game brings out only those on it: SaveFolder.write adds whoever got a habitat there (works in game, 2026-12-28).
HOME_NONE, HOME_HABITAT, HOME_HOUSE = 0, 1, 3
MAX_OUT = 50        # residents the game brings out at once on a fully grown island


def home_of(common, i):
    """(type, habitat uid, island) of a resident's home record."""
    h = common.L.home + i * ps.HOME_SIZE
    d = common.data
    return d[h], struct.unpack_from('<H', d, h + 1)[0], d[h + 3]


def occupant(common, area, uid, skip=None):
    """Index of the resident living in habitat `uid` on island `area`, or None."""
    for i in common.villagers():
        if i != skip and home_of(common, i) == (HOME_HABITAT, uid, area):
            return i
    return None


def empty_habitats(common, area, habitats, keep=None):
    """The finished habitats of an island where nobody lives; keep: a resident whose own one counts as empty."""
    return [h for h in habitats if h.finished and occupant(common, area, h.uid, skip=keep) is None]


def home_choices(save, i):
    """{island: (its empty habitats, how many residents live there)} for resident i, islands without one left out. A missing
    resident's own habitat is a choice too."""
    c, out, keep = save.common, {}, i if i in save.missing() else None
    for area in save.stage_files():
        here = save.island_peek(area)
        free = empty_habitats(c, area, here[1], keep=keep) if here else []
        if free:
            out[area] = free, sum(home_of(c, k)[2] == area for k in c.villagers())
    return out


def home_notes(living):
    """What to know about an island as a new home; living: how many have theirs there, None without any empty habitat."""
    if living is None:
        return ['No empty habitat: make one on the Island Map']
    return ['Finished habitats nobody lives in'] + ([f'Residents living here: {living}'] if living else []) + (
        [f'Only {MAX_OUT} are out at a time: it can take a while to meet them'] if living >= MAX_OUT else [])


def housemates(common, area, rows):
    """Names of the residents living in a house on island `area` (rows: its rows in the building list, a house's ID)."""
    return [ps.name_of(ps.VILLAGER_NAMES, i, 'A resident') for i in common.villagers()
            if (h := home_of(common, i))[0] == HOME_HOUSE and h[1] in rows and h[2] == area]


def set_home(common, i, area, uid, xyz):
    """Make habitat `uid` on island `area` the home of resident i, standing at xyz."""
    if not common.villager_present(i):
        raise ValueError('That resident is not in this save')
    h = common.L.home + i * ps.HOME_SIZE
    d = common.data
    if d[h] not in (HOME_NONE, HOME_HABITAT):
        raise ValueError(f'{ps.name_of(ps.VILLAGER_NAMES, i, "This resident")} does not live in a habitat; '
                         'move them in the game')
    x, y, z = xyz
    before = d[h:h + ps.HOME_SIZE]
    d[h] = HOME_HABITAT
    struct.pack_into('<H', d, h + 1, uid)
    d[h + 3] = area
    d[h + 4] = d[h + 5] = 0
    struct.pack_into('<3h', d, h + 6, x, y, z)
    d[h + 12] = area
    struct.pack_into('<f', d, h + 14, -1.0)
    d[h + 20] = 1
    if d[h:h + ps.HOME_SIZE] == before:
        struct.pack_into('<f', d, h + 14, 0.0)      # the same home for a missing resident: still an edit to save


def move_resident(common, i, area, habitat, habitats_by_area, missing=False):
    """Move resident i into `habitat` (pokopia_island.Habitat) on island `area`. If someone already lives there and
    resident i has a habitat of its own, the two swap homes. Returns the index of the resident who swapped, or None.
    habitats_by_area: {area: {uid: Habitat}} for the islands that are loaded (to find a swap partner's new spot).
    missing: the game does not bring them out (SaveFolder.missing), so their own home is a choice too."""
    if not habitat.finished:
        raise ValueError('This habitat is not complete, so nobody can live in it yet')
    t, uid, old_area = home_of(common, i)
    if (t, uid, old_area) == (HOME_HABITAT, habitat.uid, area) and not missing:
        raise ValueError('Already lives here')
    other = occupant(common, area, habitat.uid, skip=i)
    swap = None
    if other is not None:
        old = habitats_by_area.get(old_area, {}).get(uid) if t == HOME_HABITAT and uid else None
        if old is None:
            who = ps.name_of(ps.VILLAGER_NAMES, other, 'Someone')
            raise ValueError(f'{who} lives there. Pick an empty habitat, or move {who} somewhere else first')
        set_home(common, other, old_area, old.uid, old.home)
        swap = other
    set_home(common, i, area, habitat.uid, habitat.home)
    return swap


# ---------------------------------------------------------------- backups
def list_backups(root=None):
    root = root or ps.default_backup_root()
    out = []
    if not os.path.isdir(root):
        return out
    for name in os.listdir(root):
        p = os.path.join(root, name)
        f = os.path.join(p, 'G00', 'CMNDAT.BIN')
        if not os.path.isfile(f):
            continue
        # when: when the game wrote this save (its CMNDAT time, copied with it); made: when the backup was taken
        m = re.search(r'(\d{8}_\d{6})', name)
        try:
            made = datetime.datetime.strptime(m.group(1), '%Y%m%d_%H%M%S') if m else None
        except ValueError:
            made = None
        made = made or datetime.datetime.fromtimestamp(os.path.getmtime(p))
        e = dict(path=p, name=name, when=datetime.datetime.fromtimestamp(os.path.getmtime(f)), made=made,
                 player='?', items=0, residents=0, playtime=None, error='')
        try:
            c = ps.SaveFolder(p).common
            e.update(player=c.player_name, items=len(c.filled_slots()), residents=len(c.villagers()), playtime=c.play_seconds)
        except Exception as ex:
            e['error'] = str(ex)
        out.append(e)
    out.sort(key=lambda e: e['made'], reverse=True)
    return out


def create_backup(folder, root=None, tag='manual'):
    root = root or ps.default_backup_root()
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    ts += pw.backup_name(folder)
    dst = os.path.join(root, f'{tag}_{ts}')
    n = 1
    while os.path.exists(dst):
        n += 1
        dst = os.path.join(root, f'{tag}_{ts}_{n}')
    pw.copy_save(folder, dst)
    return dst


def delete_backup(path, root=None):
    """Permanently delete one backup folder. Only a save folder directly inside the backup root is accepted."""
    root = os.path.abspath(root or ps.default_backup_root())
    path = os.path.abspath(path)
    if os.path.normcase(os.path.dirname(path)) != os.path.normcase(root):
        raise ValueError('That folder is not inside the backup folder')
    if os.path.islink(path) or not os.path.isfile(os.path.join(path, 'G00', 'CMNDAT.BIN')):
        raise ValueError('That folder is not a save backup')
    shutil.rmtree(path)


def restore_backup(backup, live, root=None, safety=True):
    """Replace the save folder `live` with a copy of `backup`.

    With safety=True (the default) the current contents are backed up first.
    Returns the path of that safety backup, or None when it was skipped."""
    backup, live = os.path.abspath(backup), os.path.abspath(live)
    if os.path.normcase(backup) == os.path.normcase(live):
        raise ValueError('That backup is the folder that is open')
    ps.SaveFolder(backup)  # must be a readable save
    if not os.path.isdir(live):
        raise ValueError('Save folder does not exist')
    was, now = pw.World.find(backup), pw.World.find(live)
    if was and not now:
        raise ValueError('This backup is from a co-op world, where the bag is not part of the save. Open that world to restore it')
    safety = create_backup(live, root, 'before_restore') if safety else None
    staging, old = live + '.restore_tmp', live + '.old_tmp'
    for p in (staging, old):
        if os.path.exists(p):
            raise ValueError(f'Leftover folder from an earlier restore: {p}')
    shutil.copytree(backup, staging)
    if was and now.root:                # the players go back beside the save, where the server reads them
        shutil.rmtree(os.path.join(staging, pw.SERVER_DIR), ignore_errors=True)
    os.rename(live, old)
    try:
        os.rename(staging, live)
    except OSError:
        os.rename(old, live)
        shutil.rmtree(staging, ignore_errors=True)
        raise
    shutil.rmtree(old, ignore_errors=True)
    if was and now.root:
        pw.copy_players(was.dir, now.dir)
    ps.SaveFolder(live)  # verify
    return safety


# ---------------------------------------------------------------- save detection
# with its folder: Windows would first look for a tasklist.exe beside the editor, in Downloads for most people
TASKLIST = os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'tasklist.exe')
TITLE_ID = '0400A3A01EE4C000'          # Pokopia's save folder name in yuzu-family emulators
YUZU_FAMILY = ('lichii', 'eglantine', 'eden', 'yuzu', 'suyu', 'sudachi', 'citron', 'torzu')


def _data_bases():
    """The folders in which emulators make their own data folder on this OS."""
    home = os.path.expanduser('~')
    if sys.platform == 'win32':
        bases = [os.environ.get('APPDATA', ''), os.environ.get('LOCALAPPDATA', '')]
    elif sys.platform == 'darwin':
        bases = [os.path.join(home, 'Library', 'Application Support')]
    else:
        bases = [os.environ.get('XDG_DATA_HOME') or os.path.join(home, '.local', 'share'),
                 os.environ.get('XDG_CONFIG_HOME') or os.path.join(home, '.config')]
    return [b for b in bases if b]


def _subfolders(folder):
    try:
        return [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if os.path.isdir(os.path.join(folder, n))]
    except OSError:
        return []


def _data_roots(name):
    """Where an emulator keeps its user data on this OS (default install, not portable)."""
    return [d for b in _data_bases() for d in _subfolders(b) if os.path.basename(d).lower() == name.lower()]


def yuzu_roots():
    """[(user folder, emulator name)] of every yuzu-family emulator with a default install: the known names first,
    then any other folder laid out like one (a fork under a new name), then the portable ones EmuDeck installed."""
    out = [(root, name.capitalize()) for name in YUZU_FAMILY for root in _data_roots(name)]
    known = {os.path.normcase(r) for r, _ in out}
    for b in _data_bases():
        for d in _subfolders(b):
            if os.path.normcase(d) not in known and os.path.isdir(os.path.join(d, 'nand', 'user', 'save')):
                out.append((d, os.path.basename(d).capitalize()))
        for d in _subfolders(os.path.join(b, 'EmuDeck', 'Emulators')):
            root = os.path.join(d, 'user')
            if os.path.isdir(os.path.join(root, 'nand')) or _configured_nand(root):
                out.append((root, emulator_from_path(d)))
    return out


def _configured_nand(root, key='nand_directory'):
    """Custom NAND (or save_directory) folder from a yuzu-family qt-config.ini, if the user moved it."""
    for ini in (os.path.join(root, 'config', 'qt-config.ini'), os.path.join(root, 'qt-config.ini')):
        try:
            with open(ini, encoding='utf-8', errors='replace') as f:
                for line in f:
                    if line.startswith(key + '='):
                        v = line.split('=', 1)[1].strip().strip('"')
                        if v:
                            return os.path.normpath(v)
        except OSError:
            pass
    return None


def save_header(folder):
    """(magic ok, version) of a candidate save folder's G00/CMNDAT.BIN, or None if it has none."""
    p = os.path.join(folder, 'G00', 'CMNDAT.BIN')
    try:
        with open(p, 'rb') as f:
            magic, ver = struct.unpack('<II', f.read(8))
    except (OSError, struct.error):
        return None
    return magic == ps.MAGIC, ver


def _walk_for_saves(root, max_depth=8):
    """Folders under root (inclusive) that contain G00/CMNDAT.BIN, for a folder the user picked by hand."""
    root = os.path.normpath(root)
    base = root.count(os.sep)
    for dp, dirs, files in os.walk(root):
        if 'G00' in dirs:
            yield dp
        if dp.count(os.sep) - base >= max_depth:
            dirs[:] = []
        dirs[:] = [d for d in dirs if d not in ('G00', 'B00', 'S00', pw.SERVER_DIR) and not d.startswith('.')
                   and '.work.' not in d]       # a co-op world: not the server's own backups and half-written saves


def _drives():
    """Fixed and removable drive roots on Windows (no CD drives); the home folder elsewhere."""
    if sys.platform != 'win32':
        return [os.path.expanduser('~')]
    import ctypes
    out = []
    try:
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        for i in range(26):
            if mask >> i & 1:
                root = f'{chr(65 + i)}:\\'
                if ctypes.windll.kernel32.GetDriveTypeW(root) in (2, 3):   # removable, fixed
                    out.append(root)
    except Exception:
        pass
    return out


def _launcher_config_dirs():
    """Where the Recomp launchers keep their settings (%APPDATA% on Windows, ~/.config elsewhere)."""
    if sys.platform == 'win32':
        roots = [os.environ.get('APPDATA', '')]
    elif sys.platform == 'darwin':
        roots = [os.path.expanduser('~/Library/Application Support'), os.path.expanduser('~/.config')]
    else:
        roots = [os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')]
    return [r for r in roots if r]


def _read_json(path):
    try:
        import json
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def recompia_launcher_info():
    """(install folders, game-file folders) the Recomp launchers have on record for Recompia."""
    installs, dumps = [], []
    for root in _launcher_config_dirs():
        lib = _read_json(os.path.join(root, 'com.recomplauncher.app', 'library.json'))
        if isinstance(lib, dict):
            inst = (lib.get('installed') or {}).get('recompia') or {}
            if isinstance(inst, dict) and inst.get('path'):
                installs.append(inst['path'])
            libdir = (lib.get('settings') or {}).get('library_dir')
            if isinstance(libdir, str) and libdir:
                installs.append(os.path.join(libdir, 'recompia'))
        old = _read_json(os.path.join(root, 'org.pkp-recomp.launcher', 'launcher.json'))
        if isinstance(old, dict):
            if isinstance(old.get('renamed_in'), str) and old['renamed_in']:
                installs.append(old['renamed_in'])
            if isinstance(old.get('dump_dir'), str) and old['dump_dir']:
                dumps.append(old['dump_dir'])
    return installs, dumps


def recompia_dirs():
    """Every Recompia install folder found: the launchers' records first, then <drive>\\Recomp Library\\recompia."""
    cands = recompia_launcher_info()[0] + [os.path.join(d, 'Recomp Library', 'recompia') for d in _drives()]
    seen, out = set(), []
    for c in cands:
        c = os.path.normpath(c)
        key = os.path.normcase(c)
        if key not in seen and os.path.isdir(c):
            seen.add(key)
            out.append(c)
    return out


def recompia_saves():
    """(folder, account) for every Recompia save: <recompia>\\save\\account\\<account>."""
    out = []
    for d in recompia_dirs():
        base = os.path.join(d, 'save', 'account')
        try:
            names = os.listdir(base)
        except OSError:
            continue
        for n in names:
            f = os.path.join(base, n)
            if os.path.isdir(os.path.join(f, 'G00')):
                out.append((f, n))
    return out


def recompia_worlds():
    """Save folders of the co-op worlds the Recompia launcher keeps: world-servers\\<world>\\account\\<account>."""
    bases = [os.path.join(b, 'org.pkp-recomp.launcher') for b in _data_bases()] + recompia_dirs()
    return [f for b in bases for f in glob.glob(os.path.join(glob.escape(b), 'world-servers', '*', 'account', '*'))
            if '.work.' not in os.path.basename(f) and os.path.isdir(os.path.join(f, 'G00'))]


# Save folders the user picked by hand (found like the others from then on) and ones they removed from the list.
# The window fills both from its settings.
REMEMBERED_SAVES = []
HIDDEN_SAVES = []


def _save_key(folder):
    return os.path.normcase(os.path.realpath(folder))


def emulator_from_path(folder):
    """'Lichii', 'Eden', 'Recompia' ... when a part of the path names one, else 'Custom'."""
    for part in reversed(os.path.normpath(folder).lower().split(os.sep)):
        for e in EMULATORS + ('recompia', 'nxnative'):
            if part.startswith(e):
                return 'NXNative' if e == 'nxnative' else e.capitalize()
    return 'Custom'


_PROCESS_CACHE = [0.0, []]


def _process_paths(max_age=20.0):
    """[(pid, executable path)] of running Switch emulators (Windows and Linux), for portable installs. Kept for
    max_age seconds: the window looks for saves several times in a row."""
    import time
    if time.monotonic() - _PROCESS_CACHE[0] < max_age:
        return _PROCESS_CACHE[1]
    out = _scan_process_paths()
    _PROCESS_CACHE[:] = [time.monotonic(), out]
    return out


def _scan_process_paths():
    out = []
    if sys.platform.startswith('linux'):
        for pid, _ in linux_emulator_pids():
            try:
                out.append((pid, os.readlink(f'/proc/{pid}/exe')))
            except OSError:
                pass
        return out
    if sys.platform != 'win32':
        return out
    try:
        import ctypes
        r = subprocess.run([TASKLIST, '/FO', 'CSV', '/NH'], capture_output=True, text=True, timeout=8,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = ctypes.c_void_p
        for line in r.stdout.splitlines():
            cols = [c.strip('"') for c in line.split('","')]
            if len(cols) < 2 or not any(cols[0].lower().startswith(e) for e in EMULATORS):
                continue
            h = k32.OpenProcess(0x1000, False, int(cols[1]))  # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                continue
            try:
                buf, n = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
                if k32.QueryFullProcessImageNameW(ctypes.c_void_p(h), 0, buf, ctypes.byref(n)):
                    out.append((int(cols[1]), buf.value))
            finally:
                k32.CloseHandle(ctypes.c_void_p(h))
    except Exception:
        pass
    return out


def portable_roots():
    """[(user folder, emulator name)] of running yuzu-family emulators that keep their data beside the program
    (portable installs: a user folder beside the program)."""
    out = []
    for _, exe in _process_paths():
        d = os.path.dirname(exe)
        for root in (os.path.join(d, 'user'), os.path.join(os.path.dirname(d), 'user')):
            if os.path.isdir(os.path.join(root, 'nand')) or _configured_nand(root):
                out.append((root, emulator_from_path(exe)))
                break
    return out


def find_saves(extra_roots=(), defaults=True, hidden=False):
    """Every Pokopia save folder found in the default emulator locations, running portable emulators and the
    folders picked by hand (REMEMBERED_SAVES), and inside extra_roots, newest first. Folders in HIDDEN_SAVES are left
    out unless hidden=True. Returns dicts: folder, emulator, profile, saved (datetime), supported (bool), game ('2.0.x',
    '3.0.0' or ''), remembered (bool)."""
    cands = []  # (folder, emulator, profile)
    for root, emu in yuzu_roots() + portable_roots() if defaults else ():
        nands = [_configured_nand(root, 'save_directory'), _configured_nand(root), os.path.join(root, 'nand')]
        nands = [n for n in nands if n]
        for nand in nands:
            save = os.path.join(nand, 'user', 'save')
            for f in glob.glob(os.path.join(save, '*', '*', TITLE_ID)):
                cands.append((f, emu, os.path.basename(os.path.dirname(f))))
            # the newer layout (Eden, Lichii), used when it exists: account/<user uuid>/<title>/0, device/<title>/0
            for f in glob.glob(os.path.join(save, 'account', '*', TITLE_ID, '0')):
                cands.append((f, emu, os.path.basename(os.path.dirname(os.path.dirname(f)))))
            for f in glob.glob(os.path.join(save, 'device', TITLE_ID, '0')):
                cands.append((f, emu, 'device'))
    for root in _data_roots('Ryujinx') if defaults else ():
        for f in glob.glob(os.path.join(root, 'bis', 'user', 'save', '*', '[01]')):
            cands.append((f, 'Ryujinx', os.path.basename(os.path.dirname(f))))
    for root in _data_roots('nxnative') if defaults and sys.platform == 'darwin' else ():
        cands.append((os.path.join(root, TITLE_ID, 'save'), 'NXNative', ''))   # macOS (AlexanderGatesDev, CREDITS.md)
    for f, account in recompia_saves() if defaults else ():
        cands.append((f, 'Recompia', account[-8:]))
    for f in recompia_worlds() if defaults else ():
        cands.append((f, 'Co-op', ''))
    for f in REMEMBERED_SAVES if defaults else ():
        cands.append((f, emulator_from_path(f), ''))
    for root in extra_roots:
        for f in _walk_for_saves(root):
            cands.append((f, emulator_from_path(f), ''))
    remembered = {_save_key(f) for f in REMEMBERED_SAVES}
    seen, out = set(), []
    if not hidden:
        seen.update(_save_key(f) for f in HIDDEN_SAVES)
    for folder, emu, profile in cands:
        key = _save_key(folder)
        if key in seen:
            continue
        seen.add(key)
        h = save_header(folder)
        if not h or not h[0]:
            continue
        mtime = os.path.getmtime(os.path.join(folder, 'G00', 'CMNDAT.BIN'))
        world = pw.World.find(folder)
        if world:
            emu, profile = 'Co-op', world.name
        out.append(dict(folder=os.path.normpath(folder), emulator=emu, profile=profile, coop=bool(world),
                        saved=datetime.datetime.fromtimestamp(mtime), supported=h[1] in ps.LAYOUTS,
                        game=ps.LAYOUTS[h[1]].game if h[1] in ps.LAYOUTS else '', remembered=key in remembered))
    out.sort(key=lambda e: e['saved'], reverse=True)
    return out


def default_save(source='emulator'):
    """The most recently saved supported save from an emulator ('emulator') or Recompia ('recompia'), falling back
    to the other kind, or None."""
    rows = [e for e in find_saves() if e['supported']]
    own = [e for e in rows if not e['coop']]        # a co-op world only opens when it is picked
    mine = [e for e in own if (e['emulator'] == 'Recompia') == (source == 'recompia')]
    return next((e['folder'] for e in mine + own + rows), None)


# ---------------------------------------------------------------- emulator check
EMULATORS = ('lichii', 'eglantine', 'pokedinner', 'eden', 'yuzu', 'ryujinx', 'citron', 'sudachi', 'suyu', 'torzu')


def linux_emulator_pids():
    """[(pid, executable name)] of Switch emulators, from /proc. An AppImage's own mount helper is skipped.
    (Linux support by frinimini, see CREDITS.md.)"""
    out = []
    for entry in glob.glob('/proc/[0-9]*/comm'):
        try:
            with open(entry) as f:
                name = f.read().strip().lower()
            try:
                exe = os.path.basename(os.readlink(os.path.join(os.path.dirname(entry), 'exe'))).lower()
            except OSError:
                exe = name
            if exe.endswith('.appimage'):
                continue
            if any(exe.startswith(e) or name.startswith(e) for e in EMULATORS):
                out.append((int(os.path.basename(os.path.dirname(entry))), exe))
        except (OSError, ValueError):
            pass  # a process can exit during the scan
    return out


def mac_emulators():
    """Names of running Switch emulators on macOS, from ps (macOS support by AlexanderGatesDev, see CREDITS.md)."""
    try:
        r = subprocess.run(['/bin/ps', '-x', '-o', 'comm='], capture_output=True, text=True, errors='replace', timeout=8)
    except (OSError, subprocess.SubprocessError):
        return []
    names = {os.path.basename(line.strip()).lower() for line in r.stdout.splitlines()}
    return sorted(n for n in names if n.startswith(EMULATORS + ('nxnative',)))


def running_coop_servers():
    """['recompia-server'] while a Recompia co-op server runs on this PC."""
    try:
        if sys.platform == 'win32':
            r = subprocess.run([TASKLIST, '/FO', 'CSV', '/NH'], capture_output=True, text=True, timeout=8,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        else:
            r = subprocess.run(['ps', '-A', '-o', 'comm='], capture_output=True, text=True, errors='replace', timeout=8)
    except (OSError, subprocess.SubprocessError):
        return []
    names = (os.path.basename(line.split('","')[0].strip('" ')).lower() for line in r.stdout.splitlines())
    return ['recompia-server'] if any(n.startswith('recompia-server') for n in names) else []


def running_emulators():
    """Names of Switch emulator processes that are running right now (Windows, Linux and macOS)."""
    if sys.platform.startswith('linux'):
        return sorted({exe for _, exe in linux_emulator_pids()})
    if sys.platform == 'darwin':
        return mac_emulators()
    if sys.platform != 'win32':
        return []
    try:
        r = subprocess.run([TASKLIST, '/FO', 'CSV', '/NH'], capture_output=True, text=True, timeout=8,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except Exception:
        return []
    found = set()
    for line in r.stdout.splitlines():
        exe = line.split(',')[0].strip('"').lower()
        if exe.endswith('.exe') and any(exe.startswith(e) for e in EMULATORS):
            found.add(exe)
    return sorted(found)


# ---------------------------------------------------------------- icons
class Icons:
    """Maps item ids / resident indexes / moves / emotes to the PNG files fetched by tools/fetch_icons.py."""
    FALLBACK_ITEM = 565

    def __init__(self):
        icons = os.path.join(DATA, 'icons')
        self.item_dir = os.path.join(icons, 'items')
        self.vil_dir = os.path.join(icons, 'villagers')
        self.skill_dir = os.path.join(icons, 'skills')
        self.reaction_dir = os.path.join(icons, 'reactions')
        self.wardrobe_dir = os.path.join(icons, 'wardrobe')
        self.item_map = self._table('item_menuicon.bin')
        self.vil_map = self._table('villager_portrait.bin')
        self.available = Image is not None and os.path.isdir(self.item_dir) and bool(self.item_map)
        self.villagers_available = Image is not None and os.path.isdir(self.vil_dir) and bool(self.vil_map)

    @staticmethod
    def _table(name):
        try:
            with open(os.path.join(DATA, name), 'rb') as f:
                b = f.read()
        except OSError:
            return ()
        return struct.unpack(f'<{len(b) // 2}H', b[:len(b) // 2 * 2])

    def has_item_icon(self, item_id):
        return bool(item_id) and item_id < len(self.item_map) and bool(self.item_map[item_id])

    def item_path(self, item_id, fallback=True):
        """PNG for an item. Without an icon of its own: the leaf icon, or None when fallback=False."""
        if not item_id or not self.available:
            return None
        n = self.item_map[item_id] if item_id < len(self.item_map) else 0
        for cand in ((n, self.FALLBACK_ITEM) if fallback else (n,)):
            if cand:
                p = os.path.join(self.item_dir, f'item_{cand:04}.png')
                if os.path.isfile(p):
                    return p
        return None

    def villager_path(self, index):
        if not self.villagers_available:
            return None
        n = self.vil_map[index] if 0 <= index < len(self.vil_map) else 0
        if not n:
            return None
        p = os.path.join(self.vil_dir, f'villager_{n:04}.png')
        return p if os.path.isfile(p) else None

    def _numbered(self, folder, prefix, i):
        p = os.path.join(folder, f'{prefix}_{i:04}.png')
        return p if Image is not None and os.path.isfile(p) else None

    def skill_path(self, skill_id):
        return self._numbered(self.skill_dir, 'skill', skill_id)

    def reaction_path(self, reaction_id):
        return self._numbered(self.reaction_dir, 'reaction', reaction_id)

    def wardrobe_path(self, kind, name):
        """PNG written by tools/extract_wardrobe_icons.py; kind is 'outfit' or 'hair'."""
        s = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
        s = ''.join(c if c.isalnum() else '_' for c in s).strip('_')
        p = os.path.join(self.wardrobe_dir, f'{kind}_{s}.png')
        return p if Image is not None and os.path.isfile(p) else None
