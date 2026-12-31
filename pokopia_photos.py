"""The in-game photo album (G00/SCSHDAT.BIN): view it, export it, and add your own pictures.

The file is a 64-byte header and a zlib stream. Own findings (2026-12-31) from the game's field directories (LINKDATA
12880 / 12893) and its code: one u32 size and one info record per place, then the pictures, 256,000 bytes each. Place 0 is
never used, and the ID in a record is its place (-1 = free). The game counts four kinds of photo, each with its own
limit; pictures added here are ordinary album photos. 3.0.0 has a second block for the places from 187 on.
A picture frame or screen keeps its own small copy on the island, which the game makes when you pick the photo there.
"""
import hashlib, io, os, struct, time, zlib
import pokopia_save as ps

try:
    from PIL import Image, ImageOps
except ImportError:
    Image = None

HEADER = 0x40
SLOT = 256000                        # room for one JPEG
MOST = 1 << 28                       # what the file of a game version the editor does not know may hold
# what Pillow may read. It goes by the content, not the name: a .png could be PostScript, which it hands to Ghostscript
JPEG = ('jpeg',)
FORMATS = JPEG + ('png', 'webp', 'bmp', 'gif', 'tiff')
PICTURES = ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif', '.tif', '.tiff')     # what can be added
SIZE = (1920, 1080)                  # every photo of the game, 4:2:0 JPEG
ALBUM, KINDS = 1, 4                  # kind bits: album, contest, Highlight Reel, story
ID, TIME, KIND = 0, 8, 25            # in an info record: i64 ID, i64 Unix time in microseconds, u8 kind bits


class Block:
    """Some places of the album: where their sizes, info records and pictures are."""
    def __init__(self, first, count, sizes, info, stride, pictures):
        self.first, self.count, self.sizes, self.info, self.stride, self.pictures = first, count, sizes, info, stride, pictures


class Layout:
    def __init__(self, size, limit, *blocks):
        self.size, self.limit, self.blocks = size, limit, blocks       # limit: how many album photos the game allows

    def places(self):
        """(place, offset of its size, of its info record, of its picture, record length)"""
        for b in self.blocks:
            for i in range(b.count):
                yield b.first + i, b.sizes + 4 * i, b.info + b.stride * i, b.pictures + SLOT * i, b.stride


LAYOUTS = {     # by file version
    0x04000006: Layout(0x2DE7603, 80, Block(0, 187, 0, 0x2EC, 0x1A, 0x15F2)),
    0x04000202: Layout(0x4EEE37D, 200, Block(0, 187, 0, 0x2EC, 0xEA, 0x12B64),
                       Block(187, 135, 0xADDA, 0xAFF6, 0xEA, 0x2DF8B7D)),
}


class Photo:
    def __init__(self, place, when, kind, jpg):
        self.place, self.when, self.kind, self.jpg = place, when, kind, jpg
        self.thumb = None            # the page's small picture


def unpack(blob):
    if len(blob) < HEADER or struct.unpack_from('<I', blob, 0)[0] != ps.MAGIC:
        raise ps.FormatError('Not a Pokopia photo file')
    length = struct.unpack_from('<I', blob, 0x10)[0]
    if not HEADER < length <= len(blob):
        raise ps.FormatError('Compressed length field is invalid')
    known = LAYOUTS.get(struct.unpack_from('<I', blob, 4)[0])
    return ps.unpack(blob[HEADER:length], known.size if known else MOST)


def open_picture(path, data=None):
    """A picture file (or its bytes), turned the way its camera held it, in plain RGB."""
    try:
        im = Image.open(path if data is None else io.BytesIO(data), formats=FORMATS)
        im.draft('RGB', (SIZE[0] * 2, SIZE[1] * 2))      # a big JPEG is read smaller, never below what is needed
        im = ImageOps.exif_transpose(im)
        icc = im.info.get('icc_profile')
        if im.mode in ('RGBA', 'LA', 'PA') or 'transparency' in im.info:
            im = im.convert('RGBA')
            im = Image.alpha_composite(Image.new('RGBA', im.size, 'white'), im)
        elif im.mode.startswith('I;16'):
            im = im.point(lambda v: v * (1 / 256)).convert('L')
        if icc and im.mode == 'RGB':
            im = _to_srgb(im, icc)
        return im.convert('RGB')
    except Exception:                # Pillow raises many kinds for a broken or unknown file
        raise ValueError(f'Cannot read this picture: {os.path.basename(path)}')


def _to_srgb(im, icc):
    """Phone cameras use wider colours than the game."""
    try:
        from PIL import ImageCms
        return ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile('sRGB'))
    except Exception:
        return im


def is_wide(im):
    """Whether a picture has the shape of a photo (16:9), within a few pixels."""
    return abs(im.width * SIZE[1] / (im.height * SIZE[0]) - 1) < 0.02


def to_photo(im, crop=True):
    """The JPEG the game would keep: 1920 x 1080, cut to that shape or with black borders, small enough for its place.
    Nothing else of the file (place, camera) goes along."""
    im = im.convert('RGB')
    if crop or is_wide(im):
        im = ImageOps.fit(im, SIZE, Image.LANCZOS)
    else:
        im = ImageOps.pad(im, SIZE, Image.LANCZOS, color='black')
    im.info.clear()
    best, lo, hi = None, 1, 95
    while lo <= hi:
        q = (lo + hi) // 2
        f = io.BytesIO()
        im.save(f, 'jpeg', quality=q, subsampling='4:2:0')
        if f.tell() <= SLOT:
            best, lo = f.getvalue(), q + 1
        else:
            hi = q - 1
    if best is None:
        raise ValueError('This picture has too much detail for the album')
    return best


class PhotoAlbum:
    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            blob = f.read()
        self.digest = hashlib.sha256(blob).digest()
        d = unpack(blob)
        self.L = LAYOUTS.get(struct.unpack_from('<I', blob, 4)[0])
        if self.L and len(d) != self.L.size:
            self.L = None
        self.lost = set()            # places in use whose picture cannot be read
        self.items = self._read(d) if self.L else self._search(d)
        self._undo, self._redo = [], []          # (label, [Photo])

    def _read(self, d):
        out = []
        for place, size, info, picture, _ in self.L.places():
            n = struct.unpack_from('<I', d, size)[0] & 0xFFFFFFF
            uid, when = struct.unpack_from('<qq', d, info)
            if uid == -1:
                continue
            if 0 < n <= SLOT and self._valid(d[picture:picture + n]):
                out.append(Photo(place, when, d[info + KIND], d[picture:picture + n]))
            else:
                self.lost.add(place)
        return out

    def _search(self, d):
        """The pictures in a file of a game version the editor does not know: to look at only."""
        out, i = [], d.find(b'\xff\xd8\xff')
        while i >= 0:
            nxt = d.find(b'\xff\xd8\xff', i + 3)
            chunk = d[i:min(i + SLOT, nxt if nxt >= 0 else len(d))]
            end = chunk.rfind(b'\xff\xd9')
            if end > 0 and self._valid(chunk[:end + 2]):
                out.append(Photo(None, 0, 0, chunk[:end + 2]))
            i = nxt
        return out

    @staticmethod
    def _valid(jpg):
        if Image is None:
            return True
        try:
            Image.open(io.BytesIO(jpg), formats=JPEG).verify()
            return True
        except Exception:
            return False

    @property
    def photos(self):
        """The JPEG files, exactly as stored."""
        return [p.jpg for p in self.items]

    def __len__(self):
        return len(self.items)

    def image(self, i):
        return Image.open(io.BytesIO(self.items[i].jpg), formats=JPEG)

    def export(self, folder, which=None):
        os.makedirs(folder, exist_ok=True)
        out = []
        for i in (range(len(self.items)) if which is None else which):
            p = os.path.join(folder, f'pokopia_photo_{i + 1:02}.jpg')
            with open(p, 'wb') as f:
                f.write(self.items[i].jpg)
            out.append(p)
        return out

    # ---------- adding pictures ----------
    def _free(self):
        """Free places, lowest first."""
        used = {p.place for p in self.items} | self.lost
        return [n for n, *_ in self.L.places() if n and n not in used]

    @property
    def room(self):
        """How many more album photos the game takes, or None if this file can only be looked at."""
        if not self.L:
            return None
        return max(0, min(self.L.limit - sum(bool(p.kind & ALBUM) for p in self.items), len(self._free())))

    @staticmethod
    def label(names):
        return f'Add {os.path.basename(names[0])} to the album' if len(names) == 1 else f'Add {len(names)} pictures to the album'

    def add(self, jpgs, label):
        """Add pictures (from to_photo) as one undo step."""
        if self.room is None:
            raise ValueError('Photos can only be added to saves of Pokopia 2.0.x and 3.0.0')
        if len(jpgs) > self.room:
            raise ValueError(f'The album has room for {self.room} more')
        when = max([int(time.time()) * 1000000] + [p.when + 1000000 for p in self.items])   # each its own, newest last
        new = [Photo(place, when + i * 1000000, ALBUM, jpg) for i, (place, jpg) in enumerate(zip(self._free(), jpgs))]
        self.items += new
        self._undo.append((label, new))
        self._redo.clear()
        return new

    @property
    def edited(self):
        return bool(self._undo)

    @property
    def history(self):
        return [lab for lab, _ in self._undo]

    def undo(self):
        if not self._undo:
            return None
        self._redo.append(self._undo.pop())
        self.items = [p for p in self.items if p not in self._redo[-1][1]]
        return self._redo[-1][0]

    def redo(self):
        if not self._redo:
            return None
        self._undo.append(self._redo.pop())
        self.items += self._undo[-1][1]
        return self._undo[-1][0]

    # ---------- the file ----------
    def changed_on_disk(self):
        try:
            with open(self.path, 'rb') as f:
                return hashlib.sha256(f.read()).digest() != self.digest
        except OSError:
            return True

    def to_bytes(self):
        """The file with the added pictures; everything else in it stays as it is."""
        with open(self.path, 'rb') as f:
            original = f.read()
        if hashlib.sha256(original).digest() != self.digest:
            raise ValueError('The save on disk changed after it was opened (the game saved again). Reopen it first.')
        if not self.edited:
            return original
        d = bytearray(unpack(original))
        where = {place: rest for place, *rest in self.L.places()}
        for _, new in self._undo:
            for p in new:
                size, info, picture, stride = where[p.place]
                if struct.unpack_from('<q', d, info)[0] != -1:
                    raise ps.FormatError('Re-encoded photo album failed validation, nothing written')
                rec = bytearray(stride)
                struct.pack_into('<qq', rec, ID, p.place, p.when)
                rec[KIND] = p.kind
                struct.pack_into('<I', d, size, len(p.jpg))
                d[info:info + stride] = rec
                d[picture:picture + SLOT] = p.jpg.ljust(SLOT, b'\0')
        comp = zlib.compress(d, 1)           # level 1 matches the game's own output
        blob = bytearray(original[:HEADER]) + comp
        struct.pack_into('<I', blob, 0x10, len(blob))
        if unpack(bytes(blob)) != d:
            raise ps.FormatError('Re-encoded photo album failed validation, nothing written')
        return bytes(blob)
