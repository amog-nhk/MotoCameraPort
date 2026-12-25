"""Offline input recovery and product checks using small synthetic files."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import extract
from verify_payload import generate
from check import declaration_conflicts


class InputTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.port = self.root / 'vendor/motorola/motocamera'
        self.port.mkdir(parents=True)
        self.archive = self.root / 'inputs.tar'
        self.rows = [r for r in extract.config('stock-files.json') if r['include_in_build']]
        self.entries = []
        for row in self.rows:
            raw = row['path'].encode()
            row.update(size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            self.entries.append((row['local'], raw))
        change_root = patch.object(extract, 'ROOT', self.port)
        change_root.start()
        self.addCleanup(change_root.stop)

    def bundle(self, entries):
        with tarfile.open(self.archive, 'w') as archive:
            for name, data in entries:
                entry = tarfile.TarInfo(name)
                if data is None:
                    entry.type = tarfile.SYMTYPE
                    entry.linkname = '../unexpected'
                    archive.addfile(entry)
                else:
                    entry.size = len(data)
                    archive.addfile(entry, io.BytesIO(data))

    def test_restore_partial_and_repeat(self):
        self.bundle(self.entries)
        first = self.port / self.entries[0][0]
        first.parent.mkdir(parents=True)
        first.write_bytes(self.entries[0][1])
        for _ in range(2):
            extract.restore_tar(self.archive, self.rows)
            extract.check_inputs(self.rows)
            for name, data in self.entries:
                self.assertEqual((self.port / name).read_bytes(), data)

    def test_bad_archive_writes_nothing(self):
        name, raw = self.entries[-1]
        for tail in ([], [(name, b'x' * len(raw))], [(name, raw[:-1])],
                     [(name, None)], [(name, raw)] * 2, [(name, raw), ('../unexpected', b'x')]):
            with self.subTest(tail=tail):
                self.bundle(self.entries[:-1] + tail)
                with self.assertRaises(ValueError):
                    extract.restore_tar(self.archive, self.rows)
                self.assertFalse((self.port / 'proprietary').exists())
                self.assertFalse((self.port.parent / 'unexpected').exists())

    def test_conflict_blocks_whole_restore(self):
        self.bundle(self.entries)
        name, data = self.entries[-1]
        target = self.port / name
        target.parent.mkdir(parents=True)
        target.write_bytes(b'x' * len(data))
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            extract.restore_tar(self.archive, self.rows)
        self.assertEqual(target.read_bytes(), b'x' * len(data))
        self.assertFalse((self.port / self.entries[0][0]).exists())

    def test_patch_requires_verified_inputs(self):
        shutil.copytree(ROOT / 'scripts', self.port / 'scripts')
        shutil.copytree(ROOT / 'config', self.port / 'config')
        shutil.copyfile(ROOT / 'proprietary-files.txt', self.port / 'proprietary-files.txt')
        (self.port / 'config/stock-files.json').write_text(json.dumps(self.rows))
        product = self.root / 'product.mk'
        product.write_text('PRODUCT_DEVICE := roadstr\n')
        (self.root / 'proprietary-files.txt').touch()
        output = self.root / 'port.patch'

        def run(script, *args):
            return subprocess.run([sys.executable, '-B', '-S', self.port / 'scripts' / script, *args],
                                  cwd=self.root, text=True, capture_output=True)
        result = run('rom.py', product, '--patch', output)
        self.assertNotEqual(result.returncode, 0)
        for name, _ in self.entries:
            self.assertIn(name, result.stderr)
        self.assertFalse(output.exists())
        self.bundle(self.entries)
        for script, args in [('extract.py', [self.archive]), ('extract.py', ['--check']),
                             ('rom.py', [product, '--patch', output])]:
            result = run(script, *args)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('inherit-product', output.read_text())
        private = self.root / 'private.patch'
        result = run('rom.py', product, '--private-snpe', '--patch', private)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('libSNPE.so', result.stderr)
        self.assertFalse(private.exists())

    def test_feature_conflicts_in_unrelated_xml(self):
        folder = self.root / 'product/etc/sysconfig'
        folder.mkdir(parents=True)
        for tag in ('feature', 'unavailable-feature'):
            (folder / 'other.xml').write_text(f'<config><{tag} name="com.motorola.camera5.roadstr"/></config>')
            errors = []
            declaration_conflicts(self.root, False, errors)
            self.assertEqual(len(errors), 1)
            self.assertIn('com.motorola.camera5.roadstr', errors[0])

    def camera_archive(self):
        config = self.port / 'config'
        config.mkdir()
        manifest = config / 'stock-files.json'
        manifest.write_text(json.dumps(self.rows))
        self.archive = self.port / 'roadstr-camera-inputs-A171WRH.35-24.tar'
        self.bundle(self.entries)
        return manifest

    def test_build_from_tar_without_extraction(self):
        manifest = self.camera_archive()
        out = self.root / 'gen'
        with patch('verify_payload.subprocess.check_output', return_value=b'badging') as aapt, \
                patch('verify_payload.verify_badging') as verify:
            generate([manifest, self.archive], out, 'aapt2')
            aapt.assert_called_once()
            verify.assert_called_once_with('badging')
        self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()},
                         {Path(n).name: data for n, data in self.entries})
        with extract.build_inputs() as inputs:
            extract.check_inputs(self.rows, root=inputs)
        self.assertFalse(inputs.exists())
        self.assertFalse((self.port / 'proprietary').exists())

    def test_build_from_loose_files_and_conflicts(self):
        manifest = self.camera_archive()
        extract.restore_tar(self.archive, self.rows)
        loose = [self.port / name for name, _ in self.entries]
        out = self.root / 'gen'
        generate([manifest, *loose], out, None)
        self.assertEqual(len(list(out.iterdir())), 6)
        generate([manifest, self.archive, loose[0]], out, None)
        loose[0].write_bytes(b'broken')
        with self.assertRaisesRegex(ValueError, 'conflicts'):
            generate([manifest, self.archive, *loose], out, None)
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            generate([manifest, *loose], out, None)
        self.assertEqual((out / loose[0].name).read_bytes(), self.entries[0][1])

    def test_build_rejects_ambiguous_archives_and_missing_payload(self):
        manifest = self.camera_archive()
        out = self.root / 'gen'
        with self.assertRaisesRegex(ValueError, 'Supply'):
            generate([manifest], out, None)
        extra = self.port / 'roadstr-camera-inputs-second.tar'
        extra.touch()
        with self.assertRaisesRegex(ValueError, 'Multiple'):
            generate([manifest, self.archive, extra], out, None)
        with self.assertRaisesRegex(ValueError, 'only one'):
            with extract.build_inputs():
                self.fail('Ambiguous archive selection')
        self.assertFalse(out.exists())

    def test_build_rejects_bad_manifest_before_installing_outputs(self):
        manifest = self.camera_archive()
        out = self.root / 'gen'
        with patch('verify_payload.subprocess.check_output', return_value=b'unexpected'):
            with self.assertRaisesRegex(ValueError, 'wrong package'):
                generate([manifest, self.archive], out, 'aapt2')
        self.assertEqual(list(out.iterdir()), [])
