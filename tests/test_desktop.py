"""Diagnostics and standalone application checks."""
import os,sys,subprocess,tempfile,unittest,shutil,time,ctypes
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'core'),str(root/'ci')]
import release_package as u
from diagnostics import Signals,EMPTY
exe=root/'dist'/'PDFVectorTrim.exe'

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
