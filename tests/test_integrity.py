"""Offline release verification with no execution of the Windows package."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'ci'))
import latest
import release_package as u


class ReleaseIntegrity(unittest.TestCase):
    @unittest.skipUnless((ROOT/'build'/'deps').is_dir(), 'needs the locked build inputs')
    def test_independent_dependency_inventory(self):
        # Re-read original archives independently of the EXE and runtime.bin.
        files = {}
        for dep in json.loads((ROOT/'runtime.lock.json').read_text(encoding='utf-8')):
            raw = (ROOT/'build'/'deps'/dep['name']).read_bytes()
            self.assertEqual(u.sha(raw), dep['sha256'])
            if dep['name'].startswith('pypdf-'):
                files['pypdf.zip'] = u.sha(raw)
            else:
                with zipfile.ZipFile(io.BytesIO(raw)) as z:
                    for entry in z.infolist():
                        if not entry.is_dir():
                            self.assertNotIn(entry.filename, files)
                            files[entry.filename] = u.sha(z.read(entry))
        self.assertEqual(len(files), u.DEPENDENCY_COUNT)
        self.assertEqual(u.dependency_index(files), u.DEPENDENCY_INDEX)

    @unittest.skipUnless((ROOT/'build'/'runtime.bin').is_file(), 'build first')
    def test_complete_runtime(self):
        data = (ROOT/'build'/'runtime.bin').read_bytes()
        self.assertEqual(u.verify_runtime(data), u.DEPENDENCY_COUNT + len(u.CLIENT_SCRIPTS) + 3)
        for invalid in (b'', data[:12], data[:-1], data + b' '):
            with self.subTest(length=len(invalid)):
                self.assertRaises(u.PackageError, u.verify_runtime, invalid)
        with patch.object(u, 'DEPENDENCY_INDEX', '0'*64):
            self.assertRaises(u.PackageError, u.verify_runtime, data)
        with patch.object(u, 'TEMPLATE_DIGESTS', set()):
            self.assertRaises(u.PackageError, u.verify_runtime, data)

    @unittest.skipUnless((ROOT/'dist'/u.EXE).is_file(), 'build first')
    def test_stale_resource_not_published(self):
        # Change only the reference files in memory.
        original = Path.read_bytes
        data = (ROOT/'dist'/u.EXE).read_bytes()
        for source in ('review.html', 'VTracer-LICENSE.txt', 'engine.py'):
            def changed(path):
                content = original(path)
                return content + b'project revision' if path.name == source else content
            with self.subTest(source=source), patch.object(Path, 'read_bytes', changed):
                self.assertRaisesRegex(u.PackageError, source, u.inspect_pe, data, u.CURRENT)

    def test_public_notes_require_verified_pair(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/u.ARCHIVE).write_bytes(b'archive fixture')
            body = b'application fixture'
            digest = u.sha((folder/u.ARCHIVE).read_bytes())
            env = dict(SCANNED_ZIP_SHA=digest, SCANNED_EXE_SHA=u.sha(body))
            args = folder, 'v'+u.CURRENT, 'a'*40, digest, body
            with patch.dict(os.environ, env):
                info = latest.file_info(*args)
                notes = latest.release_notes(info)
                self.assertIn(digest, notes)
                self.assertIn(u.sha(body), notes)
                self.assertIn('/tree/'+'a'*40, notes)
                latest.verify_notes({'body': notes.replace('\n', '\r\n')}, info)
                for stale in (None, '', notes.replace(digest, '1'*64), notes.replace(u.sha(body), '')):
                    self.assertRaises(ValueError, latest.verify_notes, {'body': stale}, info)
                os.environ['SCANNED_EXE_SHA'] = '2'*64
                self.assertRaises(ValueError, latest.file_info, *args)


if __name__ == '__main__':
    unittest.main()
