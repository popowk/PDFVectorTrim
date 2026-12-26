"""Updater stops before execution and before the caller exits on any denial."""
from pathlib import Path
from unittest import TestCase, mock
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'core'), str(ROOT / 'ci')]
import updates as u
import winsafety as safety
import scan_release


class SafetyTests(TestCase):
    def test_amsi_requires_clear_status_and_result(self):
        for value in (0, 1):
            safety.require_scan(0, value)
        for status, value in [(1,0), (-1,1), (0,-1), (0,100), (0,0x4000), (0,0x8000)]:
            self.assertRaises(safety.SecurityError, safety.require_scan, status, value)

    def test_scan_failure_identifies_the_windows_error(self):
        with self.assertRaisesRegex(safety.SecurityError, '80004005'):
            safety.require_scan(-2147467259, 0)

    def test_policy_decisions(self):
        never = mock.Mock(side_effect=AssertionError("No prompt permitted"))
        safety.allow_execution(0, never)
        self.assertRaises(safety.SecurityError, safety.allow_execution, -1, never)
        safety.allow_execution(1, lambda: (0, 2))
        for result in [(0,0), (0,1), (-1,2), (1,2)]:
            self.assertRaises(safety.SecurityError, safety.allow_execution, 1, lambda: result)

    def test_denied_or_quarantined_update_never_runs(self):
        for action in ('deny', 'alter', 'removed', 'missing-before-scan'):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as d:
                target = Path(d) / u.EXE
                target.write_bytes(b'prior')
                artwork = Path(d) / 'proof.pdf'
                artwork.write_bytes(b'original')
                staged = Path(d) / 'staged.exe'
                if action != 'missing-before-scan':
                    staged.write_bytes(b'candidate')
                def inspect(path, url, data, report):
                    self.assertEqual(data, b'candidate')
                    if action == 'deny':
                        raise safety.SecurityError('denied')
                    if action == 'alter':
                        path.write_bytes(b'modified')
                    if action == 'removed':
                        path.unlink()
                wait = mock.Mock()
                with (mock.patch.object(u, 'parent', return_value=(target, wait)),
                      mock.patch.object(u, 'inspect_pe'),
                      mock.patch.object(u, 'download', return_value=(staged, u.sha(b'candidate'))),
                      mock.patch.object(safety, 'approve', side_effect=inspect) as approve,
                      mock.patch.object(u, 'progress') as progress,
                      mock.patch.object(u, 'self_test') as run,
                      mock.patch.object(u, 'backup_original') as backup,
                      mock.patch.object(u, 'swap') as swap):
                    self.assertRaises(u.UpdateError, u.install, u.Release('9.0.0','unused',0,''))
                    self.assertEqual(approve.call_count, int(action != 'missing-before-scan'))
                    for obj in (wait, progress, run, backup, swap):
                        obj.assert_not_called()
                self.assertEqual(target.read_bytes(), b'prior')
                self.assertEqual(artwork.read_bytes(), b'original')
                self.assertEqual(set(Path(d).iterdir()), {target,artwork})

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
    def test_native_windows_attachment_on_text(self):
        class ConsentRequired(Exception):
            pass
        def decline(key, message):
            self.assertEqual(message,'等待 Windows 安全确认')
            raise ConsentRequired()
        with tempfile.TemporaryDirectory() as d:
            file=Path(d)/'SHA256SUMS.txt'
            content=b'Ordinary text for the Windows attachment policy test.'
            file.write_bytes(content)
            src=f'https://github.com/{u.REPO}/releases/download/v{u.CURRENT}/SHA256SUMS.txt'
            try:
                safety.save_attachment(file,src,decline)
            except ConsentRequired:
                pass
            self.assertEqual(file.read_bytes(),content)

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
