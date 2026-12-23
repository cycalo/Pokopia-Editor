"""Build data/lang/names/<code>.json from a RomFS dump: the game's own names in another language.

Usage: py tools\\extract_language_names.py ROMFS_DIR CODE [CODE...]      codes: ja fr it de es zh-Hant ko zh-Hans

Every text table of the game is stored nine times in a row, one per language, in the order of LANGS (own finding,
2026-12-23, 3.0.0: Bulbasaur is in entries 5211-5219). A name is looked up in English and taken from the same row of the
other language's table. Only names the editor shows are written: the ones in data/. Nothing is downloaded.
"""
import json
import os
import re
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rom_tables as rt  # noqa: E402
from extract_item_tags import read_entry  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
LANGS = ['ja', 'en', 'fr', 'it', 'de', 'es', 'zh-Hant', 'ko', 'zh-Hans']
# tables looked at first: the same English word can be two things ("Mew" is also a cry)
FIRST = ['dex_names', 'item_names', 'habitat_names', 'photoop_names', 'frame_names', 'outfit_names', 'hair_names',
         'habitat_group_names', 'body_part_names', 'request_titles', 'emote_names']


def rows(t, stride):
    out = []
    for i in range(struct.unpack_from('<I', t)[0]):
        at = rt.HEADER + i * stride
        rel = struct.unpack_from('<I', t, at)[0] if at + 4 <= len(t) else 0
        end = t.find(b'\0', at + rel) if rel and at + rel < len(t) else -1
        try:
            text = t[at + rel:end].decode('utf-8').strip() if end >= 0 else ''
            out.append(re.sub('<([^<>:$]+):[^<>:]+>', r'\1', text))     # Japanese: kanji without their readings
        except UnicodeDecodeError:
            out.append('')
    return out


def stride_of(t):
    """Record size: the first text starts right behind the records."""
    n = struct.unpack_from('<I', t)[0] if len(t) >= rt.HEADER else 0
    for size in (8, 16, 24, 32, 40, 48):
        if not n or rt.HEADER + n * size > len(t):
            break
        at = [rt.HEADER + i * size for i in range(n)]
        to = [a + struct.unpack_from('<I', t, a)[0] for a in at if struct.unpack_from('<I', t, a)[0]]
        if to and rt.HEADER + n * size <= min(to) < rt.HEADER + n * size + 64 and max(to) < len(t):
            return size
    return None


def quest_titles(romfs, code, known):
    """{English title: title in the language}: titles hold item and Pokémon names, so they are put together as
    tools/extract_quest_table.py does it for English. `known`: names found so far."""
    import extract_quest_table as qt
    shift = LANGS.index(code) - 1
    habitat = rt.entry(romfs, 'habitat_names')

    def read(k):
        t = qt.Titles(romfs)
        if k:
            t.req = read_entry(romfs, rt.entry(romfs, 'request_titles') + k)
            t.names = read_entry(romfs, rt.entry(romfs, 'item_names') + k)
            t.word['hatname'] = rows(read_entry(romfs, habitat + k), 12)
            for key in ('cname', 'sklname'):
                t.word[key] = [known.get(x.strip(), x) for x in t.word[key]]
        return t
    en, other = read(0), read(shift)
    out = {}
    for row in range(1, struct.unpack_from('<I', en.req)[0]):
        a, b = en.title(row), other.title(row)
        if a and b:
            out[a] = b
    return out


def wanted():
    """Every name in data/ that may need a translation."""
    out = set()

    def walk(v):
        if isinstance(v, str):
            out.add(v.strip())
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    for f in os.listdir(DATA):
        path = os.path.join(DATA, f)
        if f.endswith('.txt'):
            with open(path, encoding='utf-8') as fh:
                out.update(x.strip() for x in fh.read().split('\n'))
        elif f.endswith('.json') and f != 'object_models.json':
            with open(path, encoding='utf-8') as fh:
                walk(json.load(fh))
    return {s for s in out if re.search('[A-Za-z]', s)}


def plain(s):
    return s.replace('’', "'").replace('é', 'e').lower()


def main():
    if len(sys.argv) < 3 or set(sys.argv[2:]) - set(LANGS):
        sys.exit(__doc__)
    romfs, codes = sys.argv[1], sys.argv[2:]
    total = os.path.getsize(os.path.join(romfs, 'LI_C0_R.IDX')) // 32
    data = {}
    for i in range(total):
        try:
            data[i] = read_entry(romfs, i)
        except (ValueError, struct.error, OSError, zlib.error):
            pass
    count = {i: struct.unpack_from('<I', t)[0] if len(t) >= rt.HEADER else 0 for i, t in data.items()}
    first = [rt.entry(romfs, n) for n in FIRST]
    tables = [e for e in first if e] + [e for e in range(1, total - 8) if e not in first]
    want = wanted()
    by_plain = {}
    for s in want:
        by_plain.setdefault(plain(s), []).append(s)
    found = {c: {} for c in codes}
    for e in tables:
        n = count.get(e, 0)
        if not n or any(count.get(e - 1 + k) != n for k in range(9)):
            continue
        # habitat names: 12-byte records, the plain name in the first field
        size = 12 if e == rt.entry(romfs, 'habitat_names') else stride_of(data[e])
        if size is None:
            continue
        en = rows(data[e], size)
        # the Japanese table before it and the Korean one after it show that this is the English one
        if not (re.search('[\u3040-\u30ff]', ''.join(rows(data[e - 1], size)))
                and re.search('[\uac00-\ud7a3]', ''.join(rows(data[e + 6], size)))):
            continue
        hits = [(i, s) for i, t in enumerate(en) for s in by_plain.get(plain(t), ()) if t]
        for c in codes if hits else ():
            other = rows(data[e - 1 + LANGS.index(c)], size)
            for i, s in hits:
                if other[i] and '<' not in other[i]:
                    found[c].setdefault(s, other[i])
    os.makedirs(os.path.join(DATA, 'lang', 'names'), exist_ok=True)
    for c in codes:
        for s, t in quest_titles(romfs, c, found[c]).items():
            if s in want:
                found[c].setdefault(s, t)
        path = os.path.join(DATA, 'lang', 'names', c + '.json')
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(dict(sorted(found[c].items())), f, ensure_ascii=False, indent=0)
        print(f'{c}: {len(found[c])} of {len(want)} names -> {path}')


if __name__ == '__main__':
    main()
