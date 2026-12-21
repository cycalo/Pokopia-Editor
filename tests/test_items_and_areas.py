"""Item paint, same-name items, exact areas and blueprint copies: the parts that need no save and no window.

    python -m unittest tests.test_items_and_areas -v
"""
import unittest

import pokopia_blueprint as pbp
import pokopia_extras as px
import pokopia_island as pi
import pokopia_items as pit
import pokopia_save as ps


def variation(item):
    px.map_part(0)
    return min(v for v, t in px._MAP_PARTS.items() if t[1] == item)


class PaintTests(unittest.TestCase):
    def test_bits_as_in_real_saves(self):
        # an arched barrier, a protruding wall and a tiled roof painted all over in the game
        self.assertEqual(pi.unpack_paint(0x18c06), (6, 6, 6))
        self.assertEqual(pi.unpack_paint(0x804), (4, 4, 0))
        self.assertEqual(pi.unpack_paint(0x180c), (12, 12, 0))

    def test_round_trip_keeps_other_flags(self):
        for paint in ((0, 0, 0), (18, 1, 18), (181, 29, 29)):
            self.assertEqual(pi.unpack_paint(pi.pack_paint(*paint)), paint)
        self.assertEqual(pi.pack_paint(181, 29, 29) & ~pi.PAINT_MASK, 0)
        with self.assertRaises(pi.EditError):
            pi.pack_paint(182, 0, 0)

    def test_parts_and_their_areas(self):
        # seen in game: part 1 is the first mask area of a plain chair, the second of a resort chair, the third of a
        # luxury bed
        self.assertEqual([pi.paint_parts(i) for i in (1328, 1343, 1355, 1338)], [2, 3, 3, 0])
        self.assertEqual(pi.paint_areas(1328, (2, 3, 0)), (2, 3, 0))
        self.assertEqual(pi.paint_areas(1343, (2, 3, 4)), (3, 2, 4))
        self.assertEqual(pi.paint_areas(1355, (2, 3, 4)), (3, 4, 2))
        self.assertEqual(pit.paint_parts(1343), 3)


class NoteTests(unittest.TestCase):
    def test_same_name_items_are_told_apart(self):
        names = {}
        px.map_part(0)
        for i in {t[1] for t in px._MAP_PARTS.values() if t[1]}:
            name = ps.item_name(i)
            if name and not name.startswith('Item ') and not pit.copy_of(i):
                names.setdefault(name.lower(), []).append(i)
        for name, ids in names.items():
            if len(ids) > 1:
                self.assertEqual(len({pit.note(i) for i in ids}), len(ids), (name, [pit.note(i) for i in ids]))

    def test_trophies_are_copies(self):
        for first in (4400, 4500):
            self.assertEqual(pit.copies(first), tuple(range(first + 1, first + 100)))
            self.assertEqual(pit.copy_of(first + 7), first)
        self.assertIsNone(pit.copy_of(4400))
        self.assertEqual(pit.note(894), 'Grows into: orange adorable hedge')


class AreaTests(unittest.TestCase):
    def setUp(self):
        try:
            from gui import boxsel
        except ImportError:
            self.skipTest('needs PySide6')
        self.b = boxsel

    def test_inside(self):
        box = (0, 0, 0, 4, 4, 4)
        self.assertTrue(self.b.inside((1, 1, 1, 4, 2, 4), box, True))
        self.assertFalse(self.b.inside((3, 1, 1, 5, 2, 2), box, True))
        self.assertTrue(self.b.inside((3, 1, 1, 5, 2, 2), box, False))
        self.assertFalse(self.b.inside((5, 1, 1, 6, 2, 2), box, False))

    def test_dragging_a_handle(self):
        box, limits = (0, 0, 0, 9, 4, 9), (0, 0, 0, 20, 10, 20)
        hs = self.b.handles(box, 1.0)
        x, y, z, *_ = hs[0, 1]                                  # the east side
        ray = (x + .5, y + .5, z + 50), (0.0, 0.0, -1.0)
        self.assertEqual(self.b.pick_handle(ray, hs), (0, 1))
        d = self.b.Drag(box, (0, 1), ray, 1.0, limits)
        self.assertEqual(d.moved(((x + 4.6, y + .5, z + 50), (0.0, 0.0, -1.0))), (0, 0, 0, 13, 4, 9))
        self.assertEqual(d.moved(((x + 90, y + .5, z + 50), (0.0, 0.0, -1.0)))[3], 20)       # the limit
        self.assertEqual(d.moved(((x - 90, y + .5, z + 50), (0.0, 0.0, -1.0)))[3], 0)        # not past the other side


class FakeIsland:
    """Two floors of a 4 x 1 wall with a neighbour's wall beside it, and one 2-wide object reaching out of the area."""
    name = 'Test'

    def __init__(self, var):
        o = pi.PlacedObject()
        o.handle, o.var, o.x, o.y, o.z, o.dir, o.kind, o.flags, o.extra = 1, var, 3, 5, 0, 0, 4, 0, 0
        o.item, o.w, o.h, o.dp = pi.part_size(var)
        o.box = pi.box_of(3, 0, 0, o.w, o.dp)
        self.by_handle = {1: o}

    def built_cells(self, x0, z0, x1, z1, y0=1, y1=127):
        return [(x, y, 0, 3) for x in range(0, 8) for y in (5, 6, 9, 10) if x0 <= x <= x1 and z0 <= 0 <= z1 and y0 <= y <= y1]

    def natural_ground(self, *_):
        return {(0, 0): 4}

    def own_cells(self, o):
        return {}


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.isl = FakeIsland(variation(1362))                  # office table: 2 blocks wide

    def test_heights(self):
        bp = pbp.capture(self.isl, [], box=(0, 0, 3, 0), ys=(9, 10))
        self.assertEqual({b[1] for b in bp.blocks}, {5, 6})
        self.assertEqual(len(bp.blocks), 8)

    def test_an_object_reaching_out_brings_no_blocks(self):
        bp = pbp.capture(self.isl, [1], box=(0, 0, 3, 0))
        self.assertEqual(bp.w, 5)
        self.assertEqual({b[0] for b in bp.blocks}, {0, 1, 2, 3})


if __name__ == '__main__':
    unittest.main()
