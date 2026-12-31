"""Languages of the window.

The program is written in English and stays English inside: names, undo labels and error messages are English strings.
They are translated at the last moment, when a widget or a painter gets a text to show. `install()` puts that step
into the Qt classes; with English chosen it does nothing.

data/lang/<code>.json        {"name": "...", "strings": {"English": "translation"}}
data/lang/names/<code>.json  {"English": "name in the game"}: items, Pokémon, habitats..., from the game's own text
                             (tools/extract_language_names.py)

A string may hold placeholders, `{0} unsaved edit{1}`: they match any text, and what they matched is translated too.
Leave out or reorder them in the translation as needed (the {1} above is the plural s); `{0|cambio|cambios}` picks the
form that goes with the number {0}. A new language is a new file:
it shows up in the header's language menu by itself. `tools/check_translations.py` lists what a file still misses.
"""
import html
import json
import os
import re
import sys

LANG_DIR = os.path.join(getattr(sys, '_MEIPASS', None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        'data', 'lang')
ENGLISH = 'en'
# code: (Qt's own translations for Yes / No / Cancel..., font families for its letters)
QT = {'zh-Hans': ('zh_CN', ('Microsoft YaHei UI', 'PingFang SC', 'Noto Sans CJK SC', 'WenQuanYi Micro Hei')),
      'zh-Hant': ('zh_TW', ('Microsoft JhengHei UI', 'PingFang TC', 'Noto Sans CJK TC', 'WenQuanYi Micro Hei')),
      'ja': ('ja', ('Yu Gothic UI', 'Meiryo UI', 'Hiragino Sans', 'Noto Sans CJK JP')),
      'ko': ('ko', ('Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans CJK KR')), 'pt': ('pt_BR', ())}
# which of a text's plural forms goes with a number, "{0} {0|bloque|bloques}"; the others: 1, or not
PLURAL = {'fr': lambda n: n >= 2, 'pt': lambda n: n >= 2,
          'ru': lambda n: 2 if n % 1 or n % 10 not in (1, 2, 3, 4) or n % 100 in (11, 12, 13, 14) else n % 10 != 1}

LANG = ENGLISH
_exact, _lower, _templates, _cache = {}, {}, [], {}
_shown = set()       # translations handed out: a widget may hand them in again, and they are not English
_misses = None      # a set while a test collects texts that have no translation
_translator = None
_installed = False


class Raw(str):
    """A text that is never translated, such as the player's name."""


def available():
    """[(code, name in that language)], English first."""
    out = []
    try:
        files = sorted(f for f in os.listdir(LANG_DIR) if f.endswith('.json'))
    except OSError:
        files = []
    for f in files:
        try:
            with open(os.path.join(LANG_DIR, f), encoding='utf-8') as fh:
                out.append((f[:-5], json.load(fh)['name']))
        except (OSError, ValueError, KeyError):
            continue
    return [(ENGLISH, 'English')] + out


def system_language():
    """The language to start with the first time: the system's, if the editor has it."""
    from PySide6.QtCore import QLocale
    have = {code for code, _ in available()}
    for tag in QLocale.system().uiLanguages():
        t = tag.replace('_', '-')
        if t.lower().startswith('zh'):
            t = 'zh-Hant' if re.search(r'hant|-tw|-hk|-mo', t, re.I) else 'zh-Hans'
        for code in (t, t.split('-')[0]):
            if code in have:
                return code
    return ENGLISH


def _read(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _hint_parts(strings):
    """The parts of hints such as "Click: place  ·  R: turn", as the map puts hints together from several texts."""
    out = {}
    for src, dst in strings.items():
        a, b = (re.sub(r'^·\s+|\s+·$', '', s).split('  ·  ') for s in (src, dst))
        if '·' in src and len(a) == len(b):
            for x, y in zip(a, b):
                if re.sub(r'\{\d+\}', '', x).strip():
                    out.setdefault(x, y)
    return out


def set_language(code, qt=True):
    """Load a language; an unknown one means English. Texts already on screen stay until the window is built again.
    qt=False: only tr() is needed (launcher/backend, which has no Qt)."""
    global LANG
    LANG = code if code in {c for c, _ in available()} else ENGLISH
    _exact.clear(), _lower.clear(), _templates.clear(), _cache.clear(), _shown.clear()
    if LANG != ENGLISH:
        strings = _read(os.path.join(LANG_DIR, LANG + '.json')).get('strings', {})
        _exact.update(_read(os.path.join(LANG_DIR, 'names', LANG + '.json')))
        for src, dst in {**_hint_parts(strings), **strings}.items():
            if not dst:
                continue
            if re.search(r'\{\d+\}', src):
                parts = re.split(r'\{\d+\}', src)
                keys = [int(n) for n in re.findall(r'\{(\d+)\}', src)]
                count = _COUNTED.search(src)
                rx = re.escape(parts[0])
                for n, (before, p) in enumerate(zip(parts, parts[1:])):
                    rx += (r'(e?s|s do|\s?does|)' if before and before[-1].isalpha() else    # "block{1}": an ending
                           r'([\d.,]+)' if count and (count[1] or count[2]) == str(keys[n]) or _NUMBERED.search(before) else
                           r'(|\s?\((?:[^()]|\([^()]*\))*\)|[\s,][^:]*?)' if not before and n else '(.+?)') + re.escape(p)
                rx = re.compile(rx, re.S | re.I)
                _templates.append((sum(map(len, parts)), max(parts, key=len).lower(), rx, keys, dst, src))
            else:
                _exact[src] = dst
        _templates.sort(key=lambda t: -t[0])    # the most specific one first
        for k, v in _exact.items():
            _lower.setdefault(k.lower(), v)
        if qt:
            install()
    if qt:
        _qt_translations()


def _qt_translations():
    """Qt's own words (Yes, Cancel, Discard...)."""
    global _translator
    from PySide6.QtCore import QCoreApplication, QLibraryInfo, QTranslator
    app = QCoreApplication.instance()
    if app is None:
        return
    if _translator is not None:
        app.removeTranslator(_translator)
        _translator = None
    if LANG != ENGLISH:
        t = QTranslator(app)
        if t.load('qtbase_' + QT.get(LANG, (LANG,))[0], QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
            app.installTranslator(t)
            _translator = t


def font_families():
    return QT[LANG][1] if LANG in QT else ()


# ---------------------------------------------------------------- looking up
# "{0} block{1}", "{0} items": the first one is a number, so that a name ending in "block" is not taken for a count
_COUNTED = re.compile(r'\{(\d+)\} (?!live|with this)(?:[a-z]+ )?[a-z]+(?:\{\d+\}|s\b)|^\{(?=0)(\d)\} of ')
_WORD = re.compile(r'[A-Za-z]{2}')
_PATH = re.compile(r'(?:[A-Za-z]:[\\/]|%\w+%|/|~/|https?:)\S')
_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
_DATE = re.compile(r'(\d\d) (' + '|'.join(_MONTHS) + r') (\d{4})(,?\s+\d\d:\d\d)?')
_TAG = re.compile(r'(<[^<>]+>)')
_SPACE = re.compile(r'^([\s•●]*)(.*?)(\s*)$', re.S)
_EDGE = re.compile(r'^([\s•●○▸→—–·"“(\[]*)(.*?)([\s:….,!"”)\]]*)$', re.S)
_COUNT = re.compile(r'^([+\-−]?[\d.,]+\s*[×x%/]?\s*[\d.,]*\s*)(\D.*)$', re.S)
_SENTENCES = re.compile(r'((?<=[.!?])\s+)')
_TIMES = re.compile(r'^(.*\S)(\s*[x×]\d+)$', re.S)
_WRAPPED = re.compile(r'\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)', re.S)
_BRACKETS = re.compile(r'^(.*[^(\s])\s\(((?:[^()]|\((?:[^()]|\([^()]*\))*\))*)\)$', re.S)
_SPLITS = [re.compile(p) for p in (r'(\n+)', r'(\s+[·|→]\s+|\s{2,}|\s->\s)', r'(:\s+)', r'(;\s+)', r'(,\s+)',
                                   r'(\s+×\s*\d*)', r'(\s+\(|\)\s*)', r'(\s+[-–—/+&]\s+)')]


_NUMBERED = re.compile(r'\b(?:quest|slot|flag|photo|state|item id) $', re.I)


def tr(s, context=None):
    """The text in the chosen language, or the text itself if there is no translation. `context` tells two meanings of
    one English word apart: tr('Back', 'button') looks for "Back|button" first."""
    if LANG == ENGLISH or type(s) is not str or not s:
        return s
    if context and f'{s}|{context}' in _exact:
        return Raw(_exact[f'{s}|{context}'])
    hit = _cache.get(s)
    if hit is None:
        if len(_cache) > 60000:
            _cache.clear()
        hit = s if s in _shown and not _one(s) else _find(s) or s
        if hit != s:
            hit = re.sub(' +（', '（', re.sub('([。！？]) +', r'\1', hit))     # full-width marks bring their own space
        if _misses is not None and re.search('[A-Za-z]{3}', hit):
            _misses.add((s, hit))
        _cache[s] = hit
        _shown.add(hit)
    return hit


def tr_change(line):
    """A line of the list of changes. What was done on an island comes after the island's name: translated on its own."""
    import pokopia_save as ps
    if line.startswith('Player name: '):        # a name stays as it is, whatever it means
        return line
    head, sep, rest = line.partition(': ')
    if sep and head in ps.AREA_NAMES:
        return tr(f'{head}: 1')[:-1] + tr(rest)
    return tr(line)


def _one(s):
    t = _exact.get(s)
    if t:
        return t
    t = _lower.get(s.lower())
    return t.upper() if t and len(s) > 2 and s.isupper() else t         # "SAVE" from the word "Save"


def _find(s, depth=0):
    if type(s) is Raw or not _WORD.search(s) and s not in _exact or _PATH.match(s) or depth > 8:
        return None
    t = _one(s)
    if t:
        return t
    m = _DATE.fullmatch(s)
    if m and 'date' in _exact:
        return _exact['date'].format(y=m[3], m=_MONTHS.index(m[2]) + 1, d=int(m[1])) + (m[4] or '').replace(',', '')
    if '&&' in s:
        t = _find(s.replace('&&', '&'), depth + 1)
        return t and t.replace('&', '&&')
    a, mid, b = _SPACE.match(s).groups()
    if a or b:
        t = _find(mid, depth + 1)
        return t and a + t + b
    low, tags = s.lower(), '<' in s and _TAG.search(s)
    # several tips or lines in one text are looked up one by one, unless a string holds them together
    sep = next((x for x in ('\n', '  ·  ', '  ') if x in s), '')
    for size, piece, rx, keys, dst, src in _templates:
        if piece in low and (not tags or '<' in src) and (sep in src or sep == '  ' and size > 18):
            m = rx.fullmatch(s)
            if m:
                groups = _word_split(rx, src, m) if '} {' in src else m.groups()
                got = {k: _find(v, depth + 1) or v for k, v in zip(keys, groups)}
                if '|' in dst:
                    dst = re.sub(r'\{(\d+)\|([^{}]*)\}', lambda g: _plural(got.get(int(g[1]), ''), g[2].split('|')), dst)
                return re.sub(r'\{(\d+)\}', lambda g: got.get(int(g[1]), ''), dst)
    if _WRAPPED.fullmatch(s):
        t = _find(s[1:-1], depth + 1)
        if t:
            return _mark('(') + t + _mark(')')
    if tags:
        return _pieces(_TAG.split(s), depth, lambda x: html.escape(x, False), html.unescape)
    if sep:
        return _pieces(_SPLITS[0 if sep == '\n' else 1].split(s), depth)
    a, mid, b = _EDGE.match(s).groups()
    if mid and mid != s:
        for end in (b[:n] for n in range(len(b), -1, -1)):     # "Name:", "Really?", with or without the end
            t = _one(mid + end)
            if t:
                return a + t + _mark(b[len(end):])
    else:
        t = _one(s + '.')           # the same sentence without its full stop
        if t:
            return t.rstrip('。.')
    m = None if ' · ' in s else _COUNT.match(s)
    if m:
        t = _find(m[2], depth + 1)
        if t:
            return m[1] + t
    m = _TIMES.match(s)
    if m:
        t = _find(m[1], depth + 1)
        if t:
            return t + m[2]
    m = _BRACKETS.match(s)
    if m:
        x, y = _find(m[1], depth + 1), _find(f'({m[2]})', depth + 1) or _find(m[2], depth + 1)
        if x or y:
            y = y or m[2]
            y = y[1:-1] if y[0] in '(（' and y[-1] in ')）' else y
            return (x or m[1]) + _mark(' (') + y + _mark(')')
    parts = _SENTENCES.split(s)
    if len(parts) > 1:
        t = _pieces(parts, depth)
        if t:
            return t
    if mid and mid != s:
        t = _find(mid, depth + 1)
        if t:
            return a + t + _mark(b)
    for rx in _SPLITS:
        parts = rx.split(s)
        if len(parts) > 1:
            t = _pieces(parts, depth)
            if t:
                return t
    return None


def _plural(number, forms):
    """The form of a word that goes with a number, as in "1,234"."""
    try:
        n = float(number.replace(',', ''))
    except ValueError:
        n = 2
    return forms[min(int(PLURAL.get(LANG, lambda n: n != 1)(n)), len(forms) - 1)]


def _mark(s):
    """Punctuation as the language writes it: ": |mark" in its strings."""
    return _exact.get(s + '|mark', s)


def _word_split(rx, src, m):
    """Two placeholders with only a space between them ("Paint {0} {1}"): the split where every part is known."""
    a = src.index('} {')
    first = src[:a].count('{') - 1
    pair = m[first + 1] + ' ' + m[first + 2]
    words, rest = pair.split(' '), list(m.groups())
    for n in range(len(words) - 1, 0, -1):
        both = ' '.join(words[:n]), ' '.join(words[n:])
        if all(_find(x, 1) or not _WORD.search(x) for x in both):
            return rest[:first] + list(both) + rest[first + 2:]
    return m.groups()


def _pieces(parts, depth, escape=str, unescape=str):
    """Translate every other part (the ones between are separators); None if none of them is known."""
    out, any_hit = [], False
    for n, p in enumerate(parts):
        if n % 2 == 0 and p:
            t = _find(unescape(p), depth + 1)
            any_hit = any_hit or bool(t)
            p = escape(t) if t else p
        out.append(_mark(p) if n % 2 else p)
    return ''.join(out) if any_hit else None


def hay(s):
    """Lower-case text to search in: the English name and, in another language, that name too."""
    if LANG == ENGLISH:
        return s.lower()
    t = tr(s)
    return s.lower() if t == s else f'{s.lower()}\n{t.lower()}'


def long_enough(q):
    """Enough letters to search a whole island for: two, or one Chinese character or the like."""
    return len(q) > 1 or q > '\u2e7f'


def break_anywhere(text, fm, w):
    """Two lines for a text without spaces, as in Chinese; None for others."""
    if text.isascii() or not re.search('[\u2e80-\u9fff\uac00-\ud7a3]', text):
        return None
    n = len(text)
    while n > 1 and fm.horizontalAdvance(text[:n]) > w:
        n -= 1
    from PySide6.QtCore import Qt
    return [text[:n], fm.elidedText(text[n:].strip(), Qt.ElideRight, w)]


def sort_key(s):
    """Alphabetical order as the chosen language has it."""
    if LANG == ENGLISH:
        return s.lower()
    global _collator
    if _collator is None or _collator[0] != LANG:
        from PySide6.QtCore import QCollator, QLocale
        _collator = LANG, QCollator(QLocale(QT.get(LANG, (LANG,))[0]))
    return _collator[1].sortKey(tr(s))


_collator = None


# ---------------------------------------------------------------- the Qt classes
def _tr_list(a):
    return [tr(x) for x in a] if isinstance(a, (list, tuple)) else tr(a)


def _patch(cls, name, which=None, static=False):
    """Translate the text arguments of one method: the argument numbers in `which`, or the first text there is."""
    old = getattr(cls, name)

    def fix(args, first):
        args, done = list(args), False
        for i in range(first, len(args)):
            n = i - first
            if which is None:
                if not done and isinstance(args[i], (str, list, tuple)):
                    args[i], done = _tr_list(args[i]), True
            elif n in which:
                args[i] = _tr_list(args[i])
        return args

    def method(*args, **kw):
        if LANG != ENGLISH:
            args = fix(args, 0 if static else 1)
            if 'text' in kw and name == '__init__':
                kw['text'] = tr(kw['text'])
        return old(*args, **kw)
    method.__name__ = name
    setattr(cls, name, staticmethod(method) if static else method)


def install():
    """Teach the Qt classes to translate. Once per run, and only when a language other than English is chosen."""
    global _installed
    if _installed:
        return
    _installed = True
    from PySide6 import QtGui as g, QtWidgets as w
    from PySide6.QtCore import Qt
    for cls in (w.QLabel, w.QPushButton, w.QCheckBox, w.QMenu, w.QListWidgetItem, w.QTreeWidgetItem, g.QAction):
        _patch(cls, '__init__')
    for cls, names in (
            (w.QWidget, ('setToolTip', 'setWindowTitle')), (w.QLabel, ('setText',)),
            (w.QAbstractButton, ('setText',)), (w.QPushButton, ('setText',)), (w.QToolButton, ('setText',)),
            (w.QMenu, ('addAction', 'addMenu', 'addSection', 'setTitle')),
            (g.QAction, ('setText', 'setToolTip')), (w.QListWidget, ('addItem', 'addItems')),
            (w.QListWidgetItem, ('setText', 'setToolTip')), (w.QTreeWidgetItem, ('setText', 'setToolTip')),
            (w.QTreeWidget, ('setHeaderLabels',)), (w.QComboBox, ('addItem', 'addItems', 'insertItem', 'setItemText')),
            (w.QLineEdit, ('setPlaceholderText',)), (w.QTextEdit, ('setHtml', 'setPlainText', 'setPlaceholderText')),
            (w.QTextBrowser, ('setHtml',)), (w.QAbstractSpinBox, ('setSpecialValueText',)),
            (w.QSpinBox, ('setSuffix', 'setPrefix')), (w.QMessageBox, ('setText', 'setInformativeText', 'addButton')),
            (g.QPainter, ('drawText',)), (g.QFontMetrics, ('horizontalAdvance', 'elidedText'))):
        for n in names:
            _patch(cls, n)
    _patch(w.QToolTip, 'showText', static=True)
    _patch(w.QMessageBox, '__init__', (1, 2))
    for n in ('question', 'warning', 'critical', 'information'):
        _patch(w.QMessageBox, n, (1, 2), static=True)
    for n in ('getOpenFileName', 'getSaveFileName', 'getExistingDirectory', 'getOpenFileNames'):
        _patch(w.QFileDialog, n, (1,), static=True)
    for n in ('getText', 'getInt', 'getItem'):
        _patch(w.QInputDialog, n, (1, 2), static=True)
    set_data = w.QComboBox.setItemData

    def set_item_data(self, index, value, role=Qt.UserRole):
        return set_data(self, index, tr(value) if role == Qt.ToolTipRole else value, role)
    w.QComboBox.setItemData = set_item_data
