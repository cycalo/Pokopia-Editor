"""The editor's languages: complete files, matching placeholders, and texts that must come out right.

    python -m unittest tests.test_translations -v
"""
import glob
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import check_translations as ct  # noqa: E402
from gui import i18n  # noqa: E402

CODES = [os.path.basename(f)[:-5] for f in glob.glob(os.path.join(ROOT, 'data', 'lang', '*.json'))]


class TranslationTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language('en')

    def test_nothing_is_missing(self):
        for code in CODES:
            self.assertEqual(ct.missing(code), {}, code)

    def test_placeholders_exist_in_the_english_text(self):
        for code in CODES:
            for src, dst in ct.load(os.path.join(ct.LANG, code + '.json'))['strings'].items():
                if src != 'date':
                    extra = set(re.findall(r'\{\d+\}', re.sub(r'\{(\d+)\|[^{}]*\}', r'{\1}', dst))) - set(re.findall(r'\{\d+\}', src))
                    self.assertFalse(extra, f'{code}: {src}')

    def test_english_is_untouched(self):
        i18n.set_language('en')
        self.assertEqual(i18n.tr('3 unsaved edits'), '3 unsaved edits')
        self.assertEqual(i18n.hay('Oak Log'), 'oak log')

    def test_unknown_language_is_english(self):
        i18n.set_language('xx')
        self.assertEqual(i18n.LANG, 'en')

    def test_chinese(self):
        i18n.set_language('zh-Hans')
        for src, want in {
            'Photos': '照片', '  Photos': '  照片', 'PHOTOS': '照片',
            '1 unsaved edit': '1 处未保存的修改', '3 unsaved edits': '3 处未保存的修改',
            'Undone: Learn Surf': '已撤销：学会冲浪',
            'Paint 3 slots red': '将3 个格子涂成红色',
            'Mew: friendship 0 -> 100': '梦幻：友好度 0 -> 100',
            'Quest 195 (Wanted: Shower!): Not started -> Done': '任务 195（摆放花洒吧！）：未开始 -> 已完成',
            'Make a resort meal prep habitat!': i18n._exact['Make a resort meal prep habitat!'],
            '19 objects · 76 blocks': '19 个物体 · 76 个方块',
            '05 Dec 2026, 12:30': '2026-12-05 12:30',
        }.items():
            self.assertEqual(i18n.tr(src), want, src)
        self.assertEqual(i18n.tr('Back', 'button'), '上一步')
        self.assertEqual(i18n.tr('Back'), '背部')

    def test_plural_forms(self):
        for code, want in {
            'es': {'1 unsaved edit': '1 cambio sin guardar', '3 unsaved edits': '3 cambios sin guardar'},
            'fr': {'0 blocks': '0 bloc', '1 block': '1 bloc', '1,234 blocks': '1,234 blocs'},
            'ru': {'1 block': '1 блок', '3 blocks': '3 блока', '11 blocks': '11 блоков', '21 blocks': '21 блок',
                   '1,112 blocks': '1,112 блоков'},
            'ja': {'3 unsaved edits': '未保存の変更 3 件'},
        }.items():
            i18n.set_language(code)
            for src, text in want.items():
                self.assertEqual(i18n.tr(src), text, code)

    def test_plural_forms_are_complete(self):
        for code in CODES:
            forms = {'ru': 3}.get(code, 2)
            for src, dst in ct.load(os.path.join(ct.LANG, code + '.json'))['strings'].items():
                for number, words in re.findall(r'\{(\d+)\|([^{}]*)\}', dst):
                    self.assertIn('{%s}' % number, src, f'{code}: {src}')
                    self.assertEqual(len(words.split('|')), forms, f'{code}: {src}')

    def test_a_translation_is_not_translated_again(self):
        i18n.set_language('es')
        text = i18n.tr('netting')
        self.assertEqual(i18n.tr(i18n.tr('3 blocks')), '3 bloques')
        self.assertEqual(i18n.tr('BAG'), 'BOLSA')
        self.assertNotEqual(text, 'netting')

    def test_names_and_paths_stay(self):
        i18n.set_language('zh-Hans')
        self.assertEqual(i18n.tr(i18n.Raw('Water')), 'Water')
        for path in (r'C:\Save\Bag', '/home/Bag/Save', '%APPDATA%\\Bag'):
            self.assertEqual(i18n.tr(path), path)

    def test_search_finds_both_names(self):
        i18n.set_language('zh-Hant')
        self.assertIn('mew', i18n.hay('Mew'))
        self.assertIn('夢幻', i18n.hay('Mew'))

    def test_map_hints(self):
        """Every hint the Island Map can put together, in every tool, brush and view."""
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        try:
            from gui.pages import map as m
        except ImportError:
            self.skipTest('PySide6 is not installed')
        from itertools import product
        from types import SimpleNamespace
        hints = set()
        page = SimpleNamespace(hint=SimpleNamespace(setText=hints.add, adjustSize=lambda: None), view_y=9, flatten_y=9,
                               place_floating=lambda: None)
        page.shape = lambda: page.sh
        for name in ('carry_hint', 'height_line', 'update_hint', 'update_hint3d'):
            setattr(page, name, getattr(m.MapPage, name).__get__(page))
        for (page.tool, page.mode3d, page.repaint, page.view_mode, page.sh, page.op3d, page.dye_only, page.height_mode,
             page.paste_bp, carry) in product([t[0] for t in m.TOOLS], (0, 1), (0, 1), ('all', 'layer'),
                                              ('square', 'box', 'fill'), ('put', 'erase', 'paint'), (0, 1),
                                              ('raise', 'lower', 'flatten'), (0, 1), (None, 'copy', 'move')):
            page.drag = {'carry': carry} if carry else None
            page.update_hint()
        self.assertGreater(len(hints), 80)
        for code in CODES:
            i18n.set_language(code)
            left = {part for h in hints for part in h.split('  ·  ') if part in i18n.tr(h).split('  ·  ')}
            self.assertEqual(left, set(), code)

    def test_qt_classes_translate(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        try:
            from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QLabel, QListWidgetItem, QMenu,
                                           QPushButton, QTreeWidgetItem)
        except ImportError:
            self.skipTest('PySide6 is not installed')
        app = QApplication.instance() or QApplication([])
        i18n.set_language('zh-Hans')
        self.assertEqual(QLabel('Photos').text(), '照片')
        b = QPushButton('Save')
        b.setText('Undo')
        b.setToolTip('Redo')
        self.assertEqual((b.text(), b.toolTip()), ('撤销', '重做'))
        self.assertEqual(QCheckBox('Undo').text(), '撤销')
        c = QComboBox()
        c.addItem('Photos', 'Photos')
        self.assertEqual((c.itemText(0), c.itemData(0)), ('照片', 'Photos'))     # what the program reads stays
        self.assertEqual(QListWidgetItem('Photos').text(), '照片')
        self.assertEqual(QTreeWidgetItem(['Photos', 'Undo']).text(1), '撤销')
        menu = QMenu()
        self.assertEqual(menu.addAction('Photos').text(), '照片')
        i18n.set_language('en')
        self.assertEqual(QLabel('Photos').text(), 'Photos')
        del app


if __name__ == '__main__':
    unittest.main()
