"""Release safety checks with no real credentials or firmware."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import source


class SourceTests(unittest.TestCase):
    def test_sensitive_content(self):
        for sample in [b'x\0\n', b'x\r\n', b'ghp_' + b'x' * 40 + b'\n',
                       b'-----BEGIN ' + b'PRIVATE KEY-----\n',
                       b'C:' + b'/Users/' + b'example/Downloads/file\n']:
            with self.assertRaises(ValueError):
                source.validate('README.md', sample)

    def test_no_bypass_of_generated_camera_inputs(self):
        bp = (ROOT / 'Android.bp').read_text()
        paths = (ROOT / 'proprietary-files.txt').read_text().splitlines()
        for mutation in ['--aapt2 $(location aapt2)', 'roadstr-camera-inputs-*.tar',
                         ':roadstr_motocamera_payload{MotCamera5.apk}',
                         ':roadstr_motocamera_payload{com.motorola.motosignature.jar}']:
            with self.assertRaises(ValueError):
                source.verify_blueprint(bp.replace(mutation, 'wrong'), paths)

    def test_source_export(self):
        files = source.sources()
        self.assertEqual(len(files), len(source.FILES) + 1)
        with tempfile.TemporaryDirectory() as directory:
            first, second = (Path(directory) / n for n in ['first.zip', 'second.zip'])
            source.export(files, first)
            source.export(files, second)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with self.assertRaises(FileExistsError):
                source.export(files, first)
            with zipfile.ZipFile(first) as archive:
                self.assertIsNone(archive.testzip())
                for path in archive.namelist():
                    self.assertNotIn(path.split('/')[0], ('proprietary', 'reference', 'scratch', 'out'))
                    self.assertNotIn(Path(path).suffix, ('.so', '.jar', '.apk', '.elf', '.zip', '.img'))

    def test_git_index_rejects_extras_and_stale_bytes(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(source, 'ROOT', Path(directory)):
            def git(*args):
                subprocess.run(['git', *args], cwd=directory, check=True, capture_output=True)
            git('init', '--quiet')
            readme = Path(directory) / 'README.md'
            readme.write_bytes(b'reviewed\n')
            git('add', 'README.md')
            files = {'README.md': readme.read_bytes()}
            source.check_index(files)
            with self.assertRaisesRegex(ValueError, 'Staged bytes'):
                source.check_index({'README.md': b'changed\n'})
            (Path(directory) / 'extra.apk').write_bytes(b'fixture')
            git('add', '-f', 'extra.apk')
            with self.assertRaisesRegex(ValueError, 'Unexpected staged'):
                source.check_index(files)


if __name__ == '__main__':
    unittest.main()
