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
                    extra = set(re.findall(r'\{\d+\}', dst)) - set(re.findall(r'\{\d+\}', src))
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

    def test_names_and_paths_stay(self):
        i18n.set_language('zh-Hans')
        self.assertEqual(i18n.tr(i18n.Raw('Water')), 'Water')
        for path in (r'C:\Save\Bag', '/home/Bag/Save', '%APPDATA%\\Bag'):
            self.assertEqual(i18n.tr(path), path)

    def test_search_finds_both_names(self):
        i18n.set_language('zh-Hant')
        self.assertIn('mew', i18n.hay('Mew'))
        self.assertIn('夢幻', i18n.hay('Mew'))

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
