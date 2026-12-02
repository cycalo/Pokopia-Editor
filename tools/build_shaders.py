"""Compile the 3D view's shaders (gui/shaders/*.vert, *.frag) into data/shaders/*.qsb.

  .build-venv\\Scripts\\python tools\\build_shaders.py

Needs Qt's shader baker (qsb), which comes with PySide6-Addons. It lives in a separate, development-only venv
(.tools-venv, not shipped):  py -3.14 -m venv .tools-venv  then  .tools-venv\\Scripts\\pip install PySide6-Addons==6.12.0
Set QSB to use another qsb.exe. The .qsb files are committed, so building the exe does not need qsb.
Each shader is compiled as '#version 440' + gui/shaders/common.glsl + its own source (where a line #include "x.glsl"
brings in another file of gui/shaders), into SPIR-V, GLSL 330 and
HLSL 5.0 (Direct3D 11, the default on Windows).
"""
import glob
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, 'gui', 'shaders')
OUT = os.path.join(HERE, 'data', 'shaders')
QSB = os.environ.get('QSB') or os.path.join(HERE, '.tools-venv', 'Lib', 'site-packages', 'PySide6', 'qsb.exe')


def main():
    if not os.path.isfile(QSB):
        print(f'qsb not found at {QSB}\n{__doc__}')
        return 2
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(SRC, 'common.glsl'), encoding='utf-8') as f:
        common = f.read()
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        for path in sorted(glob.glob(os.path.join(SRC, '*.vert')) + glob.glob(os.path.join(SRC, '*.frag'))):
            name = os.path.basename(path)
            with open(path, encoding='utf-8') as f:
                body = f.read()
            # '#include "x.glsl"' pulls in another file of gui/shaders
            lines = []
            for line in body.splitlines():
                if line.startswith('#include "'):
                    with open(os.path.join(SRC, line.split('"')[1]), encoding='utf-8') as f:
                        lines.append(f.read())
                else:
                    lines.append(line)
            body = '\n'.join(lines) + '\n'
            # keep line numbers of the shader's own source readable in error messages
            src = f'#version 440\n{common}\n#line 1\n{body}'
            tmp_path = os.path.join(tmp, name)
            with open(tmp_path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(src)
            out = os.path.join(OUT, name + '.qsb')
            r = subprocess.run([QSB, '--glsl', '330', '--hlsl', '50', '-o', out, tmp_path],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL)
            if r.returncode:
                bad += 1
                print(f'{name}: FAILED\n{r.stdout}{r.stderr}')
            else:
                print(f'{name}: {os.path.getsize(out):,} bytes')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
