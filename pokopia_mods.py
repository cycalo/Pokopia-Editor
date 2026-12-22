"""Game mods shipped with Pokopia Editor (mods/<id>/mod.json + files/).

Install into an emulator's load folder, remove again, or export for an emulator or a Switch 2's SD card.
Only files listed in a mod's manifest are ever written or deleted.
"""
import json, os, sys

import pokopia_extras as px

HERE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
MODS_DIR = os.path.join(HERE, 'mods')
LAYOUTS = {'emulator': 'Emulator (Eden, Yuzu and forks)', 'sd': 'Switch 2 SD card (kaiHEN or ns2jb-modloader)'}
# Pokopia is a Switch 2 game, and Atmosphère does not run on a Switch 2. These loaders do, and each reads only its own folder:
# https://github.com/ouncebrew/kaihen/blob/main/layeredfs/README.md, https://github.com/SebaaMG/ns2jb-modloader
SD_ROOTS = ('kaihen', 'ns2jb-modloader')


class Mod:
    def __init__(self, folder):
        self.folder = folder
        with open(os.path.join(folder, 'mod.json'), encoding='utf-8') as f:
            self.meta = json.load(f)
        m = self.meta
        self.id, self.name, self.title_id = m['id'], m['name'], m['title_id']
        # One set of files per game version, all installed together: the system uses the files named after its game's build.
        self.builds = {b['build_id']: b['game'] for b in m['builds']}  # build ID -> game version
        self.kinds = m['files']  # kind -> file name with {build} / {short} (its first 16 digits); kinds: exefs, cheats,
                                 # module (a program file the system loads beside the game's own, e.g. subsdk1: also in the exefs folder)
        self.files = [(kind, build) for build in self.builds for kind in self.kinds]
        # Optional "replaces": names of older mods this one takes over from. They used the same file names and
        # the same button combos, so installing this mod removes their copies.
        self.replaces = m.get('replaces', [])
        # Optional "choice": one file is rewritten for the option the user picks (e.g. which Pokémon).
        # The shipped file is written for default_value; every 4-hex-digit occurrence of it is swapped.
        self.choice = m.get('choice')
        # Optional choice["any"]: an extra option with its own file, which reads the number from the game's
        # memory instead (pokopia_live sets it while the game runs). Its label maps to None in `options`.
        # Optional choice["experimental"]: label -> number for forms that are not Pokémon (story objects, Ditto's
        # move forms). They are only offered for the live transform, never as the installed option.
        # Optional choice["new_options"]: more of both ("pokemon", "experimental"), which only game 3.0.0 has.
        self.options, self.option, self.any_label, self.experimental, self.new = {}, None, None, {}, set()
        if self.choice:
            with open(os.path.join(folder, self.choice['options']), encoding='utf-8') as f:
                numbers = json.load(f)  # label -> number
            if self.choice.get('experimental'):
                with open(os.path.join(folder, self.choice['experimental']), encoding='utf-8') as f:
                    self.experimental = json.load(f)
            if self.choice.get('new_options'):
                with open(os.path.join(folder, self.choice['new_options']), encoding='utf-8') as f:
                    more = json.load(f)
                numbers = dict(sorted({**numbers, **more['pokemon']}.items(), key=lambda kv: kv[0].lower()))
                self.experimental = dict(sorted({**self.experimental, **more['experimental']}.items(), key=lambda kv: kv[0].lower()))
                self.new = {*more['pokemon'].values(), *more['experimental'].values()}
            if self.choice.get('any'):
                self.any_label = self.choice['any']['label']
                self.options[self.any_label] = None
            self.options.update(numbers)
            self.option = self.choice['default']

    @property
    def numbers(self):
        """label -> number, without the "any" option."""
        return {k: v for k, v in self.options.items() if v is not None}

    def file_name(self, file, pattern=None):
        kind, build = file
        return (pattern or self.kinds[kind]).format(build=build, short=build[:16])

    def source(self, file, pattern=None):
        return os.path.join(self.folder, 'files', self.file_name(file, pattern))

    def _token(self, value):
        return f'0000{value:04X}'

    def content(self, file):
        """Bytes to install for one file (kind, build), with the chosen option applied."""
        kind, build = file
        chosen = self.choice and kind == self.choice['file']
        only_300 = self.options.get(self.option) in self.new and not self.builds[build].startswith('3.')
        if chosen and self.any_label and (self.option == self.any_label or only_300):
            with open(self.source(file, self.choice['any']['file']), 'rb') as f:
                return f.read()
        with open(self.source(file), 'rb') as f:
            data = f.read()
        if chosen and self.options.get(self.option) is not None:
            old, new = self._token(self.choice['default_value']), self._token(self.options[self.option])
            data = data.replace(old.encode(), new.encode())
        return data

    def installed_option(self, load_dir):
        """Label of the option an installed copy was written for, or None."""
        if not self.choice:
            return None
        targets, data = self.targets(load_dir), None
        for build in self.builds:  # the newest game's file first: it has every option (mods before 1.9.0 had no file for it)
            file = (self.choice['file'], build)
            try:
                with open(targets[file], 'rb') as f:
                    data = f.read()
                break
            except OSError:
                pass
        if data is None:
            return None
        keep = self.option
        try:
            for label in self.options:
                self.option = label
                if self.content(file) == data:
                    return label
        finally:
            self.option = keep
        return None

    def targets(self, load_dir):
        """Destination path for each file, below an emulator's load folder."""
        return {file: os.path.join(load_dir, self.title_id, self.name, _folder(file[0]), self.file_name(file)) for file in self.files}

    def sd_targets(self, root):
        """[(file, destination path)] below an SD card's root, once for each loader. No cheat files: neither loader has cheats."""
        out = []
        for loader in SD_ROOTS:
            for file in self.files:
                if file[0] == 'exefs':
                    out.append((file, os.path.join(root, loader, 'exefs_patches', self.name, self.file_name(file))))
                elif file[0] == 'module':
                    out.append((file, os.path.join(root, loader, 'contents', self.title_id, 'exefs', self.file_name(file))))
        return out

    def old_targets(self, root, layout='emulator'):
        """Paths where the mods named in "replaces" kept their files."""
        out = []
        for name in self.replaces:
            for file in self.files:
                kind, fn = file[0], self.file_name(file)
                if layout == 'emulator':
                    out.append(os.path.join(root, self.title_id, name, kind, fn))
                elif kind == 'exefs':
                    out += [os.path.join(root, loader, 'exefs_patches', name, fn) for loader in SD_ROOTS]
        return out

    def old_installed(self, root, layout='emulator'):
        return [p for p in self.old_targets(root, layout) if os.path.isfile(p)]

    def remove_old(self, root, layout='emulator'):
        removed = self.old_installed(root, layout)
        for p in removed:
            os.remove(p)
            _rmdir_if_empty(os.path.dirname(p))
            if layout == 'emulator':
                _rmdir_if_empty(os.path.dirname(os.path.dirname(p)))
        return removed

    def status(self, load_dir):
        """'installed', 'outdated' (different files there, or an older mod it replaces), or 'missing'."""
        if self.old_installed(load_dir):
            return 'outdated'
        states = []
        for file, dst in self.targets(load_dir).items():
            if not os.path.isfile(dst):
                states.append('missing')
            else:
                with open(dst, 'rb') as a:
                    states.append('installed' if a.read() == self.content(file) else 'outdated')
        if all(s == 'installed' for s in states):
            return 'installed'
        return 'missing' if all(s == 'missing' for s in states) else 'outdated'

    def write(self, root, layout='emulator'):
        written = []
        for file, dst in (self.targets(root).items() if layout == 'emulator' else self.sd_targets(root)):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, 'wb') as f:
                f.write(self.content(file))
            written.append(dst)
        self.remove_old(root, layout)
        return written

    def remove(self, load_dir):
        """Delete this mod's files from an emulator load folder, then its folders if they are left empty."""
        removed = self.remove_old(load_dir)
        for dst in self.targets(load_dir).values():
            if os.path.isfile(dst):
                os.remove(dst)
                removed.append(dst)
        mod_root = os.path.join(load_dir, self.title_id, self.name)
        for d in {os.path.join(mod_root, _folder(k)) for k in self.kinds}:
            _rmdir_if_empty(d)
        _rmdir_if_empty(mod_root)
        _rmdir_if_empty(os.path.join(load_dir, self.title_id))
        return removed


def _folder(kind):
    return 'exefs' if kind == 'module' else kind


def _rmdir_if_empty(d):
    try:
        os.rmdir(d)
    except OSError:
        pass


def list_mods(mods_dir=MODS_DIR):
    out = []
    try:
        names = sorted(os.listdir(mods_dir))
    except OSError:
        return out
    for n in names:
        if os.path.isfile(os.path.join(mods_dir, n, 'mod.json')):
            try:
                out.append(Mod(os.path.join(mods_dir, n)))
            except (OSError, ValueError, KeyError):
                pass
    return out


def _configured_load(root):
    for ini in (os.path.join(root, 'config', 'qt-config.ini'), os.path.join(root, 'qt-config.ini')):
        try:
            with open(ini, encoding='utf-8', errors='replace') as f:
                for line in f:
                    if line.startswith('load_directory='):
                        v = line.split('=', 1)[1].strip().strip('"')
                        if v:
                            return os.path.normpath(v)
        except OSError:
            pass
    return None


def find_load_dirs():
    """[(emulator name, load folder)] for installed yuzu-family emulators (default user folders, and EmuDeck's).

    POKOPIA_MODS_LOAD_DIR replaces the search with one folder (used for testing against a copy)."""
    test = os.environ.get('POKOPIA_MODS_LOAD_DIR')
    if test:
        return [('test folder', test)]
    out, seen = [], set()
    linux = sys.platform.startswith('linux')
    conf = os.path.normpath(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'))
    roots_of = {}
    for root, emu in px.yuzu_roots():
        name = os.path.basename(root) if os.path.basename(root) != 'user' else emu   # 'user' = a portable install
        roots_of.setdefault(name.lower(), []).append(root)
    for name, roots in roots_of.items():
        if linux:
            # ~/.config/<emulator> holds only qt-config.ini: a load folder set there wins, else ~/.local/share/<emulator>/load
            cfg = next((c for c in map(_configured_load, roots) if c), None)
            dirs = [cfg] if cfg else [os.path.join(r, 'load') for r in roots if os.path.dirname(os.path.normpath(r)) != conf]
            roots = []
            for d in dirs:
                key = os.path.normcase(os.path.abspath(d))
                if key not in seen:
                    seen.add(key)
                    out.append((name, d))
        for root in roots:
            d = _configured_load(root) or os.path.join(root, 'load')
            key = os.path.normcase(os.path.abspath(d))
            if key not in seen:
                seen.add(key)
                out.append((name if os.path.basename(root) == 'user' else os.path.basename(root), d))
    return out
