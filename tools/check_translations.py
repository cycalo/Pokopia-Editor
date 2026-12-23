"""List the editor's texts that a language file does not translate yet.

Usage: py tools\\check_translations.py [CODE] [--json]     (no code: every language, counts only)

Texts come from the source itself: every string that reads like words, with {0}, {1}... for the changing parts of an
f-string. Names the game has (items, Pokémon...) are in data/lang/names and are not listed. See gui/i18n.py.
"""
import ast
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANG = os.path.join(ROOT, 'data', 'lang')
SKIP = {'theme.py', 'shots.py', 'i18n.py', 'pokopia_cli.py', 'pokopia_gui.py', 'modelbuild.pyc'}
# program words, file names, key names and brand names: the same in every language
SAME = re.compile(r'.*(://|/proc/|~/|\.(png|jpg|json|pkisland)$|_shape_btns|^\w*APPDATA$|^USERPROFILE$).*|PokopiaEditor/.*|stop:.*|'
                  r'(Ctrl|Shift|Esc|Del|Ctrl\+.{1,5}( / .*)?|RGBA|NFKD|State|Protect|Type|Library|Application Support|If|'
                  r'es|s do|does|it|them|was|were|Recompia|Ryujinx|Recomp Library|Pokopia( Save)?( Editor| Layouts| Blueprints)?|'
                  r'Dazzling Decorations|Usage: .*|\{0\}  ·  Language)', re.S)
CODE_ARGS = {'compile', '_rx', 'getenv', 'get', 'setProperty', 'setObjectName', 'setStyleSheet', 'strftime', 'encode', 'startswith',
             'endswith', 'join_path', 'QShortcut', 'QKeySequence', '_json', '_names', 'pop', 'mimeData'}


def words(s):
    s = re.sub(r'<[^<>]*>|\{\d+\}|&\w+;', ' ', s)
    return bool(re.search(r'[A-Za-z]{2}', s))


def looks_like_text(s):
    return bool(re.search(r'[A-Za-z]{2,}:? [A-Za-z(]|^\dD [a-z]{3,}|^[A-Z][a-z]+[:….!?]*$|^[A-Z][A-Z]{2}[A-Z ]+$|^[A-Z][a-z]+\b.*\s', s)) and not re.search(
        r'[{};]\s*\n|^[\w.]+\.(?:py|json|bin|txt)$|padding:|color:|border|^#version|u8|struct', s)


def strings_of(path):
    with open(path, encoding='utf-8') as f:
        tree = ast.parse(f.read())
    skip, inside = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            skip.add(id(n.value))                                       # docstrings
        elif isinstance(n, ast.Call):
            name = getattr(n.func, 'attr', getattr(n.func, 'id', ''))
            if name in CODE_ARGS:
                for a in n.args[:1] if name in ('get', 'pop') else n.args:
                    skip.update(id(x) for x in ast.walk(a))
        elif isinstance(n, ast.Subscript):
            skip.update(id(x) for x in ast.walk(n.slice))
        elif isinstance(n, ast.Compare):
            # what is compared, but not the texts of a dialog whose answer is compared
            for x in (n.left, *n.comparators):
                skip.update(id(y) for y in (ast.walk(x) if isinstance(x, (ast.Tuple, ast.List, ast.Set)) else (x,)))
    for n in ast.walk(tree):
        if isinstance(n, ast.JoinedStr) and id(n) not in skip:
            text, k = '', 0
            for v in n.values:
                if isinstance(v, ast.Constant):
                    inside.add(id(v))
                    text += v.value
                else:
                    text, k = text + '{%d}' % k, k + 1
                    if v.format_spec:
                        inside.update(id(x) for x in ast.walk(v.format_spec))
            if words(text) and 'padding:' not in text and 'rgba' not in text:
                yield n.lineno, text
            # short words a placeholder can become ("on" / "off")
            for v in n.values:
                for x in ast.walk(v):
                    if isinstance(x, ast.IfExp):
                        for y in (x.body, x.orelse):
                            if isinstance(y, ast.Constant) and isinstance(y.value, str) and words(y.value):
                                inside.add(id(y))
                                yield y.lineno, y.value
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip | inside \
                and looks_like_text(n.value):
            yield n.lineno, n.value


def all_strings():
    """{text: 'file:line'} in reading order."""
    out = {}
    files = glob.glob(os.path.join(ROOT, 'gui', '*.py')) + glob.glob(os.path.join(ROOT, 'gui', 'pages', '*.py')) \
        + glob.glob(os.path.join(ROOT, 'pokopia_*.py')) + [os.path.join(ROOT, 'version.py')]
    for p in files:
        if os.path.basename(p) in SKIP:
            continue
        for line, s in strings_of(p):
            s = s.strip()
            if s and not SAME.fullmatch(s):
                out.setdefault(s, f'{os.path.relpath(p, ROOT)}:{line}')
    # the mods' own descriptions
    for p in glob.glob(os.path.join(ROOT, 'mods', '*', 'mod.json')):
        m = load(p)
        texts = [m.get('summary', ''), (m.get('choice') or {}).get('label', ''),
                 ((m.get('choice') or {}).get('any') or {}).get('label', '')]
        texts += m.get('known_issues', []) + [t for row in m.get('controls', []) for t in row]
        for s in filter(None, texts):
            out.setdefault(s, os.path.relpath(p, ROOT))
    return out


def load(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except OSError:
        return {}


def missing(code):
    have = load(os.path.join(LANG, code + '.json')).get('strings', {})
    names = {k.lower() for k in load(os.path.join(LANG, 'names', code + '.json'))}
    return {s: w for s, w in all_strings().items() if s not in have and s.lower() not in names}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    args = [a for a in sys.argv[1:] if a != '--json']
    if not args:
        for f in sorted(glob.glob(os.path.join(LANG, '*.json'))):
            code = os.path.basename(f)[:-5]
            print(f'{code}: {len(missing(code))} of {len(all_strings())} texts missing')
        return
    miss = missing(args[0])
    if '--json' in sys.argv:
        print(json.dumps({s: '' for s in miss}, ensure_ascii=False, indent=1))
    else:
        for s, w in miss.items():
            print(f'{w}\t{s!r}')


if __name__ == '__main__':
    main()
