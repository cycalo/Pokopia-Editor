"""Build data/item_notes.json: what tells items with the same name apart, and which of them are true copies.

Usage: py tools\\build_item_notes.py ROMFS_DIR      (game 3.0.0)

Output: {"notes": {item ID: short text}, "copies": {item ID: [other item IDs that are the same thing]}}

Where it comes from (own findings, 2026-12-21; nothing is downloaded):
- Colours: read off the item icons (COLOURS below).
- Saplings: the growth table lists the stages one after the other (soil, sapling, ..., grown plant), 12 bytes each, the
  variation first. Dry plants: the reaction table (16 bytes: before, after, ..., action) has a row with action
  WATERED for each dry plant that water brings back; the second version of a dry tree or crop has none.
- Copies: the first field of a part row (tools/rom_tables.py) names the part whose looks it uses. Items with the same
  name, looks and size and no note of their own are copies: 100 jump rope and 100 hide-and-sneak trophies (the game
  gives one per record and writes the record into it), and a quest kit.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), HERE]
import rom_tables as rt  # noqa: E402
from extract_catalog_tables import table  # noqa: E402
from extract_item_tags import read_entry  # noqa: E402

OUT = os.path.join(HERE, 'data', 'item_notes.json')
SOIL = (541, 792)               # variations of sown soil in the growth table
WATERED = 256 << 16 | 514       # last word of a reaction row: water on a dry plant

COLOURS = {
    'adorable hedge': {1210: 'pink', 2570: 'orange', 2571: 'red', 2572: 'blue', 2573: 'purple'},
    'damp hedge': {2561: 'purple', 2565: 'white', 2566: 'blue', 2567: 'red', 2568: 'pink'},
    'healthy hedge': {2560: 'red', 2574: 'light pink', 2575: 'yellow', 2576: 'pink', 2577: 'purple'},
    'stylish hedge': {778: 'yellow', 785: 'white', 786: 'orange', 787: 'purple', 788: 'blue'},
    'beautiful flowers': {775: 'red', 790: 'yellow', 791: 'white', 792: 'purple', 793: 'pink'},
    'cute flowers': {1215: 'red', 2554: 'white', 2555: 'pink', 2556: 'yellow', 2557: 'blue'},
    'elegant flowers': {752: 'yellow', 753: 'orange', 754: 'pink', 755: 'red', 776: 'white'},
    'lovely flowers': {2485: 'orange', 2486: 'pink', 2487: 'blue', 2488: 'yellow', 2489: 'purple'},
    'mountain flowers': {770: 'purple', 771: 'white', 772: 'pink', 773: 'red', 2559: 'blue'},
    'robust flowers': {760: 'white', 761: 'orange', 762: 'purple', 763: 'blue', 774: 'red'},
    'seabed flowers': {439: 'light blue', 474: 'pink', 475: 'red', 476: 'purple', 477: 'yellow'},
    'seashore flowers': {766: 'blue', 767: 'white', 768: 'yellow', 769: 'orange', 1214: 'purple'},
    'skyland flowers': {756: 'pink', 757: 'yellow', 758: 'orange', 759: 'blue', 765: 'white'},
    'wildflowers': {777: 'orange', 789: 'purple', 2533: 'pink', 2551: 'red', 2552: 'blue'},
    'small coral': {440: 'blue', 478: 'red', 479: 'green'},
    'tall coral': {442: 'yellow', 480: 'purple'},
}
OTHER = {93: 'The key item', 1831: 'The decoration'}


def main():
    if len(sys.argv) != 2 or not os.path.isfile(os.path.join(sys.argv[1], 'LI_C0_R.IDX')):
        sys.exit(__doc__)
    romfs = sys.argv[1]
    if rt.version(romfs) != '3.0.0':
        sys.exit('This needs the files of game 3.0.0.')
    import pokopia_extras as px
    import pokopia_island as pi
    import pokopia_save as ps
    px.map_part(0)
    var_item = {v: t[1] for v, t in px._MAP_PARTS.items() if t[1]}
    first = {}
    for v, t in sorted(px._MAP_PARTS.items()):
        if t[1] and ps.item_name(t[1]) and not ps.item_name(t[1]).startswith('Item '):
            first.setdefault(t[1], (v, t[0]))
    colour = {i: c for group in COLOURS.values() for i, c in group.items()}
    notes = {i: c[:1].upper() + c[1:] for i, c in colour.items()}
    notes.update(OTHER)

    def called(i):
        return f'{colour[i]} {ps.item_name(i)}' if i in colour else ps.item_name(i)
    same = {}
    for i in first:
        same.setdefault(ps.item_name(i).lower(), []).append(i)
    shared = {i for ids in same.values() if len(ids) > 1 for i in ids}

    # saplings: the last stage of their row of the growth table
    grow = read_entry(romfs, rt.entry(romfs, 'growth'))
    stages, runs = [], []
    for r in range(struct.unpack_from('<I', grow)[0]):
        v = struct.unpack_from('<H', grow, rt.HEADER + r * 12)[0]
        if v and v not in SOIL:
            stages.append(var_item.get(v, 0))
        elif stages:
            runs.append(stages)
            stages = []
    for run in runs + [stages]:
        for i in run[:-1]:
            if i in shared:
                notes[i] = f'Grows into: {called(run[-1])}'
    # dry plants: what water makes of them
    react = read_entry(romfs, rt.entry(romfs, 'reactions'))
    wet = {}
    for r in range(struct.unpack_from('<I', react)[0]):
        a, _, b, act = struct.unpack_from('<4I', react, rt.HEADER + r * 16)
        if act == WATERED and a in var_item and b in var_item:
            wet[var_item[a]] = var_item[b]
    for i in first:
        if ps.item_name(i).startswith('dry ') and i in shared:
            notes[i] = f'Watered: {called(wet[i])}' if i in wet else 'Stays dry when watered'
    slates = sorted(same['mysterious slate'])
    notes.update({i: f'Carving {n} of {len(slates)}' for n, i in enumerate(slates, 1)})

    # copies: same name, looks and size, nothing to tell them apart
    parts = table(romfs, 'parts', 4096, rt.PART_SIZE['3.0.0'])
    copies = {}
    for ids in same.values():
        by = {}
        for i in sorted(ids):
            if i not in notes:
                looks = struct.unpack_from('<H', parts[first[i][1]])[0]
                by.setdefault((looks, pi.part_size(first[i][0])[1:]), []).append(i)
        copies.update({g[0]: g[1:] for g in by.values() if len(g) > 1})
    for i, rest in copies.items():
        if 'trophy' in ps.item_name(i):
            notes[i] = f'{len(rest) + 1} numbered copies, each holds one record'
    gone = {j for rest in copies.values() for j in rest}
    for name, ids in same.items():
        left = [i for i in sorted(ids) if i not in gone]
        if len(left) > 1:
            for n, i in enumerate(left, 1):
                notes.setdefault(i, f'{n} of {len(left)}')
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'notes': {str(i): notes[i] for i in sorted(notes)},
                   'copies': {str(i): copies[i] for i in sorted(copies)}}, f, indent=0, ensure_ascii=False)
        f.write('\n')
    print(f'{len(notes)} notes, {len(copies)} items with copies ({len(gone)} copies) -> {OUT}')


if __name__ == '__main__':
    main()
