"""Build Unlimited Storage Range for Recompia (a Modtopia code mod) into
dist/recompia_unlimited_crafting_storage_range-<version>.pkmod (+ .sha256),
and dist/recompia_unlimited_storage_range-<version>.zip with both and the README. The .pkmod and the mod id keep the mod's old name:
the Modtopia hub finds releases and ratings by it, Recompia the player's settings.

Usage:  py recompia\\unlimited-crafting-storage-range\\build.py [--zig PATH] [--clang PATH] [--full-zig PATH] [--ndk PATH]

Writes mod.toml, compiles src/unlimited_crafting_storage_range.c for windows-x64 (mod.dll), linux-x64 (mod.so),
linux-arm64 and macos-arm64 (with a full zig: --full-zig) and android-arm64 (with the Android NDK: --ndk), and packs mod.toml + bin/ into the .pkmod (a zip). The compilers are found as in ../play-as-pokemon/build.py, whose helpers
this uses: zig (--zig, ZIG, PATH; Recompia ships one at <install>/tools/build/zig/zig.exe), and for the Linux library
clang + ld.lld when that zig has no Linux headers (--clang, CLANG, PATH; llvm-mingw works).
"""
import argparse, importlib.util, os, shutil, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
DIST = os.path.join(REPO, 'dist')
PAP = os.path.join(REPO, 'recompia', 'play-as-pokemon')

# The mod's first name. Keep it: the Modtopia hub finds the file by it, and updates and settings are kept by it.
MOD_ID = 'unlimited_crafting_storage_range'
VERSION = '1.4.0'
OUT_NAME = f'recompia_{MOD_ID}-{VERSION}'

HOOKS = [
    ('scan_local', 0x7504F0, 0x97EC1E55, 'bl right after the station\'s own scan: station x19'),
    ('scan_shared', 0x7505E8, 0xAA1403E0, 'mov x0, x20 right after the scan for a station in use: station x20, flag w21, player w19'),
    ('range_count', 0x5B1C84, 0xD503237F, 'slot range for counting (entry): w1 kind, w2 index, x4 *start, x5 *count'),
    ('range_take', 0x2EE4BC, 0xD503237F, 'slot range for checking and taking (entry): w0 kind, w1 index, x2 *start, x3 *count'),
    # 1.3.0, cooking
    ('cook_state', 0xE5F340, 0xD503237F, 'the cooking menu changes state (entry): x0 menu, w1 state, 2 = the ingredient menu opens'),
    ('cook_guide', 0xE606C0, 0xD503237F, 'after a change of state (entry): x0 menu'),
    ('cook_first', 0xE5F464, 0xB4FFFF40, 'after a bag slot read, looking for the first ingredient: x0 slot, w20 number, x19 menu'),
    ('cook_filter', 0xE6247C, 0xB4000300, 'after a bag slot read, can it be picked: x0 slot, w20 number, x19 menu'),
    ('cook_pick', 0xE6292C, 0xB40002C0, 'after a bag slot read, when one is picked: x0 slot, w20 number, x19 menu'),
    ('cook_cell', 0xFE4AD4, 0xAA0003FB, 'after the slot read of a bag screen cell: x0 slot, w26 number, the panel in x20 (2.0.1) or x19'),
    ('cook_open', 0xFEDD48, 0xB941A269, 'the bag screen opens, after reading the bag size: w0 size, x19 screen'),
    ('cook_rows', 0xFEB410, 0x14000009, 'the cells of a bag page, after reading the bag size: w0 size, x20 panel'),
    ('cook_pages', 0xFEB55C, 0x14000009, 'the number of bag pages, after reading the bag size: w0 size, x19 panel'),
    ('cook_dishes', 0xE609D4, 0x52800028, 'after counting the dishes the bag is good for: w0 count, w19 player, sp+0x18 the ingredients'),
    ('cook_take', 0x758388, 0xD503237F, 'cooking takes an ingredient (entry): x0 station, w1 item, w2 count, w3 bag slot, w4 a guest asked'),
    # 1.4.0, the 3D printer. The counts: w0 = how many the bag holds
    ('print_list', 0xF7C6B4, 0xB94013E9, 'after a count for a photo in the list: the item at sp+0x10'),
    ('print_ask', 0x1024188, 0x528000C8, 'after the count for a thing that is being printed already: the item at x29-8'),
    ('print_open', 0x10246A0, 0x785F43A9, 'after the count when the "how many" window opens: the item at x29-0x10'),
    ('print_confirm', 0x1021E30, 0x2A0003E8, 'after the count when the number is chosen: the item at x19+0x40'),
    ('print_start', 0x7FA514, 0x794033B7, 'after the last count: the item in w22'),
    ('print_pay', 0x7FA548, 0x97EBB883, 'bl that takes the payment from the bag: x1 -> item +8, u16 count +0xC'),
]
# 1.2.0: the same points in game 3.0.0 (main build 24b7f2793553d9d2); the other places that differ are in src/layout.h
HOOKS_300 = {
    'scan_local': (0x7D8190, 0x97EA7ABE),
    'scan_shared': (0x7D8288, 0xAA1403E0),
    'range_count': (0x61A9C4, 0xD503237F),
    'range_take': (0x31D290, 0xD503237F),
    'cook_state': (0xF53A00, 0xD503237F),
    'cook_guide': (0xF54D80, 0xD503237F),
    'cook_first': (0xF53B24, 0xB4FFFF40),
    'cook_filter': (0xF56D3C, 0xB4000300),
    'cook_pick': (0xF571EC, 0xB40002C0),
    'cook_cell': (0x10FDE8C, 0xAA0003FB),
    'cook_open': (0x11070B0, 0xB941A269),
    'cook_rows': (0x1104530, 0x14000009),
    'cook_pages': (0x110467C, 0x14000009),
    'cook_dishes': (0xF55094, 0x52800028),
    'cook_take': (0x7E0188, 0xD503237F),
    'print_list': (0x1090014, 0xB94013E9),
    'print_ask': (0x1140D48, 0x528000C8),
    'print_open': (0x1141280, 0x785F43A9),
    'print_confirm': (0x113E4F0, 0x2A0003E8),
    'print_start': (0x88DA58, 0x794033B7),
    'print_pay': (0x88DA8C, 0x97EA2664),
}

DESCRIPTION = (
    "Craft, cook and 3D print with everything in your storage boxes, chests, crates and Portal Pods, at any distance. "
    "Items come from storage first, then your bag.")


def load_pap_build():
    spec = importlib.util.spec_from_file_location('pap_build', os.path.join(PAP, 'build.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_mod_toml(pap, launcher_2_0_1=False):
    L = [
        '# Generated by build.py: edit it there.',
        f'id = "{MOD_ID}"',
        'name = "Unlimited Storage Range"',
        f'version = "{VERSION}"',
        'authors = ["cycalo"]',
        f'description = {pap.toml_str(DESCRIPTION)}',
        'license = "GPL-3.0-or-later"',
        'homepage = "https://github.com/cycalo/Pokopia-Editor"',
        'loader = ">=0.6.0 <1.0.0"',
        'game = ["2.0.1", "3.0.0"]',
        'platforms = ["windows-x64", "linux-x64", "linux-arm64", "macos-arm64", "android-arm64"]   # the libraries in bin/',
        'affects = "gameplay"',
        '',
        '[[settings]]',
        'key = "cooking"',
        'type = "bool"',
        'default = true',
        'label = "Cook with ingredients from storage"',
        'description = "The ingredient menu lists your bag and all your storage together. Off: cooking uses your bag only."',
        '',
        '[[settings]]',
        'key = "printing"',
        'type = "bool"',
        'default = true',
        'label = "3D print with Pokémetal from storage"',
        'description = "The 3D printer uses the Pokémetal and rare Pokémetal in your storage first, then your bag. Off: your bag only."',
        '',
        '# Every code patch of the emulator version (an IPS for main build 76a489f3bd3642fa), as a take_over point.',
    ]
    points = {'2.0.1': HOOKS, '3.0.0': [(name, *HOOKS_300[name], what) for name, _, _, what in HOOKS]}
    if launcher_2_0_1:   # see --launcher-0.25
        L.append('# For game 3.0.0 only. Recompia 0.25.0 to 0.25.3 read the 2.0.1 list on game 3.0.0 too, so it holds the 3.0.0 places (build.py --launcher-0.25).')
        points['2.0.1'] = points['3.0.0']
    for game, rows in points.items():
        for name, off, word, what in rows:
            L += ['', f'[[hooks."{game}"]]', f'name = "{name}"   # {what}', f'target = "main+{off:#x}"', f'word = {word:#010x}',
                  'kind = "take_over"']
    with open(os.path.join(HERE, 'mod.toml'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(L) + '\n')


def build_linux_with_clang(pap, clang, flags, src, dst):
    work = os.path.join(HERE, 'build', 'linux-sdk')
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(os.path.join(work, 'include'))
    for name, text in pap.LINUX_SHIM.items():
        with open(os.path.join(work, 'include', name), 'w', encoding='ascii', newline='\n') as f:
            f.write(text)
    for name, text in (('libc_stub.c', pap.LIBC_STUB), ('libc.map', pap.LIBC_VERSIONS)):
        with open(os.path.join(work, name), 'w', encoding='ascii', newline='\n') as f:
            f.write(text)
    libc = os.path.join(work, 'libc.so.6')
    base = [clang, '-target', 'x86_64-linux-gnu', '-ffreestanding', '-nostdlib', '-shared', '-fPIC', '-fuse-ld=lld']
    cmds = [base + ['-Wl,-soname,libc.so.6', '-Wl,--version-script,' + os.path.join(work, 'libc.map'), '-o', libc,
                    os.path.join(work, 'libc_stub.c')],
            base + [*flags, '-nostdlibinc', '-isystem', os.path.join(work, 'include'), '-fvisibility=hidden',
                    '-Wl,--no-undefined', '-Wl,-z,now', '-Wl,-z,relro', '-o', dst, src, libc]]
    for cmd in cmds:
        print(' '.join(cmd))
        if subprocess.run(cmd).returncode:
            return False
    return True


def compile_all(pap, zig, clang, full_zig, ndk, out):
    src = os.path.join(HERE, 'src', f'{MOD_ID}.c')
    flags = ['-std=c11', '-O2', '-Wall', '-Wextra', '-Wno-unused-parameter', '-Werror', '-I', os.path.join(PAP, 'include'),
             '-I', os.path.join(HERE, 'src')]
    targets = [('windows-x64', 'x86_64-windows-gnu', 'mod.dll', []),
               ('linux-x64', 'x86_64-linux-gnu', 'mod.so', ['-fPIC', '-fvisibility=hidden'])]
    built = []
    for plat, triple, lib, extra in targets:
        d = os.path.join(out, 'bin', plat)
        os.makedirs(d, exist_ok=True)
        dst = os.path.join(d, lib)
        cmd = [zig, 'cc', '-target', triple, '-shared', *flags, *extra, '-o', dst, src]
        print(' '.join(cmd))
        if subprocess.run(cmd).returncode:
            if plat != 'linux-x64':
                sys.exit(f'the {plat} build failed')
            print('note: this zig cannot build the Linux library (no Linux headers); trying clang + lld')
            if not clang:
                sys.exit('no clang with ld.lld for the Linux library: pass --clang PATH (any LLVM, e.g. llvm-mingw)')
            if not build_linux_with_clang(pap, clang, flags, src, dst):
                sys.exit('the linux-x64 build failed')
        for junk in ('mod.lib', 'mod.pdb', f'{MOD_ID}.lib'):
            p = os.path.join(d, junk)
            if os.path.exists(p):
                os.remove(p)
        built.append(f'bin/{plat}/{lib}')
    built += pap.build_arm(full_zig, flags, src, out)
    built.append(pap.build_android(ndk, flags, src, os.path.join(out, 'bin', 'android-arm64', 'mod.so')))
    return built


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--zig')
    ap.add_argument('--clang', help='clang with ld.lld beside it, for the Linux library when zig has no Linux headers')
    ap.add_argument('--full-zig', help='zig with the Linux and Mac headers (pip install ziglang)')
    ap.add_argument('--ndk', help='Android NDK folder (r27 or newer)')
    ap.add_argument('--launcher-0.25', dest='launcher', action='store_true',
                    help='the build for game 3.0.0 only, for Recompia 0.25.0 to 0.25.3 (as in ../play-as-pokemon/build.py)')
    a = ap.parse_args()
    out_name = OUT_NAME + ('-game3.0.0' if a.launcher else '')
    pap = load_pap_build()
    write_mod_toml(pap, a.launcher)
    stage = os.path.join(HERE, 'build', 'stage')
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    shutil.copy(os.path.join(HERE, 'mod.toml'), stage)
    files = ['mod.toml'] + compile_all(pap, pap.find_zig(a.zig), pap.find_clang(a.clang), pap.find_full_zig(a.full_zig), pap.find_ndk(a.ndk), stage)
    os.makedirs(DIST, exist_ok=True)
    out = os.path.join(DIST, out_name + '.pkmod')
    sha = pap.pack(stage, files, out)
    with open(out + '.sha256', 'w', encoding='ascii', newline='\n') as f:
        f.write(f'{sha}  {os.path.basename(out)}\n')
    # the download for people who want the README with it
    with zipfile.ZipFile(os.path.join(DIST, out_name.replace('_crafting_', '_') + '.zip'), 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(out, os.path.basename(out))
        z.write(out + '.sha256', os.path.basename(out) + '.sha256')
        z.write(os.path.join(HERE, 'README.md'), 'README.md')
    print(out)
    print('sha256', sha)


if __name__ == '__main__':
    main()
