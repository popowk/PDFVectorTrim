"""Run with Python 3.12/3.13 + pypdfium2. Optional VTPDF / VTEDIT pair for a real-file regression."""
import tempfile,sys,os,unittest,shutil,subprocess,concurrent.futures
from pathlib import Path
from unittest import mock
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'core'),str(root/'core'/'pypdf.zip')]
import engine,illustrator
from pypdf import PdfWriter,PdfReader
from pypdf.generic import NameObject as N,DictionaryObject as D,ArrayObject as A,NumberObject as Num,FloatObject as F,DecodedStreamObject as Stream,BooleanObject as Bool

def stream(data):
    s=Stream();s.set_data(data);return s

def sample(path,pages=1,kind='plain',mode=None):
    w=PdfWriter()
    for i in range(pages):
        g=w.add_blank_page(width=340+i,height=256)
        body=b'q 0.2 0.4 0.7 rg 10 10 20 20 re f Q\n'*300
        if kind=='dots':
            cs=D({N('/Ink'):N('/DeviceRGB')})
            states=D({N('/Off'):D({N('/CA'):Num(1),N('/ca'):Num(1)}),N('/Layer'):D({N('/CA'):F(.8),N('/ca'):F(.8)})})
            group=D({N('/S'):N('/Transparency'),N('/I'):Bool(False),N('/K'):Bool(False)})
            xo=D();g[N('/Group')]=group
            g[N('/Resources')]=D({N('/XObject'):xo,N('/ColorSpace'):cs,N('/ExtGState'):states})
            for side in [0,1]:
                code=(b'/Ink CS 0.12 0.36 0.61 SCN 0.8 w 10 M 1 j 1 J []0 d ' if side else b'/Ink cs 0.12 0.36 0.61 scn ')
                code+=b'/Perceptual ri /Off gs q 1 0 0 1 120 100 cm 0 0 m 0 -4 -6 -4 -6 0 c -6 4 0 4 0 0 c '+(b'S' if side else b'f')+b' Q'
                if side and mode=='offset':code=code.replace(b'120 100',b'122 100')
                if side and mode=='color':code=code.replace(b'0.12 ',b'0.22 ')
                if side and mode=='unclosed':code=code.replace(b'0 0 c S',b'1 0 c S')
                f=stream(code)
                f.update({N('/Type'):N('/XObject'),N('/Subtype'):N('/Form'),N('/Group'):group,
                          N('/BBox'):A(map(Num,[118 if mode=='clip' else 80,50,155,140])),
                          N('/Resources'):D({N('/ColorSpace'):cs,N('/ExtGState'):states})})
                xo[N('/Mark'+str(side))]=w._add_object(f)
            body+=b'q 0 g /Layer gs 0 TL/Mark0 Do Q\nq 0 g /Layer gs 0 TL/Mark1 Do Q\n'
        if kind=='report':
            w.root_object[N('/PageMode')]=N('/UseNone')
            g[N('/Trans')]=D()
        if kind=='raw':body=b'0 0 8 8 re f'
        if kind=='preserve':g[N('/PieceInfo')]=D({N('/Studio'):D()})
        g[N('/Contents')]=w._add_object(stream(body))
    if kind=='encrypted':w.encrypt('test')
    if kind=='action':w.root_object[N('/AA')]=D()
    w.write(path)
    return path

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='VT 中文 (test) & ')
        self.dir=Path(self.tmp.name);self.p=self.dir/'中文 % ! & (3).pdf'
    def tearDown(self):self.tmp.cleanup()
    def test_ordinary_two_pages(self):
        p=sample(self.p,2);d=p.read_bytes()
        r=engine.process(p)
        self.assertEqual((r.mode,r.pages,r.mean),('compressed',2,0))
        self.assertEqual(p.read_bytes(),d)
        self.assertEqual(len(PdfReader(r.output).pages),2)
    def test_report_empty_transition(self):
        r=engine.process(sample(self.p,3,'report'),parallel=False)
        self.assertEqual((r.pages,r.mode),(3,'compressed'))
        self.assertEqual(PdfReader(r.output).root_object['/PageMode'],'/UseNone')
    def test_paired_color_paths(self):
        p=sample(self.p,2,'dots')
        r=engine.process(p)
        self.assertEqual((r.mode,r.markers,r.nodes),('vector',2,4))
        self.assertNotIn('/XObject',PdfReader(r.output).pages[0]['/Resources'])
    def test_mismatch(self):
        for mode in ['color','clip','offset','unclosed']:
            p=sample(self.p,1,'dots',mode)
            r=engine.process(p,parallel=False)
            self.assertFalse(r.markers)
            self.assertIn('/XObject',PdfReader(r.output).pages[0]['/Resources'])
    def test_special_data(self):
        for kind in ['preserve','raw']:
            p=sample(self.p,kind=kind);r=engine.process(p,parallel=False)
            self.assertEqual(r.mode,'copy')
            self.assertEqual(p.read_bytes(),r.output.read_bytes())
            self.assertNotEqual(p,r.output)
    def test_reject(self):
        for kind in ['action','encrypted']:
            with self.assertRaises(engine.Invalid):engine.process(sample(self.p,kind=kind))
        self.p.write_bytes(b'garbage')
        with self.assertRaises(engine.Invalid):engine.process(self.p)
        self.assertFalse((self.dir/'VectorTrim').exists())
    def test_conflict(self):
        p=sample(self.p)
        first=engine.process(p,parallel=False)
        first.output.write_bytes(b'user changes in this copy')
        second=engine.process(p,parallel=False)
        self.assertNotEqual(first.output,second.output)
        self.assertEqual(first.output.read_bytes(),b'user changes in this copy')
        self.assertTrue(second.output.name.endswith('-2.pdf'))
    def test_mixed_user_paths(self):
        p=sample(self.p);d=p.read_bytes()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            paths=list(pool.map(lambda _:engine.publish(p,d,d,'copy'),range(12)))
        self.assertEqual(len(set(paths)),12)
        self.assertEqual(p.read_bytes(),d)
        self.assertTrue(all(z.read_bytes()==d for z in paths))
    def test_readonly(self):
        p=sample(self.p);p.chmod(0o444)
        try:
            r=engine.process(p,parallel=False)
            self.assertTrue(r.output.is_file())
        finally:p.chmod(0o600)
    def test_concurrent_save(self):
        p=sample(self.p)
        def changed(n,_):
            if n==90:p.write_bytes(b'changed elsewhere')
        with self.assertRaises(engine.Invalid):engine.process(p,changed,False)
        self.assertEqual(p.read_bytes(),b'changed elsewhere')
        self.assertEqual(list((self.dir/'VectorTrim').iterdir()),[])
    def test_comparison_guards(self):
        m=[300,200,0,'text',300,200,3,3]
        with self.assertRaises(engine.Mismatch):engine.compare(([m],bytes(3)),([m[:-1]+[2]],bytes([240,0,0])),[1])
        with self.assertRaises(engine.Mismatch):engine.compare(([m],bytes(3)),([m],bytes(3)),[1])
        with mock.patch.object(engine,'compare',side_effect=engine.Mismatch('test')):
            r=engine.process(sample(self.p),parallel=False)
            self.assertEqual(r.mode,'copy')
            self.assertEqual(r.output.read_bytes(),self.p.read_bytes())
    def test_detect_versions(self):
        self.assertEqual(illustrator.exe_in(r'"D:\程序\Adobe Illustrator 2027\Support Files\Contents\Windows\Illustrator.exe" /Automation'),r'D:\程序\Adobe Illustrator 2027\Support Files\Contents\Windows\Illustrator.exe')
        self.assertIsNone(illustrator.exe_in(r'D:\Adobe\Reader.exe'))
        self.assertGreater(illustrator.rank((31,0,1,0),False),illustrator.rank((31,2,0,0),True))
    def test_launch_never_original(self):
        p=sample(self.p);r=engine.process(p,parallel=False)
        exe=self.dir/'Illustrator.exe';op=mock.Mock();op.return_value.wait.return_value=0
        with mock.patch.object(illustrator,'checked_program') as checked:
            illustrator.launch(exe,r.output,p,op)
            checked.assert_called_once_with(exe)
        self.assertEqual(op.call_args.args[0],[str(exe),str(r.output.resolve())])
        self.assertFalse(op.call_args.kwargs['shell'])
        with self.assertRaises(ValueError):illustrator.launch(exe,p,p,op)
        with self.assertRaises(ValueError):illustrator.launch(self.dir/'other.exe',r.output,p,op)
        op.assert_called_once()
    def test_unverified_program_preserves_saved_copy(self):
        import run
        src=sample(self.p)
        original=src.read_bytes()
        records=[]
        with mock.patch.object(run,'line',side_effect=lambda k,v:records.append((k,v))), \
             mock.patch.object(illustrator,'detect',side_effect=illustrator.UnverifiedProgram(illustrator.VERIFY_ERROR)), \
             mock.patch.object(illustrator,'launch') as launch:
            self.assertEqual(run.dispatch([str(src)]),1)
            launch.assert_not_called()
        dest=Path(dict(records)['O'])
        self.assertTrue(dest.is_file())
        self.assertFalse(dest.samefile(src))
        self.assertIn(('W',illustrator.VERIFY_ERROR),records)
        self.assertNotIn('E',dict(records))
        self.assertEqual(original,src.read_bytes())
    def test_one_launch_warning_per_saved_file(self):
        import run
        files=[sample(self.dir/f'paper-{n}.pdf') for n in (1,2)]
        with mock.patch.object(run,'line') as line, mock.patch.object(illustrator,'detect',
                side_effect=illustrator.UnverifiedProgram('无法核验')) as detect, mock.patch.object(illustrator,'launch') as launch:
            self.assertEqual(run.dispatch(list(map(str,files))),1)
            detect.assert_called_once()
            launch.assert_not_called()
            self.assertEqual([v for (k,v),kw in line.call_args_list if k=='W'],['无法核验']*2)
            self.assertFalse(any(k=='E' for (k,_),kw in line.call_args_list))
            self.assertTrue(all(Path(v).is_file() for (k,v),kw in line.call_args_list if k=='O'))

    def test_cli(self):
        p=sample(self.p);f=self.dir/'另 一份.PDF';shutil.copyfile(p,f)
        child=subprocess.run([sys.executable,'-I','-B','-u',str(root/'core/run.py'),'--no-open',str(p),str(f)],capture_output=True)
        self.assertEqual(child.returncode,0,child.stdout)
        self.assertEqual(child.stdout.count(b'O\t'),2)
        self.assertEqual(child.stdout.count(b'K\tcompressed'),2)
        self.assertIn(b'B\t',child.stdout)
    def test_ui_protocol_mixed_batch(self):
        a=sample(self.dir/'first.pdf',1,'dots')
        b=sample(self.dir/'second.pdf',3,'plain')
        c=sample(self.dir/'third.pdf',1,'preserve')
        bad=self.dir/'broken.pdf';bad.write_bytes(b'NOT A PDF')
        files=[a,b,bad,c]
        original=[f.read_bytes() for f in files]
        cmd=[sys.executable,'-I','-B',str(root/'core/run.py'),'--no-open',*map(str,files)]
        run=subprocess.run(cmd,capture_output=True)
        self.assertEqual(run.returncode,1)
        records=[]
        for line in run.stdout.decode('utf-8').splitlines():
            k,value=line.split('\t',1)
            if k=='F':records.append({})
            records[-1][k]=value
        self.assertEqual([q['F'] for q in records],[f.name for f in files])
        self.assertEqual([q.get('K') for q in records],['vector','compressed',None,'copy'])
        for i in [0,1,3]:
            q=records[i]
            self.assertTrue(all(key in q for key in 'OSTRVGDK'))
            self.assertNotIn('A',q)
            self.assertNotIn('E',q)
            self.assertNotEqual(Path(q['O']),files[i])
            self.assertTrue(Path(q['O']).is_file())
        self.assertIn('E',records[2]);self.assertNotIn('O',records[2])
        self.assertTrue(records[1]['V'].endswith('3 页'))
        self.assertEqual(records[-1]['G'],'10000')
        self.assertEqual(records[-1]['R'],'0%')
        self.assertEqual([f.read_bytes() for f in files],original)
    def test_limits(self):
        with self.assertRaises(engine.Invalid):engine.process(sample(self.p,81),parallel=False)
        child=subprocess.run([sys.executable,'-I','-B',str(root/'core/run.py'),'--no-open']+[str(self.p)]*25,capture_output=True)
        self.assertEqual(child.returncode,1)
        self.assertIn(b'E\t',child.stdout)
        self.assertFalse((self.dir/'VectorTrim').exists())
    @unittest.skipUnless(os.getenv('VTPDF') and os.getenv('VTEDIT'),'optional private case')
    def test_real_case(self):
        shutil.copyfile(os.environ['VTPDF'],self.p)
        original=engine.sha(self.p.read_bytes())
        r=engine.process(self.p)
        self.assertEqual(r.mode,'vector')
        self.assertEqual(r.output.read_bytes(),Path(os.environ['VTEDIT']).read_bytes())
        self.assertEqual(engine.sha(self.p.read_bytes()),original)
        self.assertLess(r.mean,.35)
if __name__=='__main__':unittest.main(verbosity=2)
