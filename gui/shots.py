"""--screenshot DIR: show every page, wait for background work, save a PNG of the window, then the Island Map's 3D view
once its game models are ready (3d_view.png, and 3d_models.txt saying what the models did), quit.

Used to check the UI. Settings are not written in this mode.
"""
import os
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

from gui import theme as T


def run_screenshots(win, outdir):
    os.makedirs(outdir, exist_ok=True)
    names = list(win.pages)

    def prep(name):
        p = win.pages[name]
        if name == 'Bag':
            p.browser.q.setText('berry')
            p.grid.sel = {0}
            p.grid.changed()
        elif name == 'Item Catalog':
            p.cats.setCurrentRow(6)
        elif name == 'Residents':
            if p.model.rows:
                p.tv.selectRow(0)
        elif name == 'Backups':
            p.compare_b00()
        elif name == 'Advanced':
            p.gate.toggle.setChecked(True)
        elif name == 'Quests':
            p.gate.toggle.setChecked(True)
            rows = [i for i in range(p.list.count()) if p.list.item(i).flags() & Qt.ItemIsSelectable]
            if rows:
                p.list.setCurrentRow(rows[0])

    def busy(name):
        if name == 'Island Map':
            return win.pages['Island Map'].data is None and bool(win.pages['Island Map'].loading or not win.map_cache)
        if name in ('Photos', 'Overview'):
            return win.album_state == 'loading'
        return False

    def step(i, waited=0):
        if i >= len(names):
            return view3d()
        name = names[i]
        name = names[i]
        if waited == 0:
            win.show_page(name)
            prep(name)
        if busy(name) and waited < 150:
            return QTimer.singleShot(200, lambda: step(i, waited + 1))
        QTimer.singleShot(700, lambda: grab(i))

    def grab(i):
        QApplication.processEvents()
        fn = f'{i + 1:02}_{names[i].replace(" & ", "_").replace(" ", "_")}_{T.NAME}.png'
        win.grab().save(os.path.join(outdir, fn))
        step(i + 1)

    def view3d(waited=0):
        page = win.pages.get('Island Map')
        if page is None or page.view_data is None:
            return QApplication.instance().quit()
        if waited == 0:
            win.show_page('Island Map')
            page.toggle_3d(True)
        v, gm = page.view3d, page.game_models
        if v is None:
            return QApplication.instance().quit()
        if (v.loading or gm.state in ('idle', 'building', 'loading') or (gm.state == 'ready' and v._lib is None))                 and waited < 900:
            return QTimer.singleShot(200, lambda: view3d(waited + 1))
        QTimer.singleShot(1500, finish3d)

    def finish3d():
        page = win.pages['Island Map']
        page.view3d.grabFramebuffer().save(os.path.join(outdir, '3d_view.png'))
        win.grab().save(os.path.join(outdir, '3d_window.png'))
        from gui import models3d as md
        with open(os.path.join(outdir, '3d_models.txt'), 'w', encoding='utf-8') as f:
            for line in (f'state: {page.game_models.state}', f'text: {page.game_models.text}',
                         f'folder: {md.models_dir()}', f'models on GPU: {page.view3d._lib is not None}',
                         f'model draws: {len(page.view3d._model_draws)}'):
                f.write(line + '\n')
        QApplication.instance().quit()

    QTimer.singleShot(900, lambda: step(0))
