"""Build data/item_paint.bin from a RomFS dump: one byte per item ID, 1 = the item can be dyed.

Usage: py tools\\extract_item_paint.py ROMFS_DIR

Own finding, 2026-11-30. Item table entry 983 (68-byte records) holds a u16 at +32; that number is a row of LINKDATA
entry 43 (0x40 header, 8-byte rows), whose u16 at +2 is set for 363 items: almost all furniture, plus house kits.
Checked against the game: the plate (set) shows the dye symbol in the bag and takes paint, the sign (not set) does
not. A few foods are also set; the editor only treats placeable items as dyeable, which drops them.
Nothing is downloaded.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_item_tags import read_entry  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'item_paint.bin')
ITEM_TABLE, PAINT_TABLE, HEADER, RECORD, ROW = 983, 43, 0x40, 68, 8


def main():
    if len(sys.argv) != 2:
        sys.exit('Usage: py tools\\extract_item_paint.py ROMFS_DIR')
    romfs = sys.argv[1]
    if not os.path.isfile(os.path.join(romfs, 'LI_C0_R.IDX')):
        sys.exit(f'No LI_C0_R.IDX in {romfs}; point this at the dumped romfs folder.')
    items, paint = read_entry(romfs, ITEM_TABLE), read_entry(romfs, PAINT_TABLE)
    count = (len(items) - HEADER) // RECORD
    rows = (len(paint) - HEADER) // ROW
    out = bytearray(count)
    for i in range(1, count):
        k = struct.unpack_from('<H', items, HEADER + i * RECORD + 32)[0]
        if k < rows and struct.unpack_from('<H', paint, HEADER + k * ROW + 2)[0]:
            out[i] = 1
    with open(OUT, 'wb') as f:
        f.write(out)
    print(f'{count} items -> {OUT}: {sum(out)} dyeable')


if __name__ == '__main__':
    main()
