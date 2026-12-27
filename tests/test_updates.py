import io,os,sys,subprocess,tempfile,unittest,shutil,time,ctypes
from pathlib import Path
from unittest import mock
from urllib.request import Request
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'core'))
import updates as u
from diagnostics import Signals,EMPTY
exe=root/'dist'/'PDFVectorTrim.exe'
next_version='.'.join(map(str,(*u.number(u.CURRENT)[:2],u.number(u.CURRENT)[2]+1)))

def descriptor(v=next_version,raw=b'x'*66000):
    return {'tag_name':'v'+v,'prerelease':False,'draft':False,'assets':[
        {'name':u.ARCHIVE,'state':'uploaded','browser_download_url':f'https://github.com/{u.REPO}/releases/download/v{v}/{u.ARCHIVE}',
         'size':len(raw),'digest':'sha256:'+u.sha(raw)}]}

class Updates(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp=Path(t.name);self.target=self.tmp/'PDFVectorTrim.exe';self.target.write_bytes(b'old')
        self.stage=self.tmp/'new.exe';self.stage.write_bytes(b'new')
    def test_opens_official_release_only(self):
        self.assertEqual(u.parse(descriptor()).version,next_version)
        self.assertTrue(u.number('1.10.0')>u.number('1.9.99'))
        self.assertIsNone(u.parse(descriptor(u.CURRENT)))
        self.assertIsNone(u.parse(descriptor('0.9.0')))
        for tag in ('v1.0.0-beta','v01.0.0','v1.0', 'x1.2.3', 'v1.3.90000', 'v1.2.3/../../','v1.2.3\n'):
            self.assertRaises(u.UpdateError,u.parse,dict(descriptor(),tag_name=tag))
        for option in ('draft','prerelease'):
            self.assertRaises(u.UpdateError,u.parse,dict(descriptor(),**{option:True}))
    def test_ambiguous_and_unsigned_metadata(self):
        d=descriptor();d['assets']*=2
        self.assertRaises(u.UpdateError,u.parse,d)
        for name,v in [('size',0),('size',u.MAX_SIZE+1),('state','new'),('name','bad.exe'),('digest',None),('digest','sha256:x'),('browser_download_url','https://example.org/installer.exe')]:
            d=descriptor();d['assets'][0][name]=v
            self.assertRaises(u.UpdateError,u.parse,d)
    def test_redirects(self):
        handler=u.SafeRedirect();req=Request(u.parse(descriptor()).url)
        redirect=lambda v:handler.redirect_request(req,None,302,'',{},v)
        for link in ('http://objects.githubusercontent.com/bin','https://objects.githubusercontent.com.example.org/bin','https://example.org/file','file:///test'):
            self.assertRaises(u.UpdateError,redirect,link)
        self.assertEqual(redirect('https://release-assets.githubusercontent.com/example').host,'release-assets.githubusercontent.com')
    def test_corrupt_truncated_not_executable(self):
        desc=u.parse(descriptor())
        before=set(self.tmp.iterdir())
        for buf in (b'x'*66001,b'x'*65999,b'y'*66000,b'x'*66000):
            self.assertRaises(u.UpdateError,u.download,desc,self.target,lambda _:io.BytesIO(buf),lambda *_:None)
            self.assertEqual(set(self.tmp.iterdir()),before)
            self.assertEqual(self.target.read_bytes(),b'old')
    def test_changed_between_check_and_install(self):
        with mock.patch.object(u,'latest',return_value=u.parse(descriptor())),mock.patch.object(u,'progress') as p,mock.patch.object(u,'install') as install:
            u.main(['--apply',next_version,'0'*64,'66000'])
            install.assert_not_called();self.assertEqual(p.call_args.args[0],'e')
    def swap(self,backup,check,launch):
        u.swap(self.target,self.stage,backup,u.sha(b'old'),u.sha(b'new'),check,launch)
    def test_swap_keeps_original_and_artwork(self):
        artwork=self.tmp/'a.pdf';artwork.write_bytes(b'art')
        backup=u.backup_original(self.target,b'old')
        called=[]
        self.swap(backup,lambda p:called.append(p),lambda p:called.append(p))
        self.assertEqual(called,[self.target,self.target])
        self.assertEqual(backup.read_bytes(),b'old')
        self.assertEqual(self.target.read_bytes(),b'new')
        self.assertEqual(artwork.read_bytes(),b'art')
    def test_failure_restores_original(self):
        backup=u.backup_original(self.target,b'old')
        def fail(p):raise RuntimeError()
        called=[]
        self.assertRaises(u.UpdateError,self.swap,backup,fail,lambda p:called.append(p.read_bytes()))
        self.assertEqual(self.target.read_bytes(),b'old')
        self.assertEqual(called,[])
    def test_permission_denied_no_retry_or_restart(self):
        backup=u.backup_original(self.target,b'old')
        with mock.patch.object(u.os,'replace',side_effect=PermissionError()) as replace:
            launch=mock.Mock()
            self.assertRaises(PermissionError,self.swap,backup,None,launch)
            replace.assert_called_once()
            launch.assert_not_called()
        self.assertEqual(self.target.read_bytes(),b'old')
    def test_quarantine_after_swap_does_not_recreate_or_launch(self):
        backup=u.backup_original(self.target,b'old')
        launch=mock.Mock()
        self.assertRaises(u.UpdateError,self.swap,backup,lambda p:p.unlink(),launch)
        launch.assert_not_called()
        self.assertFalse(self.target.exists())
        self.assertEqual(backup.read_bytes(),b'old')
    def test_replaced_file_after_test_is_neither_run_nor_overwritten(self):
        backup=u.backup_original(self.target,b'old')
        other=self.tmp/'unrelated.exe'
        other.write_bytes(b'new')
        launch=mock.Mock()
        self.assertRaises(u.UpdateError,self.swap,backup,lambda p:other.replace(p),launch)
        launch.assert_not_called()
        self.assertEqual(self.target.read_bytes(),b'new')
        self.assertEqual(backup.read_bytes(),b'old')
    def test_modified_backup_cannot_be_restored(self):
        backup=u.backup_original(self.target,b'old')
        def fail(p):
            backup.write_bytes(b'changed')
            raise RuntimeError()
        launch=mock.Mock()
        self.assertRaises(u.UpdateError,self.swap,backup,fail,launch)
        launch.assert_not_called()
        self.assertEqual(self.target.read_bytes(),b'new')
    def test_cannot_overwrite_unrelated_change(self):
        backup=u.backup_original(self.target,b'old')
        self.target.write_bytes(b'another version')
        self.assertRaises(u.UpdateError,self.swap,backup,None,None)
        self.assertEqual(self.target.read_bytes(),b'another version')
    def test_cleanup_preserves_unrelated_file(self):
        identity=self.stage.stat()
        other=self.tmp/'other'
        other.write_bytes(b'unrelated')
        other.replace(self.stage)
        u.cleanup_owned(self.stage,identity)
        self.assertEqual(self.stage.read_bytes(),b'unrelated')

    def test_bad_replacement(self):
        backup=u.backup_original(self.target,b'old')
        self.stage.write_bytes(b'changed during handoff')
        self.assertRaises(u.UpdateError,self.swap,backup,None,None)
        self.assertEqual(self.target.read_bytes(),b'old')
    @unittest.skipUnless(exe.is_file(),'Build application first')
    def test_pe(self):
        buf=exe.read_bytes()
        u.inspect_pe(buf,u.CURRENT)
        self.assertRaises(u.UpdateError,u.inspect_pe,buf,next_version)
        self.assertRaises(u.UpdateError,u.inspect_pe,buf[:4096],u.CURRENT)
        self.assertRaises(u.UpdateError,u.inspect_pe,b'XY'+buf[2:],u.CURRENT)

class Diagnosis(unittest.TestCase):
    def test_hints_only(self):
        s=Signals();s.page(b'q 0 1 2 3 re W n \n'+b'10 15 l\n'*11000+b'Q\n')
        self.assertIn('线段密集',s.hint([[0,0,0,EMPTY,3]],'compressed'))
        self.assertIn('未提取到文字',s.hint([[0,0,0,EMPTY,3]],'compressed'))
        self.assertIn('顶层对象',s.hint([[0,0,0,'abc',10001]],'compressed'))
        self.assertNotIn('顶层对象',s.hint([[0,0,0,'abc',10001]],'vector'))
    def test_masks_and_fragments(self):
        s=Signals();s.page(b'q 0 1 2 3 re W n Q\n'*100+b'(a) Tj\n'*2000)
        h=s.hint([[0,0,0,'abc',1300]],'compressed')
        self.assertIn('裁剪',h);self.assertIn('分段',h)

@unittest.skipUnless(os.name=='nt' and exe.is_file(),'Native Windows test only')
class WindowsIntegration(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(prefix='PDFVectorTrim 空格 & ')
        self.addCleanup(t.cleanup)
        self.folder=Path(t.name);self.exe=self.folder/u.EXE
        shutil.copyfile(exe,self.exe)
    def test_short_path_maps_to_same_application(self):
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        get_short=kernel.GetShortPathNameW
        get_short.argtypes=[ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_uint]
        get_short.restype=ctypes.c_uint
        buf=ctypes.create_unicode_buffer(32768)
        self.assertTrue(0<get_short(str(self.exe),buf,len(buf))<len(buf))
        self.assertEqual(u.local_executable(buf.value),self.exe.resolve(strict=True))
        self.assertRaises(u.UpdateError,u.local_executable,'relative.exe')
        self.assertRaises(u.UpdateError,u.local_executable,'C:\\example.pdf')
        self.assertRaises(u.UpdateError,u.local_executable,r'\\server\share\program.exe')
    def test_only_one_executable_needed(self):
        self.assertEqual(len(list(self.folder.iterdir())),1)
        subprocess.run([str(self.exe),'--self-test'],check=True,timeout=60,cwd=self.folder)
        from pypdf import PdfWriter,PdfReader
        p=self.folder/'中文 100% & (1).pdf'
        w=PdfWriter();w.add_blank_page(200,240);w.write(str(p))
        raw=p.read_bytes()
        subprocess.run([str(self.exe),'--no-open',str(p)],check=True,timeout=60,cwd=self.folder)
        dest=next((self.folder/'VectorTrim').glob('*.pdf'))
        self.assertEqual(len(PdfReader(str(dest)).pages),1)
        self.assertEqual(p.read_bytes(),raw)
    def test_swap_and_launch_real_exe(self):
        target=self.folder/'second.exe';target.write_bytes(b'prior test')
        backup=u.backup_original(target,b'prior test')
        u.swap(target,self.exe,backup,u.sha(b'prior test'),u.sha(self.exe.read_bytes()),launch=u.self_test)
        self.assertEqual(backup.read_bytes(),b'prior test')
    def test_window_opens_and_closes(self):
        u32=ctypes.WinDLL('user32')
        u32.FindWindowW.argtypes=[ctypes.c_wchar_p,ctypes.c_wchar_p]
        u32.FindWindowW.restype=ctypes.c_void_p
        u32.PostMessageW.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.c_size_t,ctypes.c_ssize_t]
        u32.GetWindowThreadProcessId.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_ulong)]
        proc=subprocess.Popen([str(self.exe)],cwd=self.folder)
        try:
            for _ in range(80):
                h=u32.FindWindowW('PDFVectorTrim.Desktop.1',None)
                pid=ctypes.c_ulong()
                if h:
                    u32.GetWindowThreadProcessId(h,ctypes.byref(pid))
                    if pid.value==proc.pid:break
                time.sleep(.1)
            else:self.fail('Application window did not start')
            self.assertTrue(u32.PostMessageW(h,0x0010,0,0))
            self.assertEqual(proc.wait(timeout=10),0)
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
if __name__=='__main__':unittest.main()
