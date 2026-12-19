"""Extract only reviewed files from the exact XT2601-4 RETIN archive."""
import argparse
import hashlib
import json
import stat
import tempfile
import zipfile
from pathlib import Path

from firmware import Ero, layout, sparse

ROOT = Path(__file__).resolve().parents[1]


def config(name):
    return json.loads((ROOT / 'config' / name).read_text(encoding='utf8'))


def materialize(record, raw):
    if len(raw) != record['size'] or hashlib.sha256(raw).hexdigest() != record['sha256']:
        raise ValueError('Extracted bytes do not match ' + record['path'])
    target = (ROOT / record['local']).resolve()
    if not target.is_relative_to(ROOT) or target.relative_to(ROOT).parts[0] not in ('proprietary', 'reference'):
        raise ValueError('Unexpected destination')
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if target.read_bytes() != raw:
            raise FileExistsError(f'Refusing to replace a different file at {target}')
    else:
        with target.open('xb') as sink:
            sink.write(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--references', action='store_true', help='Also extract analysis-only stock files')
    parser.add_argument('--scratch', type=Path, help='Existing temporary directory with 23 GiB free')
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit('Run without Python optimization so format checks stay active.')
    info = config('firmware.json')
    records = [r for r in config('stock-files.json') if r['include_in_build'] or args.references]
    print('Checking input SHA-256...', flush=True)
    with args.archive.open('rb') as src:
        if hashlib.file_digest(src, 'sha256').hexdigest() != info['zip_sha256']:
            raise SystemExit('Wrong firmware archive. Expected XT2601-4 RETIN A171WRH.35-24 with the pinned SHA-256.')
        src.seek(0)
        with tempfile.TemporaryDirectory(dir=args.scratch) as directory:
            tmp = Path(directory)
            with zipfile.ZipFile(src) as archive:
                sparse(archive, tmp)
            if json.loads((tmp / 'chunks.json').read_text()) != info['sparse_chunks']:
                raise ValueError('Sparse chunk inventory differs from the pinned build')
            with (tmp / 'super.raw').open('rb') as image:
                partitions = layout(image)
                if partitions != info['logical_partitions']:
                    raise ValueError('LP partition map changed')
                for part in sorted({r['partition'] for r in records}):
                    extent, = partitions[part]
                    filesystem = Ero(image, *extent)
                    index = {p: nid for p, nid, mode, _, _ in filesystem.walk() if stat.S_ISREG(mode)}
                    for row in records:
                        if row['partition'] != part:
                            continue
                        path = row['path'] if part == 'system_a' else row['path'].removeprefix('/' + part[:-2])
                        if index.get(path) != row['nid']:
                            raise ValueError('Unexpected path or inode for ' + path)
                        materialize(row, filesystem.data(row['nid']))
    print(f'Verified {len(records)} stock files. Temporary image removed.')


if __name__ == '__main__':
    main()
