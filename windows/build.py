"""Run from any directory with Python 3.11+, Go and NSIS 3."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

root = Path(__file__).resolve().parents[1]
dist = root / 'dist'
dist.mkdir(exist_ok=True)
archive = dist / 'python.3.13.17.nupkg'
if not archive.exists():
    urllib.request.urlretrieve('https://api.nuget.org/v3-flatcontainer/python/3.13.17/' + archive.name, archive)
if hashlib.sha256(archive.read_bytes()).hexdigest() != 'dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5':
    raise SystemExit('Unexpected Python package checksum')

with tempfile.TemporaryDirectory(dir=dist) as temp:
    base = Path(temp)
    payload = base / 'payload'
    payload.mkdir()
    runtime = payload / 'runtime'
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if name.startswith(('tools/Lib/site-packages/', 'tools/Lib/test/', 'tools/Lib/ensurepip/')):
                continue
            if name.startswith(('tools/Lib/', 'tools/DLLs/')) or (name.startswith('tools/') and name.count('/') == 1):
                z.extract(name, base)
    (base / 'tools').rename(runtime)
    (runtime / 'python313._pth').write_text('Lib\nDLLs\n.\n')
    for source in ['vned.py', 'packages.py']:
        shutil.copy(root / source, runtime)
    for doc in ['README.md', 'LICENSE']:
        shutil.copy(root / doc, payload)
    shutil.copytree(root / 'examples', payload / 'examples')
    subprocess.run(['go','build','-trimpath','-ldflags=-s -w','-o',str(payload/'vned.exe'),
                    str(root/'windows/launcher.go')], check=True,
                   env=dict(os.environ, GOOS='windows', GOARCH='amd64', CGO_ENABLED='0'))
    shutil.copy(root/'windows/setup.nsi', base)
    # Delete only files shipped in this build, never user programs.
    with (base/'remove.nsh').open('w') as out:
        for path in sorted(payload.rglob('*'), reverse=True):
            action = 'RMDir' if path.is_dir() else 'Delete'
            out.write(f'{action} "$INSTDIR\\{path.relative_to(payload).as_posix().replace("/", chr(92))}"\n')
    subprocess.run(['makensis','setup.nsi'], cwd=base, check=True)
