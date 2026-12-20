"""Build the emulator / Switch (SD card) version of Unlimited Storage Range from storage.c: one IPS32 patch per game version.

  py mods\\unlimited-crafting-storage-range\\src\\build_emulator.py --llvm DIR_WITH_clang_ld.lld_llvm-objcopy_llvm-objdump

The code goes into the unused end of main's last code page; the places of the game in SITES branch to it. The addresses are the Recompia
mod's (recompia/unlimited-crafting-storage-range/src/layout.h and build.py). Every address in the result is PC-relative, so it runs wherever
the system loads main. Writes files/<build id>.ips; the system picks the one for its game.
"""
import argparse, importlib.util, os, re, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(MOD))
RECOMPIA = os.path.join(REPO, 'recompia', 'unlimited-crafting-storage-range')
MAIN_TEXT = os.path.join(REPO, 're', 'build')   # main's code, unpatched
# cave: from the end of main's code to the end of its last page. ram: a page behind main's own variables (zero at start, main's bss
# goes on to 0x3D20000 / 0x3EA0000), clear of Play as Pokemon's (its build_emulator.py: 0x3D15000 / 0x3E9F000, and 0x3D14C00 / 0x3E9DC00).
# panel: the register that holds the bag panel where it reads a cell.
GAMES = {
    '2.0.1': dict(build_id='76A489F3BD3642FA5E18BD83D32C98BACC5F7D0E', text='main_text.bin', cave=(0x2749480, 0x274A000), ram=0x3D16000, panel='x20'),
    '3.0.0': dict(build_id='24B7F2793553D9D274609FDD0DB4B90F032C50DB', text='main_text_300.bin', cave=(0x288F600, 0x2890000), ram=0x3E9E000, panel='x19'),
}
# The Recompia mod's hook points -> how the patch does the same:
#   'entry'  the function's first instruction (pacibsp) becomes `b ours`; the name is the rest of the function, from its second instruction
#   'call'   the `bl` at or just before the point becomes `bl ours`; the name is the game function it called ('' = ours does not need it)
#   'here'   the instruction itself becomes `bl ours`
SITES = {
    'scan_local': ('call', 'at_scan_local', 'F_AFTER_A'), 'scan_shared': ('here', 'at_scan_shared', ''),
    'range_count': ('entry', 'range_count', 'F_COUNT_BODY'), 'range_take': ('entry', 'range_take', 'F_CHECK_BODY'),
    'cook_state': ('entry', 'cook_state', 'F_STATE_BODY'), 'cook_guide': ('entry', 'cook_guide', 'F_GUIDE_BODY'),
    'cook_take': ('entry', 'cook_take', 'F_TAKE_FOOD_BODY'),
    'cook_first': ('call', 'at_slot', 'F_SLOT'), 'cook_filter': ('call', 'at_slot', 'F_SLOT'), 'cook_pick': ('call', 'at_slot', 'F_SLOT'),
    'cook_cell': ('call', 'at_cell', 'F_CELL'),
    'cook_open': ('call', 'at_open', 'F_SIZE'), 'cook_rows': ('call', 'at_rows', 'F_SIZE'), 'cook_pages': ('call', 'at_pages', 'F_SIZE'),
    'cook_dishes': ('call', 'cook_dishes', 'F_DISHES'),
    **{n: ('call', 'print_count', 'F_COUNT') for n in ('print_list', 'print_ask', 'print_open', 'print_confirm', 'print_start')},
    'print_pay': ('call', 'print_pay', 'F_PAY'),
}
PACIBSP, SCAN_SHARED = 0xD503237F, 0xAA1403E0   # mov x0, x20: at_scan_shared gives the same x0
PC_RELATIVE = {'R_AARCH64_ADR_PREL_PG_HI21', 'R_AARCH64_ADD_ABS_LO12_NC', 'R_AARCH64_CALL26', 'R_AARCH64_JUMP26', 'R_AARCH64_CONDBR19'
               } | {f'R_AARCH64_LDST{n}_ABS_LO12_NC' for n in (8, 16, 32, 64)}


def recompia_build():
    spec = importlib.util.spec_from_file_location('recompia_build', os.path.join(RECOMPIA, 'build.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def layout(game):
    with open(os.path.join(RECOMPIA, 'src', 'layout.h'), encoding='utf-8') as f:
        rows = re.findall(r'X\((\w+),\s*(0x\w+),\s*(0x\w+)\)', f.read())
    return {n: int(b if game == '3.0.0' else a, 0) for n, a, b in rows}


def branch(at, to, link):
    d = (to - at) // 4
    assert -(1 << 25) <= d < (1 << 25)
    return (0x94000000 if link else 0x14000000) | (d & 0x3FFFFFF)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(' '.join(cmd) + '\n' + r.stdout + r.stderr)
    return r.stdout


def find_sites(text, hooks):
    """[(main offset, link, our symbol)] and {game symbol: main offset}, read from the game's own instructions."""
    word = lambda o: struct.unpack_from('<I', text, o)[0]
    sites, syms = [], {}
    for name, off, expect in hooks:
        assert word(off) == expect, f'{name}: main+{off:#x} is not {expect:#x}'
        kind, ours, game = SITES[name]
        if kind == 'entry':
            assert expect == PACIBSP
            to = off + 4
        elif kind == 'here':
            assert expect == SCAN_SHARED
        else:
            off = next(o for o in (off, off - 4, off - 8) if word(o) >> 26 == 0x25)   # the bl
            d = word(off) & 0x3FFFFFF
            to = off + 4 * (d - (1 << 26) if d >> 25 else d)
        if game:
            assert syms.setdefault(game, to) == to, f'{name}: calls main+{to:#x}, not {game}'
        sites.append((off, kind != 'entry', ours))
    return sites, syms


def build(tool, game, g, hooks):
    L = layout(game)
    text = open(os.path.join(MAIN_TEXT, g['text']), 'rb').read()
    cave, cave_end = g['cave']
    assert len(text) in (cave, cave_end) and not any(text[cave:cave_end]), 'the cave is in use'
    sites, syms = find_sites(text, hooks)
    syms.update({k: L[k] for k in ('F_IS_GUEST', 'F_PLAYER_BY_IDX', 'F_ADD_BOX', 'F_IS_VISITOR', 'F_BAG', 'F_INGREDIENT_OK', 'G_SAVE')},
                GLOBALS=L['G_MGR'], TABLES=L['T_SIZE'], ram=g['ram'])
    places = {k: L[k] for k in ('REGISTRY', 'LIST', 'H_PLAYER', 'GIMMICK_MAP', 'VF_KIND', 'POOL', 'TABLE_ITEM', 'ITEM_FLAGS', 'ITEM_MAX', 'USE_SLOT')}
    places.update({k: L[k] - L['T_SIZE'] for k in ('T_NINST', 'T_REGBASE')}, **{k: L[k] - L['G_MGR'] for k in ('G_MGR', 'G_TABLES', 'G_HOLDER')})
    flags = ['-target', 'aarch64-none-elf', '-march=armv8.3-a', '-Oz', '-std=gnu11', '-ffreestanding', '-fno-builtin', '-fno-pic', '-fno-pie',
             '-fomit-frame-pointer', '-mgeneral-regs-only', '-fno-jump-tables', '-fno-stack-protector', '-fno-unwind-tables',
             '-fno-asynchronous-unwind-tables', '-Wall', '-Wextra', '-Werror']
    with tempfile.TemporaryDirectory() as tmp:
        obj, script, elf, blob = (os.path.join(tmp, n) for n in ('storage.o', 'storage.ld', 'storage.elf', 'storage.bin'))
        with open(os.path.join(tmp, 'places.h'), 'w') as f:
            f.write(''.join(f'#define {k} {v:#x}\n' for k, v in places.items()) + f'#define CELL_PANEL "{g["panel"]}"\n')
        run([tool('clang'), *flags, '-I', tmp, '-c', os.path.join(HERE, 'storage.c'), '-o', obj])
        bad = [l for l in run([tool('llvm-objdump'), '-r', obj]).splitlines() if 'R_AARCH64' in l and l.split()[1] not in PC_RELATIVE]
        assert not bad, 'relocations that depend on where main is loaded:\n' + '\n'.join(bad)
        with open(script, 'w') as f:
            f.write(''.join(f'{k} = {v:#x};\n' for k, v in syms.items()))
            f.write(f'SECTIONS {{\n  . = {cave:#x};\n  .text : {{ *(.text .text.*) }}\n'
                    '  .left : { *(.rodata .rodata.* .data .data.* .bss .bss.* COMMON) }\n'
                    '  ASSERT(SIZEOF(.left) == 0, "only code fits here")\n'
                    '  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.ARM.attributes) *(.llvm_addrsig) }\n}\n')
        run([tool('ld.lld'), '-T', script, '-nostdlib', '--no-undefined', '--no-relax', '-o', elf, obj])
        have = {p[-1]: int(p[0], 16) for p in (l.split() for l in run([tool('llvm-objdump'), '-t', elf]).splitlines())
                if len(p) >= 2 and re.fullmatch('[0-9a-f]{16}', p[0])}
        run([tool('llvm-objcopy'), '-O', 'binary', '-j', '.text', elf, blob])
        code = open(blob, 'rb').read()
    assert cave + len(code) <= cave_end, f'{len(code)} bytes, {cave_end - cave} fit'
    recs = [(cave, code)] + [(off, struct.pack('<I', branch(off, have[ours], link))) for off, link, ours in sites]
    assert len({off for off, _ in recs}) == len(hooks) + 1
    o = bytearray(b'IPS32')
    for off, data in sorted(recs):
        o += struct.pack('>IH', off + 0x100, len(data)) + data
    with open(os.path.join(MOD, 'files', g['build_id'] + '.ips'), 'wb') as f:
        f.write(o + b'EEOF')
    print(f'game {game}: {len(code)} of {cave_end - cave} bytes at main+{cave:#x}; {len(sites)} places')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--llvm', required=True, help='folder with clang, ld.lld, llvm-objcopy, llvm-objdump (llvm-mingw has them)')
    a = ap.parse_args()
    tool = lambda n: os.path.join(a.llvm, n + ('.exe' if os.name == 'nt' else ''))
    rb = recompia_build()
    for game, g in GAMES.items():
        build(tool, game, g, [(h[0], *(h[1:3] if game == '2.0.1' else rb.HOOKS_300[h[0]])) for h in rb.HOOKS])


if __name__ == '__main__':
    main()
