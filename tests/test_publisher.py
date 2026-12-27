"""Only a verified Adobe installation may receive a generated copy."""
from contextlib import contextmanager, ExitStack, nullcontext
import ctypes as c
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'core'))
import illustrator as ai
import publisher


class PublisherPolicy(unittest.TestCase):
    def setUp(self):
        scope = ExitStack()
        self.addCleanup(scope.close)
        self.folder = Path(scope.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.app = self.folder/'Illustrator.exe'
        self.original = self.folder/'original.pdf'
        self.output = self.folder/'copy.pdf'
        for p in (self.app, self.original, self.output):
            p.write_text('test document', encoding='ascii')
        self.invoke = Mock()
        self.invoke.return_value.wait.return_value = 0
        self.signer = scope.enter_context(patch.object(ai, 'verified_signer', return_value='Adobe Inc.'))
        self.version = scope.enter_context(patch.object(ai, 'version', return_value=(31, 0, 1, 0)))
        self.lock = scope.enter_context(patch.object(ai, 'locked_file', side_effect=lambda p:nullcontext(78)))
        self.running = scope.enter_context(patch.object(ai, 'running', return_value=[str(self.app)]))
        self.registered = scope.enter_context(patch.object(ai, 'registered', return_value=[]))
        scope.enter_context(patch.object(ai, 'standard', return_value=[]))
        self.choice = scope.enter_context(patch.object(ai, 'choice', return_value=None))

    def launch(self):
        ai.launch(self.app, self.output, self.original, self.invoke)

    def test_selection_and_launch_both_fail_closed(self):
        for org in (None, '', 'Another Publisher', 'Adobe Inc. Other', 'Adobe Inc.\x00'):
            with self.subTest(org=org):
                self.signer.return_value = org
                self.assertRaises(ai.UnverifiedProgram, ai.find_installation)
                self.assertRaises(ai.UnverifiedProgram, self.launch)
        self.choice.assert_not_called()
        self.invoke.assert_not_called()
        self.assertEqual(self.original.read_bytes(), b'test document')
        self.assertEqual(self.output.read_bytes(), b'test document')

    def test_pick_only_verified_program_and_recheck_before_launch(self):
        other = self.folder/'Adobe'/'Illustrator.exe'
        other.parent.mkdir()
        other.touch()
        self.registered.return_value = [str(other)]
        self.signer.side_effect = [None, 'Adobe Inc.', None]
        self.assertEqual(ai.find_installation(), other)
        self.assertRaises(ai.UnverifiedProgram, ai.launch, other, self.output, self.original, self.invoke)
        self.invoke.assert_not_called()

    def test_manual_picker_cannot_override_verification(self):
        self.running.return_value = []
        self.choice.return_value = str(self.app)
        self.signer.return_value = None
        self.assertRaises(ai.UnverifiedProgram, ai.find_installation)
        self.signer.return_value = 'Adobe Systems Incorporated'
        self.assertEqual(ai.find_installation(), self.app)
        self.version.return_value = (30, 0, 0, 0)
        self.assertRaises(ValueError, self.launch)
        self.invoke.assert_not_called()

    def test_unavailable_trust_service_and_inaccessible_program(self):
        self.signer.side_effect = OSError('unavailable')
        self.assertRaises(ai.UnverifiedProgram, self.launch)
        self.lock.side_effect = PermissionError('locked')
        self.assertRaises(ai.UnverifiedProgram, self.launch)
        self.invoke.assert_not_called()

    def test_resolve_alias_before_both_checks(self):
        alias=self.folder/'short'/'..'/'Illustrator.exe'
        (self.folder/'short').mkdir()
        self.running.return_value=[str(alias)]
        self.assertEqual(ai.find_installation(),self.app)
        self.lock.assert_called_once_with(self.app)

    def test_actionable_issuer_path_and_trust_messages(self):
        self.signer.side_effect=publisher.TrustFailure(0x800B010A)
        self.assertRaisesRegex(ai.UnverifiedProgram,'证书链.*800B010A',ai.find_installation)
        self.lock.side_effect=PermissionError('denied')
        self.assertRaisesRegex(ai.UnverifiedProgram,'路径或访问权限',self.launch)
        self.invoke.assert_not_called()

    def test_secondary_signature_has_independent_trust_state(self):
        history=[]
        def invoke(hwnd,action,ptr):
            data=c.cast(ptr,c.POINTER(publisher._TrustData)).contents
            opt=c.cast(data.settings,c.POINTER(publisher._SignatureSettings)).contents
            history.append((data.action,opt.index))
            if data.action==2:return 0
            self.assertTrue(data.flags & 0x1000)
            if not opt.index:
                opt.secondary=2
                return 0x800B010A
            data.state=70+opt.index
            opt.verified=opt.index
            return 0
        with patch.object(publisher,'_library'),patch.object(publisher,'_function',return_value=invoke), \
             patch.object(publisher,'_organization',return_value='Adobe Inc.') as org:
            self.assertEqual(publisher.verified_signer(self.app,42),'Adobe Inc.')
            self.assertEqual(history,[(1,0),(2,0),(1,1),(2,1)])
            self.assertEqual(org.call_args.args[-1],71)

    def test_reject_tampered_revoked_or_unsigned_file(self):
        for status in (0x80096010,0x800B010C,0x800B0100):
            def invoke(hwnd,action,ptr):
                data=c.cast(ptr,c.POINTER(publisher._TrustData)).contents
                opt=c.cast(data.settings,c.POINTER(publisher._SignatureSettings)).contents
                self.assertEqual(opt.index,0)
                opt.secondary=3
                return status
            with patch.object(publisher,'_library'),patch.object(publisher,'_function',return_value=invoke), \
                 patch.object(publisher,'_organization') as org:
                self.assertRaises(publisher.TrustFailure,publisher.verified_signer,self.app,42)
                org.assert_not_called()

    def test_hold_file_through_process_creation(self):
        events = []
        @contextmanager
        def lock(path):
            events.append('lock')
            try:
                yield 42
            finally:
                events.append('close')
        self.lock.side_effect = lock
        self.signer.side_effect = lambda *_: events.append('verify') or 'Adobe Inc.'
        self.invoke.side_effect = lambda *a, **kw: events.append('launch') or self.invoke.return_value
        self.launch()
        self.signer.assert_called_once_with(self.app, 42)
        self.assertEqual(events, ['lock','verify','launch','close'])
        self.assertFalse(self.invoke.call_args.kwargs['shell'])

    def test_wintrust_closes_state_even_when_verification_fails(self):
        actions = []
        def call(hwnd, action, ptr):
            data = c.cast(ptr, c.POINTER(publisher._TrustData)).contents
            actions.append(data.action)
            self.assertTrue(data.flags & 0x1000)
            self.assertEqual(data.file.contents.handle, 42)
            return 1
        with patch.object(publisher, '_library'), patch.object(publisher, '_function', return_value=call), \
             patch.object(publisher, '_organization') as read:
            self.assertIsNone(publisher.verified_signer(self.app, 42))
            self.assertEqual(actions, [1, 2])
            read.assert_not_called()


@unittest.skipUnless(os.name == 'nt', 'requires native Windows Authenticode')
class WindowsTrust(unittest.TestCase):
    def test_signed_third_party_and_unsigned_input(self):
        # Read the locked upstream Python binary as data only. No process is launched.
        dep = next((ROOT/'build'/'deps').glob('python-*-embed-amd64.zip'))
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(dep) as archive:
            sample = Path(tmp).resolve()/'python.exe'
            sample.write_bytes(archive.read('python.exe'))
            with publisher.locked_file(sample) as handle:
                self.assertEqual(publisher.verified_signer(sample, handle), 'Python Software Foundation')
                with self.assertRaises(PermissionError):
                    with sample.open('ab'):
                        pass
            sample.write_bytes(b'unsigned test fixture')
            with publisher.locked_file(sample) as handle:
                self.assertRaises(publisher.TrustFailure,publisher.verified_signer,sample,handle)

    def test_network_and_relative_paths_are_rejected(self):
        for p in (Path(r'\\example.invalid\share\Illustrator.exe'), Path('Illustrator.exe')):
            with self.assertRaises(ValueError), publisher.locked_file(p):
                self.fail('Unexpected path accepted')


if __name__ == '__main__':
    unittest.main()
