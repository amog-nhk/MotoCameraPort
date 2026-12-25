"""Compare actual ELF symbols rather than just library filenames."""
import io
import zipfile
from pathlib import Path
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = 'lib/arm64-v8a/libqc-snpe.so'
APK = ROOT / 'proprietary/product/priv-app/MotCamera5/MotCamera5.apk'


def dynamic_symbols(stream):
    elf = ELFFile(stream)
    if elf.elfclass != 64 or elf['e_machine'] != 'EM_AARCH64':
        raise ValueError("expected AArch64 ELF")
    dyn = elf.get_section_by_name('.dynsym')
    if dyn is None:
        raise ValueError('missing dynamic symbol table')
    imports, exports = set(), set()
    for sym in dyn.iter_symbols():
        if not sym.name:
            continue
        if sym['st_shndx'] == 'SHN_UNDEF':
            if sym['st_info']['bind'] == 'STB_GLOBAL':
                imports.add(sym.name)
        elif (sym['st_info']['bind'] in ('STB_GLOBAL', 'STB_WEAK')
              and sym['st_other']['visibility'] in ('STV_DEFAULT', 'STV_PROTECTED')):
            exports.add(sym.name)
    return imports, exports


def snpe_requirements(apk_path=APK):
    with zipfile.ZipFile(apk_path) as apk:
        symbols, _ = dynamic_symbols(io.BytesIO(apk.read(WRAPPER)))
    required = {s for s in symbols if '3zdl' in s and s.startswith('_Z')}
    if not required:
        raise ValueError('unrecognized SNPE wrapper, review ABI before proceeding')
    return required


def snpe_missing(path, apk_path=APK):
    required = snpe_requirements(apk_path)
    with path.open('rb') as stream:
        _, exported = dynamic_symbols(stream)
    return sorted(required - exported)


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library', type=Path, nargs='?',
                        default=ROOT / 'reference/stock/vendor/lib64/libSNPE.so')
    args = parser.parse_args()
    from extract import build_inputs
    with build_inputs() as inputs:
        apk = inputs / APK.relative_to(ROOT)
        absent = snpe_missing(args.library, apk)
        required = len(snpe_requirements(apk))
    print(json.dumps({'wrapper': WRAPPER, 'required_zdl_symbols': required,
                      'missing_count': len(absent), 'missing': absent}, indent=2))
    raise SystemExit(1 if absent else 0)
