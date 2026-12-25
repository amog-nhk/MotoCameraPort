"""Prepare MotoCameraPort from the XT2601-4 RETIN firmware ZIP or a private six-file TAR."""
import argparse
import hashlib
import json
import stat
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def config(name):
    return json.loads((ROOT / 'config' / name).read_text(encoding='utf8'))


def destination(record):
    target = ROOT / record['local']
    if (not target.is_relative_to(ROOT) or target == ROOT
            or target.relative_to(ROOT).parts[0] not in ('proprietary', 'reference')
            or target.resolve() != target or target.is_symlink()):
        raise ValueError('Unexpected destination for ' + record['local'])
    return target


def check_inputs(records, allow_missing=False):
    errors = []
    for row in records:
        path = destination(row)
        if not path.exists():
            if not allow_missing:
                errors.append('Missing ' + row['local'])
            continue
        if not path.is_file() or path.stat().st_size != row['size']:
            errors.append('Unexpected file or size at ' + row['local'])
            continue
        with path.open('rb') as src:
            if hashlib.file_digest(src, 'sha256').hexdigest() != row['sha256']:
                errors.append('Wrong SHA-256 for ' + row['local'])
    if errors:
        raise ValueError('\n'.join(errors) + '\nIf any files conflict, move them aside. Run '
                         'python3 vendor/motorola/motocamera/scripts/extract.py ARCHIVE from the ROM root.')


def validate(record, raw):
    if len(raw) != record['size'] or hashlib.sha256(raw).hexdigest() != record['sha256']:
        raise ValueError('Size or SHA-256 mismatch for ' + record['path'])


def materialize(record, raw):
    validate(record, raw)
    target = destination(record)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        check_inputs([record])
    else:
        with target.open('xb') as sink:
            sink.write(raw)


def restore_tar(path, records):
    # Validate the entire set before writing. Never unpack member paths or metadata.
    expected = {r['local']: r for r in records}
    data = {}
    with tarfile.open(path, 'r:') as archive:
        for member in archive:
            row = expected.get(member.name)
            if (not row or member.name in data or not member.isfile() or member.issparse()
                    or member.size != row['size']):
                raise ValueError('Unexpected, duplicate or invalid TAR entry: ' + member.name)
            with archive.extractfile(member) as src:
                raw = src.read()
            validate(row, raw)
            data[member.name] = raw
    if expected.keys() != data.keys():
        raise ValueError('Incomplete TAR, missing ' + ', '.join(sorted(expected.keys() - data.keys())))
    check_inputs(records, allow_missing=True)
    for name, row in expected.items():
        materialize(row, data[name])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('archive', type=Path, nargs='?', help='Original firmware ZIP or private .tar')
    mode.add_argument('--check', action='store_true', help='Check local files without extracting')
    parser.add_argument('--references', action='store_true', help='Also extract analysis-only stock files')
    parser.add_argument('--scratch', type=Path, help='Existing temporary directory with 23 GiB free')
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit('Run without Python optimization so format checks stay active.')
    info = config('firmware.json')
    records = [r for r in config('stock-files.json') if r['include_in_build'] or args.references]
    if args.check:
        check_inputs(records)
        print(f'OK: {len(records)} local files verified.')
        return
    if args.archive.suffix.lower() == '.tar':
        if args.references:
            parser.error('--references requires the full firmware ZIP')
        restore_tar(args.archive, records)
        print(f'OK: {len(records)} build inputs verified and restored.')
        return
    try:
        from firmware import Ero, layout, sparse
    except ModuleNotFoundError as exc:
        raise SystemExit(f'{exc}. Install scripts/requirements.txt for firmware extraction.')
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
    try:
        main()
    except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as exc:
        raise SystemExit(f'MotoCameraPort: {exc}')
