"""Checks that a built PokopiaEditor.exe holds only this repo's files, the pip packages and Python itself.
Run with the Python that built it:  .build-venv\\Scripts\\python tools\\check_windows_exe.py [exe]
Every packed file is compared by hash and every Python module with its source. Exit code 1 lists what does not match."""
import base64, csv, glob, hashlib, io, marshal, os, sys, types, zipfile
from collections import Counter

import PyInstaller
from PyInstaller.archive.readers import CArchiveReader

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.dirname(os.path.dirname(PyInstaller.__file__))
LIB = os.path.join(sys.base_prefix, 'Lib')
RUNTIME = os.path.join(SITE, 'PyInstaller', 'fake-modules')   # PyInstaller's own helper modules


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    with open(path, 'rb') as f:
        return f.read()


def known_files():
    out = {sha(read(os.path.join(ROOT, 'LICENSE'))): 'repo'}
    for top in ('data', 'mods'):
        for folder, _, names in os.walk(os.path.join(ROOT, top)):
            out.update((sha(read(os.path.join(folder, n))), 'repo') for n in names)
    for path in glob.glob(sys.base_prefix + '/*.dll') + glob.glob(sys.base_prefix + '/DLLs/*'):
        out[sha(read(path))] = 'Python'
    for record in glob.glob(SITE + '/*.dist-info/RECORD'):   # the hashes the packages were published with
        with open(record, encoding='utf8', newline='') as f:
            for row in csv.reader(f):
                if row[1].startswith('sha256='):
                    out[base64.urlsafe_b64decode(row[1][7:] + '==').hex()] = os.path.basename(os.path.dirname(record))
    return out


def shape(code):
    """What a code object does, without file names and line numbers."""
    return code.co_code, code.co_names, tuple(
        shape(k) if isinstance(k, types.CodeType) else sorted(map(repr, k)) if isinstance(k, frozenset) else repr(k)
        for k in code.co_consts)


def same_as_source(name, code):
    rel = name.replace('.', '/')
    for base in (ROOT, SITE, LIB, RUNTIME):
        for path in (f'{base}/{rel}.py', f'{base}/{rel}/__init__.py'):
            if os.path.isfile(path):
                return shape(compile(read(path), code.co_filename, 'exec', dont_inherit=True, optimize=0)) == shape(code)
    return False


def check(exe):
    archive, known = CArchiveReader(exe), known_files()
    seen, bad = Counter(), []
    for name, entry in archive.toc.items():
        kind = entry[-1]
        if kind == 'z':
            pyz = archive.open_embedded_archive(name)
            for mod in pyz.toc:
                code = pyz.extract(mod)
                if not isinstance(code, types.CodeType):   # a folder without __init__.py
                    continue
                if same_as_source(mod, code):
                    seen['Python modules'] += 1
                else:
                    bad.append(f'module {mod}')
        elif name == 'base_library.zip':
            with zipfile.ZipFile(io.BytesIO(archive.extract(name))) as z:
                for n in z.namelist():
                    mod = n[:-4].replace('/', '.').removesuffix('.__init__')
                    if n.endswith('.pyc') and same_as_source(mod, marshal.loads(z.read(n)[16:])):
                        seen['Python modules'] += 1
                    else:
                        bad.append(f'{name}: {n}')
        elif kind == 'b':
            source = known.get(sha(archive.extract(name)))
            if source:
                seen[source] += 1
            else:
                bad.append(f'file {name}')
    return seen, bad


if __name__ == '__main__':
    exe = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'dist', 'PokopiaEditor.exe')
    seen, bad = check(exe)
    for source, count in seen.most_common():
        print(f'{count:5} {source}')
    print('sha256', sha(read(exe)))
    if bad:
        sys.exit('Not from the repo, the packages or Python:\n  ' + '\n  '.join(bad))
    print('Everything in the exe is accounted for.')
