"""Read source bundles in memory. VFDN is a separate data-only format."""
from hashlib import sha256
import json
import re
import unicodedata
import zipfile

LIMIT = 8 * 1024**2


def check_sources(files):
    if 'main.vned' not in files or len(files) > 256 or sum(files.values()) > LIMIT:
        raise ValueError('Expected main.vned and at most 256 sources (8 MiB total)')
    for name in files:
        if not re.fullmatch(r'[A-Za-z_]\w*\.vned', name):
            raise ValueError('Expected top-level VNED modules')


def pack(folder, output):
    if output.suffix.lower() != '.vnedpack':
        raise ValueError('Use a .vnedpack output filename')
    sources = sorted(folder.glob('*.vned'))
    if any(p.is_symlink() or not p.is_file() for p in sources):
        raise ValueError('Expected regular source files')
    check_sources({p.name: p.stat().st_size for p in sources})
    with zipfile.ZipFile(output, 'x', zipfile.ZIP_DEFLATED) as bundle:
        for source in sources:
            bundle.write(source, source.name)


def load_pack(path):
    if path.stat().st_size > LIMIT * 2:
        raise ValueError('Oversized VNED package')
    with zipfile.ZipFile(path) as bundle:
        items = bundle.infolist()
        files = {item.filename: item.file_size for item in items}
        if len(items) != len(files) or any(i.flag_bits & 1 for i in items):
            raise ValueError('Duplicate or encrypted module')
        check_sources(files)
        return {name: bundle.read(name).decode('utf-8-sig') for name in files}


def inspect_vfdn(path):
    size = path.stat().st_size
    with path.open('rb') as stream:
        if size > 2**31 or stream.read(8) != b'VFDNPK1\n':
            raise ValueError('Invalid VFDN package')
        length = int.from_bytes(stream.read(4), 'little')
        if not 2 <= length <= LIMIT:
            raise ValueError('Invalid header size')
        header = json.loads(stream.read(length).decode('utf-8'))
        if not isinstance(header,dict) or header.get('format') != 'vfdn' or header.get('version') != 1:
            raise ValueError('Unsupported VFDN format')
        files, dirs = header.get('files'), header.get('directories')
        if not isinstance(files,list) or not files or not isinstance(dirs,list) or len(files)+len(dirs)>20000:
            raise ValueError('Invalid inventory')
        seen = set()
        for entry in dirs + files:
            name = entry.get('path') if isinstance(entry,dict) else entry
            if (not isinstance(name,str) or len(name)>240 or not unicodedata.is_normalized('NFC',name)
                    or name.lower() in seen):
                raise ValueError('Invalid path')
            for part in name.split('/'):
                if (not part or part.endswith(('.', ' ')) or re.search(r'[\\<>:"|?*\x00-\x1f\x7f]',part)
                        or re.match(r'^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(\.|$)',part,re.I)):
                    raise ValueError('Unsafe path')
            seen.add(name.lower())
        if not all(isinstance(name,str) for name in dirs):
            raise ValueError('Invalid directory')
        folders = set(dirs)
        if any(not isinstance(item,dict) for item in files):
            raise ValueError('Invalid file')
        for name in dirs + [f['path'] for f in files]:
            if '/' in name and name.rsplit('/',1)[0] not in folders:
                raise ValueError('Missing parent')
        for item in files:
            left = item.get('size')
            if type(left) is not int or not 0 <= left <= size:
                raise ValueError('Invalid file size')
            digest = sha256()
            while left:
                data = stream.read(min(left, 1024**2))
                if not data:
                    raise ValueError('Truncated package')
                digest.update(data)
                left -= len(data)
            if digest.hexdigest() != item.get('sha256'):
                raise ValueError('File hash mismatch')
        if stream.read(1):
            raise ValueError('Trailing package data')
        return header
