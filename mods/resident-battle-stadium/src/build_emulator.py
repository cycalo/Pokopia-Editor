"""Build the emulator / Switch (SD card) version of Resident Battle Stadium from the Recompia mod's own source.

  python mods\\resident-battle-stadium\\src\\build_emulator.py --zig PATH [--test]

Needs build/engine.js, build/arena_blocks.h and build/quickjs in recompia/battle-stadium (see its README.md), a full zig (for example
`pip install ziglang`), and the game's main in re/build/main_text_300.bin (its code, unpatched) to check the places it patches.

The battle engine is 2 MB of JavaScript and needs about 20 MB to run, so unlike the other mods this one does not fit into main: it is a
module of its own. Two files, for game 3.0.0 only:

  files/subsdk1              recompia/battle-stadium/src/stadium.c (with STADIUM_SWITCH), QuickJS and src/switch/ as a module (NSO)
  files/<build id>.ips       one branch at each hook point (HOOKS) and at the game's calls of nn::hid::GetNpadState, to a few stubs in main

Where the module is, counted from main, is not known before the game runs: emulators and Atmosphere put the modules back to back, a Switch 2
does not (it can be further away than a branch reaches). So the two never point at each other: the module finds main when it is loaded
(host.c host_start) and writes the addresses of its entries into TABLE, in main's spare memory; the stubs jump there. Until then, and
without the module, the stubs run the game's own instruction.

Nothing in main is moved, and nothing here uses a place the other two mods use (checked).
--test: with the test commands of src/devtest.h, into build/ instead of files/.
"""
import argparse, glob, hashlib, importlib.util, os, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(MOD))
RECOMPIA = os.path.join(REPO, 'recompia', 'battle-stadium')
SWITCH = os.path.join(HERE, 'switch')
BUILD = os.path.join(HERE, 'build')
FILES = os.path.join(MOD, 'files')
BUILD_ID = '24B7F2793553D9D274609FDD0DB4B90F032C50DB'
# The stubs: the end of a function no known code asks for (Play as Pokemon's second cave; its build_emulator.py leaves this part alone)
STUBS, STUBS_END = 0x73F398, 0x73F4D8       # host.h has the first
# One address for each hook, then one for each of PADS: behind main's own variables, after Unlimited Storage Range's (0x3E9E000 to 0x3E9EF28)
TABLE, TABLE_END = 0x3E9EF80, 0x3E9F000     # host.h has the first

# In the order of host.c's HOOK_*: name, main offset, the instruction there, its place in the Recompia mod's list (None: only here).
# player_tick is one instruction before the Recompia mod's: Play as Pokemon's emulator version branches away at that one.
HOOKS = [
    ('player_tick', 0x329ee4, 0xf9410508), ('ai_tick', 0x34cb80, 0xd503237f), ('save_ready', 0x616a00, 0xd503237f), ('cam_before', 0x2058148, 0x94000024),
    ('cam_after', 0x205814c, 0x39458668), ('ears', 0x24bb78, 0xf9401ec0), ('music_volume', 0x10bd88, 0xd503237f),
    ('nvn_procs', 0x12908bc, 0xa9414ff4),       # the end of nvnLoadCProcs: x19 = nvnDeviceGetProcAddress, x20 = the device
]
PADS = {0x288CA30: 'fullkey', 0x288CA40: 'handheld', 0x288CA50: 'joydual'}      # the imports of GetNpadState; their callers go through pad_* in host.c
PUSH, POP, BR = 0xA9BF47F0, 0xA8C147F0, 0xD61F0200      # stp x16, x17, [sp, #-16]! / ldp x16, x17, [sp], #16 / br x16


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(' '.join(cmd) + '\n' + r.stdout + r.stderr)
    return r.stdout


def branch(at, to, link=False):
    d = (to - at) >> 2
    assert -(1 << 25) <= d < (1 << 25)
    return (0x94000000 if link else 0x14000000) | (d & 0x3FFFFFF)


def target(at, word):
    d = word & 0x3FFFFFF
    return at + 4 * (d - (1 << 26) if d >> 25 else d)


def stubs():
    """The code in main -> its words, {hook: its stub}, {hook: where it goes on after the module}, {import: its stub}.
    hook: x16 and x17 go on the stack (the game may be using them), x16 = the module's entry, there. Back from the module (x16 and x17 are
    still on the stack), or with no module: the game's own instruction and on with the next. pad: a call, which may change x16."""
    w, enter, leave, pads = [], {}, {}, {}
    here = lambda: STUBS + 4 * len(w)
    def load(n):
        at = TABLE + 8 * n
        d = (at >> 12) - (here() >> 12)
        w.append(0x90000010 | (d & 3) << 29 | (d >> 2 & 0x7FFFF) << 5)          # adrp x16
        w.append(0xF9400210 | (at & 0xFFF) // 8 << 10)                          # ldr x16, [x16, #..]
        w.extend((0xB4000050, BR))                                              # cbz x16, the one after the next; br x16
    for n, (name, off, word) in enumerate(HOOKS):
        enter[name] = here()
        w.append(PUSH)
        load(n)
        leave[name] = here()
        w.append(POP)
        w.append(branch(here(), target(off, word), True) if word >> 26 == 0x25 else word)
        w.append(branch(here(), off + 4))
    for n, (plt, name) in enumerate(PADS.items()):
        pads[plt] = here()
        load(len(HOOKS) + n)
        w.append(branch(here(), plt))
    assert here() <= STUBS_END and TABLE + 8 * (len(HOOKS) + len(PADS)) <= TABLE_END, hex(here())
    return w, enter, leave, pads


def trampolines(leave):
    """One for each hook point: every register goes into an MtHookCtx (host.h), host_hook runs, and then either back to the stub (0), or out of
    the game's function with x0 and v0 from the MtHookCtx (1). The stub has left x16 and x17 on the stack, at sp + 0x320 here."""
    o = ['.section .text.entry, "ax", %progbits', '.p2align 2']
    save = [f'  stp x{i}, x{i + 1}, [sp, #{8 * i:#x}]' for i in range(0, 30, 2)]
    vs = [f'  stp q{i}, q{i + 1}, [sp, #{0x110 + 16 * i:#x}]' for i in range(0, 32, 2)]
    for n, (name, off, word) in enumerate(HOOKS):
        o += [f'.global tramp_{name}', f'.hidden tramp_{name}', f'tramp_{name}:', '  hint #34', '  sub sp, sp, #0x320', '  str x30, [sp, #0xf0]', '  bl save_all', f'  mov w0, #{n}',
              '  mov x1, sp', '  bl host_hook', '  str w0, [sp, #0x108]', '  bl restore_all', '  ldr x30, [sp, #0x108]', '  cbnz w30, 1f', '  ldr x30, [sp, #0xf0]', '  add sp, sp, #0x320',
              '  adrp x16, g_main', '  ldr x16, [x16, :lo12:g_main]', f'  movz x17, #{leave[name] & 0xFFFF:#x}', f'  movk x17, #{leave[name] >> 16:#x}, lsl #16', '  add x16, x16, x17', '  br x16',
              '1:ldr x30, [sp, #0xf0]', '  add sp, sp, #0x330', '  ret']
    o += ['save_all:', *save, '  add x11, sp, #0x320', '  ldp x9, x10, [x11]', '  stp x9, x10, [sp, #0x80]', '  add x9, sp, #0x330', '  str x9, [sp, #0xf8]', '  mrs x9, nzcv', '  str x9, [sp, #0x100]', *vs, '  ret']
    o += ['restore_all:', *[l.replace('stp', 'ldp') for l in vs], '  ldp x9, x10, [sp, #0x80]', '  add x11, sp, #0x320', '  stp x9, x10, [x11]', '  ldr x9, [sp, #0x100]', '  msr nzcv, x9',
          *[l.replace('stp', 'ldp') for l in save], '  ret']
    # what host_start writes into TABLE
    o += ['.section .data.rel.ro.entries, "aw", %progbits', '.p2align 3', '.global host_entries', '.hidden host_entries', 'host_entries:', *[f'  .quad tramp_{h[0]}' for h in HOOKS],
          *[f'  .quad pad_{n}' for n in PADS.values()]]
    return '\n'.join(o) + '\n.hidden host_hook, g_main, ' + ', '.join(f'pad_{n}' for n in PADS.values()) + '\n'


def font():
    """font.h: the letters as pictures of 44 by 84, from Cascadia Mono (SIL Open Font License 1.1)"""
    from PIL import Image, ImageDraw, ImageFont
    W, H = 44, 84
    extra = 'éÉèêàâäöüñçß♀♂’‘“”…–×½°'
    face = ImageFont.truetype(os.path.join(SWITCH, 'CascadiaMono.ttf'), 72)
    try:
        face.set_variation_by_axes([500])
    except (OSError, NotImplementedError):
        pass
    up, down = face.getmetrics()
    data = bytearray()
    for ch in [chr(i) for i in range(32, 127)] + list(extra):
        im = Image.new('L', (W, H))
        ImageDraw.Draw(im).text(((W - face.getlength(ch)) / 2, (H - up - down) / 2), ch, 255, face)
        data += im.tobytes()
    rows = [', '.join(map(str, data[i:i + 64])) for i in range(0, len(data), 64)]
    with open(os.path.join(BUILD, 'font.h'), 'w', newline='\n') as f:
        f.write(f'enum {{ FONT_W = {W}, FONT_H = {H}, FONT_MORE = {len(extra)} }};\nstatic const uint16_t FONT_EXTRA[] = {{{", ".join(str(ord(c)) for c in extra)}}};\n'
                'static const uint8_t FONT[] = {\n' + ',\n'.join(rows) + '};\n')


class Elf:
    def __init__(self, path):
        self.d = open(path, 'rb').read()
        shoff, = struct.unpack_from('<Q', self.d, 0x28)
        size, n, names = struct.unpack_from('<3H', self.d, 0x3A)
        raw = [struct.unpack_from('<IIQQQQIIQQ', self.d, shoff + i * size) for i in range(n)]
        name = lambda t, o: self.d[raw[t][4] + o:self.d.index(b'\0', raw[t][4] + o)].decode()
        self.sections = {name(names, s[0]): dict(type=s[1], flags=s[2], at=s[3], off=s[4], size=s[5], link=s[6]) for s in raw}
        t = self.sections['.symtab']
        self.symbols, self.undefined = {}, []
        for i in range(t['off'], t['off'] + t['size'], 24):
            n, info, _, shn, value, _ = struct.unpack_from('<IBBHQQ', self.d, i)
            if shn:
                self.symbols[name(t['link'], n)] = value
            elif n:
                self.undefined.append(name(t['link'], n))


def lz4(data):
    """One block of LZ4 (a plain greedy search): what the loader unpacks"""
    out, table, i, start, n = bytearray(), {}, 0, 0, len(data)
    def length(v):
        while v >= 255:
            out.append(255)
            v -= 255
        out.append(v)
    def emit(lit, off, m):
        a, b = len(lit), m - 4 if m else 0
        out.append(min(a, 15) << 4 | min(b, 15))
        if a >= 15:
            length(a - 15)
        out.extend(lit)
        if m:
            out.extend(struct.pack('<H', off))
            if b >= 15:
                length(b - 15)
    while i < n - 12:
        k = data[i:i + 4]
        j = table.get(k)
        table[k] = i
        if j is None or i - j > 65535:
            i += 1
            continue
        m = 4
        while i + m + 64 < n - 5 and data[j + m:j + m + 64] == data[i + m:i + m + 64]:
            m += 64
        while i + m < n - 5 and data[j + m] == data[i + m]:
            m += 1
        emit(data[start:i], i - j, m)
        i += m
        start = i
    emit(data[start:], 0, 0)
    return bytes(out)


def unlz4(src, n):
    o, i = bytearray(), 0
    while i < len(src):
        t = src[i]; i += 1
        def more(v):
            nonlocal i
            if v == 15:
                while True:
                    b = src[i]; i += 1; v += b
                    if b != 255:
                        break
            return v
        l = more(t >> 4); o += src[i:i + l]; i += l
        if i >= len(src):
            break
        off = src[i] | src[i + 1] << 8; i += 2
        m = more(t & 15) + 4; s = len(o) - off
        while m > 0:
            part = o[s:s + min(m, off)]; o += part; m -= len(part); s += len(part)
    assert len(o) == n
    return bytes(o)


def nso(image, text, ro, data, bss, module_id):
    """image: the three parts at their places; text, ro, data: (at, size)"""
    parts = [image[a:a + n] for a, n in (text, ro, data)]
    packed = [lz4(p) for p in parts]
    assert all(unlz4(q, len(p)) == p for p, q in zip(parts, packed))
    h, off, offs = bytearray(0x100), 0x101, []
    for q in packed:
        offs.append(off)
        off += len(q)
    struct.pack_into('<4sIII', h, 0, b'NSO0', 0, 0, 0x3F)       # all three packed, and their hashes to be checked
    for i, ((a, n), last) in enumerate(zip((text, ro, data), (0x100, 1, bss))):
        struct.pack_into('<IIII', h, 0x10 + 16 * i, offs[i], a, n, last)
        struct.pack_into('<I', h, 0x60 + 4 * i, len(packed[i]))
        h[0xA0 + 32 * i:0xC0 + 32 * i] = hashlib.sha256(parts[i]).digest()
    h[0x40:0x54] = module_id
    return bytes(h) + b'\0' + b''.join(packed)


def write_ips32(recs):
    return b'IPS32' + b''.join((off + 0x100).to_bytes(4, 'big') + len(d).to_bytes(2, 'big') + d for off, d in sorted(recs)) + b'EEOF'


def ips_places(path):
    d, i, out = open(path, 'rb').read(), 5, set()
    while d[i:i + 4] != b'EEOF':
        off, n = int.from_bytes(d[i:i + 4], 'big') - 0x100, int.from_bytes(d[i + 4:i + 6], 'big')
        out.update(range(off & ~3, off + n, 4))
        i += 6 + n
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--zig', required=True)
    ap.add_argument('--test', action='store_true')
    ap.add_argument('--re', default=os.path.join(REPO, 're', 'build'), help='folder with main_text_300.bin and sdk_symbols_300.txt (names the system offers)')
    a = ap.parse_args()
    os.makedirs(BUILD, exist_ok=True)
    text = open(os.path.join(a.re, 'main_text_300.bin'), 'rb').read()
    for name, off, word in HOOKS:
        assert struct.unpack_from('<I', text, off)[0] == word, f'{name}: main+{off:#x} is not {word:#x}'
    words, enter, leave, pads = stubs()
    with open(os.path.join(BUILD, 'trampolines.S'), 'w', newline='\n') as f:
        f.write(trampolines(leave))
    if not os.path.isfile(os.path.join(BUILD, 'font.h')):
        font()
    rb = os.path.join(RECOMPIA, 'build')
    cc = [a.zig, 'cc', '-target', 'aarch64-linux-musl', '-c', '-fPIC', '-fvisibility=hidden', '-mno-outline-atomics', '-mbranch-protection=bti', '-fno-stack-protector', '-fno-unwind-tables',
          '-fno-asynchronous-unwind-tables', '-fno-sanitize=undefined', '-ffunction-sections', '-fdata-sections', '-ffixed-x18', '-D_GNU_SOURCE']
    warn = ['-Wall', '-Wextra', '-Werror', '-Wno-unused-function', '-Wno-unused-parameter']
    inc = [x for d in (os.path.join(RECOMPIA, 'include'), os.path.join(RECOMPIA, 'src'), rb, os.path.join(rb, 'quickjs'), SWITCH, BUILD) for x in ('-I', d)]
    objs = []
    for s in ('quickjs', 'libregexp', 'libunicode', 'dtoa'):
        o = os.path.join(BUILD, s + '.o')
        if not os.path.isfile(o):
            run([*cc, '-O2', '-w', '-o', o, os.path.join(rb, 'quickjs', s + '.c')])
        objs.append(o)
    for s in (os.path.join(RECOMPIA, 'src', 'stadium.c'), *(os.path.join(SWITCH, n) for n in ('host.c', 'draw.c', 'heap.c', 'head.S', 'call.S')), os.path.join(BUILD, 'trampolines.S')):
        o = os.path.join(BUILD, os.path.splitext(os.path.basename(s))[0] + '.o')
        run([*cc, *inc, *([] if s.endswith('.S') else ['-std=gnu2x', '-O2', '-fno-builtin-malloc', *warn, '--embed-dir=' + rb]), '-DSTADIUM_SWITCH', *(['-DSTADIUM_TEST'] if a.test else []), '-o', o, s])
        objs.append(o)
    elf = os.path.join(BUILD, 'stadium-test.elf' if a.test else 'stadium.elf')
    run([a.zig, 'ld.lld', '-shared', '-Bsymbolic', '--hash-style=sysv', '-z', 'norelro', '-z', 'now', '--gc-sections', '-u', 'mod0', '-init', 'host_start', '--allow-shlib-undefined', '-T', os.path.join(SWITCH, 'module.ld'), '-o', elf, *objs])
    e = Elf(elf)
    for bad in ('.init_array', '.tdata', '.tbss'):
        assert bad not in e.sections, bad
    wanted = sorted(set(e.undefined) - {'_DYNAMIC'})
    syms = os.path.join(a.re, 'sdk_symbols_300.txt')
    if os.path.isfile(syms):            # every function it takes from the system's library (its names, one a line) must be there
        have = set(open(syms).read().split())
        missing = [w for w in wanted if w not in have]
        assert not missing, f'not in the sdk: {missing}'
    end, image = max(s['at'] + s['size'] for s in e.sections.values() if s['flags'] & 2 and s['type'] != 8), bytearray()
    image = bytearray(end)
    for s in e.sections.values():
        if s['flags'] & 2 and s['type'] != 8 and s['size']:
            image[s['at']:s['at'] + s['size']] = e.d[s['off']:s['off'] + s['size']]
    S = e.symbols
    recs = [(STUBS, struct.pack(f'<{len(words)}I', *words))] + [(off, struct.pack('<I', branch(off, enter[name]))) for name, off, _ in HOOKS]
    callers = 0
    for i, w in enumerate(struct.unpack(f'<{len(text) // 4}I', text[:len(text) & ~3])):
        if w >> 26 in (0x25, 5) and target(4 * i, w) in PADS:
            assert w >> 26 == 0x25 and 4 * i not in PADS
            recs.append((4 * i, struct.pack('<I', branch(4 * i, pads[target(4 * i, w)], True))))
            callers += 1
    assert callers == 18, callers
    for other in glob.glob(os.path.join(REPO, 'mods', '*', 'files', BUILD_ID + '.ips')):
        if os.path.dirname(os.path.dirname(other)) != MOD:
            assert not ips_places(other) & {at for off, d in recs for at in range(off, off + len(d), 4)}, f'{other} patches the same place'
    page = lambda n: (n + 0xFFF) & ~0xFFF
    ro, data, bss = e.sections['.rodata']['at'], e.sections['.data']['at'] if '.data' in e.sections else e.sections['.dynamic']['at'], e.sections['.bss']
    t_end = max(s['at'] + s['size'] for s in e.sections.values() if s['flags'] & 4)
    r_end = max(s['at'] + s['size'] for s in e.sections.values() if s['flags'] & 2 and ro <= s['at'] < data)
    assert bss['at'] == page(end) and not data & 0xFFF and not ro & 0xFFF
    image += bytes(page(end) - end)
    mod_id = hashlib.sha256(bytes(image)).digest()[:20]
    out = os.path.join(BUILD, 'test') if a.test else FILES
    os.makedirs(out, exist_ok=True)
    blob = nso(bytes(image), (0, t_end), (ro, r_end - ro), (data, page(end) - data), bss['size'], mod_id)
    open(os.path.join(out, 'subsdk1'), 'wb').write(blob)
    open(os.path.join(out, BUILD_ID + '.ips'), 'wb').write(write_ips32(recs))
    if not a.test:
        with open(os.path.join(MOD, 'THIRD_PARTY_LICENSES.txt'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(open(os.path.join(RECOMPIA, 'THIRD_PARTY_LICENSES.txt'), encoding='utf-8').read().rstrip().replace('each under its own MIT license', 'each under its own license')
                    + '\n\n' + '=' * 64 + '\nCascadia Mono: the letters of the menus\nhttps://github.com/microsoft/cascadia-code\n\n'
                    + open(os.path.join(SWITCH, 'CascadiaMono-OFL.txt'), encoding='utf-8').read())
    print(f'{out}: subsdk1 {len(blob)} bytes (code {t_end:#x}, read-only {r_end - ro:#x}, data {page(end) - data:#x}, variables {bss["size"] >> 20} MB), {len(recs) - 1} places in main, stubs {4 * len(words)} of {STUBS_END - STUBS} bytes; '
          f'{len(wanted)} functions from the system, log at module+{S["host_log_text"]:#x}')


if __name__ == '__main__':
    main()
