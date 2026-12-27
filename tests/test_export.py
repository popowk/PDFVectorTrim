"""Regression coverage for native paths, local comparisons and shared resources."""
from pathlib import Path
from xml.etree import ElementTree as ET
import json,os,re,sys,subprocess,tempfile,unittest,zipfile
from PIL import Image,ImageDraw
from pptx import Presentation
from test_all import D,N,Num,A,PdfWriter,PdfReader,root,stream
import engine,artwork,exports,review,probe,vectors,drawingml

def paper(path,caption=True):
    pdf=PdfWriter()
    font=pdf._add_object(D({N('/Type'):N('/Font'),N('/Subtype'):N('/Type1'),N('/BaseFont'):N('/Helvetica')}))
    for k in range(2):
        pg=pdf.add_blank_page(width=400,height=600)
        pg[N('/Resources')]=D({N('/Font'):D({N('/F1'):font})})
        code=(b'BT /F1 12 Tf 36 535 Td (Paper body) Tj ET\n'
              b'q 0.2 0.4 0.7 rg 60 240 180 120 re f Q\n'
              b'q 1 0.3 0.2 RG 3 w 80 255 m 80 320 180 300 215 338 c S Q\n'
              b'BT /F1 14 Tf 80 310 Td (Value & label) Tj ET\n')
        if caption and k==1:code+=b'BT /F1 11 Tf 60 216 Td (Figure 2. A test chart.) Tj ET\n'
        pg[N('/Contents')]=pdf._add_object(stream(code))
    pdf.write(path)
    return path

def shared(path,different=False):
    w=PdfWriter()
    def image(value):
        im=stream(bytes(value)*4)
        im.update({N('/Type'):N('/XObject'),N('/Subtype'):N('/Image'),N('/ColorSpace'):N('/DeviceRGB'),
                   N('/BitsPerComponent'):Num(8),N('/Width'):Num(2),N('/Height'):Num(2)})
        return w._add_object(im)
    xo=D({N('/A'):image([15,50,180]),N('/B'):image([15,50,181 if different else 180]),N('/C'):image([220,4,80])})
    res=w._add_object(D({N('/XObject'):xo}))
    prefix=w._add_object(stream(b'q\n'+b'% keep shared data\n'*120));suffix=w._add_object(stream(b'Q\n'))
    for mid in (b'q 20 0 0 20 10 40 cm /A Do Q q 20 0 0 20 50 40 cm /B Do Q\n',b'30 0 0 20 40 5 cm /C Do\n'):
        p=w.add_blank_page(width=100,height=100);p[N('/Resources')]=res
        p[N('/Contents')]=A([prefix,w._add_object(stream(mid)),suffix])
    w.write(path)
    return path

def graphic(path,kind):
    im=Image.new('RGB',(180,100),'white');d=ImageDraw.Draw(im)
    d.rectangle((30,24,58,90),fill='#554acc');d.ellipse((80,16,140,66),fill='#33acaa')
    im.save(path,kind)
    return path

def silent(*args):pass

class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='VT Tests & ')
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)
        self.src=self.dir/'PDF & Chart 例.pdf'

    def test_drawingml_and_svg(self):
        src=paper(self.src);content=src.read_bytes()
        result,paths=exports.convert(src,'svg',False,silent)
        self.assertEqual((result.pages,len(paths)),(2,2))
        self.assertEqual(len(list(paths[0].parent.iterdir())),2)
        s=paths[1].read_text(encoding='utf8')
        self.assertIn('Value &amp; label',s);self.assertIn('<path',s)
        self.assertNotIn('<image',s);self.assertNotIn('file:',s)
        _,decks=exports.convert(src,'pptx',False,silent)
        deck=Presentation(str(decks[0]))
        self.assertEqual(len(deck.slides),2)
        self.assertTrue(any(v.has_text_frame and 'Value &' in v.text for v in deck.slides[1].shapes))
        with zipfile.ZipFile(decks[0]) as z:
            self.assertIn(b'<a:cubicBezTo>',z.read('ppt/slides/slide1.xml'))
            self.assertFalse(any(k.startswith('ppt/media/') for k in z.namelist()))
        self.assertEqual(content,src.read_bytes())
        _,again=exports.convert(src,'pptx',False,silent)
        self.assertNotEqual(decks,again)

    def test_incomplete_export_leaves_no_partial_files(self):
        src=paper(self.src)
        raw=src.read_bytes()
        with self.assertRaises(engine.Invalid):
            engine.save_outputs(src,raw,[('-p001.svg',b'<svg/>'),('-p002.svg',b'')])
        self.assertEqual(list((self.dir/'VectorTrim').iterdir()),[])
        self.assertEqual(src.read_bytes(),raw)

    def test_export_rechecks_original_after_staging(self):
        src=paper(self.src)
        def outputs():
            yield '-p001.svg',b'<svg/>'
            src.write_bytes(b'edited during export')
            yield '-p002.svg',b'<svg/>'
        with self.assertRaises(engine.Invalid):
            engine.save_outputs(src,src.read_bytes(),outputs())
        self.assertEqual(src.read_bytes(),b'edited during export')
        self.assertEqual(list((self.dir/'VectorTrim').iterdir()),[])

    def test_figures_only(self):
        self.assertTrue(probe.CAPTION.search('标题\n图 12：分类'))
        self.assertTrue(probe.CAPTION.search('Fig. S2a. Text'))
        self.assertFalse(probe.CAPTION.search('See Figure 2.'))
        src=paper(self.src)
        _,files=exports.convert(src,'svg',True,silent)
        self.assertEqual(len(files),1)
        self.assertIn('Fig-001',files[0].stem)
        text=files[0].read_text(encoding='utf-8')
        self.assertIn('Value &amp;',text);self.assertNotIn('Paper body',text)
        self.assertNotIn('Figure 2.',text)
        _,decks=exports.convert(src,'pptx',True,silent)
        self.assertEqual(len(Presentation(str(decks[0])).slides),1)
        with self.assertRaises(ValueError):exports.convert(paper(src,False),'svg',True,silent)

    def test_trace_each_format_and_mixed_batch(self):
        files=[]
        for kind in ('PNG','JPEG','WEBP'):
            src=graphic(self.dir/('图.'+kind),kind)
            files.append(src);original=src.read_bytes()
            r,paths=exports.convert(src,'pptx',False,silent)
            self.assertEqual(r.mode,'pptx')
            with zipfile.ZipFile(paths[0]) as z:
                slide=z.read('ppt/slides/slide1.xml')
                self.assertGreaterEqual(slide.count(b'<a:custGeom>'),3)
                self.assertNotIn(b'<p:pic>',slide)
                self.assertIn(b'<a:cubicBezTo>',slide)
            self.assertEqual(src.read_bytes(),original)
        child=subprocess.run([sys.executable,'-I','-B',str(root/'core/run.py'),'--no-open',str(paper(self.src)),*map(str,files)],capture_output=True)
        self.assertEqual(child.returncode,0,child.stdout)
        output=child.stdout.decode('utf-8')
        self.assertEqual(output.count('K\tsvg'),3)
        for path in re.findall(r'^O\t(.+\.svg)$',output,re.M):
            text=Path(path).read_text(encoding='utf8')
            self.assertIn('<path',text);self.assertNotIn('<image',text)

    def test_alpha_animated_and_bad_inputs(self):
        im=Image.new('RGBA',(80,40),(0,0,0,0));d=ImageDraw.Draw(im)
        d.rectangle((10,5,30,20),fill='#aabbcc')
        im.save(self.dir/'alpha.png')
        art=vectors.trace((self.dir/'alpha.png').read_bytes())
        self.assertTrue(all(v.box[0]>1 for v in art.items))
        im.save(self.dir/'loop.png',save_all=True,append_images=[Image.new('RGBA',im.size,'red')],loop=1)
        self.assertRaises(ValueError,vectors.trace,(self.dir/'loop.png').read_bytes())
        self.assertRaises((ValueError,OSError),vectors.trace,b'broken')
        self.assertRaises(ValueError,vectors.parse_path,'M0,0R1,1')

    def test_resources_and_shared_contents(self):
        for different in (False,True):
            src=shared(self.src,different)
            r=engine.process(src,parallel=False)
            self.assertEqual(r.mode,'compressed')
            self.assertEqual(r.resources,(3,0 if different else 1))
            self.assertEqual(engine.proof(src.read_bytes())[1],engine.proof(r.output.read_bytes())[1])
            pages=PdfReader(r.output).pages
            a=pages[0]['/Resources']['/XObject'];b=pages[1]['/Resources']['/XObject']
            self.assertEqual(set(a),{'/A','/B'});self.assertEqual(set(b),{'/C'})
            self.assertEqual(a.raw_get('/A')==a.raw_get('/B'),not different)
            self.assertIn(b'/C Do',engine.get_body(pages[1]))
            self.assertNotIn(b'/C Do',engine.get_body(pages[0]))
        _,f=exports.convert(src,'svg',False,silent)
        self.assertIn('data:image/png;base64,',f[0].read_text(encoding='utf8'))
        _,f=exports.convert(src,'pptx',False,silent)
        self.assertEqual(len(Presentation(str(f[0])).slides[0].shapes),2)

    def test_review_is_opt_in_and_detects_edits(self):
        src=paper(self.src);r=engine.process(src,parallel=False)
        self.assertFalse(list(r.output.parent.glob('*.html')))
        args=(src,r.output,*r.fingerprint.split())
        report=review.report(*args)
        s=report.read_text(encoding='utf8')
        obj=json.loads(re.search('id="payload">(.*?)</script>',s).group(1))
        self.assertEqual(obj['name'],src.name);self.assertEqual(len(obj['pages']),2)
        self.assertTrue(obj['pages'][1]['fig']);self.assertFalse(obj['pages'][0]['fig'])
        self.assertEqual(obj['pages'][1]['mae'],0)
        self.assertNotIn('<script src=',s)
        self.assertNotEqual(report,review.report(*args))
        r.output.write_bytes(b'edited')
        self.assertRaises(ValueError,review.report,*args)
        self.assertEqual(probe.classify([[4,1,3,True,False]]),'矢量与位图（抽样）')

    @unittest.skipUnless(os.name=='nt' and os.getenv('GITHUB_ACTIONS')=='true','disposable Windows browser')
    def test_local_report_in_chrome(self):
        chrome=Path(os.environ['ProgramFiles'])/'Google/Chrome/Application/chrome.exe'
        if not chrome.is_file():self.skipTest('no Chrome on this runner')
        src=paper(self.src);r=engine.process(src,parallel=False)
        report=review.report(src,r.output,*r.fingerprint.split())
        from playwright.sync_api import sync_playwright,expect
        with sync_playwright() as driver:
            browser=driver.chromium.launch(executable_path=str(chrome),headless=True)
            try:
                tab=browser.new_page()
                errors=[]
                tab.on('pageerror',lambda err:errors.append(str(err)))
                tab.goto(report.as_uri())
                tab.locator('#next').click()
                expect(tab.locator('#page')).to_have_value('1')
                tab.locator('#sweep').fill('750')
                self.assertEqual(tab.locator('#bar').evaluate('(el)=>el.style.left'),'75%')
                tab.locator('#diff').click()
                expect(tab.locator('#canvas')).to_be_visible(timeout=15000)
                self.assertTrue(tab.locator('#canvas').evaluate('(el)=>el.width>0 && el.getContext("2d").getImageData(0,0,1,1).data[3]===255'))
                tab.locator('#zoom').click()
                tab.locator('#diff').click()
                expect(tab.locator('#canvas')).to_be_hidden()
                tab.locator('#prev').click()
                expect(tab.locator('#page')).to_have_value('0')
                self.assertEqual(errors,[])
            finally:browser.close()

    def test_clipping(self):
        p=artwork.Item('path',(-5,10,40,10),path=(('M',-5,10),('L',40,10)),stroke=artwork.BLACK,width=1)
        self.assertEqual(drawingml.ppt_path(p,(0,0,10,30))[1],(0,10,10,10))
        p.clips=((('M',0,0),('L',8,2),('L',1,7),('Z',)),)
        self.assertRaises(ValueError,drawingml.ppt_path,p,(0,0,100,100))

    @unittest.skipUnless(os.name=='nt','native embedded Windows application')
    def test_packaged_export(self):
        exe=root/'dist'/'PDFVectorTrim.exe'
        src=paper(self.src)
        img=graphic(self.dir/'figure.webp','WEBP')
        for fmt in ('--pptx','--svg'):
            subprocess.run([str(exe),'--no-open',fmt,'--figures',str(src),str(img)],check=True,timeout=65)
        folder=src.parent/'VectorTrim'
        self.assertEqual(len(list(folder.glob('*.svg'))),2)
        self.assertEqual(len(list(folder.glob('*.pptx'))),2)
        for file in folder.glob('*.pptx'):self.assertTrue(len(Presentation(str(file)).slides[0].shapes)>1)
        for file in folder.glob('*.svg'):ET.parse(file)

if __name__=='__main__':unittest.main()
