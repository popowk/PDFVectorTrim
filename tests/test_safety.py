"""Keep software installation out of the desktop client and check all release artifacts."""
from pathlib import Path
from unittest import TestCase, mock
import ast
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'ci'))
import release_package as u
import scan_release


class SafetyTests(TestCase):
    def test_document_workers_have_no_update_or_network_imports(self):
        forbidden = {'updates', 'winsafety', 'release_package', 'socket', 'http.client',
                     'urllib.request', 'requests', 'httpx', 'aiohttp'}
        for src in (ROOT / 'core').glob('*.py'):
            code = ast.parse(src.read_bytes(), filename=str(src))
            for node in ast.walk(code):
                if isinstance(node, ast.Import):
                    names = [item.name for item in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or ''] + [f'{node.module}.{i.name}' for i in node.names]
                else:
                    continue
                self.assertFalse(forbidden.intersection(names), (src, names))

    @unittest.skipUnless((ROOT / 'dist' / u.EXE).exists(), 'build EXE first')
    def test_built_desktop_contains_only_manual_release_page(self):
        binary = (ROOT / 'dist' / u.EXE).read_bytes()
        page = f'https://github.com/{u.REPO}/releases/latest'
        self.assertTrue(page.encode('utf-16-le') in binary, page)
        for marker in ('updates.py', 'winsafety.py', 'release_package.py',
                       '--apply ', '更新并重启', 'api.github.com/repos/'+u.REPO,
                       'github.com/'+u.REPO+'/releases/download/'):
            for encoding in ('utf-8', 'utf-16-le'):
                self.assertFalse(marker.encode(encoding) in binary, marker)

    def test_desktop_scripts_match_reviewed_sources(self):
        self.assertEqual({s.name for s in (ROOT/'core').glob('*.py')},set(u.CLIENT_SCRIPTS))
        self.assertFalse({'updates.py','winsafety.py','release_package.py'}.intersection(u.CLIENT_SCRIPTS))

    def test_reject_stale_or_unexpected_worker(self):
        import struct
        for name,body,reason in [('updates.py',b'', 'Unexpected update'),
                                 ('extra.py',b'', 'Unexpected or duplicate'),
                                 ('run.py',b'old', 'differs from the source')]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as d:
                entry=struct.pack('<II',len(name),len(body))+name.encode()+body
                block=b'VTB1'+struct.pack('<I',11)+entry*11
                with mock.patch.object(scan_release,'verify_package',return_value=block), \
                     mock.patch.object(scan_release.shutil,'copyfile'):
                    self.assertRaisesRegex(ValueError,reason,scan_release.stage,ROOT,Path(d),'',u.sha(block),len(block))

    def test_release_scan_requires_all_files_and_success(self):
        with tempfile.TemporaryDirectory() as path:
            folder = Path(path)
            entry = folder / 'example.txt'
            entry.write_bytes(b'original')
            with mock.patch.object(scan_release.subprocess, 'run') as scanner:
                self.assertRaises(RuntimeError, scan_release.scan, folder, 2)
                scanner.assert_not_called()
                scan_release.scan(folder, 1)
                self.assertTrue(scanner.call_args.kwargs['check'])
                scanner.side_effect = subprocess.CalledProcessError(1, 'scanner')
                self.assertRaises(subprocess.CalledProcessError, scan_release.scan, folder, 1)
                scanner.side_effect = lambda *a, **k: entry.write_bytes(b'modified')
                self.assertRaises(RuntimeError, scan_release.scan, folder, 1)
                scanner.side_effect = lambda *a, **k: entry.unlink()
                self.assertRaises(RuntimeError, scan_release.scan, folder, 1)

    @unittest.skipUnless((ROOT / 'dist' / u.ARCHIVE).exists(), 'build ZIP first')
    def test_scan_on_actual_build(self):
        folder = ROOT/'dist'
        digest = u.sha((folder/u.ARCHIVE).read_bytes())
        blob = (ROOT/'build/runtime.bin').read_bytes()
        with tempfile.TemporaryDirectory() as d:
            stage = Path(d)
            self.assertRaises(ValueError, u.verify_package, folder, '0'*64)
            expected = scan_release.stage(folder,stage,digest,u.sha(blob),len(blob))
            self.assertGreater(expected, 200)
            self.assertEqual((stage/u.EXE).read_bytes(), (folder/u.EXE).read_bytes())
            self.assertEqual(len(list((stage/'runtime').iterdir())),int.from_bytes(blob[4:8],'little'))
        with tempfile.TemporaryDirectory() as d:
            self.assertRaises(ValueError, scan_release.stage, folder, Path(d), digest,'0'*64,len(blob))

    @unittest.skipUnless(os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted',
                         'scratch runtime on disposable Windows runner')
    def test_runtime_rejects_missing_or_unlisted_content(self):
        # Work only in an independent build of a test harness with a temporary folder.
        exe = ROOT/'build'/'runtime-verify.exe'
        subprocess.run([sys.executable,'-m','ziglang','cc','-municode','-Ibuild',
                        'tests/runtime.c','build/VectorTrim.res','-o',str(exe),
                        '-lshell32','-lbcrypt'],cwd=ROOT,check=True)
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([str(exe),d],timeout=60,check=True)

if __name__ == '__main__':
    unittest.main()
