"""Prepare a reviewable product patch without editing a ROM or selecting a ROM by brand."""
import argparse
import difflib
import json
import re
from pathlib import Path

from extract import build_inputs, check_inputs, config
from check_lineage import COMPONENTS, destinations
from verify_snpe import LINK, PRIVATE, check_prepared

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = '$(call inherit-product, vendor/motorola/motocamera/motocamera.mk)'
SNPE_INCLUDE = '$(call inherit-product, vendor/motorola/motocamera/snpe.mk)'
DEVICE = re.compile(r'^[ \t]*PRODUCT_DEVICE[ \t]*:?=[ \t]*roadstr[ \t]*(?:#.*)?$', re.M)


def plan(product, extra_lists=(), private_snpe=False):
    if product.suffix != '.mk' or not re.fullmatch(r'[\w.+-]+\.mk', product.name):
        raise ValueError('Choose the actual roadstr product makefile.')
    src = product.read_text(encoding='utf8')
    matches = list(DEVICE.finditer(src))
    if len(matches) != 1 or len(re.findall(r'^\s*PRODUCT_DEVICE\s*:?=', src, re.M)) != 1:
        raise ValueError('Expected a single literal PRODUCT_DEVICE := roadstr. Review indirect definitions manually.')
    if any('motocamera.mk' in line.split('#')[0] for line in src.splitlines()):
        raise ValueError('This product already inherits a camera port.')
    paths = set(extra_lists)
    paths.update(product.parent.glob('proprietary-files*.txt'))
    for file in product.parent.glob('*.dependencies'):
        for project in json.loads(file.read_text(encoding='utf8')):
            target = project.get('target_path', '')
            if re.fullmatch(r'device/motorola/[\w.-]+-common', target):
                common = product.parent.parent / Path(target).name
                matches_common = list(common.glob('proprietary-files*.txt'))
                if not matches_common and not extra_lists:
                    raise ValueError('Also provide the shared tree blob list with --list for ' + target)
                paths.update(matches_common)
    if not paths:
        raise ValueError('No proprietary lists found. Pass --list with the target blob inventory.')
    expected = set((ROOT / 'proprietary-files.txt').read_text().splitlines())
    expected.add(COMPONENTS)
    if private_snpe:
        expected.update((LINK, PRIVATE))
    collisions = set()
    for path in paths:
        collisions |= destinations(path.read_text(encoding='utf-8-sig')) & expected
    if collisions:
        raise ValueError('ROM already owns these paths. Resolve ownership before generating a patch:\n' +
                         '\n'.join(sorted(collisions)))
    for makefile in [product, product.parent / 'device.mk']:
        if not makefile.is_file():
            continue
        body = '\n'.join(line.split('#')[0] for line in makefile.read_text().splitlines())
        if re.search(r'\bMotCamera5\b|com\.motorola\.motosignature\b|motocamera\.mk|motocamera/snpe\.mk', body):
            raise ValueError('Existing Motorola camera integration in ' + makefile.name)
    pos = matches[0].end()
    updated = src[:pos] + '\n' + INCLUDE + ('\n' + SNPE_INCLUDE if private_snpe else '') + src[pos:]
    if not updated.endswith('\n') or not src.endswith('\n'):
        raise ValueError('Product has no final newline. Review formatting before generating a patch.')
    return ''.join(difflib.unified_diff(src.splitlines(True), updated.splitlines(True),
                                       fromfile='a/' + product.name, tofile='b/' + product.name, n=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('product', type=Path)
    parser.add_argument('--private-snpe', action='store_true', help='Also propose the optional app-local provider')
    parser.add_argument('--list', type=Path, action='append', default=[], help='Additional proprietary list, repeatable')
    parser.add_argument('--patch', type=Path, help='Write a new patch. Existing files are never replaced.')
    args = parser.parse_args()
    try:
        diff = plan(args.product, args.list, args.private_snpe)
        with build_inputs() as inputs:
            check_inputs([r for r in config('stock-files.json') if r['include_in_build']], root=inputs)
        if args.private_snpe:
            check_prepared(ROOT)
        if args.patch:
            with args.patch.open('x', encoding='utf8', newline='\n') as out:
                out.write(diff)
            print('Wrote', args.patch, 'for review. No ROM files changed.')
        else:
            print(diff, end='')
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
