"""Build the habitat data from your own Pokopia RomFS dump (nothing is downloaded).

Usage: py tools\\extract_habitat_tables.py ROMFS_DIR

Writes:
  data/habitat_pokemon.json  {habitat: [Pokédex slot, ...]}: the Pokémon that can come to each habitat
  data/habitat_groups.json   {group: {"name": ..., "variations": [...]}}: what counts for "Seat (any)" and the rest
  data/habitat_recipes.json  what each habitat needs, rebuilt from the game's own table (liquids and notes the
                             table does not hold are kept from the file)

Own findings (2026-12-15, game 2.0.1 code and both dumps):
- Habitat pieces: entry habitat_items, 2048 x 16 bytes: u16 piece, u16 0, u16 habitat, u16 picture size, u16 kind
  (high byte 1 = an object variation, 3 = a group; low byte = content pack), 3 x u16, u16 shown (0 = not needed).
- Groups: entry habitat_groups, u16 variation, u16 0x100 | group. A variation can be in several groups.
  Group names: text entry habitat_group_names, entry g = group g.
- Spawns: entry habitat_spawns, 2048 x 40 bytes: u16 +4 Pokémon table row, u16 +10 habitat. The Pokémon table's u16
  +18 is the creature (Pokédex table row), whose u16 +40 is the Pokédex slot. The game's SetHabitatHintsAll
  (2.0.1 main+0xA97360) walks the same chain.
"""
import json
import os
import re
import struct
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rom_tables as rt  # noqa: E402
from build_habitat_recipes import OUT as RECIPES, placeable, ps, px  # noqa: E402
from extract_item_tags import read_entry  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
VARIATION, GROUP = 1, 3
# groups the game's text table leaves without a name
UNNAMED = {34: 'Table (large)', 41: 'Table (any)'}


def rows(romfs, name, size):
    t = read_entry(romfs, rt.entry(romfs, name))
    n = struct.unpack_from('<I', t)[0]
    return [t[rt.HEADER + i * size:rt.HEADER + (i + 1) * size] for i in range(n)]


def u16(b, o):
    return struct.unpack_from('<H', b, o)[0]


def group_names(romfs):
    t = read_entry(romfs, rt.entry(romfs, 'habitat_group_names'))
    n = struct.unpack_from('<I', t)[0]
    out = {}
    for g in range(n):
        field = rt.HEADER + g * 8
        if field + 4 > len(t):
            break
        start = field + struct.unpack_from('<I', t, field)[0]
        if not 0 <= start < len(t):
            continue
        text = t[start:t.index(b'\0', start)].decode('utf-8')
        m = re.search(r'\$iname\((\d+)\)', text)
        if m:
            text = ps.item_name(int(m.group(1)))
        text = re.sub(r'<[^<>]*>', '', text).strip()
        if text:
            out[g] = text
    return out


def main():
    if len(sys.argv) != 2 or not os.path.isfile(os.path.join(sys.argv[1], 'LI_C0_R.IDX')):
        sys.exit(__doc__)
    romfs = sys.argv[1]
    print('Game', rt.version(romfs))

    # ---- Pokémon per habitat
    pokemon = rows(romfs, 'pokemon', 48)
    slot_of = {u16(r, 24): u16(r, 40) for r in rows(romfs, 'dex', 104) if u16(r, 40)}
    hab_pokemon = defaultdict(list)
    for r in rows(romfs, 'habitat_spawns', 40):
        row, habitat = u16(r, 4), u16(r, 10)
        if not (0 < row < len(pokemon) and 0 < habitat < 512):
            continue
        slot = slot_of.get(u16(pokemon[row], 18))
        if slot and slot not in hab_pokemon[habitat]:
            hab_pokemon[habitat].append(slot)
    with open(os.path.join(DATA, 'habitat_pokemon.json'), 'w', encoding='utf-8') as f:
        json.dump({h: sorted(v) for h, v in sorted(hab_pokemon.items())}, f, separators=(',', ':'))
    print(f'{len(hab_pokemon)} habitats with Pokémon')

    # ---- groups
    names = group_names(romfs)
    groups = defaultdict(list)
    for r in rows(romfs, 'habitat_groups', 4):
        var, kind = u16(r, 0), u16(r, 2)
        if var and kind >> 8 == 1 and var not in groups[kind & 0xFF]:
            groups[kind & 0xFF].append(var)
    with open(os.path.join(DATA, 'habitat_groups.json'), 'w', encoding='utf-8') as f:
        json.dump({g: dict(name=names.get(g) or UNNAMED.get(g, ''), variations=v) for g, v in sorted(groups.items())}, f,
                  ensure_ascii=False, separators=(',', ':'))
    print(f'{len(groups)} groups, {sum(1 for g in groups if g in names)} named')

    # ---- recipes
    need = defaultdict(list)
    for r in rows(romfs, 'habitat_items', 16):
        piece, _, habitat, _, kind, _, _, shown = struct.unpack('<8H', r)
        if piece and habitat and shown:
            need[habitat].append((kind >> 8, piece))
    with open(RECIPES, encoding='utf-8') as f:
        old = {r['type']: r for r in json.load(f) if r.get('type')}
    table = placeable()
    placeable_vars = {var for _, var in table.values()}
    out, changed = [], 0
    for habitat in sorted(set(need) | set(old)):
        prev = old.get(habitat)
        if habitat not in need:
            out.append(prev)
            continue
        prev_items = [p for p in prev['parts'] if p['kind'] == 'item'] if prev else []
        parts = []
        for (kind, piece), count in Counter(need[habitat]).items():
            if kind == VARIATION:
                m = px.map_part(piece)
                if m and m[1]:
                    parts.append(dict(kind='item', label=ps.item_name(m[1]), count=count, item=m[1], var=piece))
                else:
                    parts.append(dict(kind='note', label='', count=count, note='the editor cannot place this one'))
                continue
            members = groups.get(piece, [])
            # keep the old choice when the game accepts it, else the first member the editor can place
            keep = next((p for p in prev_items if p.get('var') in members), None)
            can = [v for v in members if v in placeable_vars] + [v for v in members if (px.map_part(v) or (0, 0))[1]]
            var = keep['var'] if keep else next(iter(can), None)
            label = names.get(piece) or UNNAMED.get(piece)
            if not label:
                label = keep['label'] if keep else f'{ps.item_name(px.map_part(var)[1])} or similar' if var else ''
            elif re.fullmatch(r'[a-z].*', label) and '(' not in label:
                label += ' (any colour)'
            if var is None:
                parts.append(dict(kind='note', label=label, count=count, note='the editor cannot place this one'))
                continue
            p = dict(kind='item', label=label, count=count, item=px.map_part(var)[1], var=var, group=piece)
            if keep and keep['label'].lower() == 'plated food':
                p['label'] = 'plated food'
            parts.append(p)
        if prev:
            parts += [p for p in prev['parts'] if p['kind'] in ('liquid', 'note') and 'cannot' not in p.get('note', '')]
        name = ps.HABITAT_NAMES[habitat] if habitat < len(ps.HABITAT_NAMES) else ''
        if not prev and not name.strip():
            continue
        r = dict(name=prev['name'] if prev else name[0].upper() + name[1:],
                 dex=prev['dex'] if prev else f'G{habitat:03}', type=habitat, parts=parts)
        before = sorted((p.get('var'), p['count']) for p in prev['parts'] if p['kind'] == 'item') if prev else None
        if before != sorted((p.get('var'), p['count']) for p in parts if p['kind'] == 'item'):
            changed += 1
            print(f'{r["dex"]} {r["name"]}: ' + '; '.join(
                f'{p["count"]} x {ps.item_name(p["item"]) if "item" in p else p.get("note", p["label"])}'
                + (f' [{p["label"]}]' if p.get('group') else '') for p in parts))
        out.append(r)
    out += [r for t, r in old.items() if t not in {x['type'] for x in out}]
    with open(RECIPES, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=0)
    print(f'{len(out)} recipes, {changed} changed')


if __name__ == '__main__':
    main()
