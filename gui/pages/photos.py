import io

from PySide6.QtCore import QAbstractListModel, QModelIndex, QRectF, QSize, Qt
from PySide6.QtGui import QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFileDialog, QHBoxLayout, QListView, QMessageBox, QSizePolicy,
                               QStyle, QStyledItemDelegate, QWidget)

import pokopia_photos as pp
from gui import theme as T
from gui import widgets as W
from gui.pages.base import Page

THUMB = (240, 135)


def thumb(jpg):
    im = pp.Image.open(io.BytesIO(jpg), formats=pp.JPEG)
    im.draft('RGB', (THUMB[0] * 2, THUMB[1] * 2))
    return im.convert('RGB').resize(THUMB, pp.Image.LANCZOS)


def pil_to_pixmap(im):
    im = im.convert('RGB')
    q = QImage(im.tobytes('raw', 'RGB'), im.width, im.height, im.width * 3, QImage.Format_RGB888).copy()
    return QPixmap.fromImage(q)


class ThumbModel(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.pms = []

    def set(self, pms):
        self.beginResetModel()
        self.pms = pms
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.pms)

    def data(self, idx, role=Qt.DisplayRole):
        if role == Qt.DecorationRole:
            return self.pms[idx.row()]
        if role == Qt.ToolTipRole:
            return f'Photo {idx.row() + 1}'
        return None


class ThumbDelegate(QStyledItemDelegate):
    def sizeHint(self, opt, idx):
        return QSize(THUMB[0] + 14, THUMB[1] + 14)

    def paint(self, p, opt, idx):
        pm = idx.data(Qt.DecorationRole)
        r = QRectF(opt.rect).adjusted(7, 7, -7, -7)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        from PySide6.QtGui import QPainterPath
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        p.setClipPath(path)
        p.drawPixmap(r, pm, QRectF(pm.rect()))
        p.setClipping(False)
        sel = bool(opt.state & QStyle.State_Selected)
        hov = bool(opt.state & QStyle.State_MouseOver)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(T.c('accent') if sel else T.c('line2') if hov else T.c('line'), 3 if sel else 1))
        p.drawRoundedRect(r, 10, 10)
        p.restore()


class Viewer(QWidget):
    def __init__(self):
        super().__init__()
        self.pm = None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set(self, pm):
        self.pm = pm
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if not self.pm:
            return
        w, h = self.width(), self.height()
        s = min(w / self.pm.width(), h / self.pm.height())
        tw, th = self.pm.width() * s, self.pm.height() * s
        r = QRectF((w - tw) / 2, (h - th) / 2, tw, th)
        from PySide6.QtGui import QPainterPath
        path = QPainterPath()
        path.addRoundedRect(r, 12, 12)
        p.setClipPath(path)
        p.drawPixmap(r, self.pm, QRectF(self.pm.rect()))


class PhotosPage(Page):
    title, nav, glyph = 'Photos', 'Photos', T.G['camera']
    subtitle = 'The in-game photo album'

    def build(self):
        self.full, self.shown = {}, []      # big pictures by photo; the photos in the list
        self.setAcceptDrops(True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        left = W.Card('Album', '', T.G['photo'], padding=12)
        self.album_card = left
        self.model = ThumbModel()
        self.list = QListView()
        self.list.setModel(self.model)
        self.list.setItemDelegate(ThumbDelegate())
        self.list.setViewMode(QListView.ListMode)
        self.list.setMouseTracking(True)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.selectionModel().currentChanged.connect(lambda idx, _: self.show(idx.row()))
        left.body.addWidget(self.list, 1)
        self.b_add = W.button('Add pictures…', T.G['add'], self.pick, accent=True, tip='Put your own pictures into the in-game album')
        left.body.addWidget(self.b_add)
        left.setFixedWidth(THUMB[0] + 60)
        lay.addWidget(left)
        right = W.Card(padding=14)
        head = QHBoxLayout()
        self.pos_lbl = W.label('', 'h3')
        head.addWidget(self.pos_lbl)
        head.addStretch(1)
        self.b_prev = W.button('', T.G['back'], lambda: self.step(-1), tip='Previous (←)')
        self.b_next = W.button('', T.G['next'], lambda: self.step(1), tip='Next (→)')
        head.addWidget(self.b_prev)
        head.addWidget(self.b_next)
        head.addSpacing(8)
        head.addWidget(W.button('Export this photo…', T.G['export'], lambda: self.export([self.cur()])))
        head.addWidget(W.button('Export all…', T.G['export'], lambda: self.export(None)))
        right.body.addLayout(head)
        self.viewer = Viewer()
        right.body.addWidget(self.viewer, 1)
        self.note = W.bullets(['Drop pictures here to add them', 'In the game, inspect a photo frame or television to show them',
                               'Exports are the original 1920 × 1080 JPEG files, not re-compressed.'], 'small')
        right.body.addWidget(self.note)
        self.empty = W.EmptyState(T.G['camera'], 'No photos', '')
        right.body.addWidget(self.empty, 1)
        lay.addWidget(right, 1)

    def save_changed(self):
        self.full, self.shown = {}, []
        self.model.set([])

    def cur(self):
        idx = self.list.currentIndex()
        return idx.row() if idx.isValid() else None

    def refresh(self):
        app = self.app
        if app.album is None:
            self.model.set([])
            self.shown = []
            self.b_add.setEnabled(False)
            msg = {'loading': 'Reading the photo album…', 'none': 'This save has no photo file.'}.get(app.album_state, app.album_state)
            self.album_card.set_subtitle(msg)
            self.empty.text.setText(msg)
            self.empty.show()
            self.viewer.hide()
            self.pos_lbl.setText('')
            return
        n = len(app.album)
        room = app.album.room
        self.album_card.set_subtitle(f'{n} photo{"s" if n != 1 else ""}')
        self.album_card.setToolTip('' if room is None else f'Room for {room} more')
        self.b_add.setEnabled(bool(room))
        if self.shown != app.album.items:
            at = self.cur()
            for p in app.album.items:
                p.thumb = p.thumb or thumb(p.jpg)
            self.shown = list(app.album.items)
            self.model.set([pil_to_pixmap(p.thumb) for p in self.shown])
            if at is not None and n:
                self.list.setCurrentIndex(self.model.index(min(at, n - 1)))
        self.empty.setVisible(n == 0)
        self.viewer.setVisible(n > 0)
        if n == 0:
            self.empty.text.setText('The album is empty.')
        elif self.cur() is None:
            self.list.setCurrentIndex(self.model.index(0))
        else:
            self.show(self.cur())

    def show(self, i):
        a = self.app.album
        if a is None or i is None or not 0 <= i < len(a):
            return
        p = a.items[i]
        if p not in self.full:
            self.full[p] = pil_to_pixmap(a.image(i))
        self.viewer.set(self.full[p])
        self.pos_lbl.setText(f'Photo {i + 1} of {len(a)}')
        self.b_prev.setEnabled(i > 0)
        self.b_next.setEnabled(i < len(a) - 1)

    def step(self, d):
        i = self.cur()
        if i is not None and 0 <= i + d < self.model.rowCount():
            self.list.setCurrentIndex(self.model.index(i + d))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Left:
            self.step(-1)
        elif e.key() == Qt.Key_Right:
            self.step(1)
        else:
            super().keyPressEvent(e)

    def export(self, which):
        a = self.app.album
        if a is None or not len(a) or (which is not None and which[0] is None):
            return
        d = QFileDialog.getExistingDirectory(self, 'Folder to export photos into')
        if d:
            files = a.export(d, which)
            self.app.toast(f'{len(files)} photo{"s" if len(files) != 1 else ""} exported to {d}')

    # ---------- the player's own pictures ----------
    def pick(self):
        files, _ = QFileDialog.getOpenFileNames(self, 'Pictures to add to the album', '',
                                                f'Pictures ({" ".join("*" + x for x in pp.PICTURES)})')
        self.add(files)

    @staticmethod
    def _dropped(e):
        return [u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith(pp.PICTURES)]

    def dragEnterEvent(self, e):
        if self.b_add.isEnabled() and self._dropped(e):
            e.acceptProposedAction()

    def dropEvent(self, e):
        e.acceptProposedAction()
        self.add(self._dropped(e))

    def add(self, files):
        a = self.app.album
        if a is None or not files:
            return
        if len(files) > (a.room or 0):
            return self.app.toast(f'The album has room for {a.room} more', 'err')
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ims = [pp.open_picture(f) for f in files]
        except ValueError as ex:
            return self.app.toast(str(ex), 'err')
        finally:
            QApplication.restoreOverrideCursor()
        crop = True
        if not all(pp.is_wide(im) for im in ims):
            crop = self.ask_shape()
            if crop is None:
                return
        label = a.label(files)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            a.add([pp.to_photo(im, crop) for im in ims], label)
        except ValueError as ex:
            return self.app.toast(str(ex), 'err')
        finally:
            QApplication.restoreOverrideCursor()
        self.app.save.note_commit('p')
        self.app.data_changed()
        self.list.setCurrentIndex(self.model.index(len(a) - 1))
        self.app.toast(label, 'info')

    def ask_shape(self):
        """True to cut, False for borders, None to stop."""
        box = QMessageBox(QMessageBox.Question, 'Add pictures', 'Photos in the game are wide (16:9). How should pictures '
                          'of another shape fit?', QMessageBox.Cancel, self)
        cut = box.addButton('Crop to fill', QMessageBox.AcceptRole)
        pad = box.addButton('Black borders', QMessageBox.AcceptRole)
        box.setDefaultButton(cut)
        box.exec()
        return {cut: True, pad: False}.get(box.clickedButton())
