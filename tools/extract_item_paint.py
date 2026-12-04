"""Build data/item_paint.bin from a RomFS dump: one byte per item ID.

    0      the item cannot be dyed
    1-3    the item can be dyed and has that many paint parts
    255    the item can be dyed; its number of parts is not known

Usage: py tools\\extract_item_paint.py ROMFS_DIR

Own findings.
- Dyeable (2026-11-30): item table entry 983 (68-byte records) holds a u16 at +32; that number is a row of LINKDATA
  entry 43 (0x40 header, 8-byte rows), whose u16 at +2 is set for 363 items: almost all furniture, plus house kits.
  Checked against the game: the plate (set) shows the dye symbol in the bag and takes paint, the sign (not set) does
  not. A few foods are also set; the editor only treats placeable items as dyeable, which drops them.
- Paint parts (2026-12-03): a dyeable model's shaders take one colour pair per part (ccrMCol, ccrMCol2, ccrMCol3;
  every model in the game has 0, 2 or 3). Dyeable models without them take one colour. The item -> model link is
  data/object_models.json (matched by icon, so a few counts may be off); items without a model stay "not known".
  OVERRIDES hold counts seen in the game.
Nothing is downloaded.
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from extract_item_tags import read_entry  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'item_paint.bin')
MAPPING = os.path.join(ROOT, 'data', 'object_models.json')
ITEM_TABLE, PAINT_TABLE, HEADER, RECORD, ROW = 983, 43, 0x40, 68, 8
UNKNOWN = 255
OVERRIDES = {
    1413: 2,     # plate: two parts in the game's paint menu (2026-11-30)
}


def model_parts(romfs):
    """{item id: paint parts of its model} for the items data/object_models.json links to a model."""
    import pokopia_models as pm
    root = pm.normalize(romfs) or pm.normalize(os.path.dirname(romfs))
    if not root:
        print('No model files found next to that romfs: part counts left out.')
        return {}
    arc = pm.Archives(root)
    objs = pm.read_objects(arc)
    with open(MAPPING, encoding='utf-8') as f:
        items = json.load(f)['items']
    out = {}
    for item, v in items.items():
        for mid in pm.model_objects(objs, int(v[0], 16))[:1]:
            g = (objs.get(mid, {}).get(pm.P_G1M) or [0])[0]
            if arc.has(pm.T_G1M, g):
                try:
                    out[int(item)] = pm.g1m_paint_parts(arc.load(pm.T_G1M, g))
                except (struct.error, ValueError):
                    pass
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit('Usage: py tools\\extract_item_paint.py ROMFS_DIR')
    romfs = sys.argv[1]
    if not os.path.isfile(os.path.join(romfs, 'LI_C0_R.IDX')):
        sys.exit(f'No LI_C0_R.IDX in {romfs}; point this at the dumped romfs folder.')
    items, paint = read_entry(romfs, ITEM_TABLE), read_entry(romfs, PAINT_TABLE)
    count = (len(items) - HEADER) // RECORD
    rows = (len(paint) - HEADER) // ROW
    parts = model_parts(romfs)
    out = bytearray(count)
    for i in range(1, count):
        k = struct.unpack_from('<H', items, HEADER + i * RECORD + 32)[0]
        if k < rows and struct.unpack_from('<H', paint, HEADER + k * ROW + 2)[0]:
            n = OVERRIDES.get(i, parts.get(i))
            out[i] = UNKNOWN if n is None else max(1, min(3, n))
    with open(OUT, 'wb') as f:
        f.write(out)
    tally = {n: sum(1 for v in out if v == n) for n in (1, 2, 3, UNKNOWN)}
    print(f'{count} items -> {OUT}: {sum(1 for v in out if v)} dyeable; parts 1: {tally[1]}, 2: {tally[2]}, '
          f'3: {tally[3]}, not known: {tally[UNKNOWN]}')


if __name__ == '__main__':
    main()
