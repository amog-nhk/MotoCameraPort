"""Host tests for the source package. No phone, network, or Motorola input required."""
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_lineage import destinations
from rom import plan, INCLUDE, SNPE_INCLUDE
from verify_snpe import PRIVATE, LINK, verified
from staged import staged_product
from verify_payload import verify_badging


class PortTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)

    def product(self, device='roadstr'):
        file = self.tmp / 'aosp_roadstr.mk'
        file.write_text(f'PRODUCT_NAME := aosp_roadstr\nPRODUCT_DEVICE := {device}\n')
        (self.tmp / 'proprietary-files.txt').write_text('# No app entries\n')
        return file

    def test_generates_only_one_line_without_editing(self):
        file = self.product()
        before = file.read_bytes()
        diff = plan(file)
        self.assertEqual([s for s in diff.splitlines() if s.startswith('+') and not s.startswith('+++')], ['+' + INCLUDE])
        self.assertEqual(file.read_bytes(), before)

    def test_device_and_duplicate_patch(self):
        with self.assertRaises(ValueError):
            plan(self.product('other'))
        file = self.product()
        file.write_text(file.read_text() + INCLUDE + '\n')
        with self.assertRaises(ValueError):
            plan(file)

    def test_private_patch_is_opt_in_and_detects_collision(self):
        product = self.product()
        self.assertNotIn(SNPE_INCLUDE, plan(product))
        patch = plan(product, private_snpe=True)
        self.assertIn('+' + INCLUDE + '\n+' + SNPE_INCLUDE, patch)
        for path in (LINK, PRIVATE):
            (product.parent / 'proprietary-files.txt').write_text('vendor/a.so:' + path + '\n')
            with self.assertRaisesRegex(ValueError, 'already owns'):
                plan(product, private_snpe=True)

    def test_reject_unreviewed_runtime(self):
        lib = self.tmp / 'libSNPE.so'
        lib.write_bytes(bytes(7669368))
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            verified(lib)

    def test_private_target_files_link(self):
        path = self.tmp / 'input.zip'
        for link, expected in [('/' + PRIVATE, True), ('/vendor/lib64/libSNPE.so', False), (None, False)]:
            with zipfile.ZipFile(path, 'w') as out:
                out.writestr('SYSTEM/build.prop', b'')
                out.writestr(PRIVATE, b'fixture')
                if link:
                    entry = zipfile.ZipInfo(LINK)
                    entry.create_system = 3
                    entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                    out.writestr(entry, link)
            if expected:
                with staged_product(path, set(), self.tmp, True) as root:
                    self.assertEqual((root / PRIVATE).read_bytes(), b'fixture')
                    self.assertFalse((root / LINK).is_symlink())
                with self.assertRaises(ValueError), staged_product(path, set(), self.tmp):
                    self.fail('Private path accepted without opt-in')
            else:
                with self.assertRaises(ValueError), staged_product(path, set(), self.tmp, True):
                    self.fail('Invalid private link accepted')

    def test_remapped_dependency_conflict(self):
        file = self.product()
        path = 'system/framework/com.motorola.motosignature.jar'
        entry = '-system/system/foo.jar:' + path + ';PRESIGNED|0123456789\n'
        self.assertEqual(destinations(entry), {path})
        (self.tmp / 'proprietary-files.txt').write_text(entry)
        with self.assertRaisesRegex(ValueError, 'already owns'):
            plan(file)

    def test_existing_sysconfig_owner(self):
        product = self.product()
        (self.tmp / 'proprietary-files.txt').write_text(
            'product/etc/sysconfig/roadstr-camera-components.xml\n')
        with self.assertRaisesRegex(ValueError, 'already owns'):
            plan(product)

    def test_manifest_contract(self):
        badging = ("package: name='com.motorola.camera5' versionCode='10004446'\n"
                   "sdkVersion:'35'\ntargetSdkVersion:'35'\n"
                   "uses-library:'com.motorola.motosignature'\n"
                   "uses-library-not-required:'moto-settings'\n"
                   "uses-library-not-required:'moto-core_services'\n"
                   "uses-library-not-required:'androidx.window.extensions'\n"
                   "uses-library-not-required:'androidx.window.sidecar'\n")
        verify_badging(badging)
        for altered in [badging.replace('motosignature', 'unknown'), badging.replace('camera5', 'camera3'),
                        badging.replace('moto-settings', 'moto-core_services'), badging.replace("'35'", "'34'")]:
            with self.assertRaises(ValueError):
                verify_badging(altered)

    def test_target_files_cleanup(self):
        path = self.tmp / 'sample.zip'
        with zipfile.ZipFile(path, 'w') as out:
            out.writestr('SYSTEM/build.prop', b'sdk=37')
            out.writestr('VENDOR/etc/public.libraries.txt', b'example.so')
            out.writestr('IMAGES/vendor.img', b'not unpacked')
        with staged_product(path, set(), self.tmp) as root:
            self.assertTrue((root / 'system/build.prop').is_file())
            self.assertFalse((root / 'IMAGES').exists())
        self.assertFalse(root.exists())

    def test_wrong_zip_type_and_unsafe_members(self):
        path = self.tmp / 'sample.zip'
        for name in ['payload.bin', 'SYSTEM/../untrusted.apk', 'SYSTEM/a!b.apk',
                     'SYSTEM/C:/file.apk', 'SYSTEM//duplicate.apk']:
            with zipfile.ZipFile(path, 'w') as out:
                out.writestr(name, b'data')
            if '!' in name:
                # zipfile normalizes backslashes on Windows when writing the ZIP.
                path.write_bytes(path.read_bytes().replace(b'a!b.apk', b'a\\b.apk'))
            with self.assertRaises(ValueError):
                with staged_product(path, set(), self.tmp):
                    self.fail('Unexpectedly accepted invalid input')

    def test_duplicate_zip_mapping(self):
        path = self.tmp / 'sample.zip'
        with zipfile.ZipFile(path, 'w') as out:
            out.writestr('SYSTEM/build.prop', b'a')
            out.writestr('SYSTEM/system/build.prop', b'b')
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            with staged_product(path, set(), self.tmp):
                self.fail('Duplicate mapping was not rejected')

    @unittest.skipUnless(shutil.which('make'), 'GNU Make unavailable')
    def test_product_make_selection(self):
        # Exercise Make variable expansion and file presence only. No Kati or Soong.
        port = self.tmp / 'vendor/motorola/motocamera'
        port.mkdir(parents=True)
        shutil.copyfile(ROOT / 'motocamera.mk', port / 'motocamera.mk')
        (self.tmp / 'Makefile').write_text(
            'PRODUCT_PACKAGES := ExistingCamera\n'
            'include vendor/motorola/motocamera/motocamera.mk\n'
            '$(info MC_MODULES=$(PRODUCT_PACKAGES))\n'
            '$(info MC_NAMESPACES=$(PRODUCT_SOONG_NAMESPACES))\n'
            '.PHONY: test\ntest: ;\n')
        def run(device='roadstr', sdk=37):
            return subprocess.run([shutil.which('make'), '-rR', '-f', 'Makefile', 'test',
                                   'PRODUCT_DEVICE=' + device, 'PLATFORM_SDK_VERSION=' + str(sdk)],
                                  cwd=self.tmp, capture_output=True, text=True)
        missing = [port / 'proprietary' / name
                   for name in (ROOT / 'proprietary-files.txt').read_text().splitlines()]
        result = run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('missing 6 input', result.stderr)
        self.assertIn('vendor/motorola/motocamera/scripts/extract.py', result.stderr)
        # A TAR alone is enough for product selection. The host rule checks its bytes.
        archive = port / 'roadstr-camera-inputs-A171WRH.35-24.tar'
        archive.touch()
        self.assertIn('MC_MODULES=ExistingCamera MotCamera5', run().stdout)
        extra = port / 'roadstr-camera-inputs-second.tar'
        extra.touch()
        self.assertIn('multiple TARs', run().stderr)
        extra.unlink()
        archive.unlink()
        for item in missing:
            self.assertIn(item.name, result.stderr)
            item.parent.mkdir(parents=True, exist_ok=True)
            item.touch()
        valid = run()
        self.assertEqual(valid.returncode, 0, valid.stderr)
        self.assertIn('MC_NAMESPACES=vendor/motorola/motocamera', valid.stdout)
        self.assertIn('MC_MODULES=ExistingCamera MotCamera5', valid.stdout)
        self.assertIn('roadstr_motocamera_single_display', valid.stdout)
        self.assertNotIn('roadstr_motocamera_snpe', valid.stdout)
        shutil.copyfile(ROOT / 'snpe.mk', port / 'snpe.mk')
        with (self.tmp / 'Makefile').open('a') as out:
            out.write('include vendor/motorola/motocamera/snpe.mk\n$(info OPTIONAL=$(PRODUCT_PACKAGES))\n')
        self.assertNotEqual(run().returncode, 0)
        folder = port / 'proprietary/snpe'
        folder.mkdir()
        for item in ('Android.bp', 'libSNPE.so', 'libc++_shared.so'):
            (folder / item).touch()
        enabled = run()
        self.assertEqual(enabled.returncode, 0, enabled.stderr)
        self.assertIn('roadstr_motocamera_snpe roadstr_motocamera_snpe_link', enabled.stdout)
        self.assertNotEqual(run('other').returncode, 0)
        self.assertNotEqual(run(sdk=36).returncode, 0)
        path = missing[0]
        path.unlink()
        partial = run()
        self.assertNotEqual(partial.returncode, 0)
        self.assertIn('missing 1 input', partial.stderr)
        self.assertIn(path.name, partial.stderr)


if __name__ == '__main__':
    unittest.main()
