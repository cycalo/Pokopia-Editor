"""An exact box: from / to on each axis (X west-east, Y height, Z north-south), typed, dragged on a slider, or by the
handles on its sides in 3D. Shared by the map's area selection (gui/pages/map.py) and the blueprint window
(gui/bpclean.py). A box is (x0, y0, z0, x1, y1, z1) in blocks, both ends included.
"""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QGridLayout, QLabel, QSpinBox, QWidget

from gui import theme as T
from gui import widgets as W

AXES = 'XYZ'
COLORS = ((232, 84, 84), (96, 200, 110), (92, 150, 245))       # X red, Y green, Z blue, as in most 3D programs
TIPS = ('West to east', 'Bottom to top', 'North to south')


# ---------------------------------------------------------------------------------------------------- handles in 3D
def handles(box, size):
    """{(axis, end): (x, y, z, w, h, d)}: a small cube in front of the middle of each side of a box."""
    lo, hi = box[:3], [v + 1 for v in box[3:]]
    mid = [(a + b) / 2 for a, b in zip(lo, hi)]
    out = {}
    for a in range(3):
        for end in (0, 1):
            c = list(mid)
            c[a] = lo[a] - size * 0.75 if end == 0 else hi[a] + size * 0.75
            out[a, end] = (c[0] - size / 2, c[1] - size / 2, c[2] - size / 2, size, size, size)
    return out


def handle_size(cam_dist):
    """Handles keep about the same size on screen."""
    return max(0.35, min(6.0, cam_dist * 0.02))


def pick_handle(ray, hs):
    """Key of the nearest handle a ray (origin, unit direction) meets, or None. A handle is a bit easier to hit than it
    looks."""
    from gui.mesh3d import _ray_box
    best = None
    for k, (x, y, z, w, h, d) in hs.items():
        g = w * 0.25
        t = _ray_box(ray[0], ray[1], (x - g, y - g, z - g), (x + w + g, y + h + g, z + d + g))
        if t is not None and (best is None or t < best[0]):
            best = (t, k)
    return best[1] if best else None


def along(ray, p, axis):
    """Where on the line through p along an axis a ray comes closest: the coordinate on that axis, None if the ray
    runs along the line."""
    o, d = ray
    w = [o[i] - p[i] for i in range(3)]
    b = d[axis]
    den = 1 - b * b
    if den < 1e-3:
        return None
    return p[axis] + (w[axis] - b * sum(d[i] * w[i] for i in range(3))) / den


class Drag:
    """A handle being dragged: moved(ray) gives the new box."""

    def __init__(self, box, key, ray, size, limits):
        self.box, self.key, self.limits = tuple(box), key, limits
        x, y, z, w, h, d = handles(box, size)[key]
        self.p = (x + w / 2, y + h / 2, z + d / 2)
        self.start = along(ray, self.p, key[0])

    def moved(self, ray):
        axis, end = self.key
        at = along(ray, self.p, axis) if ray else None
        if at is None or self.start is None:
            return None
        i = axis + 3 * end
        v = self.box[i] + round(at - self.start)
        b = list(self.box)
        b[i] = min(max(v, self.limits[axis]), b[axis + 3]) if end == 0 else max(min(v, self.limits[axis + 3]), b[axis])
        return tuple(b)


def handle_previews(box, size, hot, add):
    """Draw the handles with the previews' add(x0, y0, z0, x1, y1, z1, colour, fill alpha, edge alpha)."""
    for k, (x, y, z, w, h, d) in handles(box, size).items():
        c = COLORS[k[0]]
        if k == hot:
            c = tuple(min(255, int(v + (255 - v) * 0.5)) for v in c)
        add(x, y, z, x + w, y + h, z + d, c, 235, 255)


# ---------------------------------------------------------------------------------------------------- the panel
class RangeSlider(QWidget):
    """A slider with two ends."""
    changed = Signal(int, int)

    def __init__(self, color):
        super().__init__()
        self.lo, self.hi, self.a, self.b = 0, 1, 0, 1
        self.color, self._grab = QColor(*color), None
        self.setFixedHeight(22)
        self.setMinimumWidth(80)
        self.setCursor(Qt.PointingHandCursor)

    def set(self, lo, hi, a, b):
        self.lo, self.hi, self.a, self.b = lo, max(hi, lo), a, b
        self.update()

    def _x(self, v):
        return 8 + (self.width() - 16) * (v - self.lo) / max(1, self.hi + 1 - self.lo)

    def _v(self, x):
        return (x - 8) / max(1, self.width() - 16) * (self.hi + 1 - self.lo) + self.lo

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        y = self.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T.P['line2']))
        p.drawRoundedRect(QRectF(8, y - 2, self.width() - 16, 4), 2, 2)
        xa, xb = self._x(self.a), self._x(self.b + 1)
        c = self.color if self.isEnabled() else QColor(T.P['faint'])
        p.setBrush(c)
        p.drawRoundedRect(QRectF(xa, y - 2.5, max(1, xb - xa), 5), 2, 2)
        p.setPen(QPen(QColor(T.P['card']), 1.5))
        for x in (xa, xb):
            p.drawEllipse(QRectF(x - 7, y - 7, 14, 14))
        p.end()

    def mousePressEvent(self, e):
        x = e.position().x()
        xa, xb = self._x(self.a), self._x(self.b + 1)
        if xa + 8 < x < xb - 8:
            self._grab = ('both', self._v(x), self.a, self.b)       # the middle moves the whole range
        else:
            self._grab = ('a' if abs(x - xa) <= abs(x - xb) else 'b',)
            self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if not self._grab:
            return
        v = self._v(e.position().x())
        a, b = self.a, self.b
        if self._grab[0] == 'a':
            a = min(max(self.lo, round(v)), b)
        elif self._grab[0] == 'b':
            b = max(min(self.hi, round(v) - 1), a)
        else:
            _, v0, a0, b0 = self._grab
            k = max(self.lo - a0, min(self.hi - b0, round(v - v0)))
            a, b = a0 + k, b0 + k
        if (a, b) != (self.a, self.b):
            self.a, self.b = a, b
            self.update()
            self.changed.emit(a, b)

    def mouseReleaseEvent(self, e):
        self._grab = None


class RangePanel(QWidget):
    """Rows X, Y, Z with from and to (and a slider between them), and how many blocks that is."""
    changed = Signal(tuple)

    def __init__(self, sliders=False, offset=(0, 0, 0)):
        """offset: added to the numbers shown on each axis (a blueprint counts its columns from 1)."""
        super().__init__()
        self.box, self.limits, self._quiet, self.offset = None, None, False, offset
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(4)
        self.rows = []
        for a in range(3):
            name = QLabel(AXES[a])
            name.setStyleSheet(f'color: rgb{COLORS[a]}; font-weight: 700;')
            name.setToolTip(TIPS[a])
            lo, hi = QSpinBox(), QSpinBox()
            for s, tip in ((lo, 'from'), (hi, 'to')):
                s.setToolTip(f'{AXES[a]} {tip}  ({TIPS[a].lower()})')
                s.setKeyboardTracking(False)
                s.setMinimumWidth(58)
                s.setMaximumWidth(84 if sliders else 110)
                s.valueChanged.connect(lambda _=0, a=a: self._typed(a))
            slider = RangeSlider(COLORS[a]) if sliders else None
            n = W.label('', 'small')
            n.setMinimumWidth(26)
            n.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            n.setToolTip('Blocks')
            g.addWidget(name, a, 0)
            g.addWidget(lo, a, 1)
            if slider:
                slider.changed.connect(lambda x, y, a=a: self._slid(a, x, y))
                g.addWidget(slider, a, 2)
            else:
                g.addWidget(W.label('to', 'small'), a, 2, Qt.AlignCenter)
            g.addWidget(hi, a, 3)
            g.addWidget(n, a, 4)
            self.rows.append((lo, slider, hi, n))
        g.setColumnStretch(2 if sliders else 1, 1)
        if not sliders:
            g.setColumnStretch(3, 1)

    def set(self, box, limits):
        """Show a box; limits is the biggest one possible. Does not emit changed."""
        self.box, self.limits = tuple(box), tuple(limits)
        self._quiet = True
        for a, (lo, slider, hi, n) in enumerate(self.rows):
            for s, v in ((lo, box[a]), (hi, box[a + 3])):
                s.setRange(limits[a] + self.offset[a], limits[a + 3] + self.offset[a])
                s.setValue(v + self.offset[a])
            if slider:
                slider.set(limits[a], limits[a + 3], box[a], box[a + 3])
            n.setText(f'{box[a + 3] - box[a] + 1:,}')
        self._quiet = False

    def _typed(self, a):
        if self._quiet or self.box is None:
            return
        lo, _, hi, _ = self.rows[a]
        x, y = lo.value() - self.offset[a], hi.value() - self.offset[a]
        if x > y:                           # one end typed past the other takes it along
            x, y = (x, x) if x != self.box[a] else (y, y)
        self._emit(a, x, y)

    def _slid(self, a, x, y):
        self._emit(a, x, y)

    def _emit(self, a, x, y):
        b = list(self.box)
        b[a], b[a + 3] = x, y
        self.set(b, self.limits)
        self.changed.emit(tuple(b))


def inside(part, box, whole):
    """True if part (x0, y0, z0, x1, y1, z1) is in the box: all of it (whole), or any of it."""
    if whole:
        return all(box[i] <= part[i] and part[i + 3] <= box[i + 3] for i in range(3))
    return all(part[i] <= box[i + 3] and box[i] <= part[i + 3] for i in range(3))
