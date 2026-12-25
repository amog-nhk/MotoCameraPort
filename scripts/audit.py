"""Recheck the APK's ELF dependencies and Motorola DEX references, offline."""
import hashlib
import io
import json
import re
import struct
import zipfile
from pathlib import Path

from elftools.elf.elffile import ELFFile
from extract import build_inputs

ROOT = Path(__file__).resolve().parents[1]
PAGE = 16384


def check_alignment(apk, member, elf):
    entry = apk.getinfo(member)
    # Local and central ZIP headers can carry different padding.
    apk.fp.seek(entry.header_offset)
    header = apk.fp.read(30)
    if len(header) != 30 or not header.startswith(b'PK\x03\x04'):
        raise ValueError('Invalid local ZIP header for ' + member)
    offset = entry.header_offset + 30 + sum(struct.unpack_from('<HH', header, 26))
    if entry.compress_type != zipfile.ZIP_STORED or offset % PAGE:
        raise ValueError('Expected uncompressed 16 KiB ZIP alignment for ' + member)
    loads = [seg for seg in elf.iter_segments() if seg['p_type'] == 'PT_LOAD']
    if not loads or any(seg['p_align'] < PAGE or (seg['p_vaddr'] - seg['p_offset']) % PAGE
                        for seg in loads):
        raise ValueError('Invalid 16 KiB ELF alignment for ' + member)


def dex_types(archive):
    referenced, defined = set(), set()
    for name in archive.namelist():
        if not re.fullmatch(r'classes\d*\.dex', name):
            continue
        data = archive.read(name)
        if data[:4] != b'dex\n' or hashlib.sha1(data[32:]).digest() != data[12:32]:
            raise ValueError('Invalid DEX ' + name)

        def word(offset):
            return struct.unpack_from('<I', data, offset)[0]

        def descriptor(index):
            offset = word(word(60) + index * 4)
            while data[offset] & 128:
                offset += 1
            return data[offset + 1:data.index(b'\0', offset + 1)].decode('utf8', 'replace')

        types = [descriptor(word(word(68) + i * 4)) for i in range(word(64))]
        defined.update(types[word(word(100) + 32 * i)] for i in range(word(96)))
        referenced.update(t.lstrip('[') for t in types)
    return referenced - defined, defined


def main(inputs):
    dep = json.loads((ROOT / 'config/dependencies.json').read_text())
    with zipfile.ZipFile(inputs / 'proprietary/product/priv-app/MotCamera5/MotCamera5.apk') as apk:
        if len(apk.namelist()) != len(set(apk.namelist())):
            raise ValueError('Duplicate APK entries')
        refs, defined = dex_types(apk)
        external = set()
        members = {n for n in apk.namelist() if n.endswith('.so')}
        if members != {v['member'] for v in dep['jni'].values()}:
            raise ValueError('JNI set differs from the stock manifest')
        for name, record in dep['jni'].items():
            raw = apk.read(record['member'])
            elf = ELFFile(io.BytesIO(raw))
            check_alignment(apk, record['member'], elf)
            dynamic = next(s for s in elf.iter_segments() if s['p_type'] == 'PT_DYNAMIC')
            needed = sorted(t.needed for t in dynamic.iter_tags('DT_NEEDED'))
            if (elf.elfclass != 64 or elf['e_machine'] != 'EM_AARCH64' or needed != record['needed']
                    or hashlib.sha256(raw).hexdigest() != record['sha256']):
                raise ValueError('ELF mismatch for ' + name)
            external.update(set(needed) - dep['jni'].keys())
    print(f'{len(members)} ARM64 libraries, {len(external)} external DT_NEEDED names')
    print('16 KiB ZIP and ELF alignment verified for all packaged JNI libraries')
    for name in sorted(external):
        row = dep['native_resolution'][name]
        print(name, 'listed in', ', '.join(row['listed_in']) or 'no inspected public list')
    print(f'{len(defined)} defined DEX types, {len(refs)} external class descriptors')
    for name in ('com.motorola.motosignature', 'moto-settings', 'moto-core_services'):
        prefix = 'proprietary' if dep['java'][name]['required'] else 'reference/stock'
        path = (inputs if prefix == 'proprietary' else ROOT) / prefix / 'system/framework' / (name + '.jar')
        if not path.exists():
            if dep['java'][name]['required']:
                raise FileNotFoundError(path)
            print(name, 'optional reference unavailable')
            continue
        with zipfile.ZipFile(path) as jar:
            _, classes = dex_types(jar)
        print(name, 'external type matches', len(refs & classes), 'classes also defined in APK', len(defined & classes))


if __name__ == '__main__':
    with build_inputs() as inputs:
        main(inputs)
