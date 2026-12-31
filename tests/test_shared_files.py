"""Files that come from other people (blueprints, layouts, saves, pictures) must not do harm: load files through their
names, fill the memory, start other programs or leave an island half changed.
Run: python -m unittest tests.test_shared_files -v"""
import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pokopia_blueprint as pb
import pokopia_extras as px
import pokopia_island as pi
import pokopia_photos as pp
import pokopia_save as ps

BASE = dict(kind='pokopia-blueprint', format=1, name='House', source='Isle', w=2, d=2, blocks=[[0, 1, 0, 5]],
            objects=[dict(var=100, item=1, x=0, y=1, z=0, dir=0, kind=4, flags=0, extra=0, cells=[])])


def zeros(megabytes):
    c = zlib.compressobj(9)
    return b''.join(c.compress(bytes(1 << 20)) for _ in range(megabytes)) + c.flush()


class Blueprints(unittest.TestCase):
    def test_a_sound_one_stays_the_same(self):
        bp = pb.Blueprint.from_dict(BASE)
        self.assertEqual((bp.name, bp.source, len(bp.objects), len(bp.blocks)), ('House', 'Isle', 1, 1))
        self.assertEqual(pb.Blueprint.from_dict(bp.to_dict()).to_dict(), bp.to_dict())

    def test_names_hold_no_tags(self):
        bp = pb.Blueprint.from_dict({**BASE, 'name': '<img src="//host/a">\nHut', 'source': '<b>x', 'created': '<i>'})
        self.assertFalse(set('<>\n') & set(bp.name + bp.source + bp.created))
        self.assertIn('Hut', bp.name)

    def test_damaged_ones_are_refused(self):
        thing = BASE['objects'][0]
        for bad in ({'w': float('inf')}, {'w': None}, {'blocks': [1]}, {'objects': [5]}, {'objects': 5},
                    *({'objects': [{**thing, k: v}]} for k, v in
                      (('kind', 16), ('flags', -1), ('extra', 1 << 32), ('x', 10 ** 9), ('z', -99), ('item', 1 << 16)))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pb.Blueprint.from_dict({**BASE, **bad})

    def test_one_bad_file_does_not_hide_the_others(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, POKOPIA_BLUEPRINTS=d):
            for name, text in (('good', json.dumps(BASE)), ('deep', '[' * 200000), ('inf', json.dumps({**BASE, 'w': float('inf')}))):
                with open(os.path.join(d, name + '.json'), 'w') as f:
                    f.write(text)
            self.assertEqual([b.name for b in pb.list_saved()], ['House'])


class Unpacking(unittest.TestCase):
    def test_stops_at_the_expected_size(self):
        with self.assertRaises(ps.FormatError):
            ps.unpack(zeros(8), 1 << 20)
        self.assertEqual(ps.unpack(zeros(1), 1 << 20), bytes(1 << 20))

    def test_cut_off_or_not_zlib(self):
        for blob in (zeros(1)[:-6], b'nonsense', b''):
            with self.assertRaises(ps.FormatError):
                ps.unpack(blob, 1 << 20)

    def test_island_and_album_use_it(self):
        head = bytearray(pi.HEADER)
        body = zeros(1)
        struct.pack_into('<II', head, 0, ps.MAGIC, next(iter(pi.LAYOUTS)))
        struct.pack_into('<I', head, 0x10, len(head) + len(body))
        with patch.object(pi, 'DATA_SIZE', 1000), self.assertRaisesRegex(ps.FormatError, 'Decompressed size'):
            pi.decode(bytes(head) + body)
        head = bytearray(pp.HEADER)
        struct.pack_into('<II', head, 0, ps.MAGIC, 1)
        struct.pack_into('<I', head, 0x10, len(head) + len(body))
        with patch.object(pp, 'MOST', 1000), self.assertRaisesRegex(ps.FormatError, 'Decompressed size'):
            pp.unpack(bytes(head) + body)


@unittest.skipIf(pp.Image is None, 'needs Pillow')
class Pictures(unittest.TestCase):
    def test_postscript_is_refused_whatever_its_name(self):
        eps = b'%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 10 10\n%%EndComments\nshowpage\n%%EOF\n'
        with self.assertRaises(ValueError):
            pp.open_picture('holiday.png', eps)
        self.assertFalse(pp.PhotoAlbum._valid(eps))

    def test_every_offered_kind_opens(self):
        import io
        im = pp.Image.new('RGB', (32, 18), 'red')
        for kind in pp.FORMATS:
            f = io.BytesIO()
            im.save(f, kind)
            with self.subTest(kind=kind):
                self.assertEqual(pp.open_picture('a', f.getvalue()).size, (32, 18))
        f = io.BytesIO()                    # two pictures in one JPEG, as some phones write
        im.save(f, 'MPO', save_all=True, append_images=[im])
        self.assertEqual(pp.open_picture('a.jpg', f.getvalue()).size, (32, 18))


@unittest.skipUnless(sys.platform == 'win32', 'Windows only')
class Programs(unittest.TestCase):
    def test_tasklist_is_the_one_of_windows(self):
        self.assertTrue(os.path.isabs(px.TASKLIST) and os.path.isfile(px.TASKLIST))


try:
    from PySide6.QtWidgets import QApplication, QLabel, QWidget
except ImportError:
    QApplication = None


@unittest.skipIf(QApplication is None, 'needs Qt')
class Labels(unittest.TestCase):
    """A picture tag as text: 300 x 200 when the label loads it, one line high when it shows the text."""
    def test_text_from_files_is_not_html(self):
        from gui import widgets as W
        QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'a.png').replace('\\', '/')
            pp.Image.new('RGB', (300, 200)).save(path)
            text = f'<img src="{path}">'
            self.assertGreaterEqual(QLabel(text).sizeHint().height(), 200)      # Qt does load it by itself
            label = W.label('')
            label.setText(text)
            elided = W.ElidedLabel()
            elided.setText(text)
            host = QWidget()
            toast = W.Toast(host, text, 'info')
            for w in (W.label(text), label, elided, *toast.findChildren(QLabel)):
                self.assertLess(w.sizeHint().height(), 100)
        self.assertNotIn('<img', W.plain_tip(text))


if __name__ == '__main__':
    unittest.main()
