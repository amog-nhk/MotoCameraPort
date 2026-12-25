"""Validate local inputs or inspect a staged AOSP product. Never accesses a device."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from verify_payload import verify_payload
from verify_snpe import PRIVATE, verified
from staged import staged_product
from check_lineage import COMPONENTS

ROOT = Path(__file__).resolve().parents[1]
FEATURES = ('com.motorola.camera5', 'com.motorola.camera5.roadstr')
CLI = 'com.motorola.camera.LaunchActionCli'


def manifest(name):
    return json.loads((ROOT / 'config' / name).read_text(encoding='utf8'))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(root, records, errors, built=False):
    for row in records:
        path = root / (row['path'][1:] if built else row['local'])
        if not path.is_file():
            errors.append(f'Missing {path}')
        elif built and path.suffix == '.jar':
            with zipfile.ZipFile(path) as new, zipfile.ZipFile(ROOT / row['local']) as orig:
                if ([n for n in new.namelist() if n.endswith('.dex')] != ['classes.dex']
                        or new.read('classes.dex') != orig.read('classes.dex')):
                    errors.append(f'DEX changed in {path}')
        elif path.stat().st_size != row['size'] or digest(path) != row['sha256']:
            errors.append(f'Size or SHA-256 mismatch for {path}')


def check_local(core, dep, errors, aapt=None):
    names = (ROOT / 'proprietary-files.txt').read_text().splitlines()
    blueprint = (ROOT / 'Android.bp').read_text()
    xml = ET.parse(ROOT / 'config' / Path(COMPONENTS).name).getroot()
    if (xml.tag != 'config' or len(xml) != 1 or xml[0].tag != 'component-override'
            or xml[0].get('package') != dep['package'] or len(xml[0]) != 1
            or xml[0][0].tag != 'component' or xml[0][0].attrib != {'class': CLI, 'enabled': 'false'}):
        errors.append('The single-display rule must disable only the cover-screen alias')
    if sorted(names) != sorted(r['path'][1:] for r in core):
        errors.append('Payload list disagrees with the stock manifest')
    if set(re.findall(r'"(proprietary/[^"]+)"', blueprint)) != {r['local'] for r in core}:
        errors.append('Soong input set differs from the reviewed file list')
    rule = re.search(r'genrule\s*\{(.*?)\}', blueprint, re.S)
    if not rule or 'src: ":roadstr_motocamera_verified_grants"' not in blueprint:
        errors.append('Missing Soong payload integrity gate')
    else:
        paths = re.findall(r'"((?:proprietary|config)/[^"]+)"', rule.group(1))
        if '--aapt2 $(location aapt2)' not in rule.group(1):
            errors.append('Build rule must verify the APK manifest')
        verify_payload([ROOT / name for name in paths], aapt)
        if not aapt:
            print('REVIEW: aapt2 unavailable. Only pinned inputs checked here. Soong still requires aapt2.')
    if 'reference/' in blueprint or 'preprocessed: true' not in blueprint:
        errors.append('Review Soong inputs and signature preservation')
    for r in core:
        path = ROOT / r['local']
        if path.suffix == '.apk':
            with zipfile.ZipFile(path) as z:
                if z.testzip() is not None:
                    errors.append('APK member CRC failure')
                for lib in dep['jni'].values():
                    if hashlib.sha256(z.read(lib['member'])).hexdigest() != lib['sha256']:
                        errors.append('JNI integrity failure in ' + lib['member'])
        elif path.suffix == '.xml':
            xml = ET.parse(path)
            if path.name.startswith('privapp-'):
                node = xml.find('privapp-permissions')
                if node is None or node.get('package') != dep['package'] or {p.get('name') for p in node} != set(dep['privapp_allowlist']):
                    errors.append('Privileged package or permission set changed')
            elif 'motosignature' in path.name:
                lib = xml.find('library')
                if lib is None or lib.get('name') != 'com.motorola.motosignature' or lib.get('file') != '/system/framework/com.motorola.motosignature.jar':
                    errors.append('Invalid Java library registration')


def properties(path):
    if not path.is_file():
        return {}
    return dict(line.strip().split('=', 1) for line in path.read_text(errors='replace').splitlines()
                if '=' in line and not line.lstrip().startswith('#'))


def declaration_conflicts(root, built, errors):
    # A ROM can ship conflicting registrations under unrelated filenames.
    owners = {'library': [], 'privapp-permissions': [], 'component': []}
    owners.update({feature: [] for feature in FEATURES})
    for part in ['system', 'system_ext', 'product', 'vendor', 'odm']:
        for folder in ('permissions', 'sysconfig'):
            for path in (root / part / 'etc' / folder).glob('*.xml'):
                text = path.read_bytes()
                if b'com.motorola.camera5' not in text and b'com.motorola.motosignature' not in text:
                    continue
                xml = ET.fromstring(text)
                for item in xml:
                    name = item.get('name')
                    if name in FEATURES:
                        if item.tag == 'feature':
                            owners[name].append(path)
                        elif item.tag == 'unavailable-feature':
                            errors.append(f'{name} disabled in {path}')
                    if item.tag == 'library' and item.get('name') == 'com.motorola.motosignature':
                        owners['library'].append(path)
                    if item.get('package') != 'com.motorola.camera5':
                        continue
                    if item.tag == 'privapp-permissions':
                        owners[item.tag].append(path)
                    if item.tag == 'component-override':
                        for child in item.findall('component'):
                            if child.get('class') == CLI:
                                owners['component'].append(path)
    for kind, paths in owners.items():
        if len(paths) != int(built):
            errors.append(f'{kind} ownership mismatch: expected {int(built)}, found {paths}')


def target(root, built, core, dep, errors, aapt, core_only=False, private_snpe=False):
    from native import snpe_missing
    system = properties(root / 'system/build.prop')
    vendor = properties(root / 'vendor/build.prop')
    if not vendor:
        vendor = properties(root / 'vendor/etc/build.prop')
    if not system:
        system = properties(root / 'system/etc/build.prop')
    abis = vendor.get('ro.vendor.product.cpu.abilist64', system.get('ro.system.product.cpu.abilist64', ''))
    if 'arm64-v8a' not in abis.split(','):
        errors.append('Missing ARM64 userspace ABI in staged build properties')
    if vendor.get('ro.product.vendor.device') != 'roadstr':
        errors.append('Expected roadstr in vendor/build.prop')
    if system.get('ro.system.build.version.sdk', system.get('ro.build.version.sdk')) != '37':
        errors.append('Expected Android 17 SDK 37 in system/build.prop')
    if vendor.get('ro.vendor.build.version.sdk') != str(manifest('firmware.json')['vendor_sdk']):
        errors.append('Unreviewed vendor SDK for roadstr')
    if vendor.get('ro.vendor.build.fingerprint') != manifest('firmware.json')['vendor_fingerprint']:
        message = 'Different vendor fingerprint. Exact camera stack checks and target qualification required.'
        if core_only and vendor.get('ro.vendor.build.fingerprint'):
            print('REVIEW:', message)
        else:
            errors.append(message)
    for row in manifest('stock-files.json'):
        if '/camera/' in row['path'] and 'mot_roadstr_' in row['path']:
            path = root / row['path'].lstrip('/')
            if not path.is_file() or digest(path) != row['sha256']:
                errors.append('Missing or changed camera sensor/tuning file ' + row['path'])
    provider = False
    for path in (root / 'vendor/etc/vintf').rglob('*.xml'):
        for hal in ET.parse(path).iter('hal'):
            instances = {s.text for s in hal.findall('fqname')}
            for interface in hal.findall('interface'):
                for instance in interface.findall('instance'):
                    instances.add(f"{interface.findtext('name')}/{instance.text}")
            if (hal.get('format') == 'aidl' and hal.findtext('name') == 'android.hardware.camera.provider'
                    and '2' in [v.text for v in hal.findall('version')]
                    and 'ICameraProvider/vendor_qti/0' in instances):
                provider = True
    if not provider:
        errors.append('Stock AIDL v2 camera provider declaration missing or changed')
    if not (root / 'vendor/bin/hw/vendor.qti.camera.provider-service_64').is_file():
        errors.append('Missing existing Qualcomm camera service. Fix the target vendor tree.')
    public = root / 'vendor/etc/public.libraries.txt'
    exposed = set()
    if public.is_file():
        for line in public.read_text().splitlines():
            fields = line.split('#', 1)[0].split()
            if fields and '32' not in fields[1:]:
                exposed.add(fields[0])
    for name in ['libcdsprpc.so', 'libarcsoft_qnnhtp.so']:
        rel = '/vendor/lib64/' + name
        file = root / rel[1:]
        if not file.is_file() or digest(file) != dep['vendor_elf'][rel]['sha256']:
            errors.append('Missing or changed vendor dependency ' + rel)
        if name not in exposed:
            message = name + ' absent from vendor public list. Check app linker visibility at runtime.'
            errors.append(message)
    snpe = root / 'vendor/lib64/libSNPE.so'
    limits = []
    if private_snpe:
        if 'libSNPE.so' in exposed:
            errors.append('Public vendor SNPE may shadow the private provider. Review the namespace.')
        if built:
            verified(root / PRIVATE)
            if snpe_missing(root / PRIVATE):
                errors.append('Private SNPE has unresolved wrapper symbols')
    elif not snpe.is_file():
        limits.append('libSNPE.so missing from vendor/lib64')
    else:
        missing = snpe_missing(snpe)
        if missing:
            limits.append(f'libSNPE.so lacks {len(missing)} zdl symbols required by libqc-snpe.so')
    if not private_snpe and 'libSNPE.so' not in exposed:
        limits.append('libSNPE.so absent from vendor public list')
    if core_only:
        for limit in limits:
            print('UNVERIFIED FEATURE:', limit)
    else:
        errors.extend(limits)
    props = [properties(root / p) for p in ('system/build.prop', 'system_ext/etc/build.prop',
             'system_ext/build.prop', 'product/etc/build.prop', 'product/build.prop')] + [vendor]
    aux = [p.get('vendor.camera.aux.packagelist', '').split(',') for p in props]
    if not any(dep['package'] in names for names in aux):
        print('REVIEW: no explicit auxiliary-camera package entry. Test wide and macro.')
    declaration_conflicts(root, built, errors)
    if built:
        verify(root, core, errors, built=True)
        if not (root / COMPONENTS).is_file() or digest(root / COMPONENTS) != digest(ROOT / 'config' / Path(COMPONENTS).name):
            errors.append('Missing or changed product single-display configuration')
    else:
        if (root / COMPONENTS).exists():
            errors.append('Existing roadstr camera component configuration')
        for row in core:
            if (root / row['path'][1:]).exists():
                errors.append('Baseline already ships ' + row['path'] + '. Resolve duplicate ownership.')
    if not aapt:
        errors.append('Provide --aapt2 with the SDK aapt2 executable for staged package checks')
        return
    matches = []
    for part in ['product', 'system', 'system_ext', 'vendor', 'odm']:
        for path in (root / part).rglob('*.apk'):
            if path.name.startswith('split_'):
                continue
            proc = subprocess.run([aapt, 'dump', 'packagename', str(path)], capture_output=True)
            if proc.returncode:
                errors.append('Unable to inspect package ' + str(path))
            elif proc.stdout.decode().strip() == dep['package']:
                matches.append(path)
    if len(matches) != int(built):
        errors.append(f'Unexpected camera package count {len(matches)} in staged system partitions')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--references', action='store_true', help='Verify every selected stock reference')
    parser.add_argument('--private-snpe', action='store_true', help='Require the pinned, prepared app-local runtime')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--baseline', type=Path, help='Clean staged product directory or target-files ZIP')
    group.add_argument('--built', type=Path, help='Integrated staged product directory or target-files ZIP')
    parser.add_argument('--scratch', type=Path, help='Existing scratch directory for temporary ZIP inspection')
    parser.add_argument('--aapt2', default=shutil.which('aapt2'))
    parser.add_argument('--core-only', action='store_true', help='Evaluate basic camera integration only. Report SNPE gaps and vendor identity differences separately.')
    args = parser.parse_args()
    if args.private_snpe:
        if args.core_only:
            parser.error('--private-snpe cannot be combined with --core-only')
        from snpe import check_prepared
        check_prepared()
    if args.core_only and not (args.baseline or args.built):
        parser.error('--core-only requires --baseline or --built')
    rows, dep = manifest('stock-files.json'), manifest('dependencies.json')
    core = [r for r in rows if r['include_in_build']]
    errors = []
    verify(ROOT, rows if args.references else core, errors)
    if not errors:
        check_local(core, dep, errors, args.aapt2)
    if not errors and (args.baseline or args.built):
        required = {r['path'].lstrip('/') for r in core} | {COMPONENTS}
        with staged_product(args.baseline or args.built, required, args.scratch,
                            bool(args.built and args.private_snpe)) as staged:
            target(staged, bool(args.built), core, dep, errors, args.aapt2, args.core_only, args.private_snpe)
    if errors:
        raise SystemExit('\n'.join('ERROR: ' + e for e in errors))
    print(f"OK: {len(core)} build inputs, {len(dep['jni'])} packaged libraries.")
    if args.references:
        print(f'OK: {len(rows)} stock files including analysis-only references.')
    if args.core_only:
        print('CORE EVALUATION ONLY. No SNPE or advanced processing qualification.')
    if args.private_snpe:
        print('Private SNPE input verified. Runtime loading and model compatibility remain untested.')
    print('Static checks only. No device, launch or capture test was performed.')


if __name__ == '__main__':
    try:
        main()
    except ModuleNotFoundError as exc:
        raise SystemExit(f'{exc}. Install scripts/requirements.txt for staged and SNPE checks.')
    except (OSError, KeyError, ValueError, ET.ParseError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        raise SystemExit(f'ERROR: {exc}')
