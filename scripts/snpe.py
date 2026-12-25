"""Audit one pinned ARM64 runtime. No network, device access or code loading."""
import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

from extract import build_inputs
from native import APK, ELFFile, ROOT, WRAPPER, dynamic_symbols, snpe_requirements
from verify_snpe import DIGEST, CPP_DIGEST, verified

DIRECTORY = ROOT / 'proprietary/snpe'
TEMPLATE = ROOT / 'config/private-snpe.bp.in'
MAPS = {
    'libc': '5831b40390f17a34536513c79735bc632aa3d3f4d81fc4ed5f5ea8ff6ed5107c',
    'libdl': '066e6d3f7ea4a46134f53265fa29b1eaa78a2acdb8163c9d90f790e5544db80f',
    'liblog': '0f6863b6ac213350f96292402c0834c8fb89fa02042e960a80428304c0355019',
    'libm': 'addb0e674222bb262646809f768328e27325266e122f569e80282216cf5c84c0',
}


def providers(folder):
    # Parser limited to the four specific, reviewed LineageOS export maps.
    entries = {}
    for lib, expected in MAPS.items():
        data = (folder / (lib + '.map.txt')).read_bytes().replace(b'\r\n', b'\n')
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError('Review changed LineageOS export map for ' + lib)
        version = None
        for line in data.decode().splitlines():
            group = re.match(r'^(\w+) \{', line)
            if group:
                version = group[1]
            symbol = re.match(r'^\s+(\w+);(.*)', line)
            if not symbol:
                continue
            arches = set(symbol[2].split()) & {'arm', 'arm64', 'x86', 'x86_64', 'riscv64'}
            if arches and 'arm64' not in arches:
                continue
            entries.setdefault(symbol[1], []).append((lib + '.so', version))
    return entries


def compare(data, maps, apk=APK):
    required = snpe_requirements(apk)
    graph = json.loads((ROOT / 'config/dependencies.json').read_text())['jni']
    with zipfile.ZipFile(apk) as archive:
        def member(name):
            blob = archive.read(name)
            if hashlib.sha256(blob).hexdigest() != graph[Path(name).name]['sha256']:
                raise ValueError('Changed APK component ' + name)
            return io.BytesIO(blob)
        wrapper = ELFFile(member(WRAPPER))
        _, cpp = dynamic_symbols(member('lib/arm64-v8a/libc++_shared.so'))
    elf = ELFFile(io.BytesIO(data))
    _, exports = dynamic_symbols(io.BytesIO(data))
    dynamic = elf.get_section_by_name('.dynamic')
    names = [t.soname for t in dynamic.iter_tags('DT_SONAME')]
    needed = sorted(t.needed for t in dynamic.iter_tags('DT_NEEDED'))
    if names != ['libSNPE.so'] or needed != sorted([lib + '.so' for lib in MAPS] + ['libc++_shared.so']):
        raise ValueError('Unexpected provider identity or dependency set')
    loads = [s for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']
    if not loads or any(s['p_align'] < 16384 or (s['p_vaddr']-s['p_offset']) % 16384 for s in loads):
        raise ValueError('Provider lacks 16 KiB ELF segment alignment')
    dyn = elf.get_section_by_name('.dynsym')
    types = {s.name: s['st_info']['type'] for s in dyn.iter_symbols() if s.name in exports}
    wanted = {s.name: s['st_info']['type'] for s in wrapper.get_section_by_name('.dynsym').iter_symbols()
              if s.name in required}
    if len(wanted) != 44 or any(types.get(name) != kind for name, kind in wanted.items()):
        raise ValueError('Mismatch in wrapper symbol names or types')
    if maps is None:
        # Only the previously audited bytes qualify for the pinned preparation path.
        pinned = json.loads((ROOT / 'config/snpe-abi.json').read_text())
        if (hashlib.sha256(data).hexdigest() != pinned['provider_sha256']
                or graph['libqc-snpe.so']['sha256'] != pinned['wrapper_sha256']
                or pinned['matched_symbols'] != wanted or pinned['missing']):
            raise ValueError('SNPE or wrapper differs from the reviewed ABI report')
        return {'scope': 'Pinned preparation. Provider imports not rechecked against platform maps.',
                'matched': len(wanted), 'provider_sha256': pinned['provider_sha256']}
    table = providers(maps)
    versions = {a.entry.vna_other: (v.name, a.name)
                for v, aux in elf.get_section_by_name('.gnu.version_r').iter_versions() for a in aux}
    indices = elf.get_section_by_name('.gnu.version')
    hits, weak = Counter(), []
    for idx, symbol in enumerate(dyn.iter_symbols()):
        if symbol['st_shndx'] != 'SHN_UNDEF' or not symbol.name:
            continue
        if symbol['st_info']['bind'] == 'STB_WEAK':
            weak.append(symbol.name)
            continue
        ver = indices.get_symbol(idx).entry.ndx
        options = list(table.get(symbol.name, []))
        if symbol.name in cpp:
            options.append(('libc++_shared.so', None))
        # Old NDK linkers can use index 0 for unversioned undefined references.
        # Only version indices above 1 designate a version-need record.
        if ver not in ('VER_NDX_GLOBAL', 'VER_NDX_LOCAL'):
            options = [p for p in options if p == versions.get(ver)]
        if len(options) != 1:
            raise ValueError('Missing or ambiguous provider for ' + symbol.name)
        hits[options[0][0]] += 1
    if sum(hits.values()) != 291:
        raise ValueError('Changed strong import count')
    return {'scope': 'Static ELF comparison only. No deployment or runtime validation.',
            'provider_sha256': DIGEST, 'wrapper_sha256': graph['libqc-snpe.so']['sha256'],
            'matched': len(wanted), 'missing': sorted(required - exports),
            'types': dict(Counter(wanted.values())), 'provider_dependencies': dict(sorted(hits.items())),
            'weak_imports': sorted(weak), 'minimum_load_alignment': min(s['p_align'] for s in loads),
            'lineage_export_map_sha256': MAPS, 'matched_symbols': dict(sorted(wanted.items()))}


def prepare(data, apk=APK):
    if DIRECTORY.resolve() != DIRECTORY or DIRECTORY.is_symlink():
        raise ValueError('Use a regular local proprietary/snpe directory')
    with zipfile.ZipFile(apk) as archive:
        cpp = archive.read('lib/arm64-v8a/libc++_shared.so')
    if hashlib.sha256(cpp).hexdigest() != CPP_DIGEST:
        raise ValueError('Unexpected C++ runtime inside the APK')
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    outputs = {DIRECTORY / 'libSNPE.so': data, DIRECTORY / 'libc++_shared.so': cpp,
               DIRECTORY / 'Android.bp': TEMPLATE.read_bytes()}
    for path, blob in outputs.items():
        if path.is_symlink() or (path.exists() and path.read_bytes() != blob):
            raise ValueError('Refusing to overwrite ' + str(path))
    for path, blob in outputs.items():
        if not path.exists():
            with path.open('xb') as out:
                out.write(blob)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library', type=Path)
    parser.add_argument('--maps', type=Path, help='Recheck the 291 imports against four pinned export maps')
    parser.add_argument('--prepare', action='store_true', help='Stage a licensed copy locally for an opt-in test build')
    args = parser.parse_args()
    if args.maps is None and not args.prepare:
        parser.error('Provide --maps for the full audit or use --prepare for the exact pinned runtime')
    try:
        data = verified(args.library)
        with build_inputs() as inputs:
            apk = inputs / APK.relative_to(ROOT)
            report = compare(data, args.maps, apk)
            if args.prepare:
                prepare(data, apk)
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
