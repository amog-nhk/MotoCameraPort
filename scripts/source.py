"""Validate or export only the explicit public source inventory. Uses Python 3.11+."""
import argparse
import ast
import fnmatch
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = """
.gitattributes .gitignore .github/workflows/verify.yml
AGENTS.md Android.bp CONTRIBUTING.md MASTER_INSTRUCTIONS.md README.md
motocamera.mk proprietary-files.txt snpe.mk
config/dependencies.json config/firmware.json config/lineage-roadstr.json
config/private-snpe.bp.in config/roadstr-camera-components.xml config/snpe-abi.json
config/stock-files.json config/motocamera.xml
docs/integration.md docs/analysis.md docs/compatibility.md docs/lineage-roadstr.md
docs/lineage-24.0-roadstr.patch docs/lineage-24.0-snpe.patch docs/snpe.md
scripts/audit.py scripts/check.py scripts/check_lineage.py scripts/extract.py
scripts/firmware.py scripts/native.py scripts/requirements.txt scripts/rom.py
scripts/snpe.py scripts/source.py scripts/staged.py scripts/verify_payload.py
scripts/verify_snpe.py tests/test_inputs.py tests/test_port.py tests/test_source.py
""".split()
SUMS = 'SHA256SUMS'
SENSITIVE = re.compile(
    r'(?i)(?:[a-z]:[\\/]users[\\/]|/(?:home|Users)/[a-z0-9_.-]+/|'
    r'-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----|github_pat_[a-z0-9_]{30,}|'
    r'gh[pousr]_[a-z0-9]{30,}|https?://[^\s/]+:[^\s/]+@|'
    r'version https://git-lfs\.github\.com/spec/v1)')


def validate(name, data):
    if (name.split('/')[0] in {'.git', 'proprietary', 'reference', 'out', 'scratch'}
            or name not in FILES or Path(name).is_absolute() or '..' in Path(name).parts):
        raise ValueError('Outside public source inventory: ' + name)
    if len(data) > 512 * 1024 or b'\0' in data or b'\r' in data or not data.endswith(b'\n'):
        raise ValueError('Expected small LF-terminated text in ' + name)
    text = data.decode('utf8')
    if SENSITIVE.search(text) or re.search(r'[A-Za-z0-9+/]{1024,}', text):
        raise ValueError('Review possible private data in ' + name)
    if name.endswith('.py'):
        ast.parse(text, filename=name)
    if name.endswith('.json'):
        json.loads(text)
    if name.endswith('.xml'):
        ET.fromstring(text)
    if name.endswith('.md'):
        for link in re.findall(r'\]\(([^)]+)\)', text):
            if link.startswith(('https://', '#')):
                continue
            target = ((ROOT / name).parent / link.split('#')[0]).resolve()
            if not target.is_relative_to(ROOT) or target.relative_to(ROOT).as_posix() not in FILES:
                raise ValueError('Unpackaged documentation link in ' + name + ' -> ' + link)


def verify_blueprint(bp, payload):
    names = sorted(Path(path).name for path in payload)
    rule = re.search(r'genrule\s*\{(.*?)\}', bp, re.S)
    if not rule or '--aapt2 $(location aapt2) --out-dir $(genDir) $(in)' not in rule[1]:
        raise ValueError('Missing Soong verification or output directory')
    outputs = re.search(r'out:\s*\[(.*?)\]', rule[1], re.S)
    references = re.findall(r'":roadstr_motocamera_payload\{([^}]+)\}"', bp)
    globs = re.findall(r'"proprietary/([^"]+)"', rule[1])
    if (not outputs or sorted(re.findall(r'"([^"]+)"', outputs[1])) != names
            or sorted(references) != names or '"roadstr-camera-inputs-*.tar"' not in rule[1]
            or '"config/stock-files.json"' not in rule[1]
            or any(re.search(r'\b(?:src|apk|jars):[^\n]*"proprietary/', line) for line in bp.splitlines())
            or any(sum(fnmatch.fnmatchcase(path, g) for g in globs) != 1 for path in payload)):
        raise ValueError('Incorrect Soong camera inputs, generated files or consumers')


def sources():
    result = {}
    for name in sorted(FILES):
        path = ROOT / name
        if name in result or path.resolve() != path or path.is_symlink() or not path.is_file():
            raise ValueError('Expected a unique regular file for ' + name)
        if path.stat().st_size > 512 * 1024:
            raise ValueError('Unexpected source size in ' + name)
        data = path.read_bytes()
        validate(name, data)
        result[name] = data
    rows = json.loads(result['config/stock-files.json'])
    payload = {r['path'].lstrip('/') for r in rows if r['include_in_build']}
    declared = result['proprietary-files.txt'].decode().splitlines()
    bp = result['Android.bp'].decode()
    mk = result['motocamera.mk'].decode()
    verify_blueprint(bp, payload)
    if (len(rows) != 74 or len(payload) != 6 or sorted(payload) != sorted(declared)
            or not all(p in mk for p in payload)):
        raise ValueError('Unexpected OEM build input inventory')
    result[SUMS] = ''.join(hashlib.sha256(data).hexdigest() + '  ' + name + '\n'
                           for name, data in result.items()).encode()
    return result


def check_index(files):
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT)
    if git('rev-parse', '--show-prefix').strip():
        raise ValueError('Run the index check in a standalone camera repository')
    entries = {}
    for row in git('ls-files', '--stage', '-z').split(b'\0'):
        if not row:
            continue
        meta, raw_name = row.split(b'\t', 1)
        name = raw_name.decode('utf8')
        mode, obj, stage = meta.split()
        if mode != b'100644' or stage != b'0' or name not in files:
            raise ValueError('Unexpected staged file, mode or conflict at ' + name)
        entries[name] = obj.decode('ascii')
    if set(entries) != set(files):
        raise ValueError('Missing staged sources: ' + ', '.join(sorted(set(files) - set(entries))))
    for name, oid in entries.items():
        if git('cat-file', 'blob', oid) != files[name]:
            raise ValueError('Staged bytes differ from source at ' + name)


def export(files, path):
    with path.open('xb') as out, zipfile.ZipFile(out, 'w') as archive:
        for name, data in files.items():
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(path) as archive:
        if archive.namelist() != list(files) or any(archive.read(n) != b for n, b in files.items()):
            raise ValueError('Export verification failed')
    print(hashlib.sha256(path.read_bytes()).hexdigest(), path.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='Recompute the public source checksums')
    parser.add_argument('--index', action='store_true', help='Require the exact source-only Git index')
    parser.add_argument('--zip', type=Path, help='Write a new source archive with fixed metadata')
    args = parser.parse_args()
    files = sources()
    path = ROOT / SUMS
    if path.is_symlink() or path.resolve() != path:
        raise ValueError('Unexpected checksum path')
    if args.refresh:
        path.write_bytes(files[SUMS])
    if path.read_bytes() != files[SUMS]:
        raise ValueError('Checksum mismatch. Review the changes before using --refresh.')
    if args.index:
        check_index(files)
    if args.zip:
        export(files, args.zip)
    print(f'OK: {len(files)} source files including checksums.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
