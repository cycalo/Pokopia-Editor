"""Adding the player's own pictures to the photo album, on made-up album files of both known game versions.

    python -m unittest tests.test_photos -v
"""
import io
import os
import struct
import unittest
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

import pokopia_photos as pp
import pokopia_save as ps
from tests.test_coop_worlds import write_common


def picture(size=(1920, 1080), color='teal'):
    return Image.new('RGB', size, color)


def noise(size=(1920, 1080)):
    return Image.merge('RGB', [Image.frombytes('L', size, os.urandom(size[0] * size[1])) for _ in range(3)])


def made_album(version, photos):
    """An album file with {place: (kind, JPEG)}."""
    lay = pp.LAYOUTS[version]
    d = bytearray(lay.size)
    for place, size, info, pic, _ in lay.places():
        struct.pack_into('<q', d, info, -1)
        if place in photos:
            kind, jpg = photos[place]
            struct.pack_into('<I', d, size, len(jpg))
            struct.pack_into('<qq', d, info, place, 1_700_000_000_000_000 + place)
            d[info + pp.KIND] = kind
            d[pic:pic + len(jpg)] = jpg
    comp = zlib.compress(d, 1)
    head = bytearray(pp.HEADER)
    struct.pack_into('<II', head, 0, ps.MAGIC, version)
    struct.pack_into('<I', head, 0x10, pp.HEADER + len(comp))
    return bytes(head) + comp


class Photos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jpg = pp.to_photo(picture())
        cls.files = {v: made_album(v, {1: (8, cls.jpg), 3: (1, cls.jpg)}) for v in pp.LAYOUTS}

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = self.dir / 'SCSHDAT.BIN'

    def album(self, version=0x04000202, blob=None):
        self.path.write_bytes(blob or self.files[version])
        return pp.PhotoAlbum(str(self.path))

    def test_added_pictures_are_read_back_and_nothing_else_changes(self):
        for version in pp.LAYOUTS:
            a = self.album(version)
            new = [pp.to_photo(picture(color=c)) for c in ('red', 'gold')]
            self.assertEqual([p.place for p in a.add(new, 'x')], [2, 4])
            before, blob = pp.unpack(self.path.read_bytes()), a.to_bytes()
            after = pp.unpack(blob)
            b = self.album(version, blob)
            self.assertEqual({p.place: p.kind for p in b.items}, {1: 8, 2: 1, 3: 1, 4: 1})
            self.assertEqual([p.jpg for p in b.items if p.place in (2, 4)], new)
            self.assertGreater(min(p.when for p in b.items if p.place in (2, 4)), 1_700_000_000_000_003)
            changed = bytearray(before)
            for place, size, info, pic, stride in a.L.places():
                if place in (2, 4):
                    for at, n in ((size, 4), (info, stride), (pic, pp.SLOT)):
                        changed[at:at + n] = after[at:at + n]
            self.assertEqual(changed, after)

    def test_second_block_of_3_0_0(self):
        a = self.album(blob=made_album(0x04000202, {n: (2, self.jpg) for n in range(1, 187)}))
        self.assertEqual([p.place for p in a.add([self.jpg], 'x')], [187])
        self.assertEqual(self.album(blob=a.to_bytes()).items[-1].place, 187)

    def test_the_game_limit_counts_album_photos_only(self):
        a = self.album(0x04000006)
        self.assertEqual(a.room, 79)
        with self.assertRaises(ValueError):
            a.add([self.jpg] * 80, 'x')
        a.add([self.jpg] * 79, 'x')
        self.assertEqual(a.room, 0)

    def test_undo_and_redo(self):
        a = self.album()
        a.add([self.jpg], 'one')
        self.assertEqual((a.undo(), len(a), a.edited), ('one', 2, False))
        self.assertEqual((a.redo(), len(a), a.edited), ('one', 3, True))

    def test_unknown_version_is_only_shown(self):
        blob = bytearray(self.files[0x04000006])
        struct.pack_into('<I', blob, 4, 0x04000999)
        a = self.album(blob=bytes(blob))
        self.assertEqual((len(a), a.room), (2, None))
        with self.assertRaises(ValueError):
            a.add([self.jpg], 'x')

    def test_every_picture_fits_its_place(self):
        for im in (picture((50, 400)), picture((4000, 3000)), noise()):
            for crop in (True, False):
                jpg = pp.to_photo(im, crop)
                self.assertLessEqual(len(jpg), pp.SLOT)
                out = Image.open(io.BytesIO(jpg))
                self.assertEqual((out.size, out.mode, out.layer[0][1:3]), (pp.SIZE, 'RGB', (2, 2)))
        side = Image.open(io.BytesIO(pp.to_photo(picture((1000, 1000), 'white'), False))).getpixel((5, 500))
        self.assertLess(max(side), 10)

    def test_picture_files(self):
        exif = Image.Exif()
        exif[0x112], exif[0x10F] = 6, 'Camera maker'
        picture((400, 300)).save(self.dir / 'turned.jpg', exif=exif)
        im = pp.open_picture(str(self.dir / 'turned.jpg'))
        self.assertEqual(im.size, (300, 400))
        self.assertNotIn(b'Camera maker', pp.to_photo(im))
        Image.new('RGBA', (32, 18), (0, 0, 0, 0)).save(self.dir / 'clear.png')
        self.assertEqual(pp.open_picture(str(self.dir / 'clear.png')).getpixel((3, 3)), (255, 255, 255))
        Image.new('I;16', (32, 18), 0x8000).save(self.dir / 'deep.png')
        self.assertEqual(pp.open_picture(str(self.dir / 'deep.png')).getpixel((3, 3)), (128, 128, 128))
        (self.dir / 'no.png').write_bytes(b'hello')
        with self.assertRaises(ValueError):
            pp.open_picture(str(self.dir / 'no.png'))

    def test_saving_the_folder(self):
        folder = self.dir / 'save'
        write_common(folder)
        file = folder / 'G00' / 'SCSHDAT.BIN'
        file.write_bytes(made_album(0x04000202, {}))
        s = ps.SaveFolder(str(folder))
        s.album = pp.PhotoAlbum(s.photo_file())
        s.album.add([self.jpg], 'Add a.png to the album')
        s.note_commit('p')
        self.assertEqual((s.edited, s.history(), s.pending_changes()), (True, ['Add a.png to the album'], ['Add a.png to the album']))
        self.assertEqual(s.undo(), ('p', 'Add a.png to the album'))
        self.assertFalse(s.edited)
        self.assertEqual(s.redo(), ('p', 'Add a.png to the album'))      # also when the album is empty
        s.write(in_place=True, backup_root=str(self.dir / 'backups'))
        self.assertEqual(pp.PhotoAlbum(str(file)).photos, [self.jpg])
        with self.assertRaises(ValueError):                              # the file is another one now
            s.write(in_place=True, backup_root=str(self.dir / 'backups'))


if __name__ == '__main__':
    unittest.main()
