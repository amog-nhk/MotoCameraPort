"""Generate the six verified camera inputs and enforce the APK library contract."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

GRANTS = "privapp-permissions-com.motorola.camera5.xml"
REQUIRED = ["com.motorola.motosignature"]
OPTIONAL = ["moto-settings", "moto-core_services", "androidx.window.extensions", "androidx.window.sidecar"]


def verify_badging(text):
    # Match the first occurrence of each entry, in manifest order, like AOSP.
    def names(prefix):
        return list(dict.fromkeys(re.findall(r"^" + prefix + r":'([^']+)'\s*$", text, re.M)))

    if not re.search(r"^package: name='com\.motorola\.camera5' ", text, re.M):
        raise ValueError("wrong package, expected com.motorola.camera5")
    if names("uses-library") != REQUIRED or names("uses-library-not-required") != OPTIONAL:
        raise ValueError("unexpected required or optional library order in MotCamera5")
    if names("sdkVersion") != ["35"] or names("targetSdkVersion") != ["35"]:
        raise ValueError("unexpected min/target SDK for the reviewed stock APK")


def read_tar(path, records):
    # Validate the entire set before writing. Never unpack member paths or metadata.
    expected = {r['local']: r for r in records}
    try:
        with tarfile.open(path, 'r:') as archive:
            return read_members(archive, expected)
    except tarfile.TarError as exc:
        raise ValueError('Invalid camera TAR: ' + str(exc)) from exc


def read_members(archive, expected):
    data = {}
    for member in archive:
        row = expected.get(member.name)
        if (not row or member.name in data or not member.isfile() or member.issparse()
                or member.size != row['size']):
            raise ValueError('Unexpected, duplicate or invalid TAR entry: ' + member.name)
        with archive.extractfile(member) as src:
            raw = src.read()
        if hashlib.sha256(raw).hexdigest() != row['sha256']:
            raise ValueError('Wrong SHA-256 for ' + member.name)
        data[member.name] = raw
    if expected.keys() != data.keys():
        raise ValueError('Incomplete TAR, missing ' + ', '.join(sorted(expected.keys() - data.keys())))
    return data


def verify_payload(files, aapt2=None):
    by_name = {p.name: p for p in files}
    if len(by_name) != len(files):
        raise ValueError("ambiguous input basename")
    manifest = by_name.pop("stock-files.json")
    rows = [row for row in json.loads(manifest.read_text(encoding="utf8")) if row["include_in_build"]]
    expected = {Path(row["path"]).name: row for row in rows}
    if len(expected) != 6 or set(expected) != set(by_name):
        raise ValueError("unexpected module input set, check Android.bp against stock-files.json")
    for name, row in expected.items():
        digest = hashlib.sha256()
        with by_name[name].open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != row["sha256"]:
            raise ValueError("wrong SHA-256 for " + name + ". Re-extract the reviewed stock firmware.")
    if aapt2:
        output = subprocess.check_output([str(aapt2), "dump", "badging", str(by_name["MotCamera5.apk"])])
        verify_badging(output.decode("utf8").replace("\r\n", "\n"))
    return by_name[GRANTS].read_bytes()


def generate(files, output, aapt2):
    """Write only declared intermediates. Never modify the ROM source tree."""
    paths = {p.name: p for p in files}
    if len(paths) != len(files):
        raise ValueError('Ambiguous camera input basename')
    manifest = paths.pop('stock-files.json')
    records = [r for r in json.loads(manifest.read_text(encoding='utf8')) if r['include_in_build']]
    expected = {Path(r['path']).name: r for r in records}
    if len(expected) != 6 or len(records) != 6:
        raise ValueError('Expected six distinct camera inputs')
    archives = [p for p in files if p.match('roadstr-camera-inputs-*.tar')]
    if len(archives) > 1:
        raise ValueError('Multiple camera archives')
    data = read_tar(paths.pop(archives[0].name), records) if archives else {}
    for name, path in paths.items():
        if name not in expected:
            raise ValueError('Unexpected camera input ' + name)
        if data and (path.stat().st_size != expected[name]['size']
                     or path.read_bytes() != data[expected[name]['local']]):
            raise ValueError('Extracted file conflicts with TAR: ' + name)
    if not data and paths.keys() != expected.keys():
        raise ValueError('Supply roadstr-camera-inputs-A171WRH.35-24.tar in vendor/motorola/motocamera '
                         'or all six extracted inputs')
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as directory:
        staged = Path(directory)
        for name, row in expected.items():
            if data:
                (staged / name).write_bytes(data[row['local']])
            else:
                shutil.copyfile(paths[name], staged / name)
        verify_payload([manifest] + [staged / name for name in expected], aapt2)
        for name in expected:
            (staged / name).replace(output / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aapt2", required=True)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("inputs", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        generate(args.inputs, args.out_dir, args.aapt2)
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.CalledProcessError) as exc:
        raise SystemExit("MotoCameraPort: " + str(exc))
