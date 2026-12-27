"""Keep software installation out of the desktop client and check all release artifacts."""
from pathlib import Path
from unittest import TestCase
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

    def test_release_scan_prevents_incomplete_publish(self):
        clean = 'Scanned files: 253\nInfected files: 0\n'
        scan_release.check_summary(clean, 253)
        for result in ('', clean.replace('253','252'), clean.replace(': 0',': 1'),
                       clean + 'ERROR: unreadable\n', clean+'x: risk FOUND\n',
                       clean+'Total errors: 1\n'):
            self.assertRaises(RuntimeError, scan_release.check_summary, result, 253)

    @unittest.skipUnless((ROOT / 'dist' / u.ARCHIVE).exists(), 'build ZIP first')
    def test_scan_on_actual_build(self):
        folder = ROOT/'dist'
        digest = u.sha((folder/u.ARCHIVE).read_bytes())
        blob = (ROOT/'build/runtime.bin').read_bytes()
        with tempfile.TemporaryDirectory() as d:
            stage = Path(d)
            self.assertRaises(ValueError, scan_release.verify, folder, '0'*64)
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
