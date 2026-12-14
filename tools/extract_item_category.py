"""Build data/item_category.bin from a RomFS dump: the in-game catalogue category of every item, one byte per item ID.

Usage: py tools\\extract_item_category.py ROMFS_DIR

Own finding (2026-12-14): byte +38 of an item record (tools/rom_tables.py, both game versions) is the row of the game's
text table with the category names (entry 4888 in 3.0.0): 4 Furniture, 5 Buildings, 6 Other, 7 Accessories, 8 Blocks,
9 Lighting (not used by any item), 10 Nature, 11 Misc., 13 Utilities, 14 Kits, 15 Food, 16 Materials, 17 Key Items,
18 Recipes, 19 Outdoor. 12 has no name: the finished buildings and cooked showpieces that cannot be in the bag.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rom_tables as rt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'item_category.bin')
CATEGORY = 38


def main():
    if len(sys.argv) != 2:
        sys.exit('Usage: py tools\\extract_item_category.py ROMFS_DIR')
    romfs = sys.argv[1]
    if not os.path.isfile(os.path.join(romfs, 'LI_C0_R.IDX')):
        sys.exit(f'No LI_C0_R.IDX in {romfs}; point this at the dumped romfs folder.')
    recs, _ = rt.items(romfs)
    out = bytes(r[CATEGORY] for r in recs)
    if max(out) > 20:
        sys.exit(f'Category {max(out)} is not known: the item records of this game version look different.')
    with open(OUT, 'wb') as f:
        f.write(out)
    print(f'{len(out)} items -> {OUT}')


if __name__ == '__main__':
    main()
